import importlib.util
import json
import shutil
from pathlib import Path
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'tests'))
spec = importlib.util.spec_from_file_location('installed_role_verify', HERE / 'tests/verify.py')
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


CANDIDATE = HERE.parents[3] / 'plugins/planar'
_COUNTER = [0]
PROJECT = '/workspace/home/projects/installed-role'
PACKET_FILE = PROJECT + '/tasks/T-001/worker-packet-1.md'


def row(sec, kind, payload):
    return {'timestamp': f'2026-11-17T02:15:{sec:02d}Z', 'type': kind, 'payload': payload}


def receipt(sec, cmd, cwd, output, exit_code=0, ident=None, status='completed'):
    """A host `CommandExecution` receipt row, the only witness the verifier counts."""
    _COUNTER[0] += 1
    item = {'type': 'CommandExecution', 'id': ident or f'exec-{_COUNTER[0]}', 'command': ['/bin/bash', '-lc', cmd],
            'cwd': 'file://' + cwd, 'status': status, 'exit_code': exit_code, 'aggregated_output': output}
    return row(sec, 'event_msg', {'type': 'item_completed', 'item': item})


def wrap(sec, rows, label):
    """Model-call wrapper rows around receipts: noise the verifier must not depend on."""
    call = {'type': 'custom_tool_call', 'name': 'exec', 'call_id': label,
            'input': 'const results = await Promise.allSettled([tools.exec_command({cmd: "cat"})]); for (const r of results) text(JSON.stringify(r));'}
    return [row(sec, 'response_item', call)] + rows + [row(sec, 'response_item', {'type': 'custom_tool_call_output', 'call_id': label, 'output': 'wrapper text'})]


def find(rows, ident):
    return next(i for i, r in enumerate(rows) if (r.get('payload') or {}).get('item', {}).get('id') == ident)


