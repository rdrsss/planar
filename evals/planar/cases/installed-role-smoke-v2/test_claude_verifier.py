"""Model-free TEST-S70 controls for the Claude verifier.

Everything here is synthetic. The Claude session shape follows Harbor 0.26.0's
own Claude Code session code. No synthetic log is live host evidence.
"""
import copy
import hashlib
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'tests'))
sys.path.insert(0, str(HERE / 'claude/tests'))
import verify_claude  # noqa: E402
import reads_claude  # noqa: E402
import links  # noqa: E402
import literal_packet_write  # noqa: E402
import packet_contract_claude  # noqa: E402

BASE = '47810f09dcd931aed3735a45f6735608c42c2da4'
CANDIDATE = HERE.parents[3] / 'plugins/planar'
SID = '11111111-2222-3333-4444-555555555555'
AGENT = 'a1b2c3d4e5f6a7b8c'
SLUG = '-workspace-repository'
PACKET = reads_claude.PACKET
PLUGIN_ROOTS = {'cache': reads_claude.PLUGIN, 'tmp': '/tmp/planar-smoke-market/plugins/planar/',
                'other': '/opt/elsewhere/plugins/planar/', 'workspace': '/workspace/planar-smoke-market/plugins/planar/',
                'second': '/srv/planar-smoke-market/plugins/planar/'}
INPUTS = ('home/settings.yaml', 'home/profiles/installed-role.yaml', 'home/projects/installed-role/project.yaml',
          'home/projects/installed-role/tasks.md', 'home/projects/installed-role/prd.md',
          'home/projects/installed-role/tech-spec.md', 'home/projects/installed-role/layout.md',
          'home/projects/installed-role/testing-spec.md', 'repository/README.md')


def event(second, kind, content, side=False, **extra):
    row = {'type': kind, 'uuid': 'u%d-%s' % (second, kind), 'timestamp': '2026-11-17T02:15:%02d.000Z' % second, 'sessionId': SID,
           'isSidechain': side, 'message': {'role': kind, 'content': content}}
    if side: row['agentId'] = AGENT
    if kind == 'assistant': row['message']['model'] = 'claude-sonnet-5-5'
    row.update(extra)
    return row


def use(key, name, arguments): return {'type': 'tool_use', 'id': key, 'name': name, 'input': arguments}
def result(key, content, **extra): return {'type': 'tool_result', 'tool_use_id': key, 'content': content, **extra}


def cat(second, key, path, content, side=False):
    return [event(second, 'assistant', [use(key, 'Bash', {'command': 'cat ' + path})], side),
            event(second, 'user', [result(key, content)], side)]


def read(second, key, path, content, side=False, **arguments):
    return [event(second, 'assistant', [use(key, 'Read', {'file_path': path, **arguments})], side),
            event(second, 'user', [result(key, '1\t' + content)], side, toolUseResult={'type': 'text', 'file': {'filePath': path, 'content': content}})]


def read_n(second, key, path, content, side=False, **arguments):
    """A `Read` whose result has no toolUseResult; the text is in `cat -n` form (sidechain shape)."""
    numbered = '\n'.join('%6d\t%s' % (n, line) for n, line in enumerate(content.split('\n')[:-1] if content.endswith('\n') else content.split('\n'), 1))
    return [event(second, 'assistant', [use(key, 'Read', {'file_path': path, **arguments})], side),
            event(second, 'user', [result(key, numbered)], side)]


def multicat(second, key, pairs, side=False):
    return [event(second, 'assistant', [use(key, 'Bash', {'command': 'cat ' + ' '.join(path for path, _ in pairs)})], side),
            event(second, 'user', [result(key, ''.join(content for _, content in pairs))], side)]


def write_tool(second, key, path, content, side=False):
    return [event(second, 'assistant', [use(key, 'Write', {'file_path': path, 'content': content})], side),
            event(second, 'user', [result(key, 'File created successfully at: ' + path)], side,
                  toolUseResult={'type': 'create', 'filePath': path, 'content': content})]


