"""Model-free launcher, gate, collection and release controls for the Claude host.

TEST-I17 and TEST-I18 source controls only: no Docker, no network, no model and
no real token. The fake token below is not a credential.
"""
import contextlib
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import installed_role_export as export
import installed_role_gate as gate
import installed_role_release as release
import launch
import smoke_claude

TOKEN = 'sk-ant-oat01-' + 'x' * 40
CASE = launch.CASES['installed-role-smoke-v2']
FROZEN = json.loads((CASE / 'claude/candidate.json').read_text())
EID = 'planar-t044-' + 'c' * 32
IMAGE, VERIFIER = 'sha256:' + 'a' * 64, 'sha256:' + 'b' * 64


def bound_case(parent):
    """A copy of the case whose Claude task binds two fake image IDs, as the driver will."""
    case = Path(parent).resolve() / 'case'
    shutil.copytree(CASE, case, ignore=shutil.ignore_patterns('__pycache__'))
    task = (case / 'claude/task.toml').read_text()
    task = re.sub(r'docker_image = "[^"]*"', f'docker_image = "{IMAGE}"', task, count=1)
    task = re.sub(r'(?s)(\[verifier\.environment\].*?)docker_image = "[^"]*"', lambda m: m.group(1) + f'docker_image = "{VERIFIER}"', task, count=1)
    (case / 'claude/task.toml').write_text(task)
    return case


