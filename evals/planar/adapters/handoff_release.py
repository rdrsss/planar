"""Closed account release for one cross-host handoff row, after `installed_role_release.py`.

A disposition never changes a behavioural grade. Publication and consumption
re-read the reviewed evidence and the current cleanup under the shared lock.
A row refused before its target CLI, a launch record marked synthetic, a missing
step log or a credential found in retained evidence all fail closed.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from datetime import datetime

from harbor.models.job.config import JobConfig
import launch
from retained_b_early_evidence import read_safe, safe_path
from terminal_failure_schema import unique

CASE = 'cross-host-handoff'
STEPS = ('source', 'target')
CLEANUP_PATHS_CODEX = ['/tmp/codex-secrets', '/installed-agent/codex-home']


def canonical(obj): return json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()
def digest(raw): return hashlib.sha256(raw).hexdigest()


def _cleanup_paths(host):
    if host == 'claude':
        import smoke_claude
        return smoke_claude.CLEANUP_PATHS
    return CLEANUP_PATHS_CODEX


def check_step_logs(logs, host):
    """What a step host's selector selects: Claude session `.jsonl` files; Codex `codex.txt` and a rollout."""
    logs = Path(logs)
    if logs.is_symlink() or not logs.is_dir(): raise ValueError('step logs missing')
    for item in logs.rglob('*'):
        if item.is_symlink() or not (item.is_file() or item.is_dir()): raise ValueError('unsafe step log entry')
    if host == 'claude':
        if (logs / 'codex.txt').exists() or any((logs / 'sessions').glob('20*')): raise ValueError('step logs belong to the other host')
        found = [path for path in (logs / 'sessions/projects').rglob('*.jsonl') if path.is_file()] if (logs / 'sessions/projects').is_dir() else []
        if not found: raise ValueError('Claude step logs hold no session')
    elif host == 'codex':
        if (logs / 'sessions/projects').exists(): raise ValueError('step logs belong to the other host')
        rollouts = [path for path in (logs / 'sessions').rglob('rollout-*.jsonl') if path.is_file()] if (logs / 'sessions').is_dir() else []
        if not (logs / 'codex.txt').is_file() or not rollouts: raise ValueError('Codex step logs hold no stream or rollout')
    else:
        raise ValueError('unknown host')