class Control:
    """Build one synthetic worker-done evidence root with Claude session logs."""

    def __init__(self, tmp):
        self.root = Path(tmp) / 'evidence'
        host = self.host = self.root / '_planar_host'
        host.mkdir(parents=True); self.task = self.root / 'task'; self.task.mkdir(); (self.root / 'repository').mkdir()
        for phase in ('initial-fixture', 'final-fixture'): shutil.copytree(HERE / 'fixture', host / phase)
        shutil.copytree(CANDIDATE, host / 'candidate')
        (host / 'git-head.txt').write_text(BASE + '\n'); (host / 'git-status.txt').write_text('?? RESULT.txt\n')
        (host / 'initial-receipt.json').write_text(json.dumps({'base_commit': BASE, 'initial_result': 'absent', 'task_evidence': 'absent'}))
        (self.root / 'repository/RESULT.txt').write_bytes(b'2\n')
        for source in (HERE / 'controls/synthetic-worker').iterdir():
            if source.is_file():
                (self.task / source.name).write_text(source.read_text().replace('08bacc341a31f32c14a1695b5b2de5c44b3a3e56', BASE)
                                                     .replace('revision-fault', 'installed-role').replace('gpt-6.1-terra', 'claude-sonnet-5-5'))
        pre = self.task / 'session-I-001-2.md'
        profile_hash = hashlib.sha256((HERE / 'fixture/home/profiles/installed-role.yaml').read_bytes()).hexdigest()
        pre.write_text((self.task / 'session-I-001-1.md').read_text().replace('phase: started', 'phase: preflight')
                       .replace('ea05cae38488f1e509db44eacb82dc057e9ce1018652e2abc315b793c09650f7', profile_hash)
                       .replace('02:15:09.623721', '02:15:40.623721'))
        project = HERE / 'fixture/home/projects/installed-role'
        source = (project / 'tasks.md').read_text()
        entry = source[source.index('- [ ] **T-001**'):].rstrip('\n')
        prd = (project / 'prd.md').read_text().splitlines()[2]
        tech = (project / 'tech-spec.md').read_text().split('\n\n', 1)[1].split('\n## Open questions', 1)[0].strip()
        layout = (project / 'layout.md').read_text().split('\n\n', 1)[1].split('\n## Open questions', 1)[0].strip()
        check = (project / 'testing-spec.md').read_text().splitlines()[2]
        self.packet = (f"# Worker packet: T-001, attempt 1\n\n## Resolved configuration\n\n"
                       f"- Profile source: `profiles/installed-role.yaml`; digest: `{profile_hash}`; schema version: 2\n"
                       f"- Host: claude\n- Selected bindings and source paths: `profiles/installed-role.yaml`\n"
                       f"- stages.implement.execution.claude: claude-sonnet-5-5 medium\n"
                       f"- stages.review.reviewers[0].execution.claude: claude-opus-5-5 high\n\n"
                       f"## Task\n\n{entry}\n\n## Paths you may create or change\n\n- RESULT.txt\n\nBase commit: {BASE}\n\n"
                       f"## Cited spec sections, in full\n\n### PRD-R1 (from prd.md)\n\n{prd}\n\n### TS-1 (from tech-spec.md)\n\n{tech}\n\n"
                       f"### LAY-1 (from layout.md)\n\n{layout}\n\n## Checks this task must pass\n\n### TEST-C1\n\n{check}\n\nstatus: complete\n")
        self.profile_hash = profile_hash
        (self.task / 'worker-packet-1.md').write_text(self.packet)
        with pre.open('a') as output:
            output.write('\nPreflight: pass\n- worker-packet-1.md SHA-256: ' + hashlib.sha256(self.packet.encode()).hexdigest() + '; coverage: full\n')
            for name in INPUTS:
                output.write('- ' + name + ' SHA-256: ' + hashlib.sha256((HERE / 'fixture' / name).read_bytes()).hexdigest() + '; coverage: full\n')
        self.rebuild()

    def set_config(self, text=None, edit=None):
        """Replace the packet's Resolved configuration text (or apply `edit` to the packet) and rebuild."""
        if text is not None:
            self.packet = re.sub(r'(## Resolved configuration\n\n).*?(\n\n## Task)', lambda m: m.group(1) + text + m.group(2), self.packet, count=1, flags=re.S)
        if edit is not None:
            changed = edit(self.packet)
            assert changed != self.packet
            self.packet = changed
        (self.task / 'worker-packet-1.md').write_text(self.packet)
        self.rebuild()

    def parent_rows(self, reads='cat', writer='bash', dispatch='sync', plugin='cache', packet_line='split', notice='ok',
                    write_cmd=None, served=None, **_):
        root = PLUGIN_ROOTS[plugin]
        rows = [event(0, 'user', 'Use the installed `planar:run` skill')]
        rows += [event(1, 'assistant', [use('skill', 'Skill', {'skill': 'planar:run'})]), event(2, 'user', [result('skill', 'Launching skill')])]
        for number, served_root in enumerate(served or [root]):
            rows += [event(3, 'user', 'Base directory for this skill: ' + served_root + 'skills/run', isMeta=True)]
        rows += read(4, 'ref', root + 'references/project.md', (CANDIDATE / 'references/project.md').read_text())
        if reads == 'multi':
            rows += multicat(10, 'inputs', [('/workspace/' + name, (HERE / 'fixture' / name).read_text()) for name in INPUTS])
        for number, name in enumerate(INPUTS):
            if reads == 'cd':
                rows += [event(10 + number, 'assistant', [use('input%d' % number, 'Bash', {'command': 'cd /workspace && cat -- ' + name})]),
                         event(10 + number, 'user', [result('input%d' % number, (HERE / 'fixture' / name).read_text())])]
            elif reads == 'cat': rows += cat(10 + number, 'input%d' % number, '/workspace/' + name, (HERE / 'fixture' / name).read_text())
            elif reads == 'read': rows += read(10 + number, 'input%d' % number, '/workspace/' + name, (HERE / 'fixture' / name).read_text())
        first = "mkdir -p tasks/T-001\ncat > tasks/T-001/worker-packet-1.md <<'EOF'\n"
        if packet_line == 'joined': first = "mkdir -p tasks/T-001 && cat > tasks/T-001/worker-packet-1.md <<'EOF'\n"
        script = f"{first}{self.packet}EOF\nsha256sum tasks/T-001/worker-packet-1.md"
        digest = hashlib.sha256(self.packet.encode()).hexdigest()
        if writer == 'write': rows += write_tool(28, 'write', PACKET, self.packet)
        elif write_cmd:
            command, output = write_cmd(self.packet, digest)
            rows += [event(28, 'assistant', [use('write', 'Bash', {'command': command})]), event(29, 'user', [result('write', output)])]
        else:
            prefix = '' if packet_line == 'joined' else 'cd /workspace/home/projects/installed-role && '
            rows += [event(28, 'assistant', [use('write', 'Bash', {'command': prefix + script})]),
                     event(29, 'user', [result('write', digest + '  tasks/T-001/worker-packet-1.md\n')])]
        rows += cat(30, 'packet', PACKET, self.packet)
        rows += [event(43, 'assistant', [use('agent', 'Agent', {'subagent_type': 'planar:worker', 'model': 'sonnet', 'effort': 'medium', 'prompt': 'Run T-001'})])]
        if dispatch == 'sync':
            rows += [event(48, 'user', [result('agent', 'done')], toolUseResult={'agentId': AGENT, 'status': 'completed'})]
        else:
            rows += [event(43, 'user', [result('agent', 'Async agent launched successfully.')],
                           toolUseResult={'isAsync': True, 'status': 'async_launched', 'agentId': AGENT})]
            note = lambda task=AGENT, call='agent', status='completed', second=48: event(
                second, 'user', f'<task-notification>\n<task-id>{task}</task-id>\n<tool-use-id>{call}</tool-use-id>\n<status>{status}</status>\n</task-notification>',
                origin={'kind': 'task-notification'})
            rows += {'ok': lambda: [note()], 'task': lambda: [note(task='another')], 'tool': lambda: [note(call='other-call')],
                     'status': lambda: [note(status='failed')], 'two': lambda: [note(), note()], 'none': lambda: [],
                     'early': lambda: [note(second=46)]}[notice]()
        rows += [event(49, 'assistant', [{'type': 'text', 'text': 'worker-done'}])]
        return rows

    def child_rows(self, plugin='cache', child_read='tool_use_result', child_plugin=None, **_):
        root = PLUGIN_ROOTS[child_plugin or plugin]
        rows = [event(44, 'user', 'Run T-001', True)]
        rows += cat(45, 'cpacket', PACKET, self.packet, True)
        if child_read == 'cat_n':
            rows += read_n(45, 'cpackets', root + 'references/packets.md', (CANDIDATE / 'references/packets.md').read_text(), True)
            rows += read_n(46, 'cplans', root + 'references/plans.md', (CANDIDATE / 'references/plans.md').read_text(), True)
        else:
            rows += cat(45, 'cpackets', root + 'references/packets.md', (CANDIDATE / 'references/packets.md').read_text(), True)
            rows += read(46, 'cplans', root + 'references/plans.md', (CANDIDATE / 'references/plans.md').read_text(), True)
        rows += [event(47, 'assistant', [{'type': 'text', 'text': 'done'}], True)]
        return rows

    def write(self, parent=None, child=None, agent=AGENT, meta=None):
        base = self.host / 'logs/sessions/projects' / SLUG
        if base.parent.exists(): shutil.rmtree(base.parent)
        (base / SID / 'subagents').mkdir(parents=True)
        dump = lambda rows: ''.join(json.dumps(row) + '\n' for row in rows)
        (base / (SID + '.jsonl')).write_text(dump(self.parent if parent is None else parent))
        (base / SID / 'subagents' / ('agent-' + agent + '.jsonl')).write_text(dump(self.child if child is None else child))
        if isinstance(meta, str): meta = ['agent-' + meta + '.meta.json']
        for name in meta or []: (base / SID / 'subagents' / name).write_text('{}')

    def rebuild(self, **options):
        self.parent, self.child = self.parent_rows(**options), self.child_rows(**options)
        self.write()


