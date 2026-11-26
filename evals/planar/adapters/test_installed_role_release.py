import json
from pathlib import Path
import subprocess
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

    def test_derive_reads_a_matching_restored_copy_when_the_recorded_root_is_empty(self):
        # TS-25.11 (c): the recorded read root stays as the launcher wrote it; the restored copy is found from the
        # execution ID and the recorded digest alone. Without one, the derivation refuses as before.
        import contextlib
        import shutil
        import lost_input_disposition as disposition
        import test_lost_input_disposition as lost
        with contextlib.ExitStack() as stack:
            s = lost.build_installed(stack)
            before = s.derive()
            saved = shutil.copytree(s.case, s.out / 'saved-case')
            lost.empty(s.case)
            with self.assertRaisesRegex(ValueError, 'empty case'):
                s.derive()
            disposition.restore(s.eid, 'case', retained=saved)
            self.assertEqual(s.derive(), before)
            self.assertEqual(list(s.case.iterdir()), [])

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
                # A published release stays released across a later source change;
                # the default strict derivation still checks the current state.
                with patch.object(launch,'source_digest',return_value='f'*64):
                    with codex_run.admission_scope() as records: self.assertEqual(codex_run.shared_pending(records),[])
                    with self.assertRaises(ValueError): release.derive(evidence,start)
                # Tampered recorded identities stay pending (fail closed).
                launcher_path=evidence/'launcher.json'; launcher_raw=launcher_path.read_bytes()
                with patch.object(launch,'source_digest',return_value='f'*64):
                    for key,value in (('implementation_sha256','e'*64),('case_sha256','e'*64),('candidate_sha256','e'*64)):
                        with self.subTest(tamper=key):
                            launcher_path.write_bytes(release.canonical({**json.loads(launcher_raw),key:value}))
                            with self.assertRaises(ValueError): release.derive(evidence,start,published=True)
                            with codex_run.admission_scope() as records: self.assertEqual(len(codex_run.shared_pending(records)),1)
                    launcher_path.write_bytes(launcher_raw)
                    gate_raw=gate_path.read_bytes(); gate_path.write_bytes(release.canonical({**gate,'implementation_sha256':'e'*64}))
                    with codex_run.admission_scope() as records: self.assertEqual(len(codex_run.shared_pending(records)),1)
                    gate_path.write_bytes(gate_raw)
                    with codex_run.admission_scope() as records: self.assertEqual(codex_run.shared_pending(records),[])
                self.assertGreaterEqual(cleanup_mock.call_count,3)
                (artifacts/'observed.txt').write_text('changed')
                with codex_run.admission_scope() as records: self.assertEqual(len(codex_run.shared_pending(records)),1)
                # Synthetic corrected export failure, through the same locked
                # producer and consumer. All account bytes remain temporary.
                import installed_role_gate
                historical_export='469cceb001911dcd735cfaab6a28b46574f8d27bc8d19f3dfe7731ab1749cb6d'
                launcher.update(implementation_sha256=historical_export,harbor_version='synthetic',codex_version='synthetic')
                launcher['prerequisites'].update(reserved_execution_id=eid,absolute_deadline='2026-12-01T00:00:00+00:00',
                    effective_configuration_sha256=release.digest(release.canonical(config)),account_scope_id=str(records.parent),
                    selection_context=selected.identity(),fixture={'manifest_sha256':'d'*64},
                    budgets_seconds={'job':1500,'agent':600,'verifier':60})
                gate=installed_role_gate.expected(launcher,eid,launcher['prerequisites']['absolute_deadline'],config)
                gate_path.write_bytes(release.canonical(gate)); (evidence/'launcher.json').write_bytes(release.canonical(launcher))
                start.write_bytes(release.canonical({'case':gate['case'],'execution_id':eid,'gate_sha256':release.digest(gate_path.read_bytes()),'gate_path':str(gate_path),'gate_authority':gate,'status':'awaiting-independent-bound-raw-audit'}))
                consumed=root/'harbor-t044-consumed'; consumed.mkdir(); consumed_marker=consumed/release.digest(release.canonical(gate)); consumed_marker.write_bytes(b'reserved\n')
                (artifacts/'observed.txt').unlink()
                status={'full_test_s69':'pending','new_live_execution':True,'reason':"[Errno 2] No such file or directory: '/workspace/home/_planar_host/initial-receipt.json'",'status':'incomplete','verifier_sha256':'8ff461546ceeb0927c7833b7379e74390fa338a6f5119217db9ce49be6363a34','verifier_version':'installed-role-verifier-v1'}
                status_path=trial_dir/'verifier/status.json'; status_path.write_bytes(release.canonical(status))
                manifest=[{'source':'/logs/artifacts','destination':'artifacts/logs/artifacts','type':'directory','status':'ok','service':None,'exclude':[]},
                          {'source':'/workspace/home','destination':'artifacts/workspace/home','type':'directory','status':'failed','service':None,'exclude':[]}]
                (trial_dir/'artifacts/logs/artifacts').mkdir(parents=True)
                manifest_path=trial_dir/'artifacts/manifest.json'; manifest_path.write_bytes(release.canonical(manifest))
                network_path=evidence/'verifier-network.json'; network_path.write_text('synthetic network')
                pins={key:release.digest(path.read_bytes()) for key,path in {'gate':gate_path,'job':job_dir/'result.json','trial':trial_dir/'result.json',
                      'status':status_path,'reward':trial_dir/'verifier/reward.txt','manifest':manifest_path,'network':network_path}.items()}
                with patch.object(release,'historical_digest',return_value=historical_export),patch.object(release,'INCOMPLETE_EXECUTION',eid),patch.object(release,'INCOMPLETE_PINS',pins):
                    derived=release.derive(evidence,start,historical_source='/synthetic/freeze',variant='incomplete-export-v1')
                    self.assertEqual((derived['schema'],derived['verifier_status'],derived['reward']),('installed-role-incomplete-export-release-evidence-v1','incomplete',0))
                    export_review={**review,'evidence_sha256':release.digest(release.canonical(derived)),
                                   'variant':'incomplete-export-v1','historical_source':'/synthetic/freeze'}
                    self.assertEqual(release._selection(release.canonical(export_review)),{'historical_source':'/synthetic/freeze','variant':'incomplete-export-v1'})
                    for bad in ({**export_review,'variant':'unknown'}, {**export_review,'historical_source':'/other'}, {k:v for k,v in export_review.items() if k!='variant'}):
                        with self.assertRaises(ValueError): release._review(release.canonical(bad),derived)
                    review_path.write_bytes(release.canonical(export_review))
                    (records/(eid+'.resolved.json')).unlink()
                    release.publish(evidence,review_path)
                    with codex_run.admission_scope() as held: self.assertEqual(codex_run.shared_pending(held),[])
                    # Historical path: a changed current selection context no longer
                    # fails a published re-derivation, but a mismatch between the
                    # launcher's recorded context and the gate's still does.
                    from types import SimpleNamespace
                    other=SimpleNamespace(identity=lambda: 'other-context')
                    kwargs={'historical_source':'/synthetic/freeze','variant':'incomplete-export-v1'}
                    with patch.object(launch,'context',return_value=other):
                        with self.assertRaises(ValueError): release.derive(evidence,start,**kwargs)
                        self.assertEqual(release.derive(evidence,start,published=True,**kwargs)['schema'],'installed-role-incomplete-export-release-evidence-v1')
                    launcher_path=evidence/'launcher.json'; launcher_raw=launcher_path.read_bytes(); tampered=json.loads(launcher_raw)
                    tampered['prerequisites']['selection_context']=other.identity()
                    launcher_path.write_bytes(release.canonical(tampered))
                    with patch.object(launch,'context',return_value=other):
                        with self.assertRaises(ValueError): release.derive(evidence,start,published=True,**kwargs)
                    launcher_path.write_bytes(launcher_raw)
                    (artifacts/'unexpected').write_text('mixed')
                    with codex_run.admission_scope() as held: self.assertEqual(len(codex_run.shared_pending(held)),1)
                    (artifacts/'unexpected').unlink()
                    manifest_path.write_text('[]')
                    with self.assertRaises(ValueError): release.derive(evidence,start,historical_source='/synthetic/freeze',variant='incomplete-export-v1')
                    manifest_path.write_bytes(release.canonical(manifest)); status_path.write_bytes(release.canonical({**status,'status':'pass'}))
                    with self.assertRaises(ValueError): release.derive(evidence,start,historical_source='/synthetic/freeze',variant='incomplete-export-v1')
                    status_path.write_bytes(release.canonical(status)); network_path.write_text('tampered')
                    with self.assertRaises(ValueError): release.derive(evidence,start,historical_source='/synthetic/freeze',variant='incomplete-export-v1')
                # Exercise the later exact binding through the same producer,
                # including cross-execution pin and source substitution failures.
                network_path.write_text('synthetic network')
                with patch.object(release,'historical_digest',return_value=release.CORRECTED_SOURCE), \
                     patch.object(release,'CORRECTED_EXECUTION',eid), patch.object(release,'CORRECTED_PINS',pins):
                    launcher['implementation_sha256']=release.CORRECTED_SOURCE
                    gate=installed_role_gate.expected(launcher,eid,launcher['prerequisites']['absolute_deadline'],config)
                    gate_path.write_bytes(release.canonical(gate)); (evidence/'launcher.json').write_bytes(release.canonical(launcher))
                    start.write_bytes(release.canonical({'case':gate['case'],'execution_id':eid,'gate_sha256':release.digest(gate_path.read_bytes()),'gate_path':str(gate_path),'gate_authority':gate,'status':'awaiting-independent-bound-raw-audit'}))
                    consumed_marker.unlink(); consumed_marker=consumed/release.digest(release.canonical(gate)); consumed_marker.write_bytes(b'reserved\n')
                    pins['gate']=release.digest(gate_path.read_bytes())
                    derived=release.derive(evidence,start,historical_source='/synthetic/freeze',variant='incomplete-export-v1')
                    self.assertEqual(derived['implementation_sha256'],release.CORRECTED_SOURCE)
                    with patch.object(release,'CORRECTED_PINS',release.INCOMPLETE_PINS):
                        with self.assertRaises(ValueError): release.derive(evidence,start,historical_source='/synthetic/freeze',variant='incomplete-export-v1')
                    with patch.object(release,'historical_digest',return_value=release.INCOMPLETE_SOURCE):
                        with self.assertRaises(ValueError): release.derive(evidence,start,historical_source='/synthetic/freeze',variant='incomplete-export-v1')
                consumed_marker.unlink(); consumed.rmdir()
                # Independently selected pregrade variant derives only from an
                # ungraded failure and refuses even one success-only receipt.
                job['stats'].update(n_errored_trials=1,evals={'control':{'n_trials':0,'n_errors':1,'metrics':[],'pass_at_k':{},'reward_stats':{},'exception_stats':{'RuntimeError':[name]}}})
                trial.update(step_results=None,verifier_result=None,reward_valid=False,verifier_environment_mode='separate',
                    started_at='2026-01-01T00:00:00Z',finished_at='2026-01-01T00:00:06Z',
                    agent_execution={'started_at':'2026-01-01T00:00:01Z','finished_at':'2026-01-01T00:00:02Z'},
                    verifier={'started_at':'2026-01-01T00:00:03Z','finished_at':'2026-01-01T00:00:04Z'},
                    exception_info={'exception_type':'RuntimeError','exception_message':'verifier container is not network-disabled',
                        'exception_traceback':'File "/synthetic/guarded_docker.py", line 1, in start\n    raise RuntimeError(\'verifier container is not network-disabled\')\nRuntimeError: verifier container is not network-disabled\n',
                        'occurred_at':'2026-01-01T00:00:05Z'})
                (job_dir/'result.json').write_bytes(release.canonical(job)); (trial_dir/'result.json').write_bytes(release.canonical(trial))
                (trial_dir/'verifier/status.json').unlink(); (trial_dir/'verifier/reward.txt').unlink()
                historical='c5e4d8649c3629dc2852c8146efdfc8db3045764e8d99cfcff2fb988b7f25313'
                import installed_role_gate
                launcher.update(implementation_sha256=historical,harbor_version='synthetic',codex_version='synthetic')
                launcher['prerequisites'].update(reserved_execution_id=eid,absolute_deadline='2026-12-01T00:00:00+00:00',
                    effective_configuration_sha256=release.digest(release.canonical(config)),account_scope_id=str(records.parent),
                    selection_context=selected.identity(),fixture={'manifest_sha256':'d'*64},
                    budgets_seconds={'job':1500,'agent':600,'verifier':60})
                gate=installed_role_gate.expected(launcher,eid,launcher['prerequisites']['absolute_deadline'],config)
                gate_path.write_bytes(release.canonical(gate)); (evidence/'launcher.json').write_bytes(release.canonical(launcher))
                start.write_bytes(release.canonical({'case':gate['case'],'execution_id':eid,'gate_sha256':release.digest(gate_path.read_bytes()),'gate_path':str(gate_path),'gate_authority':gate,'status':'awaiting-independent-bound-raw-audit'}))
                consumed=root/'harbor-t044-consumed'; consumed.mkdir(); marker=consumed/release.digest(release.canonical(gate)); marker.write_bytes(b'reserved\n')
                with patch.object(release,'historical_digest',return_value=historical):
                    derived=release.derive(evidence,start,historical_source='/synthetic/freeze')
                    self.assertEqual(derived['schema'],'installed-role-pregrade-release-evidence-v1')
                    (trial_dir/'verifier/reward.txt').write_text('0\n')
                    with self.assertRaises(ValueError): release.derive(evidence,start,historical_source='/synthetic/freeze')
                    (trial_dir/'verifier/reward.txt').unlink()
                    (trial_dir/'verifier/reward.json').write_text('{}')
                    with self.assertRaises(ValueError): release.derive(evidence,start,historical_source='/synthetic/freeze')
                    (trial_dir/'verifier/reward.json').unlink()
                    (trial_dir/'verifier').rename(trial_dir/'verifier-real'); (trial_dir/'verifier').symlink_to('verifier-real')
                    with self.assertRaises(ValueError): release.derive(evidence,start,historical_source='/synthetic/freeze')
                    (trial_dir/'verifier').unlink(); (trial_dir/'verifier-real').rename(trial_dir/'verifier')
                    marker.unlink()
                    with self.assertRaises((ValueError,OSError)): release.derive(evidence,start,historical_source='/synthetic/freeze')

    def test_pregrade_native_exception_requires_ungraded_single_error(self):
        import copy
        path=Path(__file__).parent/'fixtures/retained-clean-disposition/native-v5-redacted.json'
        data=json.loads(path.read_text())['data']
        data=json.loads(json.dumps(data).replace('clean-retained-a-continuation','installed-role-smoke-v2'))
        job,trial,config=data['job'],data['trial'],data['config']
        start={'job_id':job['id'],'trial_id':trial['id'],'trial_name':trial['trial_name'],'job_dir':'/fixture/job'}
        job['stats'].update(n_errored_trials=1,evals={'synthetic':{'n_trials':0,'n_errors':1,'metrics':[],'pass_at_k':{},'reward_stats':{},'exception_stats':{'RuntimeError':[trial['trial_name']]}}})
        trial.update(step_results=None,verifier_result=None,reward_valid=False,verifier_environment_mode='separate',
            started_at='2026-01-01T00:00:00Z',finished_at='2026-01-01T00:00:06Z',
            agent_execution={'started_at':'2026-01-01T00:00:01Z','finished_at':'2026-01-01T00:00:02Z'},
            verifier={'started_at':'2026-01-01T00:00:03Z','finished_at':'2026-01-01T00:00:04Z'},
            exception_info={'exception_type':'RuntimeError','exception_message':'verifier container is not network-disabled',
                'exception_traceback':'File "/synthetic/guarded_docker.py", line 134, in start\n    raise RuntimeError(\'verifier container is not network-disabled\')\nRuntimeError: verifier container is not network-disabled\n',
                'occurred_at':'2026-01-01T00:00:05Z','policy':{'should_retry':True,'should_grade':True,'has_valid_reward':True}})
        self.assertIsNone(release.native_shape(job,trial,config,start,pregrade=True))
        for key,value in (('reward_valid',True),('verifier_result',{'rewards':{'reward':0}}),('step_results',[]),('verifier_environment_mode','inline')):
            bad=copy.deepcopy(trial); bad[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): release.native_shape(job,bad,config,start,pregrade=True)
        for key,value in (('exception_type','ValueError'),('exception_message','other'),('exception_traceback','RuntimeError: verifier container is not network-disabled'),('occurred_at','2026-01-01T00:00:00Z')):
            bad=copy.deepcopy(trial); bad['exception_info'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): release.native_shape(job,bad,config,start,pregrade=True)
        for key,value in (('n_trials',1),('n_errors',0),('reward_stats',{'reward':{}}),('exception_stats',{})):
            bad=copy.deepcopy(job); bad['stats']['evals']['synthetic'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): release.native_shape(bad,trial,config,start,pregrade=True)
        with self.assertRaises(ValueError): release.native_shape(job,trial,config,start)

    def test_pregrade_review_selection_is_explicit_and_bound(self):
        evidence={'schema':'installed-role-pregrade-release-evidence-v1','execution_id':'test','historical_source':'/scratch/source'}
        review={'schema':'installed-role-release-review-v1','decision':'release-account','independent_review':True,
                'reviewer':'independent','reviewed_at':'2026-11-18T00:00:00+00:00',
                'evidence_sha256':release.digest(release.canonical(evidence)),'execution_id':'test',
                'variant':'pregrade-network-error-v1','historical_source':'/scratch/source'}
        self.assertEqual(release._selection(release.canonical(review)),'/scratch/source')
        self.assertEqual(release._review(release.canonical(review),evidence),review)
        for bad in ({k:v for k,v in review.items() if k!='variant'}, {**review,'historical_source':'/other'}, {**review,'variant':'other'}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                release._review(release.canonical(bad),evidence)

    def test_incomplete_bindings_are_exact_and_distinct(self):
        old=release.incomplete_binding(release.INCOMPLETE_EXECUTION)
        new=release.incomplete_binding('planar-t044-3016e499f48e43adb6e1b518df7d514a')
        self.assertEqual(new[0], 'ca1e7b879424f5336e4c38db4781eeeb9604fd00d55907452f2a357fdc89975c')
        self.assertEqual(set(new[1]), {'gate','job','trial','status','reward','manifest','network'})
        self.assertNotEqual(old, new)
        for bad in ('planar-t044-3016e499f48e43adb6e1b518df7d514b', '', release.CORRECTED_SOURCE):
            with self.assertRaises(ValueError): release.incomplete_binding(bad)

    def test_historical_inventory_is_project_scoped_and_rehashed(self):
        with tempfile.TemporaryDirectory() as tmp:
            project=Path(tmp).resolve(); source=project/'scratch/freeze'; evals=source/'evals'; adapters=evals/'planar/adapters'; adapters.mkdir(parents=True)
            case=evals/'planar/cases/installed-role-smoke-v2'; case.mkdir(parents=True)
            for path in (evals/'pyproject.toml',evals/'uv.lock',evals/'README.md',evals/'planar/README.md',evals/'planar/experiments/codex_run.py'):
                path.parent.mkdir(parents=True,exist_ok=True); path.write_text('synthetic')
            for i in range(143): (adapters/str(i)).write_text('synthetic')
            with patch.object(launch,'project_dir',return_value=project):
                before=release.historical_digest(source)
                (adapters/'0').write_text('changed')
                self.assertNotEqual(before,release.historical_digest(source))
                (adapters/'extra').write_text('extra')
                self.assertNotEqual(before,release.historical_digest(source))
                with self.assertRaises(ValueError): release.historical_digest(project)


class ClaudeSetupErrorDisposition(TestCase):
    """The Claude-only `claude-setup-error-v1` disposition: a trial that failed in agent setup."""

    TRACE=('Traceback (most recent call last):\n  File "/synthetic/harbor/trial/trial.py", line 1911, in _setup_agent\n    await x\n'
           '  File "/synthetic/adapters/smoke_claude.py", line 167, in setup\n    await self._install_installed_role_fixture(environment)\n'
           '  File "/synthetic/adapters/smoke_claude.py", line 179, in _install_installed_role_fixture\n    result = await self.exec_as_agent()\n'
           'harbor.agents.installed.base.NonZeroAgentExitCodeError: Command failed\n')
    MESSAGE=('Command failed (exit 1): python3 -c \'import sys,json; sys.path.insert(0,"/tmp/planar-installed-role/case"); from install_fixture import install; print(json.dumps(install("/workspace")))\' \n'
             "stdout: Traceback\n  File \"/tmp/planar-installed-role/case/install_fixture.py\", line 31, in install\n    git('init', '-q')\n"
             "subprocess.CalledProcessError: Command '['git', '-C', '/workspace/repository', 'init', '-q']' returned non-zero exit status 1.\n\nstderr: None")

    def synthetic(self):
        path=Path(__file__).parent/'fixtures/retained-clean-disposition/native-v5-redacted.json'
        data=json.loads(json.dumps(json.loads(path.read_text())['data']).replace('clean-retained-a-continuation','installed-role-smoke-v2'))
        job,trial,config=data['job'],data['trial'],data['config']
        start={'job_id':job['id'],'trial_id':trial['id'],'trial_name':trial['trial_name'],'job_dir':'/fixture/job'}
        job['stats'].update(n_errored_trials=1,evals={'synthetic':{'n_trials':0,'n_errors':1,'metrics':[],'pass_at_k':{},'reward_stats':{},
            'exception_stats':{'NonZeroAgentExitCodeError':[trial['trial_name']]}}})
        trial.update(step_results=None,verifier_result=None,verifier=None,agent_result=None,agent_execution=None,reward_valid=False,
            verifier_environment_mode='separate',started_at='2026-01-01T00:00:00Z',finished_at='2026-01-01T00:00:06Z',
            agent_setup={'started_at':'2026-01-01T00:00:01Z','finished_at':'2026-01-01T00:00:02Z'},
            exception_info={'exception_type':'NonZeroAgentExitCodeError','exception_message':self.MESSAGE,'exception_traceback':self.TRACE,
                'occurred_at':'2026-01-01T00:00:03Z','policy':{'should_retry':False,'should_grade':True,'has_valid_reward':True}})
        return job,trial,config,start

    def test_native_shape_accepts_only_the_ungraded_setup_error(self):
        import copy
        job,trial,config,start=self.synthetic()
        self.assertIsNone(release.native_shape(job,trial,config,start,setup_error=True))
        with self.assertRaisesRegex(ValueError,'native terminal state ambiguous'): release.native_shape(job,trial,config,start)
        with self.assertRaises(ValueError): release.native_shape(job,trial,config,start,pregrade=True,setup_error=True)
        for key,value in (('reward_valid',True),('verifier_result',{'rewards':{'reward':0}}),('step_results',[]),('verifier_environment_mode','inline'),
                          ('agent_result',{}),('agent_execution',{'started_at':'x'}),('verifier',{'started_at':'x'}),('agent_setup',None),
                          ('started_at','2026-01-01T00:00:02.5Z'),('finished_at','2026-01-01T00:00:02Z')):
            bad=copy.deepcopy(trial); bad[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): release.native_shape(job,bad,config,start,setup_error=True)
        for key,value in (('exception_type','RuntimeError'),('exception_message','other'),
                          ('exception_message',self.MESSAGE.replace('install_fixture.py','other.py',1).replace('/install_fixture.py','/other.py')),
                          ('exception_message',self.MESSAGE.replace("'init'","'status'")),
                          ('exception_traceback','NonZeroAgentExitCodeError'),
                          ('exception_traceback',self.TRACE.replace('in _setup_agent','in other')),
                          ('exception_traceback',self.TRACE.replace('smoke_claude.py','smoke_codex.py')),
                          ('occurred_at','2026-01-01T00:00:00Z')):
            bad=copy.deepcopy(trial); bad['exception_info'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): release.native_shape(job,bad,config,start,setup_error=True)
        for key,value in (('n_trials',1),('n_errors',0),('reward_stats',{'reward':{}}),('metrics',[1]),('pass_at_k',{'1':1}),('exception_stats',{}),
                          ('exception_stats',{'RuntimeError':[trial['trial_name']]})):
            bad=copy.deepcopy(job); bad['stats']['evals']['synthetic'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError): release.native_shape(bad,trial,config,start,setup_error=True)
        bad=copy.deepcopy(job); bad['stats']['n_errored_trials']=0
        with self.assertRaises(ValueError): release.native_shape(bad,trial,config,start,setup_error=True)

    def test_review_and_selection_round_trip_and_refuse_a_mismatch(self):
        evidence={'schema':'installed-role-claude-setup-error-release-evidence-v1','execution_id':'test','historical_source':'/scratch/source'}
        review={'schema':'installed-role-release-review-v1','decision':'release-account','independent_review':True,'reviewer':'independent',
                'reviewed_at':'2026-11-18T00:00:00+00:00','evidence_sha256':release.digest(release.canonical(evidence)),'execution_id':'test',
                'variant':'claude-setup-error-v1','historical_source':'/scratch/source'}
        self.assertEqual(release._selection(release.canonical(review)),{'historical_source':'/scratch/source','variant':'claude-setup-error-v1'})
        self.assertEqual(release._review(release.canonical(review),evidence),review)
        for bad in ({k:v for k,v in review.items() if k!='variant'},{**review,'variant':'incomplete-export-v1'},{**review,'variant':'pregrade-network-error-v1'},
                    {**review,'historical_source':'/other'},{**review,'variant':'other'}):
            with self.subTest(bad=bad),self.assertRaises(ValueError): release._review(release.canonical(bad),evidence)
        other={**evidence,'schema':'installed-role-incomplete-export-release-evidence-v1'}
        with self.assertRaises(ValueError): release._review(release.canonical({**review,'evidence_sha256':release.digest(release.canonical(other))}),other)
        with self.assertRaises(ValueError): release._selection(release.canonical({**review,'variant':'other'}))
        with self.assertRaises(ValueError): release._selection(release.canonical({**review,'historical_source':3}))

    def test_pins_are_exact_and_the_launcher_source_is_bound(self):
        self.assertEqual(set(release.SETUP_ERROR_PINS),{'gate','job','trial','manifest'})
        for value in (*release.SETUP_ERROR_PINS.values(),release.SETUP_ERROR_SOURCE):
            self.assertRegex(value,r'^[0-9a-f]{64}$')
        self.assertEqual(release.SETUP_ERROR_SOURCE,'84c846a9790d0601165b0178c92da21cc6ba63f40251f093f45b852d163d9132')
        self.assertEqual(release.SETUP_ERROR_EXECUTION,'planar-t044-30ca50c411cb4dc39625039292252738')

    def derive_refusal(self, host, **kwargs):
        """Drive the real `derive` as far as the disposition check, over minimal synthetic bytes."""
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve(); jobs=root/'jobs'; jobs.mkdir(); eid=release.SETUP_ERROR_EXECUTION
            evidence=jobs/eid; evidence.mkdir()
            gate={'case':'installed-role-smoke-v2','execution_id':eid,'case_sha256':'a'*64,'candidate_sha256':'b'*64,'implementation_sha256':'c'*64,
                  'configuration_sha256':'d'*64,'image_id':'sha256:'+'e'*64,'verifier_image_id':'sha256:'+'f'*64}
            gate_path=root/'gate.json'; gate_path.write_bytes(release.canonical(gate))
            launcher={k:v for k,v in gate.items() if k not in ('execution_id',)}
            launcher['prerequisites']={'case_read_root':str(root/'case'),'package_read_root':str(root/'package'),'host':host}
            (evidence/'launcher.json').write_bytes(release.canonical(launcher))
            start=root/(eid+'.start.json')
            start.write_bytes(release.canonical({'case':gate['case'],'execution_id':eid,'gate_sha256':release.digest(gate_path.read_bytes()),
                'gate_path':str(gate_path),'gate_authority':gate,'status':'awaiting-independent-bound-raw-audit'}))
            with patch.object(launch,'reviews_root',return_value=root),patch.object(launch,'jobs_root',return_value=jobs):
                release.derive(evidence,start,**kwargs)

    def test_claude_derive_refuses_every_other_disposition(self):
        for kwargs in ({'historical_source':'/s'},{'historical_source':'/s','variant':'incomplete-export-v1'},{'variant':'incomplete-export-v1'},
                       {'variant':'claude-setup-error-v1'},{'historical_source':'/s','variant':'other'}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError) as caught: self.derive_refusal('claude',**kwargs)
            self.assertRegex(str(caught.exception),'Codex-only|invalid disposition variant')
        # The new variant is reachable only for a Claude launcher.
        with self.assertRaisesRegex(ValueError,'Claude-only'): self.derive_refusal('codex',historical_source='/s',variant='claude-setup-error-v1')
        # With a Claude launcher the disposition check passes and the frozen source is what fails.
        with patch.object(release,'historical_digest',side_effect=ValueError('historical source missing')):
            with self.assertRaisesRegex(ValueError,'historical source missing'): self.derive_refusal('claude',historical_source='/s',variant='claude-setup-error-v1')

    def cleanup_tree(self, root, host='claude'):
        eid='planar-t044-'+'c'*32; trial='trial_1'; evidence=root/'jobs'/eid; (evidence/'projects').mkdir(parents=True)
        dead=subprocess.Popen(['true']); dead.wait()
        def write(name,value): (evidence/name).write_text(json.dumps(value))
        for name in ('launcher-terminal.json','watchdog-terminal.json'): write(name,{'execution_id':eid,'status':'completed','return_code':0})
        write('harbor-process.json',{'execution_id':eid,'pid':dead.pid}); write('launcher.json',{'prerequisites':{'host':host}})
        write('agent-compose-up.json',{'execution_id':eid,'command':['up','--detach','--wait','--no-build','--pull','never']})
        project=(eid+'-'+trial).lower()+'__env'
        write('planar-container.json',{'execution_id':eid,'id':'e'*12,'image_id':'sha256:'+'a'*64,'compose_project':project})
        (evidence/'projects'/(release.digest(project.encode())+'.json')).write_text(json.dumps({'execution_id':eid,'compose_project':project}))
        return evidence,trial,project

    def cleanup(self, evidence, trial, **kwargs):
        from types import SimpleNamespace
        fake=lambda *args,**kw: SimpleNamespace(returncode=0,stdout='')
        with patch.object(launch,'reviews_root',return_value=evidence.parent.parent),patch.object(release.retained_b_census,'check',return_value={'matching_commands':0,'unresolved':0}):
            return release.live_cleanup(evidence,trial,{'image_id':'sha256:'+'a'*64,'verifier_image_id':'sha256:'+'b'*64},setup_error=True,**kwargs)

    def test_live_cleanup_for_a_setup_error_audits_the_agent_project_only(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve(); evidence,trial,project=self.cleanup_tree(root)
            fake=lambda *args,**kw: SimpleNamespace(returncode=0,stdout='')
            self.assertEqual(self.cleanup(evidence,trial,run=fake)['registered_projects'],[project])
            # The strict audit still demands every later receipt of this producer.
            with patch.object(launch,'reviews_root',return_value=root),patch.object(release.retained_b_census,'check',return_value={'matching_commands':0,'unresolved':0}):
                with self.assertRaises((ValueError,OSError)): release.live_cleanup(evidence,trial,{'image_id':'sha256:'+'a'*64,'verifier_image_id':'sha256:'+'b'*64},run=fake)
            for name in ('planar-terminal.json','planar-cleanup.json','verifier-compose-up.json','verifier-network.json'):
                with self.subTest(receipt=name):
                    (evidence/name).write_text('{}')
                    with self.assertRaisesRegex(ValueError,'unexpected receipt after setup error'): self.cleanup(evidence,trial,run=fake)
                    (evidence/name).unlink()
                    (evidence/name).symlink_to('launcher.json')
                    with self.assertRaisesRegex(ValueError,'unexpected receipt after setup error'): self.cleanup(evidence,trial,run=fake)
                    (evidence/name).unlink()
            # A second registered project, a remaining docker resource and a wrong host all refuse.
            second=(evidence.name+'-'+trial).lower()+'__verifier__trial'
            extra=evidence/'projects'/(release.digest(second.encode())+'.json')
            extra.write_text(json.dumps({'execution_id':evidence.name,'compose_project':second}))
            with self.assertRaises(ValueError): self.cleanup(evidence,trial,run=fake)
            extra.unlink()
            remaining=lambda *args,**kw: SimpleNamespace(returncode=0,stdout='leftover\n')
            with self.assertRaisesRegex(ValueError,'owned resources remain or unknown'): self.cleanup(evidence,trial,run=remaining)
            (evidence/'launcher.json').write_text(json.dumps({'prerequisites':{'host':'codex'}}))
            with self.assertRaisesRegex(ValueError,'Claude-only'): self.cleanup(evidence,trial,run=fake)
            (evidence/'launcher.json').write_text(json.dumps({'prerequisites':{'host':'claude'}}))
            (evidence/'agent-compose-up.json').unlink()
            with self.assertRaises((ValueError,OSError)): self.cleanup(evidence,trial,run=fake)
