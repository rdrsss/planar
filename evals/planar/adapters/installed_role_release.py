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
import lost_input_disposition
import retained_b_census
from retained_b_early_evidence import read_safe, safe_path
from terminal_failure_schema import unique


def canonical(obj): return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()
def digest(raw): return hashlib.sha256(raw).hexdigest()


# This disposition is for the independently audited corrected execution only.
INCOMPLETE_EXECUTION='planar-t044-e1b76476cbfc4b23b1853620afcd9695'
INCOMPLETE_SOURCE='469cceb001911dcd735cfaab6a28b46574f8d27bc8d19f3dfe7731ab1749cb6d'
INCOMPLETE_PINS={
    'gate':'e2af48206890e9aa8b467f771d8d600d79084a1558c882c0810dca17baf5e2b3',
    'job':'7c0fe2617cc563b32ddc1bf3ce3e0b390e140bf45c64415314bdc79df29b3086',
    'trial':'b5786dee6be10b783541de350ea7dd3acc3141000308bee64821fbad975e4a9b',
    'status':'45a5cc6a42f4f413a4416aa9c590fa1e5ee10507a90ecd3e1dde9e146ef1228e',
    'reward':'9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa',
    'manifest':'4cd6135a382b0d990a282891f70846147b40925fb4a6b727e8f5267034a8dd5d',
    'network':'4c5af8206d21e7cf71499dc64a620de0d374c962e15d2a053e1bac97a890389d',
}


# Independently audited subsequent export failure; the earlier binding remains valid.
CORRECTED_EXECUTION='planar-t044-3016e499f48e43adb6e1b518df7d514a'
CORRECTED_SOURCE='ca1e7b879424f5336e4c38db4781eeeb9604fd00d55907452f2a357fdc89975c'
CORRECTED_PINS={
    'gate':'02191020cc4d84e23f053de24bd9d7ec9f59e28788a2c4c60f97b16bd43d6e1e',
    'job':'efd1209d16bfcf721f4a9cb2f384ba13cde63dc74434348a436307c8a719cd9f',
    'trial':'cd25274454a968ea3e3ca1c567e0d7fd2a23fd4f52cf45ef3296c4132b02cab4',
    'status':'45a5cc6a42f4f413a4416aa9c590fa1e5ee10507a90ecd3e1dde9e146ef1228e',
    'reward':'9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa',
    'manifest':'4cd6135a382b0d990a282891f70846147b40925fb4a6b727e8f5267034a8dd5d',
    'network':'bfcc4708293aca934286b536780eb31cf8b0697975bd19bb05d7d2c8c71928f1',
}


# Claude-only: a trial that failed in agent setup before any model process. The
# audited execution, its source tree and its raw native files are pinned here.
SETUP_ERROR_EXECUTION='planar-t044-30ca50c411cb4dc39625039292252738'
SETUP_ERROR_SOURCE='84c846a9790d0601165b0178c92da21cc6ba63f40251f093f45b852d163d9132'
SETUP_ERROR_PINS={
    'gate':'661e5f2ebdb631bcc63c0ca28d70825751108e706b9d2c31f1a4f9763ae6849b',
    'job':'27ce9369e398da4ea0a01c7441cff4f1f3ce8347f8136bcfc3fbaf5bfd8b58fe',
    'trial':'b10238857e1840f39532e8a16af203086cfa4e90ccf56d84081b1b51c792d341',
    'manifest':'4cd6135a382b0d990a282891f70846147b40925fb4a6b727e8f5267034a8dd5d',
}


def incomplete_binding(eid):
    if eid == INCOMPLETE_EXECUTION: return INCOMPLETE_SOURCE, INCOMPLETE_PINS
    if eid == CORRECTED_EXECUTION: return CORRECTED_SOURCE, CORRECTED_PINS
    raise ValueError('incomplete execution mismatch')


