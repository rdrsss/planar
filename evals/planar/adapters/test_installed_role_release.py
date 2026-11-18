import json
from pathlib import Path
import sys
import tempfile
from unittest import TestCase
from unittest.mock import patch
import launch
import installed_role_release as release


class ReleaseControls(TestCase):
    def test_review_is_closed_and_binds_evidence(self):
        evidence={'execution_id':'planar-t044-'+'a'*32,'reward':1}
        review={'schema':'installed-role-release-review-v1','decision':'release-account','independent_review':True,
                'reviewer':'independent','reviewed_at':'2026-11-18T00:00:00+00:00',
                'evidence_sha256':release.digest(release.canonical(evidence)),'execution_id':evidence['execution_id']}
        raw=release.canonical(review)
        self.assertEqual(release._review(raw,evidence),review)
        for key,value in (('independent_review',1),('evidence_sha256','wrong'),('reviewer','')):
            bad={**review,key:value}
            with self.subTest(key=key),self.assertRaises(ValueError): release._review(release.canonical(bad),evidence)
        with self.assertRaises(ValueError): release._review(release.canonical({**review,'extra':True}),evidence)

    def test_consumer_rechecks_exact_review_and_derived_evidence(self):
        sys.path.insert(0,str(launch.EVALS/'planar/experiments'))
        self.addCleanup(sys.path.remove,str(launch.EVALS/'planar/experiments'))
        import codex_run
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve(); records=root/'records'; records.mkdir(); jobs=root/'jobs'; jobs.mkdir()
            eid='planar-t044-'+'a'*32; start=records/(eid+'.start.json'); start.write_text('{}')
            evidence={'execution_id':eid,'reward':1}; review=root/'review.json'
            doc={'schema':'installed-role-release-review-v1','decision':'release-account','independent_review':True,
                 'reviewer':'independent','reviewed_at':'2026-11-18T00:00:00+00:00',
                 'evidence_sha256':release.digest(release.canonical(evidence)),'execution_id':eid}
            review.write_bytes(release.canonical(doc)); marker={'schema':'installed-role-release-marker-v1','execution_id':eid,
                'review_path':str(review),'review_sha256':release.digest(review.read_bytes()),'evidence_sha256':doc['evidence_sha256']}
            path=records/(eid+'.resolved.json'); path.write_bytes(release.canonical(marker)+b'\n')
            token=codex_run._ACTIVE_ADMISSION.set(records.resolve()); self.addCleanup(codex_run._ACTIVE_ADMISSION.reset,token)
            with patch.object(launch,'reviews_root',return_value=root),patch.object(launch,'jobs_root',return_value=jobs),patch.object(release,'derive',return_value=evidence):
                self.assertTrue(release.validate_published(start,path,marker))
                review.write_text('{}')
                self.assertFalse(release.validate_published(start,path,marker))
                review.write_bytes(release.canonical(doc)); (records/(eid+'.closed.json')).write_text('{}')
                self.assertFalse(release.validate_published(start,path,marker))

    def test_unstepped_native_shape_and_terminal_negatives(self):
        # Redacted model-free Harbor producer shape; case identity is rewritten
        # solely inside this synthetic control and is never stored as evidence.
        import copy
        path=Path(__file__).parent/'fixtures/retained-clean-disposition/native-v5-redacted.json'
        raw=json.loads(path.read_text()); self.assertTrue(raw['synthetic_noauth_only'])
        data=json.loads(json.dumps(raw['data']).replace('clean-retained-a-continuation','installed-role-smoke-v2'))
        job,trial,config=data['job'],data['trial'],data['config']
        start={'job_id':job['id'],'trial_id':trial['id'],'trial_name':trial['trial_name'],'job_dir':'/fixture/job'}
        self.assertEqual(release.native_shape(job,trial,config,start),0)
        for key,value in (('step_results',[]),('reward_valid',False),('exception_info',{}),('verifier_environment_mode','inline')):
            bad=copy.deepcopy(trial); bad[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): release.native_shape(job,bad,config,start)
        bad=copy.deepcopy(job); bad['stats']['n_running_trials']=1
        with self.assertRaises(ValueError): release.native_shape(bad,trial,config,start)

    def test_artifact_binding_detects_mutation_and_unsafe_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve(); (root/'file').write_bytes(b'initial')
            first=release.artifact_digest(root)
            (root/'file').write_bytes(b'changed')
            self.assertNotEqual(first,release.artifact_digest(root))
            (root/'link').symlink_to('file')
            with self.assertRaises(ValueError): release.artifact_digest(root)

    def test_synthetic_producer_review_publication_and_consumption(self):
        # Only current process/resource absence is mocked; all gate, native
        # producer, artifact, review, publication and consumer bytes are real.
        import os
        from candidate import inventory
        sys.path.insert(0,str(launch.EVALS/'planar/experiments'))
        self.addCleanup(sys.path.remove,str(launch.EVALS/'planar/experiments'))
        import codex_run
        path=Path(__file__).parent/'fixtures/retained-clean-disposition/native-v5-redacted.json'
        raw=json.loads(path.read_text()); self.assertTrue(raw['synthetic_noauth_only'])
        data=raw['data']; case=launch.CASES['installed-role-smoke-v2']; candidate=launch.CANDIDATE
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve(); jobs=root/'jobs'; jobs.mkdir(); eid='planar-t044-'+'a'*32
            evidence=jobs/eid; evidence.mkdir(); job_dir=evidence/eid; job_dir.mkdir()
            with patch.dict(os.environ,{'PLANAR_EVALS_OUTPUT_ROOT':str(root)}): selected=launch.context()
            job,trial,config=data['job'],data['trial'],data['config']
            config['job_name']=eid; config['jobs_dir']=str(evidence)
            config['tasks'][0]['path']=str(case); config['agents'][0]['import_path']='smoke_codex:SmokeCodex'
            trial['task_name']='planar/installed-role-smoke-v2'; trial['task_id']['path']=str(case)
            trial['config']['task']=config['tasks'][0]; trial['config']['agent']=config['agents'][0]
            trial['config']['trials_dir']=str(job_dir)
            name=trial['trial_name']; trial_dir=job_dir/name; (trial_dir/'verifier').mkdir(parents=True)
            artifacts=trial_dir/'artifacts/workspace/home'; artifacts.mkdir(parents=True); (artifacts/'observed.txt').write_text('synthetic')
            (evidence/'job-config.json').write_bytes(release.canonical(config)); (job_dir/'config.json').write_bytes(release.canonical(config))
            (job_dir/'result.json').write_bytes(release.canonical(job)); (trial_dir/'result.json').write_bytes(release.canonical(trial))
            (trial_dir/'verifier/status.json').write_text('{"status":"incomplete"}\n'); (trial_dir/'verifier/reward.txt').write_bytes(b'0\n')
            native={'job_id':job['id'],'trial_id':trial['id'],'trial_name':name,'job_dir':str(job_dir)}
            (evidence/'native-trial-start.json').write_bytes(release.canonical(native))
            gate={'case':'installed-role-smoke-v2','execution_id':eid,'case_sha256':launch.case_inventory(case),'candidate_sha256':inventory(candidate)['sha256'],
                  'implementation_sha256':launch.source_digest(case),'configuration_sha256':'a'*64,'image_id':'sha256:'+'b'*64,'verifier_image_id':'sha256:'+'c'*64,
                  'effective_configuration_sha256':release.digest(release.canonical(config))}
            gate_path=root/'gate.json'; gate_path.write_bytes(release.canonical(gate))
            launcher={k:gate[k] for k in ('case','case_sha256','candidate_sha256','implementation_sha256','configuration_sha256','image_id','verifier_image_id')}
            launcher['prerequisites']={'case_read_root':str(case),'package_read_root':str(candidate)}
            (evidence/'launcher.json').write_bytes(release.canonical(launcher))
            cleanup={'execution_id':eid,'registered_projects':['synthetic'],'native_group':'absent','matching_commands':0,'unresolved':0}
            with patch.object(launch,'context',return_value=selected),patch.object(launch,'reviews_root',return_value=root),patch.object(launch,'jobs_root',return_value=jobs),patch.object(release,'live_cleanup',return_value=cleanup) as cleanup_mock:
                with codex_run.admission_scope() as records:
                    start=records/(eid+'.start.json')
                    start.write_bytes(release.canonical({'case':gate['case'],'execution_id':eid,'gate_sha256':release.digest(gate_path.read_bytes()),'gate_path':str(gate_path),'gate_authority':gate,'status':'awaiting-independent-bound-raw-audit'}))
                    derived=release.derive(evidence,start)
                review={'schema':'installed-role-release-review-v1','decision':'release-account','independent_review':True,'reviewer':'synthetic independent control','reviewed_at':'2026-11-18T00:00:00+00:00','evidence_sha256':release.digest(release.canonical(derived)),'execution_id':eid}
                review_path=root/'release-review.json'; review_path.write_bytes(release.canonical(review))
                release.publish(evidence,review_path)
                with codex_run.admission_scope() as records: self.assertEqual(codex_run.shared_pending(records),[])
                self.assertGreaterEqual(cleanup_mock.call_count,3)
                (artifacts/'observed.txt').write_text('changed')
                with codex_run.admission_scope() as records: self.assertEqual(len(codex_run.shared_pending(records)),1)
