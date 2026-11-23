"""Closed gate binding for one cross-host handoff row, after `installed_role_gate.py`.

Validation alone authorizes nothing. A one-use gate names the row and binds the
inputs below; `admit` holds the shared account admission, consumes the gate
once and records a durable start before any credential is resolved.
"""
from datetime import datetime, timezone
import hashlib
import json
import re

CASE = 'cross-host-handoff'
JOB_SECONDS = 3600
STEP_SECONDS = 1200
VERIFIER_SECONDS = 300
RUNTIME_MIN_SECONDS = 900
STEPS = ('source', 'target')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def configuration_defects(config, row):
    """The closed JobConfig of F1: verification on, no resume, no error-policy override, no mounts, one agent."""
    out = []
    agents = config.get('agents') if isinstance(config, dict) else None
    if not isinstance(agents, list) or len(agents) != 1:
        return ['exactly one agent']
    agent = agents[0]
    if agent.get('import_path') != 'handoff_agent:HandoffAgent': out.append('agent import path')
    if agent.get('kwargs') != {'row': row}: out.append('agent kwargs')
    if agent.get('resume_trajectory') is not False: out.append('resume_trajectory')
    if agent.get('load_trajectory') is not None: out.append('load_trajectory')
    if agent.get('override_error_policy'): out.append('agent override_error_policy')
    if config.get('override_error_policy'): out.append('override_error_policy')
    if (config.get('verifier') or {}).get('disable') is not False: out.append('verifier.disable')
    environment = config.get('environment') or {}
    if environment.get('kwargs') != {'auto_mounting': False} or environment.get('mounts') or environment.get('mounts_json'): out.append('mounts')
    if config.get('n_attempts') != 1 or (config.get('retry') or {}).get('max_retries') != 0: out.append('retries')
    return out


def task_defects(task):
    """The task side of F1: exactly the two steps, the source's `min_reward` and the caps."""
    steps = task.steps or []
    out = []
    if [step.name for step in steps] != list(STEPS): out.append('step names')
    if not steps or steps[0].min_reward != 1: out.append('source min_reward')
    if len(steps) > 1 and steps[1].min_reward is not None and steps[1].min_reward != 0: out.append('target min_reward')
    if any(step.agent.timeout_sec != STEP_SECONDS or step.verifier.timeout_sec != VERIFIER_SECONDS for step in steps): out.append('step caps')
    if task.agent.timeout_sec != STEP_SECONDS or task.verifier.timeout_sec != VERIFIER_SECONDS: out.append('task caps')
    return out


def killed_codes(case):
    import handoff_agent
    return tuple(handoff_agent.load_handoff_module(case, 'source_outcome').KILLED_RETURN_CODES)


def expected(snapshot, execution_id, expiry, effective_config):
    if not re.fullmatch(r'planar-t044-[0-9a-f]{32}', execution_id or ''):
        raise ValueError('invalid execution identity')
    try:
        deadline = datetime.fromisoformat(expiry)
        if deadline.tzinfo is None: raise ValueError()
    except (ValueError, TypeError):
        raise ValueError('invalid expiry') from None
    if snapshot.get('case') != CASE: raise ValueError('wrong case')
    prerequisites = snapshot['prerequisites']
    budget = prerequisites['budgets_seconds']
    if (budget.get('job') != JOB_SECONDS or type(budget['job']) is not int or budget.get('agent') != STEP_SECONDS
            or budget.get('verifier') != VERIFIER_SECONDS or budget.get('step_agent') != [STEP_SECONDS, STEP_SECONDS]
            or budget.get('step_verifier') != [VERIFIER_SECONDS, VERIFIER_SECONDS] or budget.get('sessions') != 2):
        raise ValueError('invalid finite caps')
    effective_hash = hashlib.sha256(canonical(effective_config)).hexdigest()
    if (prerequisites.get('reserved_execution_id') != execution_id or prerequisites.get('absolute_deadline') != expiry
            or prerequisites.get('effective_configuration_sha256') != effective_hash
            or not isinstance(prerequisites.get('account_scope_id'), str)):
        raise ValueError('reservation or effective configuration mismatch')
    for key in ('image_id', 'verifier_image_id'):
        if not re.fullmatch(r'sha256:[0-9a-f]{64}', snapshot.get(key) or ''):
            raise ValueError('independently reviewed image identities are required')
    if snapshot['image_id'] == snapshot['verifier_image_id']:
        raise ValueError('agent and verifier images must differ')
    if configuration_defects(effective_config, snapshot['row']):
        raise ValueError('configuration is not the closed configuration')
    if tuple(snapshot.get('killed_return_codes') or ()) == ():
        raise ValueError('KILLED_RETURN_CODES is unbound; no SIGKILL row can be declared')
    return {'schema': 'handoff-gate-v1', 'verdict': 'approve', 'max_attempts': 1,
            'case': CASE, 'row': snapshot['row'], 'execution_id': execution_id, 'expires_at': expiry,
            'candidate_sha256': snapshot['candidate_sha256'], 'case_sha256': snapshot['case_sha256'],
            'implementation_sha256': snapshot['implementation_sha256'],
            'configuration_sha256': snapshot['configuration_sha256'],
            'effective_configuration_sha256': effective_hash,
            'account_scope_id': prerequisites['account_scope_id'],
            'fixture_manifest_sha256': prerequisites['fixture']['manifest_sha256'],
            'selection_context': prerequisites['selection_context'],
            'image_id': snapshot['image_id'], 'verifier_image_id': snapshot['verifier_image_id'],
            'harbor_version': snapshot['harbor_version'], 'claude_version': snapshot['claude_version'],
            'codex_version': snapshot['codex_version'], 'models': snapshot['models'], 'efforts': snapshot['efforts'],
            'steps': list(snapshot['steps']), 'source_min_reward': snapshot['source_min_reward'],
            'killed_return_codes': list(snapshot['killed_return_codes']),
            'closed_configuration': snapshot['closed_configuration'],
            'budgets_seconds': budget}