def native_shape(job, trial, config, start, *, pregrade=False, setup_error=False):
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
    if pregrade and setup_error: raise ValueError('pregrade and setup error are exclusive')
    if type(job.get('n_total_trials')) is not int or job['n_total_trials']!=1 or any(type(stats.get(k)) is not int or stats[k]!=v for k,v in (('n_completed_trials',1),('n_errored_trials',1 if pregrade or setup_error else 0),('n_running_trials',0),('n_pending_trials',0),('n_cancelled_trials',0),('n_retries',0))): raise ValueError('native terminal state ambiguous')
    if pregrade:
        return pregrade_shape(job, trial, start)
    if setup_error:
        return setup_error_shape(job, trial, start)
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


def pregrade_shape(job, trial, start):
    exception=trial.get('exception_info')
    if (trial.get('step_results','missing') is not None or trial.get('verifier_result','missing') is not None
        or trial.get('reward_valid') is not False or trial.get('verifier_environment_mode')!='separate'
        or not isinstance(exception,dict) or exception.get('exception_type')!='RuntimeError'
        or exception.get('exception_message')!='verifier container is not network-disabled'):
        raise ValueError('pregrade exception shape invalid')
    trace=exception.get('exception_traceback')
    if not isinstance(trace,str) or not re.search(r'File "[^"\n]*/guarded_docker\.py", line [0-9]+, in start\n',trace) or "raise RuntimeError('verifier container is not network-disabled')" not in trace or not trace.rstrip().endswith('RuntimeError: verifier container is not network-disabled'):
        raise ValueError('pregrade exception origin invalid')
    def timestamp(value):
        try:
            dt=datetime.fromisoformat(value.replace('Z','+00:00'))
            if dt.tzinfo is None: raise ValueError()
            return dt
        except (TypeError,ValueError,AttributeError): raise ValueError('pregrade chronology invalid') from None
    try:
        times=[timestamp(trial['started_at']),timestamp(trial['agent_execution']['started_at']),timestamp(trial['agent_execution']['finished_at']),timestamp(trial['verifier']['started_at']),timestamp(trial['verifier']['finished_at']),timestamp(exception['occurred_at']),timestamp(trial['finished_at'])]
    except (KeyError,TypeError): raise ValueError('pregrade chronology missing') from None
    if times!=sorted(times): raise ValueError('pregrade chronology invalid')
    evals=job.get('stats',{}).get('evals')
    if not isinstance(evals,dict) or len(evals)!=1: raise ValueError('pregrade job evaluation ambiguous')
    row=next(iter(evals.values()))
    if (type(row.get('n_trials')) is not int or row['n_trials']!=0 or type(row.get('n_errors')) is not int or row['n_errors']!=1
        or row.get('reward_stats')!={} or row.get('metrics')!=[] or row.get('pass_at_k')!={}
        or row.get('exception_stats')!={'RuntimeError':[start['trial_name']]}): raise ValueError('pregrade job grade ambiguous')
    return None


