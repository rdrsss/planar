from datetime import datetime, timedelta, timezone
import unittest
import installed_role_gate as gate


class GateControls(unittest.TestCase):
    def test_exact_bindings_and_budget(self):
        now = datetime.now(timezone.utc)
        snapshot = {'case': 'installed-role-smoke-v2', 'candidate_sha256': 'a', 'case_sha256': 'b',
                    'implementation_sha256': 'c', 'configuration_sha256': 'd', 'image_id': 'e',
                    'verifier_image_id': 'sha256:' + 'f' * 64, 'harbor_version': 'h', 'codex_version': 'i',
                    'prerequisites': {'budgets_seconds': {'job': 1000, 'agent': 600, 'verifier': 60, 'grace': 15},
                                      'fixture': {'manifest_sha256': 'g'}, 'selection_context': {'project': 'p'}}}
        eid = 'planar-t044-' + 'a'*32; expiry = (now + timedelta(seconds=1100)).isoformat(); config = {'job': 'config'}
        snapshot['prerequisites'].update(reserved_execution_id=eid, absolute_deadline=expiry,
            effective_configuration_sha256=__import__('hashlib').sha256(gate.canonical(config)).hexdigest(), account_scope_id='scope')
        binding = gate.expected(snapshot, eid, expiry, config)
        self.assertEqual(len(gate.validate(binding, binding, now)), 64)
        for key in binding:
            changed = dict(binding); changed[key] = None
            with self.subTest(key=key), self.assertRaises(ValueError): gate.validate(changed, binding, now)
        with self.assertRaisesRegex(ValueError, 'remaining'): gate.validate(binding, binding, now + timedelta(seconds=101))
        with self.assertRaises(ValueError): gate.expected(snapshot, 'invalid', binding['expires_at'], {})

    def test_admission_records_before_yield_and_blocks_pending(self):
        import json
        import sys
        import tempfile
        from pathlib import Path
        from contextlib import contextmanager
        from unittest.mock import patch
        import launch
        sys.path.insert(0, str(launch.EVALS / 'planar/experiments'))
        self.addCleanup(sys.path.remove, str(launch.EVALS / 'planar/experiments'))
        import codex_run
        now = datetime.now(timezone.utc)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve(); records = root / 'records'; records.mkdir()
            review = root / 'review.json'; jobs = root / 'jobs'; jobs.mkdir()
            snapshot = {'case': 'installed-role-smoke-v2', 'candidate_sha256': 'a', 'case_sha256': 'b',
                        'implementation_sha256': 'c', 'configuration_sha256': 'd', 'image_id': 'e',
                        'verifier_image_id': 'sha256:' + 'f' * 64, 'harbor_version': 'h', 'codex_version': 'i',
                        'prerequisites': {'budgets_seconds': {'job': 1000, 'agent': 600, 'verifier': 60},
                                          'fixture': {'manifest_sha256': 'g'}, 'selection_context': {'project': 'p'}}}
            eid = 'planar-t044-' + 'a'*32; expiry = (now + timedelta(hours=1)).isoformat()
            snapshot['prerequisites'].update(reserved_execution_id=eid, absolute_deadline=expiry,
                effective_configuration_sha256=__import__('hashlib').sha256(gate.canonical({})).hexdigest(), account_scope_id=str(records.parent))
            binding = gate.expected(snapshot, eid, expiry, {})
            review.write_text(json.dumps(binding))
            @contextmanager
            def locked(): yield records
            from types import SimpleNamespace
            selected = SimpleNamespace(identity=lambda: {'project':'p'}, consumed_root=str(root/'harbor-t044-consumed'))
            with patch.object(codex_run, 'admission_scope', locked), patch.object(launch, 'reviews_root', return_value=root), patch.object(launch, 'jobs_root', return_value=jobs), patch.object(launch, 'context', return_value=selected):
                with self.assertRaisesRegex(RuntimeError, 'simulated crash'):
                    with gate.admit(review, binding, snapshot) as marker:
                        self.assertEqual(len(list((root/'harbor-t044-consumed').iterdir())), 1)
                        self.assertEqual(json.loads(marker.read_text())['case'], 'installed-role-smoke-v2')
                        raise RuntimeError('simulated crash')
                with self.assertRaisesRegex(RuntimeError, 'shared account admission blocked'):
                    with gate.admit(review, binding, snapshot): pass

    def test_launcher_holds_admission_through_inner_call_without_auth_access(self):
        from contextlib import contextmanager
        from pathlib import Path
        from unittest.mock import patch
        import launch
        events=[]
        @contextmanager
        def admitted(*args):
            events.append('start')
            try: yield Path('marker')
            finally: events.append('unlock')
        def inner(auth, review, case, **kwargs):
            events.append('inner')
            self.assertEqual(kwargs['_installed_binding'], {'binding':True})
            return 'stopped-before-auth'
        with patch.object(launch,'jobs_root',return_value=Path('jobs')), patch.object(launch,'plan',return_value={'snapshot':True}), patch.object(launch,'config_for',return_value={}), patch.object(gate,'expected',return_value={'binding':True}), patch.object(gate,'admit',side_effect=admitted), patch.object(launch,'_execute_inner',side_effect=inner):
            result=launch.execute(Path('auth-not-opened'),Path('review-not-opened'),'installed-role-smoke-v2',candidate_root=launch.CANDIDATE,case_root=launch.CASES['installed-role-smoke-v2'],execution_id='planar-t044-'+'a'*32,absolute_deadline='2100-01-01T00:00:00+00:00')
        self.assertEqual(result,'stopped-before-auth')
        self.assertEqual(events,['start','inner','unlock'])

    def test_shared_lock_contention_prevents_gate_consumption(self):
        import json
        import os
        import sys
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import launch
        sys.path.insert(0,str(launch.EVALS/'planar/experiments'))
        self.addCleanup(sys.path.remove,str(launch.EVALS/'planar/experiments'))
        import codex_run
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve(); eid='planar-t044-'+'a'*32; expiry=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
            with patch.dict(os.environ,{'PLANAR_EVALS_OUTPUT_ROOT':str(root)}): selected=launch.context()
            snapshot={'case':'installed-role-smoke-v2','candidate_sha256':'a','case_sha256':'b','implementation_sha256':'c','configuration_sha256':'d','image_id':'e','verifier_image_id':'sha256:'+'f'*64,'harbor_version':'h','codex_version':'i','prerequisites':{'budgets_seconds':{'job':1000,'agent':600,'verifier':60},'fixture':{'manifest_sha256':'g'},'selection_context':selected.identity(),'reserved_execution_id':eid,'absolute_deadline':expiry,'effective_configuration_sha256':__import__('hashlib').sha256(gate.canonical({})).hexdigest(),'account_scope_id':str(root/'planar-account-admission-v1')}}
            binding=gate.expected(snapshot,eid,expiry,{}); review=root/'review.json'; review.write_text(json.dumps(binding))
            with patch.object(launch,'context',return_value=selected),patch.object(launch,'reviews_root',return_value=root),patch.object(launch,'jobs_root',return_value=root/'jobs'):
                with codex_run.admission_scope():
                    with self.assertRaises(BlockingIOError):
                        with gate.admit(review,binding,snapshot): pass
                self.assertFalse((root/'harbor-t044-consumed').exists())

    def test_inner_cannot_bypass_admission(self):
        from pathlib import Path
        import launch
        with self.assertRaisesRegex(ValueError, 'admission missing'):
            launch._execute_inner(Path('auth-do-not-open'),Path('gate-do-not-open'),'installed-role-smoke-v2')

    def test_launcher_real_gate_start_precedes_auth_boundary(self):
        import json, os, sys, tempfile
        from pathlib import Path
        from unittest.mock import patch
        import launch
        sys.path.insert(0,str(launch.EVALS/'planar/experiments'))
        self.addCleanup(sys.path.remove,str(launch.EVALS/'planar/experiments'))
        import codex_run
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve(); jobs=root/'jobs'; jobs.mkdir()
            eid='planar-t044-'+'a'*32; expiry=(datetime.now(timezone.utc)+timedelta(hours=1)).isoformat()
            with patch.dict(os.environ,{'PLANAR_EVALS_OUTPUT_ROOT':str(root)}): selected=launch.context()
            config={}; snapshot={'case':'installed-role-smoke-v2','candidate_sha256':'a','case_sha256':'b','implementation_sha256':'c','configuration_sha256':'d','image_id':'e','verifier_image_id':'sha256:'+'f'*64,'harbor_version':'h','codex_version':'i','prerequisites':{'budgets_seconds':{'job':1000,'agent':600,'verifier':60},'fixture':{'manifest_sha256':'g'},'selection_context':selected.identity(),'reserved_execution_id':eid,'absolute_deadline':expiry,'effective_configuration_sha256':__import__('hashlib').sha256(gate.canonical(config)).hexdigest(),'account_scope_id':str(root/'planar-account-admission-v1')}}
            review=root/'review.json'; review.write_bytes(gate.canonical(gate.expected(snapshot,eid,expiry,config)))
            def stop_before_auth(auth, gate_path, case, **kwargs):
                records=root/'planar-account-admission-v1/records'
                self.assertTrue((records/(eid+'.start.json')).is_file())
                self.assertEqual(len(list((root/'harbor-t044-consumed').iterdir())),1)
                self.assertEqual(codex_run._ACTIVE_ADMISSION.get(),records.resolve())
                self.assertEqual(auth,Path('auth-do-not-open'))
                return 'no-auth-boundary'
            with patch.object(launch,'context',return_value=selected),patch.object(launch,'reviews_root',return_value=root),patch.object(launch,'jobs_root',return_value=jobs),patch.object(launch,'plan',return_value=snapshot),patch.object(launch,'config_for',return_value=config),patch.object(launch,'_execute_inner',side_effect=stop_before_auth):
                result=launch.execute(Path('auth-do-not-open'),review,'installed-role-smoke-v2',candidate_root=launch.CANDIDATE,case_root=launch.CASES['installed-role-smoke-v2'],trial_deadline=1000,execution_id=eid,absolute_deadline=expiry)
                self.assertEqual(result,'no-auth-boundary')
                with codex_run.admission_scope() as records: self.assertEqual(len(codex_run.shared_pending(records)),1)