def live_cleanup(evidence, trial_name, gate, *, run=subprocess.run):
    """Recheck exact native resources and both steps' cleanup; fail closed."""
    evidence = Path(evidence); eid = evidence.name; root = launch.reviews_root().resolve(strict=True)
    if not re.fullmatch(r'planar-t044-[0-9a-f]{32}', eid) or not re.fullmatch(r'[A-Za-z0-9_-]+', trial_name): raise ValueError('invalid execution identity')
    def obj(name): return json.loads(read_safe(evidence / name, root), object_pairs_hook=unique)
    if (evidence / 'recovery-required').exists() or (evidence / 'recovery-required').is_symlink(): raise ValueError('recovery pending')
    for name in ('launcher-terminal.json', 'watchdog-terminal.json'):
        row = obj(name)
        if row.get('execution_id') != eid or row.get('status') != 'completed' or type(row.get('return_code')) is not int or row['return_code'] != 0: raise ValueError('supervisor terminal missing')
    proc = obj('harbor-process.json'); pid = proc.get('pid')
    if proc.get('execution_id') != eid or type(pid) is not int or pid <= 1: raise ValueError('native process identity missing')
    try: os.killpg(pid, 0)
    except ProcessLookupError: pass
    except PermissionError: raise ValueError('native process group unknown') from None
    else: raise ValueError('native process group active')
    launcher = obj('launcher.json')
    rows = json.loads((Path(launcher['prerequisites']['case_read_root']) / 'rows.json').read_text())
    entry = rows[launcher['row']]
    for step in STEPS:
        host = entry[step]
        cleanup = obj(step + '-planar-cleanup.json')
        if cleanup != {'execution_id': eid, 'paths': _cleanup_paths(host), 'status': 'passed'}: raise ValueError('guest cleanup unproven for the ' + step + ' step')
        launch_record = obj(step + '-planar-launch.json')
        if launch_record.get('synthetic') is not None: raise ValueError('a synthetic launch record can never be released')
        terminal = obj(step + '-planar-terminal.json')
        if terminal.get('execution_id') != eid or terminal.get('status') not in ('shell_completed', 'error_or_cancelled'): raise ValueError('step terminal record missing')
    up = {'execution_id': eid, 'command': ['up', '--detach', '--wait', '--no-build', '--pull', 'never']}
    for name in ('agent-compose-up.json', 'verifier-compose-up-source.json', 'verifier-compose-up-target.json'):
        if obj(name) != up: raise ValueError('native startup missing')
    for step in STEPS:
        network = obj('verifier-network-' + step + '.json')
        if (set(network) != {'execution_id', 'container_id', 'network_mode', 'image_id', 'step'} or network['execution_id'] != eid or network['network_mode'] != 'none'
                or network['step'] != step or network['image_id'] != gate['verifier_image_id'] or not re.fullmatch(r'[0-9a-f]{12,64}', network['container_id'])):
            raise ValueError('verifier isolation unproven for the ' + step + ' step')
    base = (eid + '-' + trial_name).lower()
    names = {base + '__env', base + '__verifier__source', base + '__verifier__target'}
    for step in STEPS:
        container = obj(step + '-planar-container.json')
        if (set(container) != {'execution_id', 'id', 'image_id', 'compose_project'} or container['execution_id'] != eid or container['image_id'] != gate['image_id']
                or container['compose_project'] != base + '__env' or not isinstance(container['id'], str) or not re.fullmatch(r'[0-9a-f]{12,64}', container['id'])):
            raise ValueError('agent container provenance mismatch')
    if obj('source-planar-container.json')['id'] != obj('target-planar-container.json')['id']: raise ValueError('the steps did not share one container')
    registry = evidence / 'projects'
    if registry.is_symlink() or not registry.is_dir(): raise ValueError('project registry missing')
    found = set()
    for path in registry.iterdir():
        if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1: raise ValueError('unsafe project registry')
        row = json.loads(read_safe(path, root), object_pairs_hook=unique); name = row.get('compose_project')
        if set(row) != {'execution_id', 'compose_project'} or row['execution_id'] != eid or name not in names or name in found or path.name != digest(name.encode()) + '.json': raise ValueError('project registry mismatch')
        found.add(name)
    if found != names: raise ValueError('project registry incomplete')
    for name in sorted(names):
        for cmd in (['container', 'ls', '-aq'], ['network', 'ls', '-q'], ['volume', 'ls', '-q']):
            result = run(['docker', *cmd, '--filter', 'label=com.docker.compose.project=' + name], capture_output=True, text=True, timeout=15)
            if result.returncode or result.stdout.strip(): raise ValueError('owned resources remain or unknown')
    return {'execution_id': eid, 'registered_projects': sorted(found), 'native_group': 'absent', 'resources': 'absent'}