def setup_error_shape(job, trial, start):
    """An ungraded Claude trial that failed in agent setup, before any model process."""
    exception=trial.get('exception_info')
    if (any(trial.get(key,'missing') is not None for key in ('agent_result','agent_execution','verifier','verifier_result','step_results'))
        or trial.get('reward_valid') is not False or trial.get('verifier_environment_mode')!='separate'
        or not isinstance(exception,dict) or exception.get('exception_type')!='NonZeroAgentExitCodeError'):
        raise ValueError('setup error shape invalid')
    message=exception.get('exception_message')
    if (not isinstance(message,str)
        or not message.startswith('Command failed (exit 1): python3 -c \'import sys,json; sys.path.insert(0,"/tmp/planar-installed-role/case")')
        or 'install_fixture.py' not in message or "'git'" not in message or "'init'" not in message):
        raise ValueError('setup error command invalid')
    trace=exception.get('exception_traceback')
    if (not isinstance(trace,str) or not re.search(r'File "[^"\n]*/smoke_claude\.py", line [0-9]+, in _install_installed_role_fixture\n',trace)
        or not re.search(r'in _setup_agent\n',trace)):
        raise ValueError('setup error origin invalid')
    def timestamp(value):
        try:
            dt=datetime.fromisoformat(value.replace('Z','+00:00'))
            if dt.tzinfo is None: raise ValueError()
            return dt
        except (TypeError,ValueError,AttributeError): raise ValueError('setup error chronology invalid') from None
    try:
        setup=trial['agent_setup']
        times=[timestamp(trial['started_at']),timestamp(setup['started_at']),timestamp(setup['finished_at']),timestamp(exception['occurred_at']),timestamp(trial['finished_at'])]
    except (KeyError,TypeError): raise ValueError('setup error chronology missing') from None
    if times!=sorted(times): raise ValueError('setup error chronology invalid')
    evals=job.get('stats',{}).get('evals')
    if not isinstance(evals,dict) or len(evals)!=1: raise ValueError('setup error job evaluation ambiguous')
    row=next(iter(evals.values()))
    if (type(row.get('n_trials')) is not int or row['n_trials']!=0 or type(row.get('n_errors')) is not int or row['n_errors']!=1
        or row.get('reward_stats')!={} or row.get('metrics')!=[] or row.get('pass_at_k')!={}
        or row.get('exception_stats')!={'NonZeroAgentExitCodeError':[start['trial_name']]}): raise ValueError('setup error job grade ambiguous')
    return None


def historical_digest(source):
    """Rehash frozen inputs without importing or executing historical code."""
    scratch=(launch.project_dir()/'scratch').resolve(strict=True)
    source=Path(source)
    if source.is_symlink() or not source.is_absolute() or not source.resolve(strict=True).is_relative_to(scratch) or source.resolve()!=source:
        raise ValueError('unsafe historical source')
    evals=source/'evals'; case=evals/'planar/cases/installed-role-smoke-v2'
    paths=[evals/'pyproject.toml',evals/'uv.lock',evals/'README.md',evals/'planar/README.md',evals/'planar/experiments/codex_run.py']
    for directory in (evals/'planar/adapters',case):
        if directory.is_symlink() or not directory.is_dir(): raise ValueError('historical source missing')
        for path in directory.rglob('*'):
            if '__pycache__' in path.parts: continue
            if path.is_symlink() or not (path.is_dir() or path.is_file()): raise ValueError('unsafe historical source')
            if path.is_file(): paths.append(path)
    records=[]
    for path in sorted(paths):
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink!=1 or path.resolve()!=path: raise ValueError('unsafe historical input')
        records.append((path.relative_to(source).as_posix(),digest(path.read_bytes())))
    return digest(json.dumps(records,separators=(',',':')).encode())


def launcher_host(launcher):
    """The host recorded by the launcher; a record without one is the Codex host."""
    host=(launcher.get('prerequisites') or {}).get('host','codex')
    if host not in ('codex','claude'): raise ValueError('unsupported launcher host')
    return host