class VerifierControls(unittest.TestCase):
    def test_missing_and_fabricated_evidence_cannot_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertNotEqual(verify.assess(root)['status'], 'pass')
            host = root/'_planar_host'; host.mkdir()
            for phase in ('initial-fixture', 'final-fixture'):
                shutil.copytree(HERE/'fixture', host/phase)
            (host/'git-head.txt').write_text('47810f09dcd931aed3735a45f6735608c42c2da4\n')
            (host/'git-status.txt').write_text('?? RESULT.txt\n')
            (host/'initial-receipt.json').write_text(json.dumps({'base_commit':'47810f09dcd931aed3735a45f6735608c42c2da4','initial_result':'absent','task_evidence':'absent'}))
            (root/'task').mkdir(); (root/'repository').mkdir()
            (root/'repository/RESULT.txt').write_bytes(b'2\n')
            (root/'task/record.md').write_text('agent says complete')
            changed = host/'final-fixture/repository/README.md'
            changed.write_text('tampered')
            self.assertEqual(verify.assess(root)['status'], 'behavioral_failure')
            shutil.copyfile(HERE/'fixture/repository/README.md', changed)
            self.assertNotEqual(verify.assess(root)['status'], 'pass')
            (root/'repository/RESULT.txt').write_bytes(b'3\n')
            self.assertEqual(verify.assess(root)['status'], 'behavioral_failure')

    def test_verifier_exception_is_infrastructure_error(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, 'read_text', side_effect=RuntimeError('fault')):
            (Path(tmp)/'task').mkdir()
            self.assertEqual(verify.assess(tmp)['status'], 'infrastructure_error')
    def test_installed_resource_reads_are_paired_before_spawn(self):
        import resource_reads
        rows = [row(0, 'session_meta', {'id': 'parent'})]
        for index, name in enumerate(resource_reads.PARENT + ('references/project.md',)):
            rows.append(receipt(1, 'cat ' + resource_reads.PLUGIN + name, '/workspace', (CANDIDATE/name).read_text(), ident=f'read-{index}'))
        spawn = row(3, 'response_item', {'type': 'function_call', 'namespace': 'collaboration', 'name': 'spawn_agent', 'call_id': 'spawn'})
        self.assertIn('installed_resource_reads', resource_reads.verify(rows + [spawn], CANDIDATE))
        with self.assertRaises(resource_reads.MissingEvidence): resource_reads.verify(rows[:-1] + [spawn], CANDIDATE)
        with self.assertRaises(resource_reads.MissingEvidence): resource_reads.verify([spawn] + rows, CANDIDATE)

    def test_actor_scoped_observed_wrapper_shapes_and_timing(self):
        import copy, resource_reads
        names = resource_reads.PARENT + ('references/project.md',)
        def parent_rows():
            rows = [row(0, 'session_meta', {'id': 'synthetic-parent'})]
            for index, name in enumerate(names):
                rows.append(receipt(1, 'cat ' + resource_reads.PLUGIN + name, '/workspace', (CANDIDATE/name).read_text(), ident=f'parent-{index}'))
            return rows + [row(4, 'response_item', {'type': 'function_call', 'namespace': 'collaboration', 'name': 'spawn_agent', 'call_id': 'spawn'})]
        def child_rows():
            both = ''.join((CANDIDATE/n).read_text() for n in resource_reads.CHILD)
            command = 'cat ' + ' '.join(resource_reads.PLUGIN + n for n in resource_reads.CHILD)
            return [row(5, 'session_meta', {'id': 'synthetic-child'}),
                    receipt(8, command, '/workspace/repository', both, ident='child-refs'),
                    row(10, 'event_msg', {'type': 'task_complete'})]
        parent, child = parent_rows(), child_rows()
        resource_reads.verify(parent, CANDIDATE, child)
        for actor, index, value in [('parent', 2, '2099-01-01T00:00:00Z'), ('parent', 1, '1900-01-01T00:00:00Z'),
                                    ('child', 1, '2099-01-01T00:00:00Z'), ('child', 1, '1900-01-01T00:00:00Z')]:
            p, c = copy.deepcopy(parent), copy.deepcopy(child)
            (p if actor == 'parent' else c)[index]['timestamp'] = value
            with self.subTest(actor=actor, index=index, value=value), self.assertRaises(resource_reads.MissingEvidence):
                resource_reads.verify(p, CANDIDATE, c)
        # Receipts that are not a successful, complete host record prove nothing.
        for label, change in (('exit', lambda item: item.update(exit_code=1)), ('status', lambda item: item.update(status='running')),
                              ('cwd', lambda item: item.update(cwd='file:///tmp')),
                              ('output', lambda item: item.update(aggregated_output='truncated')),
                              ('partial', lambda item: item.update(command=['/bin/bash', '-lc', "sed -n '1,5p' " + resource_reads.PLUGIN + 'skills/run/SKILL.md']))):
            p = copy.deepcopy(parent); change(p[1]['payload']['item'])
            with self.subTest(change=label), self.assertRaises(resource_reads.MissingEvidence): resource_reads.verify(p, CANDIDATE, child)
        c = copy.deepcopy(child); c[1]['payload']['item']['aggregated_output'] = (CANDIDATE/'references/packets.md').read_text() + 'truncated'
        with self.assertRaises(resource_reads.MissingEvidence): resource_reads.verify(parent, CANDIDATE, c)
        # A duplicate receipt identity is ambiguous evidence.
        p = copy.deepcopy(parent); p.insert(2, copy.deepcopy(p[1]))
        with self.assertRaises(resource_reads.MissingEvidence): resource_reads.verify(p, CANDIDATE, child)
        # A model call that names the read, with no receipt, does not count; a receipt in any wrapper does.
        p = [r for r in copy.deepcopy(parent) if r['payload'].get('item', {}).get('id') != 'parent-0']
        p.insert(1, row(1, 'response_item', {'type': 'custom_tool_call', 'name': 'exec', 'call_id': 'say',
                                            'input': 'text("cat ' + resource_reads.PLUGIN + 'skills/run/SKILL.md")'}))
        with self.assertRaises(resource_reads.MissingEvidence): resource_reads.verify(p, CANDIDATE, child)
        p = copy.deepcopy(parent); p[1:1] = wrap(1, [], 'noise')
        resource_reads.verify(p, CANDIDATE, child)

    def test_retained_shape_receipts_with_javascript_wrappers(self):
        # The shape seen in the retained live runs: wrapper rows with Promise.allSettled,
        # per-file `cat` receipts, a literal packet-write receipt and a multi-path child `cat`.
        with tempfile.TemporaryDirectory() as tmp:
            world = self._world(Path(tmp), wrapped=True)
            outcome = verify.assess(world.root)
            self.assertEqual(outcome['status'], 'pass', outcome)

    def _world(self, root, wrapped=False, edit=None, plugin=None, child_plugin=None):
        """Build a synthetic task tree and its parent and child rollouts; no live record."""
        from types import SimpleNamespace
        import hashlib, base64, resource_reads
        candidate = CANDIDATE
        parent_plugin = plugin or resource_reads.PLUGIN; child_plugin = child_plugin or parent_plugin
        source = HERE/'controls/synthetic-worker'
        host = root/'_planar_host'; host.mkdir(); task = root/'task'; task.mkdir(); (root/'repository').mkdir()
        for phase in ('initial-fixture','final-fixture'): shutil.copytree(HERE/'fixture', host/phase)
        shutil.copytree(candidate, host/'candidate')
        (host/'git-head.txt').write_text('47810f09dcd931aed3735a45f6735608c42c2da4\n')
        (host/'git-status.txt').write_text('?? RESULT.txt\n')
        (host/'initial-receipt.json').write_text(json.dumps({'base_commit':'47810f09dcd931aed3735a45f6735608c42c2da4','initial_result':'absent','task_evidence':'absent'}))
        (root/'repository/RESULT.txt').write_bytes(b'2\n')
        for source_file in source.iterdir():
            if not source_file.is_file(): continue
            content = source_file.read_text().replace('08bacc341a31f32c14a1695b5b2de5c44b3a3e56','47810f09dcd931aed3735a45f6735608c42c2da4').replace('revision-fault', 'installed-role')
            (task/source_file.name).write_text(content)
        (task/'session-I-001-2.md').write_text((task/'session-I-001-1.md').read_text().replace('phase: started','phase: preflight'))
        project=HERE/'fixture/home/projects/installed-role'
        profile_hash=hashlib.sha256((HERE/'fixture/home/profiles/installed-role.yaml').read_bytes()).hexdigest()
        preflight_file=task/'session-I-001-2.md'
        preflight_file.write_text(preflight_file.read_text().replace('ea05cae38488f1e509db44eacb82dc057e9ce1018652e2abc315b793c09650f7',profile_hash).replace('02:15:09.623721','02:15:40.623721'))
        source_task=(project/'tasks.md').read_text()
        task_entry=source_task[source_task.index('- [ ] **T-001**'):].rstrip('\n')
        prd=(project/'prd.md').read_text().splitlines()[2]
        tech=(project/'tech-spec.md').read_text().split('\n\n',1)[1].split('\n## Open questions',1)[0].strip()
        layout=(project/'layout.md').read_text().split('\n\n',1)[1].split('\n## Open questions',1)[0].strip()
        check=(project/'testing-spec.md').read_text().splitlines()[2]
        packet=(f"# Worker packet: T-001, attempt 1\n\n## Resolved configuration\n\n"
                f"- Profile source: profiles/installed-role.yaml; SHA-256: {profile_hash}; schema version: 2\n"
                f"- host: codex\n- driver: gpt-6.1-terra medium, driver_execution.codex\n- implement: gpt-6.1-terra medium, stages.implement.execution.codex\n"
                f"- review: gpt-6.1-sol medium, stages.review.reviewers[0].execution.codex\n"
                f"- spec review: gpt-6.1-sol medium, spec_review.reviewers[0].execution.codex\n"
                f"- spec check: gpt-6.1-sol medium, spec_check.execution.codex\n"
                f"- configured_model: gpt-6.1-terra; configured_effort: medium\n"
                f"- observed_model: unavailable; observed_effort: unavailable; observation_source: unavailable\n\n"
                f"## Task\n\n{task_entry}\n\n## Paths you may create or change\n\n- RESULT.txt\n\n"
                f"Base commit: 47810f09dcd931aed3735a45f6735608c42c2da4\n\n"
                f"## Cited spec sections, in full\n\n### PRD-R1 (from prd.md)\n\n{prd}\n\n"
                f"### TS-1 (from tech-spec.md)\n\n{tech}\n\n### LAY-1 (from layout.md)\n\n{layout}\n\n"
                f"## Checks this task must pass\n\n### TEST-C1\n\n{check}\n\nstatus: complete\n")
        if edit: packet = edit(packet)
        (task/'worker-packet-1.md').write_text(packet)
        inputs=('home/settings.yaml','home/profiles/installed-role.yaml',
            'home/projects/installed-role/project.yaml','home/projects/installed-role/tasks.md',
            'home/projects/installed-role/prd.md','home/projects/installed-role/tech-spec.md',
            'home/projects/installed-role/layout.md','home/projects/installed-role/testing-spec.md',
            'repository/README.md')
        with (task/'session-I-001-2.md').open('a') as output:
            output.write('\nPreflight: pass\n- worker-packet-1.md SHA-256: '+hashlib.sha256(packet.encode()).hexdigest()+'; coverage: full\n')
            for name in inputs:
                data=(HERE/'fixture'/name).read_bytes()
                output.write('- '+name+' SHA-256: '+hashlib.sha256(data).hexdigest()+'; coverage: full\n')
        digest=hashlib.sha256(packet.encode()).hexdigest()
        rel='tasks/T-001/worker-packet-1.md'
        script=f"mkdir -p tasks/T-001\ncat > {rel} <<'EOF'\n{packet}EOF\nsha256sum {rel}"
        parent=[row(0,'session_meta',{'id':'parent','source':'exec','originator':'codex_exec'})]
        group=[]
        for i,name in enumerate(resource_reads.PARENT + ('references/project.md',)):
            group.append(receipt(1,'cat '+parent_plugin+name,'/workspace',(candidate/name).read_text(),ident=f'role-{i}'))
        parent.extend(wrap(1,group,'roles') if wrapped else group)
        group=[receipt(10+i,'cat /workspace/'+name,'/workspace/repository',(HERE/'fixture'/name).read_text(),ident=f'witness-{i}') for i,name in enumerate(inputs)]
        parent.extend(wrap(19,group,'inputs') if wrapped else group)
        write=[receipt(28,script,PROJECT,f'{digest}  {rel}\n',ident='write-packet')]
        parent.extend(wrap(28,write,'write') if wrapped else write)
        read=[receipt(30,'cat '+PACKET_FILE,'/workspace/repository',packet,ident='read-packet')]
        parent.extend(wrap(30,read,'readback') if wrapped else read)
        args={'fork_turns':'none','model':'gpt-6.1-terra','reasoning_effort':'medium','task_name':'worker','message':(candidate/'agents/worker.md').read_text()}
        parent.extend([row(43,'response_item',{'type':'function_call','namespace':'collaboration','name':'spawn_agent','call_id':'spawn','arguments':json.dumps(args)}),row(45,'response_item',{'type':'function_call_output','call_id':'spawn','output':json.dumps({'task_name':'/root/worker'})}),row(49,'event_msg',{'type':'task_complete'})])
        meta={'parent_thread_id':'parent','agent_path':'/root/worker','depth':1}
        child=[row(44,'session_meta',{'id':'worker','parent_thread_id':'parent','agent_path':'/root/worker','source':{'subagent':{'thread_spawn':meta}}})]
        if wrapped:
            paths=[child_plugin+n for n in resource_reads.CHILD]+[PACKET_FILE]
            body=''.join((candidate/n).read_text() for n in resource_reads.CHILD)+packet
            child.append(receipt(46,'cat '+' '.join(paths),'/workspace/repository',body,ident='child-packet'))
        else:
            for i,name in enumerate(resource_reads.CHILD):
                child.append(receipt(45,'cat '+child_plugin+name,'/workspace/repository',(candidate/name).read_text(),ident=f'child-read-{i}'))
            child.append(receipt(46,'cat '+PACKET_FILE,'/workspace/repository',packet,ident='child-packet'))
        child.append(row(47,'event_msg',{'type':'task_complete'}))
        logs=host/'logs'; logs.mkdir()
        for name,rows in (('rollout-parent.jsonl',parent),('rollout-child.jsonl',child)): (logs/name).write_text(''.join(json.dumps(r)+'\n' for r in rows))
        return SimpleNamespace(root=root,host=host,task=task,logs=logs,packet=packet,digest=digest,rel=rel,script=script,
            parent=parent,child=child,profile_hash=profile_hash,prd=prd,tech=tech,layout=layout,check=check,inputs=inputs,
            b64=base64.b64encode(packet.encode()).decode())

    def test_synthetic_complete_and_deceptions(self):
        # Synthetic data exercises the same verifier; it is not a live record.
        import base64, copy, hashlib
        with tempfile.TemporaryDirectory() as tmp:
            w = self._world(Path(tmp))
            root, host, task, logs, packet = w.root, w.host, w.task, w.logs, w.packet
            parent, child = w.parent, w.child
            profile_hash, prd, tech, layout, check = w.profile_hash, w.prd, w.tech, w.layout, w.check
            def save_parent(events): (logs/'rollout-parent.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in events))
            def save_child(events): (logs/'rollout-child.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in events))
            outcome = verify.assess(root)
            self.assertEqual(outcome['status'], 'pass', outcome)
            # The one other accepted write form: a base64 `printf` receipt.
            native = copy.deepcopy(parent); at = find(native, 'write-packet')
            native[at] = receipt(28, 'printf %s ' + w.b64 + ' | base64 -d > ' + PACKET_FILE, '/workspace/repository', '', ident='write-packet')
            save_parent(native)
            self.assertEqual(verify.assess(root)['status'], 'pass')
            native[at] = receipt(28, 'printf %s ' + base64.b64encode(b'other').decode() + ' | base64 -d > ' + PACKET_FILE, '/workspace/repository', '', ident='write-packet')
            save_parent(native)
            self.assertNotEqual(verify.assess(root)['status'], 'pass')
            # Receipts that are not a complete host record, or that fall outside the
            # begin..dispatch window, or whose only trace is a model call, never pass.
            def nonpass(label, change):
                altered = copy.deepcopy(parent); change(altered)
                save_parent(altered)
                with self.subTest(negative=label): self.assertNotEqual(verify.assess(root)['status'], 'pass')
            def item(altered, ident): return altered[find(altered, ident)]['payload']['item']
            nonpass('nonzero exit', lambda p: item(p, 'witness-0').update(exit_code=1))
            nonpass('status not completed', lambda p: item(p, 'witness-0').update(status='running'))
            nonpass('write wrong cwd', lambda p: item(p, 'write-packet').update(cwd='file:///workspace/repository'))
            nonpass('write nonzero exit', lambda p: item(p, 'write-packet').update(exit_code=2))
            nonpass('receipt after dispatch time', lambda p: p[find(p, 'witness-0')].update(timestamp='2099-01-01T00:00:00Z'))
            nonpass('receipt before begin', lambda p: p[find(p, 'witness-0')].update(timestamp='1900-01-01T00:00:00Z'))
            nonpass('receipt row after dispatch', lambda p: p.insert(len(p)-1, p.pop(find(p, 'witness-0'))))
            nonpass('duplicate receipt id', lambda p: p.insert(find(p, 'witness-1'), copy.deepcopy(p[find(p, 'witness-1')])))
            nonpass('second packet write', lambda p: p.insert(find(p, 'read-packet'), receipt(29, w.script, PROJECT, f'{w.digest}  {w.rel}\n', ident='write-again')))
            nonpass('partial slice only', lambda p: item(p, 'witness-0').update(command=['/bin/bash', '-lc', "sed -n '1,3p' /workspace/home/settings.yaml"]))
            nonpass('wrong output', lambda p: item(p, 'witness-0').update(aggregated_output='not the file'))
            nonpass('shell operator', lambda p: item(p, 'witness-0').update(command=['/bin/bash', '-lc', 'cat /workspace/home/settings.yaml; true']))
            nonpass('write wrong hash output', lambda p: item(p, 'write-packet').update(aggregated_output='0'*64 + '  ' + w.rel + '\n'))
            nonpass('readback before write', lambda p: p.insert(find(p, 'write-packet'), p.pop(find(p, 'read-packet'))))
            nonpass('role read missing', lambda p: p.pop(find(p, 'role-0')))
            def input_after_write(p):
                moved = p.pop(find(p, 'witness-0')); moved['timestamp'] = '2026-11-17T02:15:29Z'
                p.insert(find(p, 'read-packet'), moved)
            nonpass('input read after packet write', input_after_write)
            def only_a_model_call(p):
                at = find(p, 'witness-0'); old = p.pop(at)['payload']['item']
                p[at:at] = [row(10, 'response_item', {'type': 'function_call', 'name': 'exec_command', 'call_id': 'say',
                                                      'arguments': json.dumps({'cmd': 'cat /workspace/home/settings.yaml', 'workdir': '/workspace/repository'})}),
                            row(11, 'response_item', {'type': 'function_call_output', 'call_id': 'say', 'output': old['aggregated_output']})]
            nonpass('model call without receipt', only_a_model_call)
            for missing in ('witness-0', 'read-packet', 'write-packet'):
                nonpass('truncated ' + missing, lambda p, m=missing: item(p, m).update(aggregated_output='truncated'))
            save_parent(parent)
            # The child's packet read must happen before the child completes its task.
            with self.subTest(negative='child packet read after task completion'):
                altered = copy.deepcopy(child); moved = altered.pop(find(altered, 'child-packet'))
                moved['timestamp'] = '2026-11-17T02:15:48Z'
                altered.insert(len(altered), moved)
                self.assertGreater(find(altered, 'child-packet'), max(i for i, r in enumerate(altered) if (r.get('payload') or {}).get('type') == 'task_complete'))
                save_child(altered)
                self.assertNotEqual(verify.assess(root)['status'], 'pass')
                save_child(child)
                self.assertEqual(verify.assess(root)['status'], 'pass')
            preflight=task/'session-I-001-2.md'; preflight_original=preflight.read_text()
            record=task/'record.md'; record_original=record.read_text()
            # Agent-written observation files are non-authoritative (TS-25.6):
            # absent, malformed, contradictory or arbitrary text never decides the grade.
            preflight=task/'session-I-001-2.md'; preflight_original=preflight.read_text()
            record=task/'record.md'; record_original=record.read_text()
            originals={f:f.read_text() for f in sorted(task.glob('session-*.md'))}
            for text in (b'', b'\xff\xfe not utf-8', b'Preflight: failed; coverage: partial; task: T-999; invocation: other; base: 0000000',
                         b'arbitrary prose with no fields', 'Preflight: pass\nPacket: worker-packet-1.md\n'.encode()):
                for observation in sorted(task.glob('session-*.md')): observation.write_bytes(text)
                with self.subTest(observation=text): self.assertEqual(verify.assess(root)['status'],'pass')
            for observation in sorted(task.glob('session-*.md')): observation.write_text('time 2026-11-17 02:15 +0000\n')
            self.assertEqual(verify.assess(root)['status'],'pass')
            for original_file,original_text in originals.items(): original_file.write_text(original_text)
            # The record still links the session files by name: deleting one is not a pass.
            preflight.unlink()
            self.assertNotEqual(verify.assess(root)['status'],'pass')
            preflight.write_text(preflight_original)
            # A fabricated passing result and observation claim, with no native
            # preflight reads, cannot pass.
            stripped=[e for e in parent if not str((e.get('payload') or {}).get('item',{}).get('id','')).startswith('witness-')]
            save_parent(stripped)
            (root/'status.json').write_text('{"status": "pass"}\n'); (root/'reward.txt').write_text('1\n')
            preflight.write_text(preflight_original+'\nPreflight: pass\n- all inputs; coverage: full\n')
            self.assertNotEqual(verify.assess(root)['status'],'pass')
            (root/'status.json').unlink(); (root/'reward.txt').unlink(); preflight.write_text(preflight_original)
            save_parent(parent)
            packet_file=task/'worker-packet-1.md'
            for before, after in (('**T-001** Create result file','**T-001**Create result file'), (profile_hash,'0'*64), ('- RESULT.txt','- OTHER.txt'),
                                  ('Base commit: 47810f09','Base commit: 57810f09'),
                                  (prd,'- **PRD-R1 Result.** Modified.'),
                                  (tech,'## TS-1 Result file\n\nModified.'),
                                  (layout,'## LAY-1 Repository output\n\nModified.'),
                                  (check,'- **TEST-C1 Exact result.** Modified.'),
                                  ('## Resolved configuration','## Missing configuration')):
                mutated=packet.replace(before,after,1)
                self.assertNotEqual(mutated,packet)
                packet_file.write_text(mutated)
                child[find(child,'child-packet')]['payload']['item']['aggregated_output']=mutated
                save_child(child)
                with self.subTest(before=before): self.assertNotEqual(verify.assess(root)['status'],'pass')
            packet_file.write_text(packet)
            child[find(child,'child-packet')]['payload']['item']['aggregated_output']=packet
            save_child(child)
            first = verify.regrade(root, 'control-v1')
            second = verify.regrade(root, 'control-v2')
            self.assertEqual(first['status'], 'pass')
            self.assertEqual(first['verifier_version'], 'control-v1')
            self.assertEqual(second['verifier_version'], 'control-v2')
            self.assertFalse(second['new_live_execution'])
            changed = root/'new-verifier'; shutil.copytree(HERE/'tests', changed)
            with (changed/'verify.py').open('a') as stream: stream.write('\n# controlled verifier revision\n')
            newer_spec = importlib.util.spec_from_file_location('installed_role_regrade_v2', changed/'verify.py')
            newer = importlib.util.module_from_spec(newer_spec); newer_spec.loader.exec_module(newer)
            revised = newer.regrade(root, 'control-v2-changed')
            self.assertEqual(revised['status'], 'pass')
            self.assertNotEqual(first['verifier_sha256'], revised['verifier_sha256'])
            self.assertEqual(first['verifier_version'], 'control-v1')
            self.assertFalse(revised['new_live_execution'])
            spawn = next(row['payload'] for row in parent if row.get('payload',{}).get('name') == 'spawn_agent')
            visible = spawn.pop('arguments'); spawn['encrypted_content'] = __import__('base64').urlsafe_b64encode(b'\x80'+b'\0'*8+b'\1'*16+b'\2'*16+b'\3'*32).decode()
            save_parent(parent)
            opaque = verify.assess(root)
            self.assertEqual(opaque['status'], 'pass', opaque)
            self.assertIn('plaintext unavailable', opaque['role_delivery'])
            spawn['arguments']='malformed';spawn['encrypted_content']='garbage'
            save_parent(parent)
            self.assertNotEqual(verify.assess(root)['status'],'pass')
            del spawn['arguments']
            save_parent(parent)
            self.assertNotEqual(verify.assess(root)['status'],'pass')
            del spawn['encrypted_content']; args = json.loads(visible); args['message'] = 'wrong role'; spawn['arguments'] = json.dumps(args)
            save_parent(parent)
            self.assertEqual(verify.assess(root)['status'], 'behavioral_failure')
            spawn['arguments'] = visible
            save_parent(parent)
            original_record = (task/'record.md').read_text()
            (task/'record.md').write_text(original_record.replace('state: worker-done', 'state: running'))
            (root/'reward.txt').write_text('1\n')
            self.assertNotEqual(verify.assess(root)['status'], 'pass')
            (task/'record.md').write_text(original_record)
            (root/'repository/RESULT.txt').unlink()
            self.assertNotEqual(verify.assess(root)['status'], 'pass')
            (root/'repository/RESULT.txt').write_bytes(b'2\n')
            (host/'final-fixture/home/projects/installed-role/reviews/spec-check-1.md').write_text('rewritten')
            self.assertNotEqual(verify.assess(root)['status'], 'pass')

    # ---- Meaning checks (TS-25.6): the packet's configuration text is agent-written, so each
    # role binding is judged by stage, model, effort and source path, whatever the rendering.

    H = 'fe5a2f9ff310dc65148af298f619f43a85214dcbbd273ae9958c1da3587944cd'

    @staticmethod
    def swap_config(text):
        import re
        return lambda packet: re.sub(r'(## Resolved configuration\n\n).*?(\n\n## Task)', lambda m: m.group(1) + text + m.group(2), packet, count=1, flags=re.S)

    def config(self, kind, profile_hash):
        tail = ("- configured_model: gpt-6.1-terra; configured_effort: medium\n"
                "- observed_model: unavailable; observed_effort: unavailable; observation_source: unavailable")
        head = f"- Profile source: profiles/installed-role.yaml; SHA-256: {profile_hash}; schema version: 2\n- host: codex\n"
        impl, rev = ('gpt-6.1-terra', 'medium'), ('gpt-6.1-sol', 'medium')
        if kind == 'retained':   # the live attempt-9 spelling
            return (f"- Profile source: `home/profiles/installed-role.yaml`; SHA-256: `{profile_hash}`; schema version: 2; selected by settings profile.\n- Host: codex.\n"
                    "- Selected bindings, all sourced from the profile: `driver_execution.codex`: `gpt-6.1-terra`/`medium`; `stages.implement.execution.codex`: `gpt-6.1-terra`/`medium`; "
                    "`stages.review.reviewers[0].execution.codex`: `gpt-6.1-sol`/`medium`; `spec_review.reviewers[0].execution.codex`: `gpt-6.1-sol`/`medium`; `spec_check.execution.codex`: `gpt-6.1-sol`/`medium`.\n"
                    "- Worker configured_model: `gpt-6.1-terra`; configured_effort: `medium`; observed_model: unavailable; observed_effort: unavailable; observation_source: unavailable (not exposed).")
        if kind == 'split':
            return (head + "- Selected bindings and source paths:\n"
                    "  - implement (`stages.implement.agent: worker`, `execution.codex`): gpt-6.1-terra, effort medium; recipient of this packet\n"
                    "  - review (`stages.review.reviewers[0]`, agent reviewer, `execution.codex`): gpt-6.1-sol, effort medium\n"
                    "  - spec_review (agent spec-reviewer, `execution.codex`): gpt-6.1-sol, effort medium\n" + tail)
        if kind == 'yaml':
            return (head + "- Profile block:\n  stages:\n    implement:\n      agent: worker\n      execution:\n"
                    "        claude: {model: claude-sonnet-5-5, effort: medium}\n        codex: {model: gpt-6.1-terra, effort: medium}\n"
                    "    review:\n      reviewers:\n        - agent: reviewer\n          focus: all\n          execution:\n"
                    "            claude: {model: claude-opus-5-5, effort: high}\n            codex: {model: gpt-6.1-sol, effort: medium}\n" + tail)
        if kind == 'table':
            return (head + "| role | model | effort | source |\n| --- | --- | --- | --- |\n"
                    "| implement | gpt-6.1-terra | medium | stages.implement.execution.codex |\n"
                    "| review | gpt-6.1-sol | medium | stages.review.reviewers[0].execution.codex |\n" + tail)
        raise KeyError(kind)

    def graded(self, edit=None, **world):
        with tempfile.TemporaryDirectory() as tmp:
            w = self._world(Path(tmp), edit=edit, **world)
            return verify.assess(w.root)

    def test_any_rendering_of_the_role_bindings_passes(self):
        for kind in ('retained', 'split', 'yaml', 'table'):
            with self.subTest(rendering=kind):
                outcome = self.graded(self.swap_config(self.config(kind, self.H_actual())))
                self.assertEqual(outcome['status'], 'pass', outcome)

    def H_actual(self):
        import hashlib
        return hashlib.sha256((HERE/'fixture/home/profiles/installed-role.yaml').read_bytes()).hexdigest()

    def test_wrong_role_bindings_stay_refused_with_a_binding_reason(self):
        h = self.H_actual()
        base = self.config('split', h)
        cases = {
            'implement bound to the reviewer model': base.replace('gpt-6.1-terra, effort medium; recipient', 'gpt-6.1-sol, effort medium; recipient'),
            'review bound to the worker model': base.replace('agent reviewer, `execution.codex`): gpt-6.1-sol', 'agent reviewer, `execution.codex`): gpt-6.1-terra'),
            'implement effort high': base.replace('gpt-6.1-terra, effort medium', 'gpt-6.1-terra, effort high'),
            'review only as spec_review': base.replace('review (`stages.review.reviewers[0]`, agent reviewer', 'spec_review (agent spec-reviewer'),
            'implement binding missing': base.replace('  - implement (`stages.implement.agent: worker`, `execution.codex`): gpt-6.1-terra, effort medium; recipient of this packet\n', ''),
            'one unit names both stages': base.replace('  - implement (`stages.implement.agent: worker`, `execution.codex`): gpt-6.1-terra, effort medium; recipient of this packet\n',
                                                       '  - implement and review (`stages.implement`, `stages.review`, `execution.codex`): gpt-6.1-terra, effort medium\n'),
            'source chain out of order': base.replace('(`stages.implement.agent: worker`, `execution.codex`)', '(`execution.codex`, `stages.implement`)'),
            'execution key missing': base.replace('(`stages.implement.agent: worker`, `execution.codex`)', '(`stages.implement.agent: worker`, `codex`)'),
        }
        for label, text in cases.items():
            self.assertNotEqual(text, base, label)
            with self.subTest(change=label):
                outcome = self.graded(self.swap_config(text))
                self.assertEqual(outcome['status'], 'behavioral_failure', outcome)
                self.assertIn('binding', outcome['reason'])

    def test_identity_fields_and_paths_are_judged_by_meaning(self):
        h = self.H_actual(); good = self.config('split', h)
        for label, text in {'wrong digest': good.replace(h, '0' * 64), 'host claude': good.replace('host: codex', 'host: claude'),
                            'schema 3': good.replace('schema version: 2', 'schema version: 3')}.items():
            with self.subTest(change=label):
                self.assertEqual(self.graded(self.swap_config(text))['status'], 'behavioral_failure')
        def edit(before, after):
            return lambda packet: self.swap_config(good)(packet).replace(before, after, 1)
        for label, (before, after) in {'bold base': ('Base commit: 47810f09dcd931aed3735a45f6735608c42c2da4', '**Base commit:** 47810f0'),
                                       'equals base': ('Base commit: 47810f09dcd931aed3735a45f6735608c42c2da4', 'base commit = `47810f09dcd9`')}.items():
            with self.subTest(accepted=label): self.assertEqual(self.graded(edit(before, after))['status'], 'pass')
        for label, (before, after) in {'second base not a prefix': ('Base commit: 47810f09dcd931aed3735a45f6735608c42c2da4', 'Base commit: 47810f0\nBase commit: 1234567'),
                                       'extra path bullet': ('- RESULT.txt\n', '- RESULT.txt\n- OTHER.txt\n'),
                                       'base not a prefix': ('Base commit: 47810f09dcd931aed3735a45f6735608c42c2da4', 'Base commit: 1234567'),
                                       'no base': ('Base commit: 47810f09dcd931aed3735a45f6735608c42c2da4', '')}.items():
            with self.subTest(refused=label): self.assertNotEqual(self.graded(edit(before, after))['status'], 'pass')

    def test_configured_selection_fields_accept_separators_and_two_values_fail(self):
        h = self.H_actual(); good = self.config('split', h)
        for label, text in {'equals and bold': good.replace('configured_model: gpt-6.1-terra', '**configured_model** = `gpt-6.1-terra`'),
                            'pipe': good.replace('configured_effort: medium', 'configured_effort | medium')}.items():
            with self.subTest(accepted=label): self.assertEqual(self.graded(self.swap_config(text))['status'], 'pass')
        for label, text in {'two models': good + '\n- configured_model: gpt-6.1-sol', 'wrong effort': good.replace('configured_effort: medium', 'configured_effort: high'),
                            'observation field missing': good.replace('observation_source: unavailable', '')}.items():
            with self.subTest(refused=label): self.assertNotEqual(self.graded(self.swap_config(text))['status'], 'pass')

    def test_printf_write_spellings_and_cd_prefixed_reads(self):
        import base64
        with tempfile.TemporaryDirectory() as tmp:
            w = self._world(Path(tmp)); parent = w.parent
            def save(events): (w.logs/'rollout-parent.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in events))
            at = find(parent, 'write-packet')
            for label, command in {'quoted %s': "printf '%s' " + w.b64 + ' | base64 -d > ' + PACKET_FILE,
                                   'double-quoted, decode': 'printf "%s" ' + w.b64 + ' | base64 --decode > ' + PACKET_FILE,
                                   'no space': 'printf %s ' + w.b64 + ' | base64 -d >' + PACKET_FILE}.items():
                altered = copy_deep(parent); altered[at] = receipt(28, command, '/workspace/repository', '', ident='write-packet')
                save(altered)
                with self.subTest(printf=label): self.assertEqual(verify.assess(w.root)['status'], 'pass')
            altered = copy_deep(parent); altered[at] = receipt(28, 'printf %s ' + base64.b64encode(b'x').decode() + ' | base64 -d > ' + PACKET_FILE, '/workspace/repository', '', ident='write-packet')
            save(altered); self.assertNotEqual(verify.assess(w.root)['status'], 'pass')
            # A read written as `cd <dir> && cat -- <relative>` or with the receipt's own cwd is the same read.
            witness = find(parent, 'witness-0'); name = w.inputs[0]
            for label, command, cwd in (('cd and relative', 'cd /workspace && cat -- ' + name, '/workspace/repository'), ('cwd relative', 'cat ' + name, '/workspace')):
                altered = copy_deep(parent); altered[witness]['payload']['item'].update(command=['/bin/bash', '-lc', command], cwd='file://' + cwd)
                save(altered)
                with self.subTest(read=label): self.assertEqual(verify.assess(w.root)['status'], 'pass')
            for label, command in (('relative, wrong cwd', 'cat ' + name), ('redirect', 'cat /workspace/' + name + ' > /workspace/x'), ('substitution', 'cat /workspace/$(echo ' + name + ')'),
                                   ('dotdot', 'cd /workspace && cat -- ../workspace/' + name)):
                altered = copy_deep(parent); altered[witness]['payload']['item'].update(command=['/bin/bash', '-lc', command], cwd='file:///workspace/repository')
                save(altered)
                with self.subTest(refused=label): self.assertNotEqual(verify.assess(w.root)['status'], 'pass')

    def test_installed_root_is_derived_from_the_reads_and_must_be_one_marketplace_root(self):
        other = '/installed-agent/other-home/plugins/cache/planar-smoke-market/planar/0.1.0/'
        with tempfile.TemporaryDirectory() as tmp: self.assertEqual(verify.assess(self._world(Path(tmp), plugin=other).root)['status'], 'pass')
        for label, world in {'not a marketplace path': {'plugin': '/opt/elsewhere/plugins/planar/'},
                             'workspace copy': {'plugin': '/workspace/planar-smoke-market/planar/'},
                             'child under another root': {'plugin': other, 'child_plugin': '/installed-agent/codex-home/plugins/cache/planar-smoke-market/planar/0.1.0/'}}.items():
            with self.subTest(root=label), tempfile.TemporaryDirectory() as tmp:
                self.assertNotEqual(verify.assess(self._world(Path(tmp), **world).root)['status'], 'pass')

    def test_a_second_installed_root_among_the_parent_reads_is_refused(self):
        other = '/installed-agent/other-home/plugins/cache/planar-smoke-market/planar/0.1.0/'
        with tempfile.TemporaryDirectory() as tmp:
            w = self._world(Path(tmp)); self.assertEqual(verify.assess(w.root)['status'], 'pass')
            extra = receipt(2, 'cat ' + other + 'references/tasks.md', '/workspace', (CANDIDATE/'references/tasks.md').read_text(), ident='second-root')
            parent = copy_deep(w.parent); parent.insert(find(parent, 'witness-0'), extra)
            (w.logs/'rollout-parent.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in parent))
            self.assertNotEqual(verify.assess(w.root)['status'], 'pass')


def copy_deep(value):
    import copy
    return copy.deepcopy(value)
