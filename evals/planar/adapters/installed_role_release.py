"""Closed single-step installed-role account release, derived from native output.

A disposition never changes a behavioral grade. Publication and consumption
re-read the reviewed evidence and current cleanup under the shared lock.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from datetime import datetime
from harbor.models.job.config import JobConfig
from harbor.models.job.result import JobResult
from harbor.models.trial.result import TrialResult
import launch
import retained_b_census
from retained_b_early_evidence import read_safe, safe_path
from terminal_failure_schema import unique


def canonical(obj): return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()
def digest(raw): return hashlib.sha256(raw).hexdigest()


def native_shape(job, trial, config, start):
    """Validate the single-step Harbor producer and its explicit reward."""
    job_obj=JobResult.model_validate(job); trial_obj=TrialResult.model_validate(trial); cfg=JobConfig.model_validate(config)
    if (str(job_obj.id)!=start['job_id'] or str(trial_obj.id)!=start['trial_id']
        or str(trial_obj.config.job_id)!=start['job_id'] or trial_obj.trial_name!=start['trial_name']
        or trial_obj.config.trial_name!=start['trial_name'] or str(trial_obj.config.trials_dir)!=start['job_dir']
        or trial_obj.task_name!='planar/installed-role-smoke-v2' or len(cfg.agents)!=1 or len(cfg.tasks)!=1
        or trial_obj.config.agent!=cfg.agents[0] or trial_obj.config.task!=cfg.tasks[0]
        or trial_obj.config.environment!=cfg.environment or trial_obj.config.verifier!=cfg.verifier
        or getattr(trial_obj.task_id,'path',None)!=cfg.tasks[0].path): raise ValueError('native identity mismatch')
    if job_obj.trial_results and (len(job_obj.trial_results)!=1 or job_obj.trial_results[0]!=trial_obj): raise ValueError('native job results mismatch')
    stats=job.get('stats',{})
    if type(job.get('n_total_trials')) is not int or job['n_total_trials']!=1 or any(type(stats.get(k)) is not int or stats[k]!=v for k,v in (('n_completed_trials',1),('n_errored_trials',0),('n_running_trials',0),('n_pending_trials',0),('n_cancelled_trials',0),('n_retries',0))): raise ValueError('native terminal state ambiguous')
    if trial.get('step_results','missing') is not None or trial.get('exception_info','missing') is not None or trial.get('verifier_environment_mode')!='separate' or trial.get('reward_valid') is not True: raise ValueError('native verifier shape invalid')
    rewards=(trial.get('verifier_result') or {}).get('rewards')
    if not isinstance(rewards,dict) or set(rewards)!={'reward'} or type(rewards['reward']) not in (int,float) or rewards['reward'] not in (0,1): raise ValueError('native reward invalid')
    times=[]
    for key in ('agent_execution','verifier'):
        item=trial.get(key)
        if not isinstance(item,dict): raise ValueError('native timing missing')
        try:
            begin=datetime.fromisoformat(item['started_at'].replace('Z','+00:00')); end=datetime.fromisoformat(item['finished_at'].replace('Z','+00:00'))
            if begin.tzinfo is None or end.tzinfo is None or end<begin: raise ValueError()
        except (KeyError,TypeError,ValueError,AttributeError): raise ValueError('native timing invalid') from None
        times.append((begin,end))
    if times[0][1]>times[1][0]: raise ValueError('native timing order invalid')
    evals=stats.get('evals')
    if not isinstance(evals,dict) or len(evals)!=1: raise ValueError('native job grade missing')
    entry=next(iter(evals.values())); scores=entry.get('reward_stats',{}).get('reward',{})
    if type(entry.get('n_trials')) is not int or entry['n_trials']!=1 or not isinstance(scores,dict) or len(scores)!=1: raise ValueError('native job grade invalid')
    score,names=next(iter(scores.items()))
    if float(score)!=rewards['reward'] or names!=[start['trial_name']]: raise ValueError('native job reward mismatch')
    return rewards['reward']


def live_cleanup(evidence, trial_name, gate, *, run=subprocess.run):
    """Recheck exact native resources and producer cleanup; fail closed."""
    evidence=Path(evidence); eid=evidence.name; root=launch.reviews_root().resolve(strict=True)
    if not re.fullmatch(r'planar-t044-[0-9a-f]{32}',eid) or not re.fullmatch(r'[A-Za-z0-9_-]+',trial_name): raise ValueError('invalid execution identity')
    def obj(name): return json.loads(read_safe(evidence/name,root),object_pairs_hook=unique)
    if (evidence/'recovery-required').exists() or (evidence/'recovery-required').is_symlink(): raise ValueError('recovery pending')
    for name in ('launcher-terminal.json','watchdog-terminal.json'):
        row=obj(name)
        if row.get('execution_id')!=eid or row.get('status')!='completed' or type(row.get('return_code')) is not int or row['return_code']!=0: raise ValueError('supervisor terminal missing')
    proc=obj('harbor-process.json'); pid=proc.get('pid')
    if proc.get('execution_id')!=eid or type(pid) is not int or pid<=1: raise ValueError('native process identity missing')
    try: os.killpg(pid,0)
    except ProcessLookupError: pass
    except PermissionError: raise ValueError('native process group unknown') from None
    else: raise ValueError('native process group active')
    if obj('planar-terminal.json')!={'execution_id':eid,'status':'shell_completed','return_code':0} or obj('planar-cleanup.json')!={'execution_id':eid,'paths':['/tmp/codex-secrets','/installed-agent/codex-home'],'status':'passed'}: raise ValueError('guest cleanup unproven')
    for name in ('agent-compose-up.json','verifier-compose-up.json'):
        if obj(name)!={'execution_id':eid,'command':['up','--detach','--wait','--no-build','--pull','never']}: raise ValueError('native startup missing')
    network=obj('verifier-network.json')
    if (set(network)!={'execution_id','container_id','network_mode','image_id'} or network['execution_id']!=eid or network['network_mode']!='none' or network['image_id']!=gate['verifier_image_id'] or not re.fullmatch(r'[0-9a-f]{12,64}',network['container_id'])): raise ValueError('verifier isolation unproven')
    names={(eid+'-'+trial_name).lower()+'__env',(eid+'-'+trial_name).lower()+'__verifier__trial'}
    container=obj('planar-container.json')
    if (set(container)!={'execution_id','id','image_id','compose_project'} or container['execution_id']!=eid
            or container['image_id']!=gate['image_id'] or container['compose_project']!=(eid+'-'+trial_name).lower()+'__env'
            or not isinstance(container['id'],str) or not re.fullmatch(r'[0-9a-f]{12,64}',container['id'])):
        raise ValueError('agent container provenance mismatch')
    registry=evidence/'projects'
    if registry.is_symlink() or not registry.is_dir(): raise ValueError('project registry missing')
    found=set()
    for path in registry.iterdir():
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink!=1: raise ValueError('unsafe project registry')
        row=json.loads(read_safe(path,root),object_pairs_hook=unique); name=row.get('compose_project')
        if set(row)!={'execution_id','compose_project'} or row['execution_id']!=eid or name not in names or name in found or path.name!=digest(name.encode())+'.json': raise ValueError('project registry mismatch')
        found.add(name)
    if found!=names: raise ValueError('project registry incomplete')
    for name in sorted(names):
        for cmd in (['container','ls','-aq'],['network','ls','-q'],['volume','ls','-q']):
            result=run(['docker',*cmd,'--filter','label=com.docker.compose.project='+name],capture_output=True,text=True,timeout=15)
            if result.returncode or result.stdout.strip(): raise ValueError('owned resources remain or unknown')
    census=retained_b_census.check(launch.ROOT,eid,evidence)
    if type(census.get('matching_commands')) is not int or census['matching_commands']!=0 or type(census.get('unresolved')) is not int or census['unresolved']!=0: raise ValueError('process census unresolved')
    return {'execution_id':eid,'registered_projects':sorted(found),'native_group':'absent','matching_commands':0,'unresolved':0}


def artifact_digest(root):
    root=Path(root)
    if root.is_symlink() or not root.is_dir(): raise ValueError('verifier artifact tree missing')
    entries=[]; total=0
    for path in sorted(root.rglob('*')):
        if path.is_symlink() or not (path.is_file() or path.is_dir()): raise ValueError('unsafe verifier artifact')
        if path.is_file():
            if path.stat().st_nlink != 1 or path.stat().st_size > 4*1024*1024 or len(entries) >= 1024: raise ValueError('verifier artifact exceeds bound')
            data=path.read_bytes(); total+=len(data)
            if total>64*1024*1024: raise ValueError('verifier artifact tree exceeds bound')
            entries.append({'path':path.relative_to(root).as_posix(),'size':len(data),'sha256':digest(data)})
    if not entries: raise ValueError('verifier artifacts missing')
    return digest(canonical(entries))


def derive(evidence, start):
    """Derive a closed reviewable identity from native producer files."""
    evidence=Path(evidence); start=Path(start); root=launch.reviews_root().resolve(strict=True)
    if evidence.is_symlink() or evidence.resolve(strict=True).parent!=launch.jobs_root().resolve(strict=True): raise ValueError('unsafe evidence root')
    def raw(path): return read_safe(path, root)
    def obj(path): return json.loads(raw(path),object_pairs_hook=unique)
    entry=obj(start); eid=evidence.name
    if (entry.get('case')!='installed-role-smoke-v2' or entry.get('execution_id')!=eid
        or entry.get('status')!='awaiting-independent-bound-raw-audit' or start.name!=eid+'.start.json'):
        raise ValueError('account start mismatch')
    gate_path=safe_path(entry['gate_path'],root); gate_raw=raw(gate_path); gate=obj(gate_path)
    if digest(gate_raw)!=entry['gate_sha256'] or canonical(gate)!=canonical(entry['gate_authority']) or gate.get('case')!='installed-role-smoke-v2' or gate.get('execution_id')!=eid: raise ValueError('gate identity mismatch')
    launcher=obj(evidence/'launcher.json')
    for key in ('case','case_sha256','candidate_sha256','implementation_sha256','configuration_sha256','image_id','verifier_image_id'):
        if launcher.get(key)!=gate.get(key): raise ValueError('launcher and gate mismatch')
    case=Path(launcher['prerequisites']['case_read_root']); candidate=Path(launcher['prerequisites']['package_read_root'])
    if case.is_symlink() or candidate.is_symlink() or launch.case_inventory(case)!=gate['case_sha256'] or launch.source_digest(launch.CASES['installed-role-smoke-v2'])!=gate['implementation_sha256']:
        raise ValueError('case or implementation identity changed')
    from candidate import inventory
    if inventory(candidate).get('sha256')!=gate['candidate_sha256']: raise ValueError('candidate identity changed')
    config_path=evidence/'job-config.json'; config_raw=raw(config_path); config=json.loads(config_raw,object_pairs_hook=unique)
    if digest(canonical(config))!=gate.get('effective_configuration_sha256'): raise ValueError('effective configuration mismatch')
    native=obj(evidence/'native-trial-start.json'); job_dir=evidence/eid; name=native.get('trial_name')
    if (set(native)!={'job_id','trial_id','trial_name','job_dir'} or native['job_dir']!=str(job_dir)
        or not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',name)):
        raise ValueError('native start identity mismatch')
    if JobConfig.model_validate_json(config_raw)!=JobConfig.model_validate_json(raw(job_dir/'config.json')): raise ValueError('native configuration drift')
    results=list(job_dir.glob('*/result.json'))
    if len(results)!=1 or results[0].parent.name!=name: raise ValueError('native trial inventory ambiguous')
    job_raw=raw(job_dir/'result.json'); trial_raw=raw(results[0])
    job=json.loads(job_raw,object_pairs_hook=unique); trial=json.loads(trial_raw,object_pairs_hook=unique)
    reward=native_shape(job,trial,config,native)
    status_raw=raw(results[0].parent/'verifier/status.json'); reward_raw=raw(results[0].parent/'verifier/reward.txt')
    status=json.loads(status_raw,object_pairs_hook=unique)
    if (not isinstance(status,dict) or status.get('status') not in ('pass','behavioral_failure','incomplete','infrastructure_error')
        or reward_raw != (b'1\n' if reward==1 else b'0\n') or (status['status']=='pass')!=(reward==1)):
        raise ValueError('verifier result mismatch')
    artifacts = artifact_digest(results[0].parent/'artifacts/workspace/home')
    cleanup=live_cleanup(evidence,name,gate)
    if artifact_digest(results[0].parent/'artifacts/workspace/home') != artifacts: raise ValueError('verifier artifacts changed during cleanup audit')
    return {'schema':'installed-role-release-evidence-v1','case':'installed-role-smoke-v2','execution_id':eid,
            'gate_sha256':entry['gate_sha256'],'config_sha256':digest(canonical(config)),
            'job_result_sha256':digest(job_raw),'trial_result_sha256':digest(trial_raw),
            'status_sha256':digest(status_raw),'reward_sha256':digest(reward_raw),'artifacts_sha256':artifacts,
            'job_id':native['job_id'],'trial_id':native['trial_id'],'trial_name':name,
            'verifier_status':status['status'],'reward':reward,'cleanup':cleanup}


def _review(raw, evidence):
    review=json.loads(raw,object_pairs_hook=unique)
    fields={'schema','decision','independent_review','reviewer','reviewed_at','evidence_sha256','execution_id'}
    if not isinstance(review,dict) or set(review)!=fields or review['schema']!='installed-role-release-review-v1' or review['decision']!='release-account' or review['independent_review'] is not True:
        raise ValueError('release review malformed')
    if not isinstance(review['reviewer'],str) or not review['reviewer'].strip() or review['execution_id']!=evidence['execution_id'] or review['evidence_sha256']!=digest(canonical(evidence)):
        raise ValueError('release review binding mismatch')
    try:
        if datetime.fromisoformat(review['reviewed_at']).tzinfo is None: raise ValueError()
    except (TypeError,ValueError): raise ValueError('release review time invalid') from None
    return review


def validate_published(start, marker_path, marker):
    try:
        import codex_run
        start=Path(start); marker_path=Path(marker_path); records=start.parent
        if codex_run._ACTIVE_ADMISSION.get()!=records.resolve(): return False
        if set(marker)!={'schema','execution_id','review_path','review_sha256','evidence_sha256'} or marker['schema']!='installed-role-release-marker-v1' or marker_path!=records/(marker['execution_id']+'.resolved.json'):
            return False
        closed=records/(marker['execution_id']+'.closed.json')
        if closed.exists() or closed.is_symlink() or marker_path.is_symlink(): return False
        root=launch.reviews_root().resolve(strict=True)
        if read_safe(marker_path,root)!=canonical(marker)+b'\n': return False
        review=safe_path(marker['review_path'],root)
        if review.is_relative_to(launch.jobs_root().resolve()): return False
        review_raw=read_safe(review,root)
        if digest(review_raw)!=marker['review_sha256']: return False
        evidence=derive(launch.jobs_root()/marker['execution_id'],start)
        if marker['evidence_sha256']!=digest(canonical(evidence)): return False
        _review(review_raw,evidence)
        return True
    except (OSError,ValueError,TypeError,KeyError,AttributeError,subprocess.SubprocessError): return False


def publish(evidence, review):
    """Publish a previously independently reviewed exact producer disposition."""
    import codex_run
    evidence=Path(evidence); root=launch.reviews_root().resolve(strict=True)
    review=safe_path(str(review),root)
    if review.is_relative_to(launch.jobs_root().resolve()): raise ValueError('review inside job evidence')
    review_raw=read_safe(review,root)
    with codex_run.admission_scope() as records:
        start=records/(evidence.name+'.start.json'); marker_path=records/(evidence.name+'.resolved.json')
        if marker_path.exists() or marker_path.is_symlink() or (records/(evidence.name+'.closed.json')).exists(): raise ValueError('conflicting account marker')
        derived=derive(evidence,start); _review(review_raw,derived)
        marker={'schema':'installed-role-release-marker-v1','execution_id':evidence.name,'review_path':str(review),
                'review_sha256':digest(review_raw),'evidence_sha256':digest(canonical(derived))}
        fd=os.open(marker_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as output: output.write(canonical(marker)+b'\n'); output.flush(); os.fsync(output.fileno())
        directory=os.open(records,os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(directory)
        finally: os.close(directory)
        return marker
