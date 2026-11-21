"""Closed, model-free gate binding for the installed-role source preparation.

Validation alone authorizes nothing. The launcher remains disabled until this
is coupled to durable admission, runtime rechecks and reviewed release.
"""
from datetime import datetime, timezone
import hashlib
import json
import re


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode()


def expected(snapshot, execution_id, expiry, effective_config):
    if not re.fullmatch(r'planar-t044-[0-9a-f]{32}', execution_id or ''):
        raise ValueError('invalid execution identity')
    try:
        deadline = datetime.fromisoformat(expiry)
        if deadline.tzinfo is None: raise ValueError()
    except (ValueError, TypeError):
        raise ValueError('invalid expiry') from None
    if snapshot.get('case') != 'installed-role-smoke-v2': raise ValueError('wrong case')
    prerequisites = snapshot['prerequisites']
    budget = prerequisites['budgets_seconds']
    if (type(budget['job']) is not int or not 1 <= budget['job'] <= 1500
            or budget['agent'] != 600 or budget['verifier'] != 60
            or budget['job'] < budget['agent'] + budget['verifier']):
        raise ValueError('invalid finite caps')
    effective_hash = hashlib.sha256(canonical(effective_config)).hexdigest()
    if (prerequisites.get('reserved_execution_id') != execution_id or prerequisites.get('absolute_deadline') != expiry
            or prerequisites.get('effective_configuration_sha256') != effective_hash
            or not isinstance(prerequisites.get('account_scope_id'), str)):
        raise ValueError('reservation or effective configuration mismatch')
    if not re.fullmatch(r'sha256:[0-9a-f]{64}', snapshot.get('verifier_image_id') or ''):
        raise ValueError('independently reviewed verifier image is required')
    if snapshot.get('host') == 'claude':
        # A gate for one host never validates for the other: the schema differs.
        import smoke_claude
        return {'schema': 'installed-role-gate-claude-v1', 'verdict': 'approve', 'max_attempts': 1,
                'case': snapshot['case'], 'execution_id': execution_id, 'expires_at': expiry,
                'candidate_sha256': snapshot['candidate_sha256'], 'case_sha256': snapshot['case_sha256'],
                'implementation_sha256': snapshot['implementation_sha256'],
                'configuration_sha256': snapshot['configuration_sha256'],
                'effective_configuration_sha256': effective_hash,
                'account_scope_id': prerequisites['account_scope_id'],
                'fixture_manifest_sha256': prerequisites['fixture']['manifest_sha256'],
                'selection_context': prerequisites['selection_context'],
                'image_id': snapshot['image_id'],
                'verifier_image_id': snapshot['verifier_image_id'],
                'harbor_version': snapshot['harbor_version'], 'host': 'claude', 'claude_version': snapshot['claude_version'],
                'model': smoke_claude.MODEL, 'effort': smoke_claude.EFFORT, 'auth_route': smoke_claude.AUTH_ROUTE,
                'budgets_seconds': budget}
    return {'schema': 'installed-role-gate-v1', 'verdict': 'approve', 'max_attempts': 1,
            'case': snapshot['case'], 'execution_id': execution_id, 'expires_at': expiry,
            'candidate_sha256': snapshot['candidate_sha256'], 'case_sha256': snapshot['case_sha256'],
            'implementation_sha256': snapshot['implementation_sha256'],
            'configuration_sha256': snapshot['configuration_sha256'],
            'effective_configuration_sha256': effective_hash,
            'account_scope_id': prerequisites['account_scope_id'],
            'fixture_manifest_sha256': prerequisites['fixture']['manifest_sha256'],
            'selection_context': prerequisites['selection_context'],
            'image_id': snapshot['image_id'],
            'verifier_image_id': snapshot['verifier_image_id'],
            'harbor_version': snapshot['harbor_version'], 'codex_version': snapshot['codex_version'],
            'model': 'gpt-6.1-terra', 'effort': 'medium', 'budgets_seconds': budget}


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
    """Hold shared admission through the caller's work, after a durable start.

    The caller must derive `binding` from the freshly validated snapshot and
    effective configuration. No authentication is resolved by this helper.
    This is not wired to live execution while the runtime and release are
    incomplete.
    """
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
                data = {'case': binding['case'], 'execution_id': binding['execution_id'],
                        'gate_sha256': hashlib.sha256(raw).hexdigest(), 'gate_path': str(review), 'gate_authority': gate,
                        'status': 'awaiting-independent-bound-raw-audit'}
                fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, 'wb') as output:
                    output.write(canonical(data) + b'\n'); output.flush(); os.fsync(output.fileno())
                directory = os.open(records, os.O_RDONLY | os.O_DIRECTORY)
                try: os.fsync(directory)
                finally: os.close(directory)
                if read_safe(review, reviews) != raw: raise ValueError('gate changed after admission')
                validate(gate, binding, min_seconds=675)
                yield marker
        finally:
            sys.path.remove(str(launch.EVALS / 'planar/experiments'))
    return held()


def verify_runtime(evidence, case, candidate):
    """Recheck frozen admission before native setup or dispatch, without auth."""
    import json
    from pathlib import Path
    import launch
    from retained_b_early_evidence import read_safe, safe_path
    from terminal_failure_schema import unique
    evidence, case, candidate = Path(evidence), Path(case), Path(candidate)
    root = launch.reviews_root().resolve(strict=True)
    if evidence.is_symlink() or evidence.resolve(strict=True).parent != launch.jobs_root().resolve(strict=True): raise ValueError('unsafe runtime evidence')
    def obj(path): return json.loads(read_safe(path,root),object_pairs_hook=unique)
    launcher = obj(evidence/'launcher.json'); config = obj(evidence/'job-config.json')
    pre = launcher['prerequisites']; eid = evidence.name
    if launcher.get('case') != 'installed-role-smoke-v2' or launcher.get('execution_id') != eid: raise ValueError('runtime launcher identity mismatch')
    records = Path(pre['account_scope_id'])/'records'; start = records/(eid+'.start.json')
    admission = obj(start); gate_path = safe_path(admission['gate_path'],root); raw=read_safe(gate_path,root)
    gate = json.loads(raw,object_pairs_hook=unique)
    if admission.get('case') != 'installed-role-smoke-v2' or admission.get('execution_id') != eid or admission.get('gate_sha256') != hashlib.sha256(raw).hexdigest() or canonical(admission.get('gate_authority')) != canonical(gate):
        raise ValueError('runtime admission mismatch')
    if (records/(eid+'.closed.json')).exists() or (records/(eid+'.resolved.json')).exists(): raise ValueError('runtime admission already released')
    snapshot=launch.plan('installed-role-smoke-v2',candidate_root=candidate,case_root=case,
        trial_deadline=pre['budgets_seconds']['job'],effort='medium',execution_id=eid,absolute_deadline=pre['absolute_deadline'],runtime_recheck=True,host=pre.get('host','codex'))
    # A runtime recheck needs enough time for agent, verifier and cleanup, not
    # the entire original preflight budget again.
    binding=expected_runtime(snapshot,eid,pre['absolute_deadline'],config)
    validate(gate,binding,min_seconds=675)
    if canonical(snapshot['prerequisites']['selection_context']) != canonical(pre['selection_context']): raise ValueError('runtime selection context changed')
    return binding


def expected_runtime(snapshot, execution_id, expiry, effective_config):
    """Build the binding without requiring the original whole-job remainder."""
    return expected(snapshot, execution_id, expiry, effective_config)