def live_cleanup(evidence, trial_name, gate, *, pregrade=False, setup_error=False, run=subprocess.run):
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
    claude=launcher_host(obj('launcher.json'))=='claude'
    if setup_error:
        # No model process ran: the guest never reached its terminal, cleanup or verifier steps.
        if pregrade or not claude: raise ValueError('setup error disposition is Claude-only')
        for name in ('planar-terminal.json','planar-cleanup.json','verifier-compose-up.json','verifier-network.json'):
            if (evidence/name).exists() or (evidence/name).is_symlink(): raise ValueError('unexpected receipt after setup error')
    else:
        if claude:
            import smoke_claude
            cleanup_paths=smoke_claude.CLEANUP_PATHS
        else: cleanup_paths=['/tmp/codex-secrets','/installed-agent/codex-home']
        if obj('planar-terminal.json')!={'execution_id':eid,'status':'shell_completed','return_code':0} or obj('planar-cleanup.json')!={'execution_id':eid,'paths':cleanup_paths,'status':'passed'}: raise ValueError('guest cleanup unproven')
    for name in ('agent-compose-up.json',) if setup_error else ('agent-compose-up.json','verifier-compose-up.json'):
        if obj(name)!={'execution_id':eid,'command':['up','--detach','--wait','--no-build','--pull','never']}: raise ValueError('native startup missing')
    network_path=evidence/'verifier-network.json'
    if setup_error: pass
    elif pregrade:
        if network_path.exists() or network_path.is_symlink(): raise ValueError('unexpected verifier network receipt')
    else:
        network=obj('verifier-network.json')
        if (set(network)!={'execution_id','container_id','network_mode','image_id'} or network['execution_id']!=eid or network['network_mode']!='none' or network['image_id']!=gate['verifier_image_id'] or not re.fullmatch(r'[0-9a-f]{12,64}',network['container_id'])): raise ValueError('verifier isolation unproven')
    names={(eid+'-'+trial_name).lower()+'__env'}
    if not setup_error: names.add((eid+'-'+trial_name).lower()+'__verifier__trial')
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