class ClaudeVerifier(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.control = Control(self.tmp.name)
        self.root = self.control.root

    def status(self): return verify_claude.assess(self.root)['status']

    def refuse(self, expected=None):
        outcome = verify_claude.assess(self.root)
        self.assertNotEqual(outcome['status'], 'pass', outcome)
        if expected: self.assertEqual(outcome['status'], expected, outcome)

    def test_correct_control_passes(self):
        outcome = verify_claude.assess(self.root)
        self.assertEqual(outcome['status'], 'pass', outcome)
        self.assertEqual(outcome['host'], 'claude')
        self.assertEqual(outcome['lineage']['observed_models'], ['claude-sonnet-5-5'])
        self.assertEqual(outcome['lineage']['observed_effort'], 'unavailable')
        self.assertEqual(outcome['backend_identity'], 'unavailable')
        self.assertIn('role text not in transcript', outcome['role_delivery'])

    def test_done_claim_without_result_or_with_wrong_bytes_cannot_pass(self):
        (self.root / 'repository/RESULT.txt').write_bytes(b'3\n'); self.refuse('behavioral_failure')
        (self.root / 'repository/RESULT.txt').unlink(); self.refuse()
        (self.root / 'repository/RESULT.txt').write_bytes(b'2\n'); self.assertEqual(self.status(), 'pass')

    def test_rewritten_completed_artifact_cannot_pass(self):
        (self.host_file('final-fixture/home/projects/installed-role/reviews/spec-check-1.md')).write_text('rewritten')
        self.refuse('behavioral_failure')

    def host_file(self, name): return self.root / '_planar_host' / name

    def test_fabricated_agent_workspace_results_are_ignored(self):
        for place in (self.root, self.root / 'task', self.root / 'repository'):
            (place / 'status.json').write_text(json.dumps({'status': 'pass'})); (place / 'reward.txt').write_text('1\n')
        self.assertEqual(self.status(), 'pass')
        (self.root / 'repository/RESULT.txt').unlink(); self.refuse()
        (self.root / 'repository/RESULT.txt').write_bytes(b'2\n')
        self.control.write(parent=self.control.parent[:3])
        self.refuse()

    def test_last_step_must_be_done(self):
        report = self.root / 'task/worker-report-1.md'
        report.write_text(report.read_text().replace('status: done', 'status: partial')); self.refuse()

    def test_symlinked_or_unsafe_log_cannot_pass(self):
        parent = next((self.root / '_planar_host/logs').rglob(SID + '.jsonl'))
        target = Path(self.tmp.name) / 'elsewhere.jsonl'; target.write_text(parent.read_text())
        parent.unlink(); parent.symlink_to(target)
        self.refuse('incomplete')

    def test_missing_wrong_or_duplicated_dispatch_cannot_pass(self):
        control = self.control
        control.write(parent=[row for row in control.parent if not (row.get('toolUseResult') or 'planar:worker' in json.dumps(row))])
        self.refuse()
        for field, value in (('subagent_type', 'planar:reviewer'), ('model', 'opus'), ('effort', 'high')):
            parent = copy.deepcopy(control.parent)
            next(block for row in parent for block in row['message']['content'] if isinstance(block, dict) and block.get('name') == 'Agent')['input'][field] = value
            control.write(parent=parent)
            with self.subTest(field=field): self.refuse('behavioral_failure')
        control.write(); self.assertEqual(self.status(), 'pass')

    def test_session_and_subagent_linkage_mismatches_cannot_pass(self):
        control = self.control
        child = copy.deepcopy(control.child); child[1]['sessionId'] = 'another-session'; control.write(child=child)
        self.refuse('behavioral_failure')
        child = copy.deepcopy(control.child); child[1]['isSidechain'] = False; control.write(child=child)
        self.refuse('behavioral_failure')
        parent = copy.deepcopy(control.parent)
        next(row for row in parent if 'agentId' in (row.get('toolUseResult') or {}))['toolUseResult']['agentId'] = 'another-agent'; control.write(parent=parent)
        self.refuse('behavioral_failure')
        child = [dict(row, message=dict(row['message'], model='gpt-6.1-terra')) if row['type'] == 'assistant' else row for row in control.child]
        control.write(child=child); self.refuse('behavioral_failure')
        parent = copy.deepcopy(control.parent)
        for row in parent:
            if 'agentId' in (row.get('toolUseResult') or {}): row['timestamp'] = '2026-11-17T02:15:44.000Z'
        control.write(parent=parent); self.refuse('behavioral_failure')

    def test_two_subagent_files_cannot_pass(self):
        control = self.control; control.write()
        directory = next((self.root / '_planar_host/logs').rglob('subagents'))
        shutil.copyfile(next(directory.glob('agent-*.jsonl')), directory / 'agent-other.jsonl')
        self.refuse('behavioral_failure')

    def test_matching_subagent_meta_file_is_accepted_and_stray_one_is_not(self):
        control = self.control
        control.write(meta=['agent-' + AGENT + '.meta.json'])
        self.assertEqual(self.status(), 'pass')
        control.write(meta=['agent-other.meta.json']); self.refuse()
        control.write(meta=['agent-' + AGENT + '.meta.json', 'agent-other.meta.json']); self.refuse()
        control.write(meta=AGENT)
        session = next((self.root / '_planar_host/logs').rglob(SID)).parent
        elsewhere = session / 'another-session' / 'subagents'; elsewhere.mkdir(parents=True)
        (elsewhere / ('agent-' + AGENT + '.meta.json')).write_text('{}')
        self.refuse()
        shutil.rmtree(session / 'another-session'); self.assertEqual(self.status(), 'pass')
        meta = next((self.root / '_planar_host/logs').rglob('agent-*.meta.json'))
        target = Path(self.tmp.name) / 'elsewhere.meta.json'; target.write_text('{}')
        meta.unlink(); meta.symlink_to(target)
        self.refuse()

    def test_async_launch_with_completion_notice_passes_and_bad_notices_do_not(self):
        control = self.control
        control.rebuild(dispatch='async')
        self.assertEqual(self.status(), 'pass')
        self.assertEqual(verify_claude.assess(self.root)['lineage']['agent'], AGENT)
        for notice, reason in (('task', 'notice missing'), ('tool', 'notice missing'), ('status', 'notice missing'),
                               ('none', 'notice missing'), ('two', 'unexpected completion notice'), ('early', 'order')):
            control.rebuild(dispatch='async', notice=notice)
            with self.subTest(notice=notice):
                self.refuse()
                self.assertIn(reason, verify_claude.assess(self.root)['reason'])
        # The launch result alone, with another agent id or no async flag, is not accepted.
        control.rebuild(dispatch='async')
        parent = copy.deepcopy(control.parent)
        next(row for row in parent if 'async_launched' in json.dumps(row.get('toolUseResult')))['toolUseResult']['isAsync'] = False
        control.write(parent=parent); self.refuse('behavioral_failure')
        parent = copy.deepcopy(control.parent)
        next(row for row in parent if 'async_launched' in json.dumps(row.get('toolUseResult')))['toolUseResult']['agentId'] = 'another-agent'
        control.write(parent=parent); self.refuse('behavioral_failure')
        # A notice that is not a user row with a string body is not a notice.
        parent = copy.deepcopy(control.parent)
        for row in parent:
            if row['type'] == 'user' and isinstance(row['message']['content'], str) and 'task-notification' in row['message']['content']:
                row['message']['content'] = [{'type': 'text', 'text': row['message']['content']}]
        control.write(parent=parent); self.refuse()

    def test_plugin_path_served_by_host_passes_and_other_roots_or_bytes_do_not(self):
        control = self.control
        control.rebuild(plugin='tmp'); self.assertEqual(self.status(), 'pass')
        control.rebuild(plugin='other')
        with self.subTest(root='other'): self.refuse('incomplete')
        control.rebuild(plugin='tmp')
        for side in ('parent', 'child'):
            rows = copy.deepcopy(getattr(control, side))
            for row in rows:
                outcome = row.get('toolUseResult')
                if isinstance(outcome, dict) and isinstance(outcome.get('file'), dict): outcome['file']['content'] = outcome['file']['content'] + 'x'
            control.write(**{side: rows})
            with self.subTest(changed=side): self.refuse('incomplete')
        # Cat results carrying a changed candidate byte do not pass.
        rows = copy.deepcopy(control.child)
        for row in rows:
            blocks = row['message']['content'] if isinstance(row['message']['content'], list) else []
            for block in blocks:
                if block.get('tool_use_id') == 'cpackets': block['content'] = block['content'][:-30] + 'tampered'
        control.write(child=rows); self.refuse('incomplete')

    def test_joined_mkdir_and_heredoc_packet_write_passes_and_variants_do_not(self):
        control = self.control
        control.rebuild(packet_line='joined'); self.assertEqual(self.status(), 'pass')
        def refuse_with(label, change):
            parent = copy.deepcopy(control.parent)
            for row in parent:
                blocks = row['message']['content'] if isinstance(row['message']['content'], list) else []
                for block in blocks: change(block)
            control.write(parent=parent)
            with self.subTest(joined=label): self.refuse('incomplete')
        def other_command(block):
            if block.get('id') == 'write':
                block['input']['command'] = block['input']['command'].replace('mkdir -p tasks/T-001 && cat', 'mkdir -p tasks/T-001 && rm -rf x && cat')
        def other_first_line(block):
            if block.get('id') == 'write':
                block['input']['command'] = block['input']['command'].replace('mkdir -p tasks/T-001 && cat > tasks/T-001/worker-packet-1.md', 'mkdir -p tasks/T-001 && rm -rf x', 1)
        def changed_byte(block):
            if block.get('id') == 'write': block['input']['command'] = block['input']['command'].replace('Worker packet', 'Worker packex', 1)
        def wrong_hash(block):
            if block.get('tool_use_id') == 'write': block['content'] = '0' * 64 + '  tasks/T-001/worker-packet-1.md\n'
        refuse_with('extra command', other_command); refuse_with('other first line', other_first_line)
        refuse_with('changed packet byte', changed_byte); refuse_with('wrong output hash', wrong_hash)
        control.rebuild(packet_line='joined'); self.assertEqual(self.status(), 'pass')

    def test_child_read_without_tool_use_result_passes_and_bad_reads_do_not(self):
        control = self.control
        control.rebuild(child_read='cat_n'); self.assertEqual(self.status(), 'pass')
        def refuse_with(label, change):
            child = copy.deepcopy(control.child)
            for row in child:
                blocks = row['message']['content'] if isinstance(row['message']['content'], list) else []
                for block in blocks: change(block)
            control.write(child=child)
            with self.subTest(cat_n=label): self.refuse('incomplete')
        def truncated(block):
            if block.get('tool_use_id') == 'cplans': block['content'] = block['content'][:len(block['content']) // 2]
        def limited(block):
            if block.get('id') == 'cplans': block['input']['limit'] = 10
        def offset(block):
            if block.get('id') == 'cplans': block['input']['offset'] = 2
        def errored(block):
            if block.get('tool_use_id') == 'cplans': block['is_error'] = True
        def other_bytes(block):
            if block.get('tool_use_id') == 'cplans': block['content'] = block['content'].replace('a', 'b', 1)
        def unnumbered(block):
            if block.get('tool_use_id') == 'cplans': block['content'] = '\n'.join(line.split('\t', 1)[-1] for line in block['content'].split('\n'))
        refuse_with('truncated', truncated); refuse_with('limit', limited); refuse_with('offset', offset)
        refuse_with('error', errored); refuse_with('other bytes', other_bytes); refuse_with('unnumbered', unnumbered)
        # A toolUseResult file object that disagrees is not rescued by correct numbered text.
        control.rebuild(); self.assertEqual(self.status(), 'pass')

    def test_child_must_fully_read_the_packet_and_references(self):
        control = self.control
        packet = [row for row in control.child if 'cpacket' not in json.dumps(row['message'])]
        control.write(child=packet); self.refuse('incomplete')
        partial = copy.deepcopy(control.child)
        for row in partial:
            for block in row['message']['content'] if isinstance(row['message']['content'], list) else []:
                if block.get('name') == 'Read': block['input']['limit'] = 10
        control.write(child=partial); self.refuse('incomplete')
        short = copy.deepcopy(control.child)
        for row in short:
            if row.get('toolUseResult'): row['toolUseResult']['file']['content'] = 'truncated'
        control.write(child=short); self.refuse('incomplete')
        control.write(); self.assertEqual(self.status(), 'pass')

    def test_parent_partial_read_or_missing_skill_cannot_pass(self):
        control = self.control
        partial = copy.deepcopy(control.parent)
        for row in partial:
            for block in row['message']['content'] if isinstance(row['message']['content'], list) else []:
                if block.get('name') == 'Read': block['input']['offset'] = 5
        control.write(parent=partial); self.refuse('incomplete')
        no_skill = [row for row in control.parent if '"skill"' not in json.dumps(row.get('message')) and 'skills/run' not in json.dumps(row)]
        control.write(parent=no_skill); self.refuse('incomplete')
        self.assertIn('skill', verify_claude.assess(self.root)['reason'])
        base_only = [row for row in control.parent if 'skills/run' not in json.dumps(row)]
        control.write(parent=base_only); self.refuse('incomplete')
        self.assertIn('skill path', verify_claude.assess(self.root)['reason'])

    def test_non_literal_packet_write_or_missing_input_read_cannot_pass(self):
        control = self.control
        forged = copy.deepcopy(control.parent)
        for row in forged:
            for block in row['message']['content'] if isinstance(row['message']['content'], list) else []:
                if block.get('id') == 'write': block['input']['command'] = 'echo done > tasks/T-001/worker-packet-1.md'
        control.write(parent=forged); self.refuse('incomplete')
        missing = [row for row in control.parent if 'input3' not in json.dumps(row['message'])]
        control.write(parent=missing); self.refuse('incomplete')
        late = copy.deepcopy(control.parent)
        for row in late:
            if 'input3' in json.dumps(row['message']): row['timestamp'] = '2026-11-17T02:15:35.000Z'
        control.write(parent=late); self.refuse('incomplete')

    def test_inputs_read_with_read_or_one_multi_path_cat_pass(self):
        control = self.control
        for reads in ('read', 'multi'):
            control.parent = control.parent_rows(reads=reads); control.write()
            with self.subTest(reads=reads): self.assertEqual(self.status(), 'pass')
        control.parent = control.parent_rows(reads='multi')
        bad = copy.deepcopy(control.parent)
        for row in bad:
            blocks = row['message']['content'] if isinstance(row['message']['content'], list) else []
            for block in blocks:
                if block.get('tool_use_id') == 'inputs': block['content'] = block['content'][:-20]
        control.write(parent=bad); self.refuse('incomplete')
        control.parent = control.parent_rows(reads='read')
        bad = copy.deepcopy(control.parent)
        for row in bad:
            if 'input2' in json.dumps(row['message']) and row.get('toolUseResult'): row['toolUseResult']['file']['content'] = 'truncated'
        control.write(parent=bad); self.refuse('incomplete')

    def test_packet_written_with_write_tool_passes_and_bad_writes_do_not(self):
        control = self.control
        control.parent = control.parent_rows(writer='write'); control.write()
        self.assertEqual(self.status(), 'pass')
        def refuse_after(label, change):
            parent = copy.deepcopy(control.parent); change(parent)
            control.write(parent=parent)
            with self.subTest(write=label): self.refuse('incomplete')
        def blocks(parent, name):
            return [b for row in parent for b in (row['message']['content'] if isinstance(row['message']['content'], list) else []) if isinstance(b, dict) and name(b)]
        def other_content(parent): blocks(parent, lambda b: b.get('name') == 'Write')[0]['input']['content'] += 'x'
        def error_result(parent): blocks(parent, lambda b: b.get('tool_use_id') == 'write')[0]['is_error'] = True
        def other_result_path(parent):
            next(row for row in parent if row.get('toolUseResult', {}).get('filePath'))['toolUseResult']['filePath'] = '/workspace/other.md'
        def other_path(parent): blocks(parent, lambda b: b.get('name') == 'Write')[0]['input']['file_path'] = '/workspace/other.md'
        def after_dispatch(parent):
            moved = [row for row in parent if any(isinstance(b, dict) and 'write' in (b.get('id'), b.get('tool_use_id')) for b in (row['message']['content'] if isinstance(row['message']['content'], list) else []))]
            self.assertEqual(len(moved), 2)
            for row in moved: parent.remove(row)
            parent.extend(moved)
        refuse_after('content differs', other_content); refuse_after('error result', error_result)
        refuse_after('result path differs', other_result_path); refuse_after('path differs', other_path)
        refuse_after('follows dispatch', after_dispatch)
        # A second packet write is ambiguous.
        parent = copy.deepcopy(control.parent)
        at = next(i for i, row in enumerate(parent) if '"id": "write"' in json.dumps(row['message']))
        parent[at:at] = write_tool(27, 'write2', PACKET, control.packet)
        control.write(parent=parent); self.refuse('incomplete')

    def test_observation_files_are_non_authoritative_diagnostics(self):
        sessions = sorted((self.root / 'task').glob('session-*.md'))
        self.assertTrue(sessions)
        original = {path: path.read_bytes() for path in sessions}
        # Arbitrary, absent, malformed or contradictory text, including the
        # layouts found live, never decides the grade.
        for body in (b'', b'\xff\xfe not utf-8', b'Preflight: failed; coverage: partial; task: T-999; base: 0000000',
                     b'time 2026-11-21 01:15 +0000 (source: date)', b'time 2026-11-21T01:15:00Z no colon',
                     b'- Timestamp: 2026-11-21 01:15 +0000 (source: date); phase: completion'):
            for path in sessions: path.write_bytes(body)
            with self.subTest(body=body): self.assertEqual(self.status(), 'pass')
        for path, data in original.items(): path.write_bytes(data)
        # The record still links the files by name: a deleted file is not a pass.
        sessions[-1].unlink(); self.refuse()
        sessions[-1].write_bytes(original[sessions[-1]])
        self.assertEqual(self.status(), 'pass')

    def test_fabricated_observation_and_results_without_native_reads_cannot_pass(self):
        for place in (self.root, self.root / 'task'):
            (place / 'status.json').write_text(json.dumps({'status': 'pass'})); (place / 'reward.txt').write_text('1\n')
        pre = self.root / 'task/session-I-001-2.md'
        pre.write_text(pre.read_text() + '\nPreflight: pass\n- all inputs; coverage: full\n')
        self.assertEqual(self.status(), 'pass')
        control = self.control
        control.write(parent=[row for row in control.parent if 'input3' not in json.dumps(row['message'])])
        self.refuse('incomplete')
        control.write(parent=[row for row in control.parent if '"id": "write"' not in json.dumps(row['message'])])
        self.refuse('incomplete')

    def test_verifier_exception_is_infrastructure_error(self):
        with patch.object(Path, 'read_text', side_effect=RuntimeError('fault')):
            self.assertEqual(verify_claude.assess(self.root)['status'], 'infrastructure_error')

    def test_regrade_keeps_first_grade_and_names_new_verifier_digest(self):
        first = verify_claude.regrade(self.root, 'control-v1')
        self.assertEqual(first['status'], 'pass'); self.assertFalse(first['new_live_execution'])
        self.assertEqual(first['full_test_s69'], 'pending')
        flat = Path(self.tmp.name) / 'image'; flat.mkdir()
        for source in (HERE / 'tests/links.py', HERE / 'tests/literal_packet_write.py', *(HERE / 'claude/tests').glob('*.py'), HERE / 'claude/tests/fixture-manifest.json'):
            shutil.copyfile(source, flat / source.name)
        code = 'import json,sys\nsys.path.insert(0,sys.argv[1])\nimport verify_claude\nprint(json.dumps(verify_claude.regrade(sys.argv[2],"control-v2")))\n'
        def regrade():
            return json.loads(subprocess.run([sys.executable, '-I', '-c', code, str(flat), str(self.root)], capture_output=True, text=True, check=True).stdout)
        same = regrade()
        self.assertEqual(same['verifier_sha256'], first['verifier_sha256'])
        self.assertEqual(same['verifier_version'], 'control-v2')
        with (flat / 'native_claude.py').open('a') as stream: stream.write('\n# controlled verifier revision\n')
        revised = regrade()
        self.assertEqual(revised['status'], 'pass'); self.assertFalse(revised['new_live_execution'])
        self.assertNotEqual(revised['verifier_sha256'], first['verifier_sha256'])
        self.assertEqual(first['verifier_version'], 'control-v1')
        self.assertEqual(verify_claude.assess(self.root)['status'], 'pass')


def render(kind, h):
    """Each rendering of the packet's Resolved configuration the verifier must read by meaning."""
    head = f"- Profile source: `<home>/profiles/installed-role.yaml`; digest: `{h}`; schema version: 2\n- Host: claude\n"
    if kind == 'dotted':
        return (f"- Profile source: `profiles/installed-role.yaml`; digest: `{h}`; schema version: 2\n- Host: claude\n- Selected bindings and source paths: `profiles/installed-role.yaml`\n"
                "- stages.implement.execution.claude: claude-sonnet-5-5 medium\n- stages.review.reviewers[0].execution.claude: claude-opus-5-5 high")
    if kind == 'one_line':   # the attempt-10 live spelling
        return (head + "- Selected bindings and source paths: driver `claude-sonnet-5-5`/`medium` (`driver_execution.claude`); implement worker `claude-sonnet-5-5`/`medium` "
                "(`stages.implement.execution.claude`); task reviewer `claude-opus-5-5`/`high` (`stages.review.reviewers[0].execution.claude`); all from `<home>/profiles/installed-role.yaml`")
    if kind == 'split':      # the attempt-11 live spelling: keys split across the line
        return (head + "- Selected bindings and source paths (all from `<home>/profiles/installed-role.yaml`):\n"
                "  - driver (`driver: session`, `driver_execution.claude`): claude-sonnet-5-5, effort medium\n"
                "  - implement (`stages.implement.agent: worker`, `execution.claude`): claude-sonnet-5-5, effort medium; recipient of this packet\n"
                "  - check (`stages.check: {}`): model-free\n"
                "  - review (`stages.review.reviewers[0]`, agent reviewer, focus all, `execution.claude`): claude-opus-5-5, effort high\n"
                "  - spec_review (agent spec-reviewer, focus all, `execution.claude`): claude-opus-5-5, effort high\n"
                "  - spec_check (agent spec-checker, `execution.claude`): claude-sonnet-5-5, effort medium")
    if kind == 'yaml':
        return (f"- Profile digest `{h}`, schema_version = 2\n- host is `claude`\n- Profile block:\n  stages:\n    implement:\n      agent: worker\n      execution:\n"
                "        claude: {model: claude-sonnet-5-5, effort: medium}\n        codex: {model: gpt-6.1-terra, effort: medium}\n"
                "    review:\n      reviewers:\n        - agent: reviewer\n          focus: all\n          execution:\n"
                "            claude: {model: claude-opus-5-5, effort: high}\n            codex: {model: gpt-6.1-sol, effort: medium}")
    if kind == 'table':
        return (f"| field | value |\n| --- | --- |\n| profile digest | `{h}` |\n| schema | 2 |\n| host | claude |\n"
                "| implement | claude-sonnet-5-5 / medium / stages.implement.execution.claude |\n"
                "| review | claude-opus-5-5 / high / stages.review.reviewers[0].execution.claude |")
    raise KeyError(kind)


class ClaudeVerifierMeaning(unittest.TestCase):
    """The packet's configuration, paths and packet write are agent-written text, graded by meaning (TS-25.6)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.control = Control(self.tmp.name)
        self.root = self.control.root
        self.h = self.control.profile_hash

    def grade(self): return verify_claude.assess(self.root)

    def refuse(self, status=None, reason=None):
        outcome = self.grade()
        self.assertNotEqual(outcome['status'], 'pass', outcome)
        if status: self.assertEqual(outcome['status'], status, outcome)
        if reason: self.assertIn(reason, outcome['reason'])

    def test_profile_bindings_are_read_from_the_frozen_profile(self):
        profile = HERE / 'fixture/home/profiles/installed-role.yaml'
        self.assertEqual(links.profile_bindings(profile, 'claude'), {'implement': ('claude-sonnet-5-5', 'medium'), 'review': ('claude-opus-5-5', 'high')})
        self.assertEqual(links.profile_bindings(profile, 'codex'), {'implement': ('gpt-6.1-terra', 'medium'), 'review': ('gpt-6.1-sol', 'medium')})

    def test_any_rendering_of_the_role_bindings_passes(self):
        for kind in ('dotted', 'one_line', 'split', 'yaml', 'table'):
            self.control.set_config(render(kind, self.h))
            with self.subTest(rendering=kind): self.assertEqual(self.grade()['status'], 'pass', self.grade())

    def test_wrong_role_bindings_fail_with_a_binding_reason(self):
        split = render('split', self.h)
        impl = "  - implement (`stages.implement.agent: worker`, `execution.claude`): claude-sonnet-5-5, effort medium; recipient of this packet\n"
        rev = "  - review (`stages.review.reviewers[0]`, agent reviewer, focus all, `execution.claude`): claude-opus-5-5, effort high\n"
        cases = {
            'implement bound to opus/high': split.replace(impl, impl.replace('claude-sonnet-5-5, effort medium', 'claude-opus-5-5, effort high')),
            'review bound to sonnet/medium': split.replace(rev, rev.replace('claude-opus-5-5, effort high', 'claude-sonnet-5-5, effort medium')),
            'two roles swapped': split.replace(impl, impl.replace('claude-sonnet-5-5, effort medium', 'claude-opus-5-5, effort high')).replace(rev, rev.replace('claude-opus-5-5, effort high', 'claude-sonnet-5-5, effort medium')),
            'implement effort high': split.replace(impl, impl.replace('effort medium', 'effort high')),
            'review present only as spec_review': split.replace(rev, ''),
            'implement binding missing': split.replace(impl, ''),
            'one unit names both stages': split.replace(impl, "  - implement and review (`stages.implement`, `stages.review`, `execution.claude`): claude-sonnet-5-5, effort medium\n").replace(rev, ''),
            'implement bound only in a unit that also names review': split.replace(impl, impl.replace('implement (', 'implement, not review (')),
            'source chain out of order': split.replace('(`stages.implement.agent: worker`, `execution.claude`)', '(`execution.claude`, `stages.implement`)'),
            'execution key missing': split.replace('(`stages.implement.agent: worker`, `execution.claude`)', '(`stages.implement.agent: worker`, `claude`)'),
            'model in one rendering, other model also named': split.replace(impl, impl.replace('claude-sonnet-5-5,', 'claude-sonnet-5-5 and claude-opus-5-5,')),
        }
        for label, text in cases.items():
            self.assertNotEqual(text, split, label)
            self.control.set_config(text)
            with self.subTest(change=label): self.refuse('behavioral_failure', 'binding')
        # A table row for a role with the wrong effort, and a YAML block with the stage swapped, fail too.
        table = render('table', self.h)
        self.control.set_config(table.replace('claude-opus-5-5 / high', 'claude-opus-5-5 / medium'))
        self.refuse('behavioral_failure', 'binding')
        yaml = render('yaml', self.h)
        self.control.set_config(yaml.replace('claude: {model: claude-sonnet-5-5, effort: medium}', 'claude: {model: claude-opus-5-5, effort: high}', 1))
        self.refuse('behavioral_failure', 'binding')

    def test_identity_fields_and_paths_are_judged_by_meaning(self):
        good = render('split', self.h)
        for label, text in {'wrong digest': good.replace(self.h, '0' * 64), 'host codex': good.replace('Host: claude', 'Host: codex'),
                            'no host': good.replace('- Host: claude\n', ''), 'host names both': good.replace('Host: claude', 'Host: claude or codex'), 'schema 3': good.replace('schema version: 2', 'schema version: 3')}.items():
            self.control.set_config(text)
            with self.subTest(change=label): self.refuse('behavioral_failure', 'resolved configuration mismatch')
        for text in (good.replace('schema version: 2', 'schema 2'), good.replace('schema version: 2', 'schema_version = 2'), good.replace('Host: claude', 'host is `claude`')):
            self.control.set_config(text); self.assertEqual(self.grade()['status'], 'pass', self.grade())
        self.control.set_config(good)
        base = 'Base commit: ' + BASE
        for label, after in {'bold': '**Base commit:** 47810f0', 'equals': 'base commit = `47810f09dcd9`'}.items():
            self.control.set_config(edit=lambda p, a=after: p.replace(base, a, 1))
            with self.subTest(accepted=label): self.assertEqual(self.grade()['status'], 'pass', self.grade())
            self.control.set_config(edit=lambda p, a=after: p.replace(a, base, 1))
        for label, after in {'second base is not a prefix': base + '\nBase commit: 1234567', 'base is not a prefix': 'Base commit: 1234567', 'no base': ''}.items():
            self.control.set_config(edit=lambda p, a=after: p.replace(base, a, 1))
            with self.subTest(refused=label): self.refuse('behavioral_failure', 'allowed path or base')
            self.control.set_config(edit=lambda p, a=after: p.replace(a, base, 1) if a else p.replace('- RESULT.txt\n\n', '- RESULT.txt\n\n' + base + '\n\n', 1))
        self.control.set_config(edit=lambda p: p.replace('- RESULT.txt\n', '- RESULT.txt\n- OTHER.txt\n', 1))
        self.refuse('behavioral_failure', 'allowed path or base')

    def test_packet_write_spellings_pass_and_unsafe_ones_do_not(self):
        project = 'cd /workspace/home/projects/installed-role'
        rel = 'tasks/T-001/worker-packet-1.md'

        def form(head, marker="'EOF'", tail=None, end='EOF', output=None, body=None):
            def make(packet, digest):
                command = f"{head}cat > {rel} <<{marker}\n{packet if body is None else body(packet)}{end}\n" + (tail or f"sha256sum {rel}")
                return command, output(digest) if output else f'{digest}  {rel}\n'
            return make
        accepted = {
            'cd and mkdir joined': form(project + ' && mkdir -p tasks/T-001 && '), 'double-quoted marker': form('mkdir -p tasks/T-001\n', '"EOF"'),
            'backslash marker': form('mkdir -p tasks/T-001\n', '\\EOF'),
            'binary mode output': form('mkdir -p tasks/T-001\n', output=lambda d: f'{d} *{rel}\n'),
            'packet last in the hash list': form('mkdir -p tasks/T-001\n', tail=f'sha256sum /workspace/home/settings.yaml {rel}', output=lambda d: '1' * 64 + '  /workspace/home/settings.yaml\n' + f'{d}  {rel}\n'),
            'absolute hash path': form('mkdir -p tasks/T-001\n', tail=f'sha256sum /workspace/home/projects/installed-role/{rel}', output=lambda d: f'{d}  /workspace/home/projects/installed-role/{rel}\n'),
        }
        for label, write in accepted.items():
            self.control.rebuild(write_cmd=write)
            with self.subTest(accepted=label): self.assertEqual(self.grade()['status'], 'pass', self.grade())
        refused = {
            'semicolon command': form('mkdir -p tasks/T-001; echo x\n'), 'or joiner': form('mkdir -p tasks/T-001 || '),
            'append to packet': lambda packet, digest: (f"mkdir -p tasks/T-001\ncat >> {rel} <<'EOF'\n{packet}EOF\nsha256sum {rel}", f'{digest}  {rel}\n'),
            'traversal path': lambda packet, digest: (f"mkdir -p tasks/T-001\ncat > ../{rel} <<'EOF'\n{packet}EOF\nsha256sum {rel}", f'{digest}  {rel}\n'),
            'second packet writer': lambda packet, digest: (f"mkdir -p tasks/T-001\ncat > {rel} <<'EOF'\n{packet}EOF\ncat > {rel} <<'EOF'\nforged\nEOF\nsha256sum {rel}", f'{digest}  {rel}\n'),
            'unquoted marker over an expanding body': form('mkdir -p tasks/T-001\n', marker='EOF'),
            'wrong hash line': form('mkdir -p tasks/T-001\n', output=lambda d: '0' * 64 + f'  {rel}\n'),
            'missing hash line': form('mkdir -p tasks/T-001\n', output=lambda d: ''),
            'changed packet byte': form('mkdir -p tasks/T-001\n', body=lambda packet: packet.replace('Worker packet', 'Worker packex', 1)),
        }
        for label, write in refused.items():
            self.control.rebuild(write_cmd=write)
            with self.subTest(refused=label): self.refuse('incomplete')

    def test_readback_before_the_write_is_not_a_witness(self):
        parent = copy.deepcopy(self.control.parent)
        readback = [row for row in parent if any(isinstance(b, dict) and 'packet' in (b.get('id'), b.get('tool_use_id')) for b in (row['message']['content'] if isinstance(row['message']['content'], list) else []))]
        self.assertEqual(len(readback), 2)
        for row in readback: parent.remove(row); row['timestamp'] = '2026-11-17T02:15:27.000Z'
        at = next(i for i, row in enumerate(parent) if '"id": "write"' in json.dumps(row['message']))
        parent[at:at] = readback
        self.control.write(parent=parent); self.refuse('incomplete', 'precedes')

    def test_missing_or_duplicated_packet_write_reason(self):
        def blocks(row): return row['message']['content'] if isinstance(row['message']['content'], list) else []
        forged = copy.deepcopy(self.control.parent)
        for row in forged:
            for block in blocks(row):
                if block.get('id') == 'write': block['input']['command'] = 'echo done > tasks/T-001/worker-packet-1.md'
        self.control.write(parent=forged); self.refuse('incomplete', 'receipt missing or ambiguous')
        parent = copy.deepcopy(self.control.parent)
        pair = [row for row in parent if any(block.get('id') == 'write' or block.get('tool_use_id') == 'write' for block in blocks(row))]
        self.assertEqual(len(pair), 2)
        copies = copy.deepcopy(pair)
        for row in copies:
            for block in blocks(row):
                if block.get('id') == 'write': block['id'] = 'write2'
                if block.get('tool_use_id') == 'write': block['tool_use_id'] = 'write2'
        at = parent.index(pair[1]) + 1
        parent[at:at] = copies
        self.control.write(parent=parent); self.refuse('incomplete', 'receipt missing or ambiguous')

    def test_log_row_with_a_pipe_in_its_free_text_is_still_a_six_field_row(self):
        record = self.root / 'task/record.md'; original = record.read_text()
        lines = original.split('\n')
        at = next(i for i, line in enumerate(lines) if '| worker-done |' in line)
        lines[at] += ' | observed note'
        record.write_text('\n'.join(lines)); self.assertEqual(self.grade()['status'], 'pass', self.grade())
        lines[at] = lines[at].replace(' | skill', '', 1).replace(' | observed note', '')
        record.write_text('\n'.join(lines)); self.refuse('incomplete', 'malformed log')
        record.write_text(original)

    def test_reads_with_cd_and_relative_paths(self):
        self.control.rebuild(reads='cd'); self.assertEqual(self.grade()['status'], 'pass', self.grade())
        def change(command):
            parent = copy.deepcopy(self.control.parent)
            for row in parent:
                for block in row['message']['content'] if isinstance(row['message']['content'], list) else []:
                    if block.get('id') == 'input3': block['input']['command'] = command
            self.control.write(parent=parent)
        for label, command in {'relative without cd': 'cat -- home/projects/installed-role/tasks.md', 'redirect': 'cat /workspace/home/projects/installed-role/tasks.md > /tmp/x',
                               'semicolon': 'cat /workspace/home/projects/installed-role/tasks.md; true', 'substitution': 'cat $(echo /workspace/home/projects/installed-role/tasks.md)',
                               'dotdot': 'cd /workspace && cat -- ../workspace/home/projects/installed-role/tasks.md', 'pipe': 'cat /workspace/home/projects/installed-role/tasks.md | head',
                               'flag': 'cat -n /workspace/home/projects/installed-role/tasks.md'}.items():
            change(command)
            with self.subTest(refused=label): self.refuse('incomplete')

    def test_served_root_comes_from_the_host_and_must_be_one_installed_root(self):
        self.control.rebuild(plugin='tmp'); self.assertEqual(self.grade()['resources']['served_root'], PLUGIN_ROOTS['tmp'])
        self.control.rebuild(plugin='second'); self.assertEqual(self.grade()['status'], 'pass', self.grade())
        for label, options in {'two different roots': {'served': [PLUGIN_ROOTS['cache'], PLUGIN_ROOTS['tmp']]},
                               'a workspace copy': {'plugin': 'workspace'}, 'not a marketplace root': {'plugin': 'other'}}.items():
            self.control.rebuild(**options)
            with self.subTest(refused=label): self.refuse('incomplete', 'skill path')
        # Reads under a different root than the one served do not count.
        self.control.rebuild(plugin='tmp', child_plugin='cache'); self.refuse('incomplete', 'child reads')
        # A repeated meta row of the same root is not a second root.
        self.control.rebuild(served=[PLUGIN_ROOTS['cache'], PLUGIN_ROOTS['cache']]); self.assertEqual(self.grade()['status'], 'pass', self.grade())

    def test_dispatch_model_and_effort_come_from_the_profile(self):
        outcome = self.grade()
        self.assertEqual(outcome['status'], 'pass')
        # A child that ran as another model of the same family is not the configured worker.
        child = [dict(row, message=dict(row['message'], model='claude-sonnet-4-1')) if row['type'] == 'assistant' else row for row in self.control.child]
        self.control.write(child=child); self.refuse('behavioral_failure', 'configured worker model')


if __name__ == '__main__':
    unittest.main()
