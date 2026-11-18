"""Durable account admission controls, with injected typed-status records."""
import tempfile
import os
import unittest
from pathlib import Path
import codex_run
import controls


class AccountStopTest(unittest.TestCase):
    def test_crash_after_classification_still_blocks(self):
        for reason in ('native usage limit', 'native authentication error'):
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                folder = root / 'executions' / 'abc'
                folder.mkdir(parents=True)
                controls.create(folder / 'native-result.json', {'classification': {'stop_account': True, 'reason': reason}})
                self.assertEqual(codex_run.pending_account_stops(root), ['abc'])
                controls.create(folder / 'account-stop-resolved.json', {'reason': 'explicit fixture resolution'})
                self.assertEqual(codex_run.pending_account_stops(root), [])

    def test_shared_scope_rejects_two_controllers(self):
        from unittest.mock import patch
        import launch
        with tempfile.TemporaryDirectory() as temp, patch.object(launch, 'reviews_root', return_value=Path(temp)):
            with patch.dict(os.environ,{'PLANAR_EVALS_OUTPUT_ROOT':temp}): selected=launch.context()
            context_patch=patch.object(launch,'context',return_value=selected); context_patch.start(); self.addCleanup(context_patch.stop)
            with codex_run.admission_scope() as records:
                self.assertEqual(records,Path(temp)/'planar-account-admission-v1'/'records')
                with self.assertRaises(BlockingIOError):
                    with codex_run.admission_scope():
                        pass
                root=Path(temp)/'schema1'; root.mkdir()
                for name in ('executions','case-snapshot','candidate-snapshot'): (root/name).mkdir()
                (root/'case-snapshot'/'fixture').write_text('case')
                (root/'candidate-snapshot'/'fixture').write_text('candidate')
                manifest={'schema':1,'kind':'codex-experiment','trials':[{'logical_id':'a:1'}],
                          'case_snapshot_sha256':controls.tree_digest(root/'case-snapshot'),
                          'candidate_snapshot_sha256':controls.tree_digest(root/'candidate-snapshot')}
                manifest['identity']=controls.digest(manifest); controls.create(root/'manifest.json',manifest)
                execution=controls.start(root,manifest['identity'],'a:1'); eid=execution['execution_id']
                controls.create(records / (eid+'.start.json'), {'execution_id':eid,'experiment':str(root)})
                self.assertEqual(len(codex_run.shared_pending(records)), 1)
            with codex_run.admission_scope() as records:
                self.assertEqual(len(codex_run.shared_pending(records)), 1)
                controls.create(records / (eid+'.resolved.json'), {'reason': 'explicit fixture resolution'})
                self.assertEqual(codex_run.shared_pending(records), [])
                # Another execution cannot borrow this manifest and a marker.
                foreign='b'*32
                controls.create(records/(foreign+'.start.json'), {'execution_id':foreign,'experiment':str(root)})
                controls.create(records/(foreign+'.closed.json'), {'status':'pass'})
                self.assertEqual(codex_run.shared_pending(records), [records/(foreign+'.start.json')])
                (records/(foreign+'.start.json')).unlink(); (records/(foreign+'.closed.json')).unlink()
                (records/(eid+'.resolved.json')).unlink()
                controls.create(records/(eid+'.closed.json'), {'status':'pass'})
                self.assertEqual(codex_run.shared_pending(records), [])