def derive(evidence, start, *, historical_source=None, variant=None, published=False):
    """Derive a closed reviewable identity from native producer files.

    ``published`` is set only when re-verifying an already published release: the
    recorded gate, launcher and frozen historical source are the authority, not the
    current settings or source digests, which may have changed since release.
    """
    evidence=Path(evidence); start=Path(start); root=launch.reviews_root().resolve(strict=True)
    if evidence.is_symlink() or evidence.resolve(strict=True).parent!=launch.jobs_root().resolve(strict=True): raise ValueError('unsafe evidence root')
    def raw(path): return read_safe(path, root)
    def obj(path): return json.loads(raw(path),object_pairs_hook=unique)
    start_raw=raw(start); entry=json.loads(start_raw,object_pairs_hook=unique); eid=evidence.name
    if (entry.get('case')!='installed-role-smoke-v2' or entry.get('execution_id')!=eid
        or entry.get('status')!='awaiting-independent-bound-raw-audit' or start.name!=eid+'.start.json'):
        raise ValueError('account start mismatch')
    gate_path=safe_path(entry['gate_path'],root); gate_raw=raw(gate_path); gate=obj(gate_path)
    if digest(gate_raw)!=entry['gate_sha256'] or canonical(gate)!=canonical(entry['gate_authority']) or gate.get('case')!='installed-role-smoke-v2' or gate.get('execution_id')!=eid: raise ValueError('gate identity mismatch')
    launcher=obj(evidence/'launcher.json')
    for key in ('case','case_sha256','candidate_sha256','implementation_sha256','configuration_sha256','image_id','verifier_image_id'):
        if launcher.get(key)!=gate.get(key): raise ValueError('launcher and gate mismatch')
    case=lost_input_disposition.read_root(eid,'case',launcher['prerequisites']['case_read_root'],gate['case_sha256'])
    candidate=lost_input_disposition.read_root(eid,'candidate',launcher['prerequisites']['package_read_root'],gate['candidate_sha256'])
    host=launcher_host(launcher)
    if host=='claude' and (historical_source is not None or variant is not None) and not (variant=='claude-setup-error-v1' and historical_source is not None):
        raise ValueError('historical dispositions are Codex-only')
    if variant not in (None,'incomplete-export-v1','claude-setup-error-v1') or (variant is not None and historical_source is None): raise ValueError('invalid disposition variant')
    if variant=='claude-setup-error-v1' and host!='claude': raise ValueError('setup error disposition is Claude-only')
    incomplete=variant=='incomplete-export-v1'
    setup_error=variant=='claude-setup-error-v1'
    pregrade=historical_source is not None and not incomplete and not setup_error
    historical=historical_source is not None
    if historical: implementation=historical_digest(historical_source)
    elif published: implementation=gate['implementation_sha256']
    else: implementation=launch.source_digest(launch.CASES['installed-role-smoke-v2'])
    if historical:
        if setup_error:
            if eid!=SETUP_ERROR_EXECUTION: raise ValueError('setup error execution mismatch')
            expected_source=SETUP_ERROR_SOURCE
        else: expected_source=incomplete_binding(eid)[0] if incomplete else 'c5e4d8649c3629dc2852c8146efdfc8db3045764e8d99cfcff2fb988b7f25313'
        if implementation!=expected_source: raise ValueError('historical implementation mismatch')
        consumed=root/'harbor-t044-consumed'/digest(canonical(gate))
        if raw(consumed)!=b'reserved\n': raise ValueError('gate consumption missing')
    if case.is_symlink() or candidate.is_symlink() or launch.case_inventory(case)!=gate['case_sha256'] or implementation!=gate['implementation_sha256']:
        raise ValueError('case or implementation identity changed')
    from candidate import inventory
    if inventory(candidate).get('sha256')!=gate['candidate_sha256']: raise ValueError('candidate identity changed')
    config_path=evidence/'job-config.json'; config_raw=raw(config_path); config=json.loads(config_raw,object_pairs_hook=unique)
    if digest(canonical(config))!=gate.get('effective_configuration_sha256'): raise ValueError('effective configuration mismatch')
    if historical:
        import installed_role_gate
        pre=launcher['prerequisites']
        if (set(entry)!={'case','execution_id','gate_sha256','gate_path','gate_authority','status'}
            or start.parent.name!='records' or str(start.parent.parent)!=gate.get('account_scope_id')
            or (not published and gate.get('selection_context')!=launch.context().identity())
            or pre.get('selection_context')!=gate.get('selection_context')
            or installed_role_gate.expected(launcher,eid,pre['absolute_deadline'],config)!=gate):
            raise ValueError('pregrade original gate scope mismatch')
    native=obj(evidence/'native-trial-start.json'); job_dir=evidence/eid; name=native.get('trial_name')
    if (set(native)!={'job_id','trial_id','trial_name','job_dir'} or native['job_dir']!=str(job_dir)
        or not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_-]+',name)):
        raise ValueError('native start identity mismatch')
    if JobConfig.model_validate_json(config_raw)!=JobConfig.model_validate_json(raw(job_dir/'config.json')): raise ValueError('native configuration drift')
    results=list(job_dir.glob('*/result.json'))
    if len(results)!=1 or results[0].parent.name!=name: raise ValueError('native trial inventory ambiguous')
    job_raw=raw(job_dir/'result.json'); trial_raw=raw(results[0])
    job=json.loads(job_raw,object_pairs_hook=unique); trial=json.loads(trial_raw,object_pairs_hook=unique)
    reward=native_shape(job,trial,config,native,pregrade=pregrade,setup_error=setup_error)
    if setup_error:
        trial_dir=results[0].parent; verifier_dir=trial_dir/'verifier'
        if verifier_dir.is_symlink() or (verifier_dir.exists() and (not verifier_dir.is_dir() or any(verifier_dir.iterdir()))): raise ValueError('unexpected verifier receipt')
        artifact_root=trial_dir/'artifacts'; home=artifact_root/'workspace/home'
        manifest_raw=raw(artifact_root/'manifest.json')
        manifest=json.loads(manifest_raw,object_pairs_hook=unique)
        if manifest!=[
            {'source':'/logs/artifacts','destination':'artifacts/logs/artifacts','type':'directory','status':'ok','service':None,'exclude':[]},
            {'source':'/workspace/home','destination':'artifacts/workspace/home','type':'directory','status':'failed','service':None,'exclude':[]}]:
            raise ValueError('setup error export manifest mismatch')
        def empty_tree():
            if artifact_root.is_symlink() or not artifact_root.is_dir(): raise ValueError('setup error export tree ambiguous')
            paths=list(artifact_root.rglob('*'))
            expected={'manifest.json','workspace','workspace/home','logs','logs/artifacts'}
            if ({path.relative_to(artifact_root).as_posix() for path in paths}!=expected
                or any(path.is_symlink() for path in paths)
                or any(not (artifact_root/name).is_dir() for name in expected-{'manifest.json'})
                or any(home.iterdir())): raise ValueError('setup error export tree ambiguous')
        empty_tree()
        pins={'gate':digest(gate_raw),'job':digest(job_raw),'trial':digest(trial_raw),'manifest':digest(manifest_raw)}
        if pins!=SETUP_ERROR_PINS: raise ValueError('setup error raw evidence mismatch')
        scan=obj(evidence/'credential-scan.json')
        if (set(scan)!={'execution_id','status','files_scanned'} or scan['execution_id']!=eid or scan['status']!='absent'
            or type(scan['files_scanned']) is not int or scan['files_scanned']<1): raise ValueError('credential scan missing or not absent')
        cleanup=live_cleanup(evidence,name,gate,setup_error=True)
        empty_tree()
        if (raw(artifact_root/'manifest.json')!=manifest_raw or raw(gate_path)!=gate_raw or raw(start)!=start_raw or raw(config_path)!=config_raw
            or raw(job_dir/'result.json')!=job_raw or raw(results[0])!=trial_raw
            or historical_digest(historical_source)!=implementation):
            raise ValueError('setup error evidence changed during cleanup audit')
        return {'schema':'installed-role-claude-setup-error-release-evidence-v1','host':'claude','case':'installed-role-smoke-v2','execution_id':eid,
                'gate_sha256':entry['gate_sha256'],'start_sha256':digest(raw(start)),'historical_source':str(historical_source),
                'implementation_sha256':implementation,'config_sha256':digest(canonical(config)),
                'job_result_sha256':pins['job'],'trial_result_sha256':pins['trial'],'manifest_sha256':pins['manifest'],
                'job_id':native['job_id'],'trial_id':native['trial_id'],'trial_name':name,'cleanup':cleanup}
    if pregrade:
        verifier_dir=results[0].parent/'verifier'
        if verifier_dir.is_symlink(): raise ValueError('unsafe verifier directory')
        for path in (verifier_dir/'status.json',verifier_dir/'reward.txt',verifier_dir/'reward.json'):
            if path.exists() or path.is_symlink(): raise ValueError('unexpected verifier grade receipt')
        cleanup=live_cleanup(evidence,name,gate,pregrade=True)
        return {'schema':'installed-role-pregrade-release-evidence-v1','case':'installed-role-smoke-v2','execution_id':eid,
                'gate_sha256':entry['gate_sha256'],'start_sha256':digest(raw(start)),'historical_source':str(historical_source),'implementation_sha256':implementation,
                'config_sha256':digest(canonical(config)),'job_result_sha256':digest(job_raw),'trial_result_sha256':digest(trial_raw),
                'job_id':native['job_id'],'trial_id':native['trial_id'],'trial_name':name,'cleanup':cleanup}
    status_raw=raw(results[0].parent/'verifier/status.json'); reward_raw=raw(results[0].parent/'verifier/reward.txt')
    status=json.loads(status_raw,object_pairs_hook=unique)
    if (not isinstance(status,dict) or status.get('status') not in ('pass','behavioral_failure','incomplete','infrastructure_error')
        or reward_raw != (b'1\n' if reward==1 else b'0\n') or (status['status']=='pass')!=(reward==1)):
        raise ValueError('verifier result mismatch')
    if incomplete:
        if reward!=0: raise ValueError('incomplete execution mismatch')
        expected_status={'full_test_s69':'pending','new_live_execution':True,
            'reason':"[Errno 2] No such file or directory: '/workspace/home/_planar_host/initial-receipt.json'",
            'status':'incomplete','verifier_sha256':'8ff461546ceeb0927c7833b7379e74390fa338a6f5119217db9ce49be6363a34',
            'verifier_version':'installed-role-verifier-v1'}
        if status!=expected_status or reward_raw!=b'0\n': raise ValueError('incomplete verifier mismatch')
        artifact_root=results[0].parent/'artifacts'; home=artifact_root/'workspace/home'
        manifest_raw=raw(artifact_root/'manifest.json')
        manifest=json.loads(manifest_raw,object_pairs_hook=unique)
        if manifest!=[
            {'source':'/logs/artifacts','destination':'artifacts/logs/artifacts','type':'directory','status':'ok','service':None,'exclude':[]},
            {'source':'/workspace/home','destination':'artifacts/workspace/home','type':'directory','status':'failed','service':None,'exclude':[]}]:
            raise ValueError('incomplete export manifest mismatch')
        def empty_home():
            if artifact_root.is_symlink() or not artifact_root.is_dir(): raise ValueError('incomplete export tree ambiguous')
            paths=list(artifact_root.rglob('*'))
            expected={'manifest.json','workspace','workspace/home','logs','logs/artifacts'}
            if ({path.relative_to(artifact_root).as_posix() for path in paths}!=expected
                or any(path.is_symlink() for path in paths)
                or any(not (artifact_root/name).is_dir() for name in expected-{'manifest.json'})
                or any(home.iterdir())): raise ValueError('incomplete export tree ambiguous')
        empty_home()
        network_raw=raw(evidence/'verifier-network.json')
        pins={'gate':digest(gate_raw),'job':digest(job_raw),'trial':digest(trial_raw),'status':digest(status_raw),
              'reward':digest(reward_raw),'manifest':digest(manifest_raw),'network':digest(network_raw)}
        if pins!=incomplete_binding(eid)[1]: raise ValueError('incomplete raw evidence mismatch')
        cleanup=live_cleanup(evidence,name,gate)
        empty_home()
        if (raw(artifact_root/'manifest.json')!=manifest_raw or raw(evidence/'verifier-network.json')!=network_raw
            or raw(gate_path)!=gate_raw or raw(start)!=start_raw or raw(config_path)!=config_raw
            or raw(job_dir/'result.json')!=job_raw or raw(results[0])!=trial_raw
            or raw(results[0].parent/'verifier/status.json')!=status_raw
            or raw(results[0].parent/'verifier/reward.txt')!=reward_raw
            or historical_digest(historical_source)!=implementation):
            raise ValueError('incomplete evidence changed during cleanup audit')
        return {'schema':'installed-role-incomplete-export-release-evidence-v1','case':'installed-role-smoke-v2','execution_id':eid,
                'gate_sha256':entry['gate_sha256'],'start_sha256':digest(raw(start)),'historical_source':str(historical_source),
                'implementation_sha256':implementation,'config_sha256':digest(canonical(config)),
                'job_result_sha256':pins['job'],'trial_result_sha256':pins['trial'],'status_sha256':pins['status'],
                'reward_sha256':pins['reward'],'manifest_sha256':pins['manifest'],'network_sha256':pins['network'],
                'job_id':native['job_id'],'trial_id':native['trial_id'],'trial_name':name,
                'verifier_status':'incomplete','reward':0,'cleanup':cleanup}
    if host=='claude':
        scan=obj(evidence/'credential-scan.json')
        if (set(scan)!={'execution_id','status','files_scanned'} or scan['execution_id']!=eid or scan['status']!='absent'
            or type(scan['files_scanned']) is not int or scan['files_scanned']<1): raise ValueError('credential scan missing or not absent')
    artifacts = artifact_digest(results[0].parent/'artifacts/workspace/home')
    cleanup=live_cleanup(evidence,name,gate)
    if artifact_digest(results[0].parent/'artifacts/workspace/home') != artifacts: raise ValueError('verifier artifacts changed during cleanup audit')
    evidence_row={'schema':'installed-role-release-evidence-v1','case':'installed-role-smoke-v2','execution_id':eid,
            'gate_sha256':entry['gate_sha256'],'config_sha256':digest(canonical(config)),
            'job_result_sha256':digest(job_raw),'trial_result_sha256':digest(trial_raw),
            'status_sha256':digest(status_raw),'reward_sha256':digest(reward_raw),'artifacts_sha256':artifacts,
            'job_id':native['job_id'],'trial_id':native['trial_id'],'trial_name':name,
            'verifier_status':status['status'],'reward':reward,'cleanup':cleanup}
    if host=='claude': evidence_row['host']='claude'
    return evidence_row