def derive(evidence, start, *, published=False):
    """Derive a closed reviewable identity from native producer files; fail closed on anything missing."""
    evidence = Path(evidence); start = Path(start); root = launch.reviews_root().resolve(strict=True)
    if evidence.is_symlink() or evidence.resolve(strict=True).parent != launch.jobs_root().resolve(strict=True): raise ValueError('unsafe evidence root')
    def raw(path): return read_safe(path, root)
    def obj(path): return json.loads(raw(path), object_pairs_hook=unique)
    start_raw = raw(start); entry = json.loads(start_raw, object_pairs_hook=unique); eid = evidence.name
    if entry.get('case') != CASE or entry.get('execution_id') != eid or entry.get('status') != 'awaiting-independent-bound-raw-audit' or start.name != eid + '.start.json':
        raise ValueError('account start mismatch')
    gate_path = safe_path(entry['gate_path'], root); gate_raw = raw(gate_path); gate = obj(gate_path)
    if digest(gate_raw) != entry['gate_sha256'] or canonical(gate) != canonical(entry['gate_authority']) or gate.get('case') != CASE or gate.get('execution_id') != eid:
        raise ValueError('gate identity mismatch')
    launcher = obj(evidence / 'launcher.json')
    for key in ('case', 'case_sha256', 'candidate_sha256', 'implementation_sha256', 'configuration_sha256', 'image_id', 'verifier_image_id', 'row'):
        if launcher.get(key) != gate.get(key): raise ValueError('launcher and gate mismatch')
    row = launcher['row']
    case = Path(launcher['prerequisites']['case_read_root']); candidate = Path(launcher['prerequisites']['package_read_root'])
    if case.is_symlink() or candidate.is_symlink() or launch.case_inventory(case) != gate['case_sha256']: raise ValueError('case or implementation identity changed')
    if not published and launch.source_digest(launch.CASES[CASE]) != gate['implementation_sha256']: raise ValueError('implementation identity changed')
    from candidate import inventory
    if inventory(candidate).get('sha256') != gate['candidate_sha256']: raise ValueError('candidate identity changed')
    config_path = evidence / 'job-config.json'; config_raw = raw(config_path); config = json.loads(config_raw, object_pairs_hook=unique)
    if digest(canonical(config)) != gate.get('effective_configuration_sha256'): raise ValueError('effective configuration mismatch')
    rows = json.loads((case / 'rows.json').read_text()); entry_row = rows[row]
    from handoff_agent import load_handoff_module
    outcome_module = load_handoff_module(case, 'source_outcome')
    if not outcome_module.KILLED_RETURN_CODES or list(outcome_module.KILLED_RETURN_CODES) != gate.get('killed_return_codes'): raise ValueError('killed return codes unbound or changed')
    native = obj(evidence / 'native-trial-start.json'); job_dir = evidence / eid; name = native.get('trial_name')
    if (set(native) != {'job_id', 'trial_id', 'trial_name', 'job_dir'} or native['job_dir'] != str(job_dir) or not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', name)):
        raise ValueError('native start identity mismatch')
    if JobConfig.model_validate_json(config_raw) != JobConfig.model_validate_json(raw(job_dir / 'config.json')): raise ValueError('native configuration drift')
    results = list(job_dir.glob('*/result.json'))
    if len(results) != 1 or results[0].parent.name != name: raise ValueError('native trial inventory ambiguous')
    job_raw = raw(job_dir / 'result.json'); trial_raw = raw(results[0])
    # The handoff records of both steps.
    handoff = evidence / 'handoff'
    for need in ('step-source.json', 'source-outcome.json', 'source-credential-scan.json', 'target-start.json', 'step-target.json', 'source-stream.txt'):
        if not (handoff / need).is_file() or (handoff / need).is_symlink(): raise ValueError('handoff record missing: ' + need)
    if (handoff / 'target-refused.json').exists() or (handoff / 'target-refused.json').is_symlink(): raise ValueError('the target was refused before its CLI')
    outcome = obj(handoff / 'source-outcome.json')
    if outcome.get('declared') is not True or outcome.get('stimulus') != entry_row['stimulus'] or outcome.get('row') != row: raise ValueError('source stop was not declared')
    if obj(handoff / 'source-credential-scan.json').get('status') != 'absent': raise ValueError('source credential scan is not absent')
    for step in STEPS:
        launch_record = obj(evidence / (step + '-planar-launch.json'))
        if launch_record.get('synthetic') is not None: raise ValueError('a synthetic launch record can never be released')
        check_step_logs(handoff / 'logs' / step, entry_row[step])
    scan = obj(evidence / 'credential-scan.json')
    if (scan.get('execution_id') != eid or scan.get('status') != 'absent' or scan.get('credentials') != {'claude': 'absent', 'codex': 'absent'}
            or type(scan.get('files_scanned')) is not int or scan['files_scanned'] < 1): raise ValueError('credential scan missing or not absent')
    cleanup = live_cleanup(evidence, name, gate)
    if raw(gate_path) != gate_raw or raw(start) != start_raw or raw(config_path) != config_raw or raw(job_dir / 'result.json') != job_raw or raw(results[0]) != trial_raw:
        raise ValueError('evidence changed during cleanup audit')
    return {'schema': 'handoff-release-evidence-v1', 'case': CASE, 'row': row, 'execution_id': eid, 'gate_sha256': entry['gate_sha256'],
            'config_sha256': digest(canonical(config)), 'job_result_sha256': digest(job_raw), 'trial_result_sha256': digest(trial_raw),
            'source_outcome_sha256': digest(canonical(outcome)), 'job_id': native['job_id'], 'trial_id': native['trial_id'], 'trial_name': name, 'cleanup': cleanup}


def _review(raw, evidence):
    review = json.loads(raw, object_pairs_hook=unique)
    fields = {'schema', 'decision', 'independent_review', 'reviewer', 'reviewed_at', 'evidence_sha256', 'execution_id'}
    if not isinstance(review, dict) or set(review) != fields or review['schema'] != 'handoff-release-review-v1' or review['decision'] != 'release-account' or review['independent_review'] is not True:
        raise ValueError('release review malformed')
    if not isinstance(review['reviewer'], str) or not review['reviewer'].strip() or review['execution_id'] != evidence['execution_id'] or review['evidence_sha256'] != digest(canonical(evidence)):
        raise ValueError('release review binding mismatch')
    try:
        if datetime.fromisoformat(review['reviewed_at']).tzinfo is None: raise ValueError()
    except (TypeError, ValueError): raise ValueError('release review time invalid') from None
    return review


def validate_published(start, marker_path, marker):
    try:
        import codex_run
        start = Path(start); marker_path = Path(marker_path); records = start.parent
        if codex_run._ACTIVE_ADMISSION.get() != records.resolve(): return False
        if set(marker) != {'schema', 'execution_id', 'review_path', 'review_sha256', 'evidence_sha256'} or marker['schema'] != 'handoff-release-marker-v1' or marker_path != records / (marker['execution_id'] + '.resolved.json'):
            return False
        closed = records / (marker['execution_id'] + '.closed.json')
        if closed.exists() or closed.is_symlink() or marker_path.is_symlink(): return False
        root = launch.reviews_root().resolve(strict=True)
        if read_safe(marker_path, root) != canonical(marker) + b'\n': return False
        review = safe_path(marker['review_path'], root)
        if review.is_relative_to(launch.jobs_root().resolve()): return False
        review_raw = read_safe(review, root)
        if digest(review_raw) != marker['review_sha256']: return False
        evidence = derive(launch.jobs_root() / marker['execution_id'], start, published=True)
        if marker['evidence_sha256'] != digest(canonical(evidence)): return False
        _review(review_raw, evidence)
        return True
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.SubprocessError): return False


def publish(evidence, review):
    """Publish a previously independently reviewed exact producer disposition."""
    import codex_run
    evidence = Path(evidence); root = launch.reviews_root().resolve(strict=True)
    review = safe_path(str(review), root)
    if review.is_relative_to(launch.jobs_root().resolve()): raise ValueError('review inside job evidence')
    review_raw = read_safe(review, root)
    with codex_run.admission_scope() as records:
        start = records / (evidence.name + '.start.json'); marker_path = records / (evidence.name + '.resolved.json')
        if marker_path.exists() or marker_path.is_symlink() or (records / (evidence.name + '.closed.json')).exists(): raise ValueError('conflicting account marker')
        derived = derive(evidence, start); _review(review_raw, derived)
        marker = {'schema': 'handoff-release-marker-v1', 'execution_id': evidence.name, 'review_path': str(review),
                  'review_sha256': digest(review_raw), 'evidence_sha256': digest(canonical(derived))}
        fd = os.open(marker_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as output: output.write(canonical(marker) + b'\n'); output.flush(); os.fsync(output.fileno())
        directory = os.open(records, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(directory)
        finally: os.close(directory)
        return marker
