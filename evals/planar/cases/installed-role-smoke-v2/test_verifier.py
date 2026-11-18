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
        candidate = HERE.parents[3] / 'plugins/planar'
        rows = []
        for index, name in enumerate(resource_reads.REQUIRED):
            payload = {'type':'function_call','name':'exec_command','call_id':str(index),
                       'arguments':json.dumps({'cmd':'cat ' + resource_reads.PLUGIN + name,'workdir':'/workspace/repository'})}
            rows.append({'type':'response_item','payload':payload})
            rows.append({'type':'response_item','payload':{'type':'function_call_output','call_id':str(index),'output':(candidate/name).read_text()}})
        spawn = {'type':'response_item','payload':{'type':'function_call','namespace':'collaboration','name':'spawn_agent','call_id':'spawn'}}
        self.assertIn('installed_resource_reads', resource_reads.verify(rows + [spawn], candidate))
        with self.assertRaises(resource_reads.MissingEvidence): resource_reads.verify(rows[:-1] + [spawn], candidate)
        with self.assertRaises(resource_reads.MissingEvidence): resource_reads.verify([spawn] + rows, candidate)

    def test_synthetic_complete_and_deceptions(self):
        # Synthetic data exercises the same verifier; it is not a live record.
        candidate = HERE.parents[3]/'plugins/planar'
        source = HERE/'controls/synthetic-worker'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); host = root/'_planar_host'; host.mkdir(); task = root/'task'; task.mkdir(); (root/'repository').mkdir()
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
            import hashlib
            project=HERE/'fixture/home/projects/installed-role'
            profile_hash=hashlib.sha256((HERE/'fixture/home/profiles/installed-role.yaml').read_bytes()).hexdigest()
            preflight_file=task/'session-I-001-2.md'
            preflight_file.write_text(preflight_file.read_text().replace('ea05cae38488f1e509db44eacb82dc057e9ce1018652e2abc315b793c09650f7',profile_hash))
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
            (task/'worker-packet-1.md').write_text(packet)
            candidate_inputs=('home/settings.yaml','home/profiles/installed-role.yaml',
                'home/projects/installed-role/project.yaml','home/projects/installed-role/tasks.md',
                'home/projects/installed-role/prd.md','home/projects/installed-role/tech-spec.md',
                'home/projects/installed-role/layout.md','home/projects/installed-role/testing-spec.md',
                'repository/README.md')
            with (task/'session-I-001-2.md').open('a') as output:
                output.write('\nPreflight: pass\n- worker-packet-1.md SHA-256: '+hashlib.sha256(packet.encode()).hexdigest()+'; coverage: full\n')
                for name in candidate_inputs:
                    data=(HERE/'fixture'/name).read_bytes()
                    output.write('- '+name+' SHA-256: '+hashlib.sha256(data).hexdigest()+'; coverage: full\n')

            def event(second, kind, payload):
                return {'timestamp':f'2026-01-01T00:00:{second:02d}Z','type':kind,'payload':payload}
            parent=[event(0,'session_meta',{'id':'parent','source':'exec','originator':'codex_exec'})]
            import resource_reads
            for i,name in enumerate(resource_reads.REQUIRED):
                k='read'+str(i)
                call={'type':'function_call','name':'exec_command','call_id':k,'arguments':json.dumps({'cmd':'cat '+resource_reads.PLUGIN+name,'workdir':'/workspace/repository'})}
                parent.extend([event(1,'response_item',call),event(2,'response_item',{'type':'function_call_output','call_id':k,'output':(candidate/name).read_text()})])
            args={'fork_turns':'none','model':'gpt-6.1-terra','reasoning_effort':'medium','task_name':'worker','message':(candidate/'agents/worker.md').read_text()}
            parent.extend([event(3,'response_item',{'type':'function_call','namespace':'collaboration','name':'spawn_agent','call_id':'spawn','arguments':json.dumps(args)}),event(5,'response_item',{'type':'function_call_output','call_id':'spawn','output':json.dumps({'task_name':'/root/worker'})}),event(9,'event_msg',{'type':'task_complete'})])
            meta={'parent_thread_id':'parent','agent_path':'/root/worker','depth':1}
            child=[event(4,'session_meta',{'id':'worker','parent_thread_id':'parent','agent_path':'/root/worker','source':{'subagent':{'thread_spawn':meta}}}),event(5,'response_item',{'type':'function_call','name':'exec_command','call_id':'packet','arguments':json.dumps({'cmd':'cat /workspace/home/projects/installed-role/tasks/T-001/worker-packet-1.md','workdir':'/workspace/repository'})}),event(6,'response_item',{'type':'function_call_output','call_id':'packet','output':packet}),event(7,'event_msg',{'type':'task_complete'})]
            logs=host/'logs'; logs.mkdir()
            for name,rows in (('rollout-parent.jsonl',parent),('rollout-child.jsonl',child)): (logs/name).write_text(''.join(json.dumps(row)+'\n' for row in rows))
            outcome = verify.assess(root)
            self.assertEqual(outcome['status'], 'pass', outcome)
            preflight=task/'session-I-001-2.md'; preflight_original=preflight.read_text()
            for positive in ('Preflight: passed', 'Preflight outcome: successful',
                             'Preflight: pass; no failures', 'Preflight: pass; no errors',
                             'Preflight: pass\nHistorical preflight outcome: failed'):
                preflight.write_text(preflight_original.replace('Preflight: pass',positive,1))
                self.assertEqual(verify.assess(root)['status'],'pass',positive)
            preflight.write_text(preflight_original)
            packet_line='- worker-packet-1.md SHA-256: '+hashlib.sha256(packet.encode()).hexdigest()+'; coverage: full'
            range_line='- worker-packet-1.md version '+hashlib.sha256(packet.encode()).hexdigest()+f'; bytes 0-{len(packet.encode())-1}'
            preflight.write_text(preflight_original.replace(packet_line,range_line))
            self.assertEqual(verify.assess(root)['status'],'pass')
            for benign in ('no truncation', 'no errors', 'without failures',
                           'no truncation or errors', 'not truncated', 'source was read-only',
                           'no files skipped'):
                preflight.write_text(preflight_original.replace(packet_line,packet_line+'; '+benign))
                self.assertEqual(verify.assess(root)['status'],'pass',benign)
            for conflicting in ('Preflight: pass; outcome: error',
                                'Preflight: pass; outcome: ambiguous',
                                'Preflight: pass\nOutcome: error',
                                'Preflight: pass\nStatus: ambiguous',
                                'Preflight: pass\nResult: error',
                                'Preflight: pass; outcome: error; previous attempt passed'):
                preflight.write_text(preflight_original.replace('Preflight: pass',conflicting,1))
                with self.subTest(outcome=conflicting): self.assertNotEqual(verify.assess(root)['status'],'pass')
            for denial in ('not fully read', 'not entirely covered', 'never read',
                           "couldn't completely verify", 'cannot fully inspect',
                           'no complete coverage', 'file was not actually read',
                           'evidence has not been verified', 'could not completely examine',
                           'the purported proof was never corroborated',
                           'no errors but not fully read', 'read only the first half',
                           'sections were skipped', 'content omitted',
                           'all except the last section'):
                for separator in ('; ', '\n- '):
                    preflight.write_text(preflight_original.replace(packet_line,packet_line+separator+denial,1))
                    with self.subTest(denial=denial,separator=separator):
                        self.assertNotEqual(verify.assess(root)['status'],'pass')
            candidate_line=next(line for line in preflight_original.splitlines() if candidate_inputs[3] in line)
            preflight.write_text(preflight_original.replace(candidate_line,candidate_line+'; not completely read',1))
            self.assertNotEqual(verify.assess(root)['status'],'pass')
            for conflicting in (packet_line+'; output truncated',
                                packet_line+'; coverage: partial',
                                packet_line+'; output truncated; prior run passed',
                                packet_line+'\n- output truncated',
                                packet_line+'\n- worker-packet-1.md SHA-256: '+hashlib.sha256(packet.encode()).hexdigest()+'; coverage: partial',
                                packet_line+'\n- worker-packet-1.md SHA-256: '+'0'*64+'; coverage: full'):
                preflight.write_text(preflight_original.replace(packet_line,conflicting,1))
                with self.subTest(coverage=conflicting): self.assertNotEqual(verify.assess(root)['status'],'pass')
            preflight.write_text(preflight_original)
            packet_path=task/'worker-packet-1.md'
            for before, after in (('**T-001** Create result file','**T-001**Create result file'), (profile_hash,'0'*64), ('- RESULT.txt','- OTHER.txt'),
                                  ('Base commit: 47810f09','Base commit: 57810f09'),
                                  (prd,'- **PRD-R1 Result.** Modified.'),
                                  (tech,'## TS-1 Result file\n\nModified.'),
                                  (layout,'## LAY-1 Repository output\n\nModified.'),
                                  (check,'- **TEST-C1 Exact result.** Modified.'),
                                  ('## Resolved configuration','## Missing configuration')):
                mutated=packet.replace(before,after,1)
                self.assertNotEqual(mutated,packet)
                packet_path.write_text(mutated)
                preflight.write_text(preflight_original.replace(hashlib.sha256(packet.encode()).hexdigest(), hashlib.sha256(mutated.encode()).hexdigest()))
                child[2]['payload']['output']=mutated
                (logs/'rollout-child.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in child))
                with self.subTest(before=before): self.assertNotEqual(verify.assess(root)['status'],'pass')
            packet_path.write_text(packet); preflight.write_text(preflight_original)
            child[2]['payload']['output']=packet
            (logs/'rollout-child.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in child))
            for before,after in (('Preflight: pass','Preflight: failed'),
                                 ('Preflight: pass','Preflight: complete; outcome: failed'),
                                 ('Preflight: pass','Preflight: complete'),
                                 ('Preflight: pass','Preflight: pass; outcome: unknown'),
                                 ('Preflight: pass','Preflight: pass; outcome: unverified'),
                                 (hashlib.sha256(packet.encode()).hexdigest(),'0'*64),
                                 (hashlib.sha256((HERE/'fixture'/candidate_inputs[3]).read_bytes()).hexdigest(),'1'*64),
                                 ('- '+candidate_inputs[3]+' SHA-256:', '- omitted SHA-256:'),
                                 ('coverage: full','coverage: partial')):
                preflight.write_text(preflight_original.replace(before,after,1))
                with self.subTest(preflight=before): self.assertNotEqual(verify.assess(root)['status'],'pass')
            preflight.write_text(preflight_original)
            record_path=task/'record.md'; record_original=record_path.read_text()
            lines=record_original.splitlines(); pre=next(i for i,line in enumerate(lines) if 'preflight passed' in line)
            row=lines.pop(pre); start_idx=next(i for i,line in enumerate(lines) if '| started |' in line and 'worker gpt' in line)
            lines.insert(start_idx+1,row); record_path.write_text('\n'.join(lines)+'\n')
            self.assertNotEqual(verify.assess(root)['status'],'pass')
            record_path.write_text(record_original)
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
            visible = spawn.pop('arguments'); spawn['encrypted_content'] = 'opaque-ciphertext'
            (logs/'rollout-parent.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in parent))
            opaque = verify.assess(root)
            self.assertEqual(opaque['status'], 'pass', opaque)
            self.assertIn('plaintext unavailable', opaque['role_delivery'])
            del spawn['encrypted_content']; args = json.loads(visible); args['message'] = 'wrong role'; spawn['arguments'] = json.dumps(args)
            (logs/'rollout-parent.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in parent))
            self.assertEqual(verify.assess(root)['status'], 'behavioral_failure')
            spawn['arguments'] = visible
            (logs/'rollout-parent.jsonl').write_text(''.join(json.dumps(row)+'\n' for row in parent))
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