def _review(raw, evidence):
    review=json.loads(raw,object_pairs_hook=unique)
    fields={'schema','decision','independent_review','reviewer','reviewed_at','evidence_sha256','execution_id'}
    if isinstance(review,dict) and review.get('variant') in ('pregrade-network-error-v1','incomplete-export-v1','claude-setup-error-v1'): fields |= {'variant','historical_source'}
    if not isinstance(review,dict) or set(review)!=fields or review['schema']!='installed-role-release-review-v1' or review['decision']!='release-account' or review['independent_review'] is not True:
        raise ValueError('release review malformed')
    if not isinstance(review['reviewer'],str) or not review['reviewer'].strip() or review['execution_id']!=evidence['execution_id'] or review['evidence_sha256']!=digest(canonical(evidence)):
        raise ValueError('release review binding mismatch')
    try:
        if datetime.fromisoformat(review['reviewed_at']).tzinfo is None: raise ValueError()
    except (TypeError,ValueError): raise ValueError('release review time invalid') from None
    if evidence.get('schema')=='installed-role-pregrade-release-evidence-v1':
        if review.get('variant')!='pregrade-network-error-v1' or review.get('historical_source')!=evidence['historical_source']: raise ValueError('pregrade selection mismatch')
    elif evidence.get('schema')=='installed-role-incomplete-export-release-evidence-v1':
        if review.get('variant')!='incomplete-export-v1' or review.get('historical_source')!=evidence['historical_source']: raise ValueError('incomplete selection mismatch')
    elif evidence.get('schema')=='installed-role-claude-setup-error-release-evidence-v1':
        if review.get('variant')!='claude-setup-error-v1' or review.get('historical_source')!=evidence['historical_source']: raise ValueError('setup error selection mismatch')
    elif 'variant' in review: raise ValueError('unexpected review variant')
    return review