class PlanControls(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.case = bound_case(tmp.name)
        # The temporary case lies outside the repository, so the source digest is fixed here.
        for patcher in (patch.dict(launch.CASES, {'installed-role-smoke-v2': self.case}), patch.object(launch, 'inventory', return_value=FROZEN),
                        patch.object(launch, 'source_digest', return_value='i' * 64)):
            patcher.start(); self.addCleanup(patcher.stop)

    def plan(self, **kwargs):
        return launch.plan('installed-role-smoke-v2', candidate_root=launch.CANDIDATE, case_root=self.case, host='claude', **kwargs)

    def test_plan_binds_the_claude_task_pins_and_candidate(self):
        snapshot = self.plan()
        self.assertEqual((snapshot['host'], snapshot['claude_version']), ('claude', '2.1.329'))
        self.assertNotIn('codex_version', snapshot)
        self.assertEqual(snapshot['candidate_sha256'], FROZEN['sha256'])
        self.assertEqual((snapshot['image_id'], snapshot['verifier_image_id']), (IMAGE, VERIFIER))
        configuration = snapshot['configuration']
        self.assertEqual(configuration['tasks'][0]['path'], str(self.case / 'claude'))
        self.assertEqual(configuration['agents'][0]['import_path'], 'smoke_claude:SmokeClaude')
        self.assertEqual(configuration['agents'][0]['model_name'], 'claude-sonnet-5-5')
        self.assertEqual(configuration['agents'][0]['kwargs'], {'version': '2.1.329', 'reasoning_effort': 'medium'})
        prerequisites = snapshot['prerequisites']
        self.assertEqual(prerequisites['host'], 'claude')
        self.assertEqual(prerequisites['checker_sha256'], launch.case_inventory(self.case / 'claude/tests'))
        self.assertIn('--auth-file', prerequisites['authentication_route'])
        self.assertNotIn('operator confirmation', prerequisites['authentication_route'])
        self.assertEqual(prerequisites['requested_versions'], {'harbor': '0.26.0', 'claude': '2.1.329'})
        self.assertEqual(prerequisites['isolated_remote_roots']['config'], '/logs/agent/sessions')
        self.assertNotIn('CODEX_', json.dumps(snapshot))
        self.assertNotRegex(json.dumps(snapshot), r'sk-ant')

    def test_codex_plan_is_unchanged_by_the_host_parameter(self):
        with patch.object(launch, 'inventory', return_value=json.loads((CASE / 'candidate.json').read_text())):
            snapshot = launch.plan('installed-role-smoke-v2', candidate_root=launch.CANDIDATE, case_root=self.case)
        self.assertNotIn('host', snapshot); self.assertNotIn('host', snapshot['prerequisites'])
        self.assertEqual(snapshot['codex_version'], launch.CODEX_VERSION)
        self.assertEqual(snapshot['configuration']['tasks'][0]['path'], str(self.case))
        self.assertEqual(snapshot['prerequisites']['checker_sha256'], launch.case_inventory(self.case / 'tests'))

    def test_placeholder_images_are_refused(self):
        placeholder = re.sub(r'docker_image = "[^"]*"', 'docker_image = "unbound:pending-driver-build"', (self.case / 'claude/task.toml').read_text())
        (self.case / 'claude/task.toml').write_text(placeholder)
        with patch.dict(launch.CASES, {'installed-role-smoke-v2': self.case}):
            with self.assertRaisesRegex(ValueError, 'task or selected configuration mismatch'):
                launch.plan('installed-role-smoke-v2', host='claude')

    def test_wrong_cwd_candidate_and_pin_mismatch_fail(self):
        old = Path.cwd()
        with tempfile.TemporaryDirectory() as temp:
            try:
                os.chdir(temp)
                with self.assertRaisesRegex(ValueError, 'repository root'): self.plan()
            finally: os.chdir(old)
        with patch.object(launch, 'inventory', return_value={}):
            with self.assertRaisesRegex(ValueError, 'candidate differs'): self.plan()
        real = launch.config_for
        def wrong_version(*args, **kwargs):
            config = real(*args, **kwargs); config['agents'][0]['kwargs']['version'] = '2.1.0'; return config
        with patch.object(launch, 'config_for', side_effect=wrong_version):
            with self.assertRaisesRegex(ValueError, 'task or selected configuration mismatch'): self.plan()
        (self.case / 'claude/candidate.json').write_text(json.dumps({**FROZEN, 'sha256': '0' * 64}))
        with self.assertRaisesRegex(ValueError, 'candidate differs'): self.plan()

    def test_claude_is_refused_for_another_case_or_a_drifted_manifest(self):
        with self.assertRaisesRegex(ValueError, 'supports only installed-role-smoke-v2'): launch.plan('plugin-smoke', host='claude')
        with self.assertRaisesRegex(ValueError, 'unsupported host'): launch.plan('installed-role-smoke-v2', host='other')
        with self.assertRaisesRegex(ValueError, 'unsupported host'): launch.config_for('x', self.case, self.case, 'medium', host='other')
        with self.assertRaisesRegex(ValueError, 'unsupported host'): launch.execute(Path('/none'), Path('/none'), 'installed-role-smoke-v2', host='other')
        with self.assertRaisesRegex(ValueError, 'unsupported host'): launch.execute(Path('/none'), Path('/none'), 'plugin-smoke', host='claude')
        (self.case / 'claude/tests/fixture-manifest.json').write_text('{}')
        with self.assertRaisesRegex(ValueError, 'claude verifier baseline differs'): self.plan()


class GateControls(unittest.TestCase):
    def snapshot(self, host):
        now = datetime.now(timezone.utc)
        snapshot = {'case': 'installed-role-smoke-v2', 'candidate_sha256': 'a', 'case_sha256': 'b', 'implementation_sha256': 'c',
                    'configuration_sha256': 'd', 'image_id': 'e', 'verifier_image_id': VERIFIER, 'harbor_version': 'h',
                    'prerequisites': {'budgets_seconds': {'job': 1000, 'agent': 600, 'verifier': 60}, 'fixture': {'manifest_sha256': 'g'}, 'selection_context': {'project': 'p'}}}
        expiry = (now + timedelta(seconds=1100)).isoformat(); config = {'job': 'config'}
        snapshot['prerequisites'].update(reserved_execution_id=EID, absolute_deadline=expiry, account_scope_id='scope',
                                         effective_configuration_sha256=hashlib.sha256(gate.canonical(config)).hexdigest())
        snapshot.update(host='claude', claude_version='2.1.329') if host == 'claude' else snapshot.update(codex_version=launch.CODEX_VERSION)
        return snapshot, expiry, config

    def test_a_gate_for_one_host_never_validates_for_the_other(self):
        bindings = {}
        for host in ('claude', 'codex'):
            snapshot, expiry, config = self.snapshot(host)
            bindings[host] = gate.expected(snapshot, EID, expiry, config)
        self.assertEqual(bindings['claude']['schema'], 'installed-role-gate-claude-v1')
        self.assertEqual({key: bindings['claude'][key] for key in ('host', 'claude_version', 'model', 'effort', 'auth_route')},
                         {'host': 'claude', 'claude_version': '2.1.329', 'model': 'claude-sonnet-5-5', 'effort': 'medium', 'auth_route': 'claude-oauth-token-file'})
        self.assertNotIn('codex_version', bindings['claude'])
        for key in ('claude_version', 'host'): self.assertNotIn(key, bindings['codex'])
        self.assertEqual(bindings['codex']['schema'], 'installed-role-gate-v1')
        self.assertEqual((bindings['codex']['model'], bindings['codex']['codex_version']), ('gpt-6.1-terra', launch.CODEX_VERSION))
        with self.assertRaisesRegex(ValueError, 'gate binding mismatch'): gate.validate(bindings['codex'], bindings['claude'])
        with self.assertRaisesRegex(ValueError, 'gate binding mismatch'): gate.validate(bindings['claude'], bindings['codex'])
        self.assertEqual(len(gate.validate(bindings['claude'], bindings['claude'])), 64)
        for key in bindings['claude']:
            changed = {**bindings['claude'], key: None}
            with self.subTest(key=key), self.assertRaises(ValueError): gate.validate(changed, bindings['claude'])

    def test_codex_gate_binding_equals_the_literal_current_values(self):
        snapshot, expiry, config = self.snapshot('codex')
        self.assertEqual(gate.expected(snapshot, EID, expiry, config), {
            'schema': 'installed-role-gate-v1', 'verdict': 'approve', 'max_attempts': 1, 'case': 'installed-role-smoke-v2',
            'execution_id': EID, 'expires_at': expiry, 'candidate_sha256': 'a', 'case_sha256': 'b', 'implementation_sha256': 'c',
            'configuration_sha256': 'd', 'effective_configuration_sha256': hashlib.sha256(gate.canonical(config)).hexdigest(),
            'account_scope_id': 'scope', 'fixture_manifest_sha256': 'g', 'selection_context': {'project': 'p'}, 'image_id': 'e',
            'verifier_image_id': VERIFIER, 'harbor_version': 'h', 'codex_version': launch.CODEX_VERSION, 'model': 'gpt-6.1-terra', 'effort': 'medium',
            'budgets_seconds': {'job': 1000, 'agent': 600, 'verifier': 60}})

    def test_codex_config_is_literal_and_host_defaults_to_codex(self):
        with tempfile.TemporaryDirectory() as temp:
            config = launch.config_for('job', Path(temp), Path(temp), 'medium')
        self.assertEqual(config['agents'][0]['import_path'], 'smoke_codex:SmokeCodex')
        self.assertEqual(config['agents'][0]['kwargs']['version'], launch.CODEX_VERSION)
        self.assertEqual(config['agents'][0]['kwargs']['config'], launch.CONFIG)
        self.assertEqual(config['tasks'][0]['path'], temp)


def tar_of(entries):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as archive:
        for name, kind, payload in entries:
            member = tarfile.TarInfo(name)
            if kind == 'dir': member.type = tarfile.DIRTYPE; archive.addfile(member)
            elif kind == 'file': member.size = len(payload); archive.addfile(member, io.BytesIO(payload))
            elif kind == 'symlink': member.type = tarfile.SYMTYPE; member.linkname = payload; archive.addfile(member)
            elif kind == 'hardlink': member.type = tarfile.LNKTYPE; member.linkname = payload; archive.addfile(member)
            elif kind == 'fifo': member.type = tarfile.FIFOTYPE; archive.addfile(member)
    return buffer.getvalue()


class CollectionControls(unittest.TestCase):
    GOOD = [('./', 'dir', None), ('./-workspace-repository', 'dir', None), ('./-workspace-repository/abc', 'dir', None),
            ('./-workspace-repository/abc/subagents', 'dir', None), ('./-workspace-repository/abc/tool-results', 'dir', None),
            ('./-workspace-repository/abc.jsonl', 'file', b'{}\n'),
            ('./-workspace-repository/abc/subagents/agent-a1b2.jsonl', 'file', b'{}\n'),
            ('./-workspace-repository/abc/subagents/agent-a1b2.meta.json', 'file', b'{}\n'),
            ('./-workspace-repository/abc/tool-results/toolu_1.txt', 'file', b'out')]

    def test_positive_tree_is_returned_under_sessions_projects(self):
        selected = export.select_claude_logs(tar_of(self.GOOD))
        self.assertEqual(sorted(selected), ['sessions/projects/-workspace-repository/abc.jsonl',
                                            'sessions/projects/-workspace-repository/abc/subagents/agent-a1b2.jsonl',
                                            'sessions/projects/-workspace-repository/abc/subagents/agent-a1b2.meta.json',
                                            'sessions/projects/-workspace-repository/abc/tool-results/toolu_1.txt'])

    def test_collector_output_grades_through_the_claude_verifier(self):
        case = CASE
        sys.path[:0] = [str(case / 'claude/tests')]
        try:
            spec = importlib.util.spec_from_file_location('collector_control_claude_verifier', case / 'test_claude_verifier.py')
            controls = importlib.util.module_from_spec(spec); spec.loader.exec_module(controls)
            import verify_claude
        finally: sys.path.remove(str(case / 'claude/tests'))
        agent = controls.AGENT
        for label, meta, expected in (('matching meta', [f'agent-{agent}.meta.json'], True), ('no meta', [], True),
                                      ('stray meta', ['agent-other.meta.json'], False)):
            with self.subTest(label), tempfile.TemporaryDirectory() as temp:
                control = controls.Control(temp); control.write(meta=meta)
                logs = control.host / 'logs'; tree = logs / 'sessions/projects'
                entries = [('./', 'dir', None)]
                for path in sorted(tree.rglob('*')):
                    name = './' + path.relative_to(tree).as_posix()
                    entries.append((name, 'dir', None) if path.is_dir() else (name, 'file', path.read_bytes()))
                selected = export.select_claude_logs(tar_of(entries))
                shutil.rmtree(logs / 'sessions')
                for name, data in selected.items():
                    target = logs / name; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(data)
                outcome = verify_claude.assess(control.root)
                if expected: self.assertEqual(outcome['status'], 'pass', outcome)
                else: self.assertNotEqual(outcome['status'], 'pass', outcome)

    def test_links_special_traversal_duplicates_and_unlisted_entries_are_refused(self):
        slug = './-workspace-repository'
        cases = {'symlink': [('./-workspace-repository/abc.jsonl', 'symlink', '/etc/passwd')],
                 'hardlink': [('./-workspace-repository/abc.jsonl', 'hardlink', 'other')],
                 'fifo': [('./-workspace-repository/abc.jsonl', 'fifo', None)],
                 'traversal': [('./-workspace-repository/../x.jsonl', 'file', b'x')],
                 'absolute': [('/etc/passwd', 'file', b'x')],
                 'duplicate': [('./-workspace-repository/abc.jsonl', 'file', b'{}'), ('./-workspace-repository/abc.jsonl', 'file', b'{}')],
                 'config file': [('./.claude.json', 'file', b'{}')],
                 'credentials': [('./.credentials.json', 'file', b'{}')],
                 'plugin cache': [('./plugins', 'dir', None), ('./plugins/cache.txt', 'file', b'x')],
                 'unlisted file': [(slug + '/notes.md', 'file', b'x')],
                 'bad slug': [('./workspace', 'dir', None), ('./workspace/abc.jsonl', 'file', b'{}')],
                 'deep subagent': [(slug + '/abc/subagents/nested/agent-a.jsonl', 'file', b'{}')],
                 'unlisted directory': [(slug + '/abc/other', 'dir', None)],
                 'oversize': [(slug + '/abc.jsonl', 'file', b'x' * (export.MAX_FILE + 1))],
                 'meta outside subagents': [(slug + '/abc.meta.json', 'file', b'{}')],
                 'meta symlink': [(slug + '/abc/subagents/agent-a.meta.json', 'symlink', '/etc/passwd')],
                 'meta duplicate': [(slug + '/abc/subagents/agent-a.meta.json', 'file', b'{}'), (slug + '/abc/subagents/agent-a.meta.json', 'file', b'{}')],
                 'meta oversize': [(slug + '/abc/subagents/agent-a.meta.json', 'file', b'x' * (export.MAX_FILE + 1))],
                 'meta under tool-results': [(slug + '/abc/tool-results/agent-a.meta.json', 'file', b'{}')],
                 'unlisted member': [(slug + '/abc/unlisted.bin', 'file', b'SECRETPAYLOAD')],
                 'too many': [(slug + '/s%d.jsonl' % i, 'file', b'{}') for i in range(export.MAX_FILES + 1)]}
        words = ('unsafe', 'unexpected', 'unlisted', 'not a regular', 'duplicate', 'size bound', 'count bound', 'exceeds')
        for label, entries in cases.items():
            with self.subTest(label=label), self.assertRaises(ValueError) as caught:
                export.select_claude_logs(tar_of([('./', 'dir', None), *entries]))
            message = str(caught.exception)
            with self.subTest(label=label, check='message'):
                rejected = (entries[-1][0] if label in ('duplicate', 'meta duplicate') else entries[0][0]).lstrip('./') if label != 'too many' else None
                if label == 'too many': rejected = 's%d.jsonl' % export.MAX_FILES
                if label in ('absolute', 'traversal'): rejected = None
                if rejected: self.assertIn(rejected, message)
                self.assertTrue(any(word in message for word in words), message)
                self.assertNotIn('SECRETPAYLOAD', message)
                self.assertNotIn('xxxx', message)
        with self.assertRaisesRegex(ValueError, 'abc/unlisted.bin'):
            export.select_claude_logs(tar_of([('./', 'dir', None), (slug + '/abc/unlisted.bin', 'file', b'SECRETPAYLOAD')]))
        with self.assertRaises(ValueError): export.select_claude_logs(b'x' * (export.MAX_ARCHIVE + 1))
        with self.assertRaises(Exception): export.select_claude_logs(b'not a tar')

    def test_guarded_docker_selects_by_host_and_refuses_unknown_hosts(self):
        import asyncio
        import guarded_docker
        archives = []
        class Fake:
            _static_verifier = False; _case_name = 'installed-role-smoke-v2'
            async def _archive(self, source): archives.append(source); return tar_of(self.tree)
        fake = Fake(); fake.tree = self.GOOD
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            fake._host = 'claude'; fake._evidence_root = root / 'evidence'
            asyncio.run(guarded_docker.GuardedDocker.download_dir(fake, '/logs/agent', root / 'logs'))
            self.assertEqual(archives, ['/logs/agent/sessions/projects/.'])
            self.assertTrue((root / 'logs/sessions/projects/-workspace-repository/abc.jsonl').is_file())
            self.assertTrue((root / 'evidence/installed-role/logs/sessions/projects/-workspace-repository/abc.jsonl').is_file())
            self.assertEqual(guarded_docker.noauth_keys('claude'), smoke_claude.NOAUTH_REFUSED)
            self.assertIn('CODEX_AUTH_JSON_PATH', guarded_docker.noauth_keys('codex'))
        with tempfile.TemporaryDirectory() as temp:
            evidence = Path(temp).resolve() / ('planar-t044-noauth-' + 'd' * 32); evidence.mkdir()
            for host, case in (('other', 'installed-role-smoke-v2'), ('claude', 'plugin-smoke')):
                with self.subTest(host=host, case=case), patch.dict(os.environ, {'PLANAR_T044_HOST': host, 'PLANAR_T044_CASE': case, 'PLANAR_T044_EVIDENCE_DIR': str(evidence)}):
                    with self.assertRaisesRegex(ValueError, 'unsupported diagnostic host'): guarded_docker.GuardedDocker()


class ReleaseControls(unittest.TestCase):
    def evidence(self, root, cleanup_paths, host):
        jobs = root / 'jobs'; evidence = jobs / EID; (evidence / 'projects').mkdir(parents=True)
        trial = 'trial_1'
        dead = subprocess.Popen(['true']); dead.wait()
        def write(name, value): (evidence / name).write_text(json.dumps(value))
        for name in ('launcher-terminal.json', 'watchdog-terminal.json'): write(name, {'execution_id': EID, 'status': 'completed', 'return_code': 0})
        write('harbor-process.json', {'execution_id': EID, 'pid': dead.pid})
        write('launcher.json', {'prerequisites': {'host': host} if host else {}})
        write('planar-terminal.json', {'execution_id': EID, 'status': 'shell_completed', 'return_code': 0})
        write('planar-cleanup.json', {'execution_id': EID, 'paths': cleanup_paths, 'status': 'passed'})
        for name in ('agent-compose-up.json', 'verifier-compose-up.json'):
            write(name, {'execution_id': EID, 'command': ['up', '--detach', '--wait', '--no-build', '--pull', 'never']})
        write('verifier-network.json', {'execution_id': EID, 'container_id': 'f' * 12, 'network_mode': 'none', 'image_id': VERIFIER})
        project = (EID + '-' + trial).lower() + '__env'
        write('planar-container.json', {'execution_id': EID, 'id': 'e' * 12, 'image_id': IMAGE, 'compose_project': project})
        for name in (project, (EID + '-' + trial).lower() + '__verifier__trial'):
            (evidence / 'projects' / (release.digest(name.encode()) + '.json')).write_text(json.dumps({'execution_id': EID, 'compose_project': name}))
        return evidence, trial

    def run_cleanup(self, cleanup_paths, host):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            evidence, trial = self.evidence(root, cleanup_paths, host)
            fake = lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout='')
            with patch.object(launch, 'reviews_root', return_value=root), patch.object(release.retained_b_census, 'check', return_value={'matching_commands': 0, 'unresolved': 0}):
                return release.live_cleanup(evidence, trial, {'image_id': IMAGE, 'verifier_image_id': VERIFIER}, run=fake)

    def test_claude_cleanup_record_is_accepted_only_for_a_claude_launcher(self):
        self.assertEqual(self.run_cleanup(smoke_claude.CLEANUP_PATHS, 'claude')['execution_id'], EID)
        codex = ['/tmp/codex-secrets', '/installed-agent/codex-home']
        self.assertEqual(self.run_cleanup(codex, None)['execution_id'], EID)
        self.assertEqual(self.run_cleanup(codex, 'codex')['execution_id'], EID)
        for paths, host in ((codex, 'claude'), (smoke_claude.CLEANUP_PATHS, None), (smoke_claude.CLEANUP_PATHS, 'codex'), ([], 'claude')):
            with self.subTest(host=host), self.assertRaisesRegex(ValueError, 'guest cleanup unproven'): self.run_cleanup(paths, host)
        with self.assertRaisesRegex(ValueError, 'unsupported launcher host'): self.run_cleanup(codex, 'other')