def validate(gate, binding, now=None, min_seconds=None):
    if not isinstance(gate, dict) or canonical(gate) != canonical(binding):
        raise ValueError('gate binding mismatch')
    now = now or datetime.now(timezone.utc)
    deadline = datetime.fromisoformat(binding['expires_at'])
    required = binding['budgets_seconds']['job'] if min_seconds is None else min_seconds
    if type(required) is not int or required < 1 or (deadline - now).total_seconds() < required:
        raise ValueError('gate lacks remaining job budget')
    return hashlib.sha256(canonical(gate)).hexdigest()


def admit(review_path, binding, snapshot):
    """Hold shared admission through the caller's work, after a durable start. No credential is resolved here."""
    from contextlib import contextmanager
    import os
    from pathlib import Path
    import sys
    import launch
    from retained_b_early_evidence import read_safe, safe_path
    from terminal_failure_schema import unique

    @contextmanager
    def held():
        sys.path.insert(0, str(launch.EVALS / 'planar/experiments'))
        try:
            import codex_run
            with codex_run.admission_scope() as records:
                if str(records.parent) != binding['account_scope_id']: raise ValueError('account scope mismatch')
                if codex_run.shared_pending(records): raise RuntimeError('shared account admission blocked')
                reviews = launch.reviews_root().resolve(strict=True)
                review = safe_path(str(review_path), reviews)
                if review.is_relative_to(launch.jobs_root().resolve()):
                    raise ValueError('review cannot be inside job evidence')
                raw = read_safe(review, reviews)
                gate = json.loads(raw, object_pairs_hook=unique)
                validate(gate, binding)
                if snapshot['prerequisites']['selection_context'] != binding['selection_context']:
                    raise ValueError('selection context mismatch')
                launch.consume_review_once(review, reviews / 'harbor-t044-consumed', reviewed_bytes=raw,
                                           expected_context=binding['selection_context'])
                marker = records / (binding['execution_id'] + '.start.json')
                data = {'case': binding['case'], 'execution_id': binding['execution_id'], 'row': binding['row'],
                        'gate_sha256': hashlib.sha256(raw).hexdigest(), 'gate_path': str(review), 'gate_authority': gate,
                        'status': 'awaiting-independent-bound-raw-audit'}
                fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, 'wb') as output:
                    output.write(canonical(data) + b'\n'); output.flush(); os.fsync(output.fileno())
                directory = os.open(records, os.O_RDONLY | os.O_DIRECTORY)
                try: os.fsync(directory)
                finally: os.close(directory)
                if read_safe(review, reviews) != raw: raise ValueError('gate changed after admission')
                validate(gate, binding, min_seconds=RUNTIME_MIN_SECONDS)
                yield marker
        finally:
            sys.path.remove(str(launch.EVALS / 'planar/experiments'))
    return held()


def verify_runtime(evidence, case, candidate):
    """Recheck frozen admission before native setup or dispatch, without authentication."""
    from pathlib import Path
    import launch
    from retained_b_early_evidence import read_safe, safe_path
    from terminal_failure_schema import unique
    evidence, case, candidate = Path(evidence), Path(case), Path(candidate)
    root = launch.reviews_root().resolve(strict=True)
    if evidence.is_symlink() or evidence.resolve(strict=True).parent != launch.jobs_root().resolve(strict=True): raise ValueError('unsafe runtime evidence')
    def obj(path): return json.loads(read_safe(path, root), object_pairs_hook=unique)
    launcher = obj(evidence / 'launcher.json'); config = obj(evidence / 'job-config.json')
    pre = launcher['prerequisites']; eid = evidence.name
    if launcher.get('case') != CASE or launcher.get('execution_id') != eid or not isinstance(launcher.get('row'), str): raise ValueError('runtime launcher identity mismatch')
    records = Path(pre['account_scope_id']) / 'records'; start = records / (eid + '.start.json')
    admission = obj(start); gate_path = safe_path(admission['gate_path'], root); raw = read_safe(gate_path, root)
    gate = json.loads(raw, object_pairs_hook=unique)
    if (admission.get('case') != CASE or admission.get('execution_id') != eid or admission.get('row') != launcher['row']
            or admission.get('gate_sha256') != hashlib.sha256(raw).hexdigest() or canonical(admission.get('gate_authority')) != canonical(gate)):
        raise ValueError('runtime admission mismatch')
    if (records / (eid + '.closed.json')).exists() or (records / (eid + '.resolved.json')).exists(): raise ValueError('runtime admission already released')
    snapshot = launch.plan(CASE, candidate_root=candidate, case_root=case, trial_deadline=JOB_SECONDS, effort='medium', execution_id=eid,
                           absolute_deadline=pre['absolute_deadline'], runtime_recheck=True, host='handoff', row=launcher['row'])
    binding = expected_runtime(snapshot, eid, pre['absolute_deadline'], config)
    validate(gate, binding, min_seconds=RUNTIME_MIN_SECONDS)
    if canonical(snapshot['prerequisites']['selection_context']) != canonical(pre['selection_context']): raise ValueError('runtime selection context changed')
    return binding


def expected_runtime(snapshot, execution_id, expiry, effective_config):
    """The binding without requiring the original whole-job remainder."""
    return expected(snapshot, execution_id, expiry, effective_config)