def _selection(raw):
    review=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(review,dict): raise ValueError('release review malformed')
    if 'variant' not in review and 'historical_source' not in review: return None
    if review.get('variant') not in ('pregrade-network-error-v1','incomplete-export-v1','claude-setup-error-v1') or not isinstance(review.get('historical_source'),str): raise ValueError('invalid release selection')
    if review['variant'] in ('incomplete-export-v1','claude-setup-error-v1'): return {'historical_source':review['historical_source'],'variant':review['variant']}
    return review['historical_source']


def _selection_args(selection):
    if selection is None: return {}
    if isinstance(selection,dict): return selection
    return {'historical_source':selection}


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
        selection=_selection(review_raw)
        evidence=derive(launch.jobs_root()/marker['execution_id'],start,published=True,**_selection_args(selection))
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
        selection=_selection(review_raw)
        derived=derive(evidence,start,**_selection_args(selection)); _review(review_raw,derived)
        marker={'schema':'installed-role-release-marker-v1','execution_id':evidence.name,'review_path':str(review),
                'review_sha256':digest(review_raw),'evidence_sha256':digest(canonical(derived))}
        fd=os.open(marker_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        with os.fdopen(fd,'wb') as output: output.write(canonical(marker)+b'\n'); output.flush(); os.fsync(output.fileno())
        directory=os.open(records,os.O_RDONLY|os.O_DIRECTORY)
        try: os.fsync(directory)
        finally: os.close(directory)
        return marker