class ExecutionControls(unittest.TestCase):
    """Drive the real `_execute_inner` to the child launch with every outside effect replaced."""

    def setUp(self):
        sys.path.insert(0, str(launch.EVALS / 'planar/experiments')); self.addCleanup(sys.path.remove, str(launch.EVALS / 'planar/experiments'))
        self.harbor = Path(sys.executable).parent / 'harbor'
        if not self.harbor.is_file(): self.skipTest('locked Harbor executable unavailable')

    @contextlib.contextmanager
    def harness(self, host, token_text, plant=None, events=None):
        import codex_run
        events = events if events is not None else []
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve(); reviews = root / 'reviews'; jobs = reviews / 'jobs'; jobs.mkdir(parents=True)
            records = reviews / 'planar-account-admission-v1' / 'records'; records.mkdir(parents=True)
            canonical = {'k': 1}
            gate_doc = {'image_id': IMAGE, 'verifier_image_id': VERIFIER, 'effective_configuration_sha256': hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(',', ':')).encode()).hexdigest()}
            review = reviews / 'gate.json'; review.write_text(json.dumps(gate_doc)); raw = review.read_bytes()
            (records / (EID + '.start.json')).write_text(json.dumps({'execution_id': EID, 'case': 'installed-role-smoke-v2', 'gate_sha256': hashlib.sha256(raw).hexdigest(),
                                                                       'gate_path': str(review), 'gate_authority': gate_doc}))
            auth = root / 'auth'; auth.write_text(token_text)
            selection = {'project': 'p'}
            context = SimpleNamespace(identity=lambda: selection, output_root=str(reviews), selection_source='default', project_dir=str(root / 'project'),
                                      layout_kind='new', settings_home_source='default', settings_home=str(root))
            snapshot = {'implementation_sha256': 'i', 'candidate_sha256': 'c', 'configuration_sha256': 'f', 'case_sha256': 's', 'image_id': IMAGE,
                        'claude_version': '2.1.329', 'prerequisites': {'selection_context': selection}}
            task = SimpleNamespace(config=SimpleNamespace(environment=SimpleNamespace(docker_image=IMAGE), verifier=SimpleNamespace(environment=SimpleNamespace(docker_image=VERIFIER))))
            captured = {}
            class Popen:
                def __init__(self, argv, cwd=None, env=None, stdout=None):
                    captured['env'] = env; self.evidence = Path(env['PLANAR_T044_EVIDENCE_DIR'])
                def wait(self):
                    events.append('child')
                    if plant: plant(self.evidence)
                def send_signal(self, signum): pass
            def run(argv, **kwargs): return SimpleNamespace(returncode=0, stdout=argv[-1] + '\n')
            real_check = launch.check_subscription_file
            def check(path, host_): events.append('token-check'); return real_check(path, host_)
            original_read = release.read_safe
            def read_safe(path, root_):
                if str(path).endswith('.start.json'): events.append('durable-start')
                return original_read(path, root_)
            token = codex_run._ACTIVE_ADMISSION.set(records.resolve())
            stack = contextlib.ExitStack()
            try:
                for patcher in (patch.object(launch, 'plan', return_value=snapshot), patch.object(launch, 'config_for', return_value=canonical),
                                patch.object(launch, 'Task', return_value=task), patch.object(launch, 'reviews_root', return_value=reviews),
                                patch.object(launch, 'jobs_root', return_value=jobs), patch.object(launch, 'context', return_value=context),
                                patch.object(launch.shutil, 'which', return_value='/usr/bin/true'), patch.object(launch.subprocess, 'run', side_effect=run),
                                patch.object(launch.subprocess, 'Popen', new=Popen), patch.object(launch, 'check_subscription_file', side_effect=check),
                                patch('installed_role_gate.validate'), patch('installed_role_gate.verify_runtime'),
                                patch('retained_b_early_evidence.read_safe', side_effect=read_safe)):
                    stack.enter_context(patcher)
                def invoke():
                    binding = {'account_scope_id': str(records.parent)}
                    return launch._execute_inner(auth, review, 'installed-role-smoke-v2', candidate_root=launch.CANDIDATE, case_root=CASE, execution_id=EID,
                                                 absolute_deadline=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(), emit=False, _installed_binding=binding, host=host)
                yield SimpleNamespace(invoke=invoke, captured=captured, jobs=jobs, auth=auth, events=events, root=root)
            finally:
                stack.close(); codex_run._ACTIVE_ADMISSION.reset(token)

    def test_token_is_checked_only_after_the_durable_start_and_env_is_claude_only(self):
        events = []
        with self.harness('claude', TOKEN + '\n', events=events) as h:
            with patch.object(smoke_claude, 'read_token', wraps=smoke_claude.read_token) as reader:
                result = h.invoke()
            self.assertEqual(events[:2], ['durable-start', 'token-check'])
            self.assertEqual(reader.call_count, 2)  # shape check, then the post-exit scan
            env = h.captured['env']
            self.assertFalse([key for key in env if key.startswith('CODEX_') or key == 'OPENAI_API_KEY'])
            self.assertEqual((env['PLANAR_T044_HOST'], env['PLANAR_T044_CLAUDE_TOKEN_PATH']), ('claude', str(h.auth)))
            self.assertEqual((env['ANTHROPIC_API_KEY'], env['ANTHROPIC_AUTH_TOKEN'], env['CLAUDE_CODE_OAUTH_TOKEN']), ('', '', ''))
            self.assertNotIn(TOKEN, json.dumps(env))
            evidence = h.jobs / EID
            launcher = json.loads((evidence / 'launcher.json').read_text())
            self.assertEqual((launcher['host'], launcher['claude_version']), ('claude', '2.1.329')); self.assertNotIn('codex_version', launcher)
            scan = json.loads((evidence / 'credential-scan.json').read_text())
            self.assertEqual((scan['status'], scan['execution_id']), ('absent', EID)); self.assertGreater(scan['files_scanned'], 0)
            self.assertNotEqual(result.get('diagnostic_verdict'), 'failed')

    def test_a_planted_token_is_caught_and_never_printed(self):
        def plant(evidence): (evidence / 'agent-output.txt').write_bytes(b'before ' + TOKEN.encode() + b' after')
        with self.harness('claude', TOKEN + '\n', plant=plant) as h:
            result = h.invoke()
            evidence = h.jobs / EID
            scan = json.loads((evidence / 'credential-scan.json').read_text())
            self.assertEqual(scan['status'], 'present')
            self.assertEqual((result['status'], result['diagnostic_verdict']), ('credential_present', 'failed'))
            for path in (evidence / 'credential-scan.json', evidence / 'launcher-terminal.json'):
                self.assertNotIn(TOKEN, path.read_text())
            self.assertNotIn(TOKEN, json.dumps(result))

    def test_api_key_shaped_or_unreadable_token_files_are_refused_before_any_job_state(self):
        for text in ('sk-ant-api03-' + 'x' * 40 + '\n', TOKEN + '\nextra\n', ''):
            with self.subTest(text=text[:12]), self.harness('claude', text) as h:
                with self.assertRaisesRegex(ValueError, 'unsupported shape'): h.invoke()
                self.assertEqual(list(h.jobs.iterdir()), [])
                self.assertNotIn('child', h.events)

    def test_codex_child_environment_is_unchanged(self):
        auth = json.dumps({'auth_mode': 'chatgpt', 'tokens': {'access_token': 'synthetic'}})
        with self.harness('codex', auth) as h:
            h.invoke()
            env = h.captured['env']
            self.assertEqual((env['OPENAI_API_KEY'], env['CODEX_API_KEY'], env['CODEX_AUTH_JSON_PATH']), ('', '', str(h.auth)))
            self.assertNotIn('PLANAR_T044_HOST', env); self.assertNotIn('ANTHROPIC_API_KEY', env)
            launcher = json.loads((h.jobs / EID / 'launcher.json').read_text())
            self.assertEqual(launcher['codex_version'], launch.CODEX_VERSION); self.assertNotIn('host', launcher)
            self.assertFalse((h.jobs / EID / 'credential-scan.json').exists())


if __name__ == '__main__':
    unittest.main()
