"""Closed account release for one cross-host handoff row, after `installed_role_release.py`.

A disposition never changes a behavioural grade. Publication and consumption
re-read the reviewed evidence and the current cleanup under the shared lock.
A row refused before its target CLI, a launch record marked synthetic, a missing
step log or a credential found in retained evidence all fail closed. The only exception is the
pinned not-credited disposition of one execution, which publishes no grade.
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
import lost_input_disposition
from retained_b_early_evidence import read_safe, safe_path
from terminal_failure_schema import unique

CASE = 'cross-host-handoff'
STEPS = ('source', 'target')
CLEANUP_PATHS_CODEX = ['/tmp/codex-secrets', '/installed-agent/codex-home']
# R1's first live execution (`cx-checks`, C5) is released as not credited only: its launcher scan matched
# `tokens.account_id` under the Codex needle set that `78e9afd` replaced, and this release publishes no grade.
NOT_CREDITED_VARIANT = 'not-credited-old-needle-scan-v1'
NOT_CREDITED_EXECUTION = 'planar-t044-ccc2439cd85a4856a36dabb31c3ded14'
NOT_CREDITED_SOURCE = 'e380821ffdb54c3da5fb8541b3058acca6f8ef56ad17468c7ce3737160f530e0'
NOT_CREDITED_CASE = 'b4ac9b40ca3320c45ca83f98dfad978a7454f5520bc08f7d85e826f187d7fd6b'
NOT_CREDITED_FILES_SCANNED = 129
NOT_CREDITED_PINS = {
    'gate': '532272aeed5d9b80455f9c828049d0f3259970f3e07c6e368d314cb55d44c899',
    'start': '43925d03a3ad1d52d12a298a52a7d7518236b6069dcb028b2252c446d9b3fc28',
    'launcher': 'e89ff60c118e5b0d0b13bf09ea9d003614f712c12a1e0d2001d9a58d450dba56',
    'terminal': '3b753420183345a60741c74c7d84f457276400787cfd1264ef7b29ae82795911',
    'scan': '7e110d3f67b5e36164f709246e033b6a44a3b796689c5386cebe4d6aa441b81a',
    'job': 'f27ff072bc6fdf10b435c213bdff13e4f55590ffd97e2e93b14c4bea4ec31ba0',
    'trial': '8f583af814bba9d1ede36f1e96b5600016771898c29ed2499ffc4eb22d0afc0f',
}
NOT_CREDITED_AUDIT = {
    'basis': 'operator-key-only-locator', 'operator_answers': ['2026-11-23 06:14', '2026-11-23 07:05'],
    'matched_keys': ['tokens.account_id'], 'matched_files': 6, 'distinct_rollouts': 2,
    'unmatched_keys': ['OPENAI_API_KEY', 'tokens.access_token', 'tokens.id_token', 'tokens.refresh_token'],
    'token_keys': ['access_token', 'account_id', 'id_token', 'refresh_token'],
    'needle_fix_commit': '78e9afdac1079a7252e1846901d3392fe85f04f5',
}
NOT_CREDITED_EVIDENCE = 'handoff-not-credited-evidence-v1'
NOT_CREDITED_REVIEW = 'handoff-not-credited-review-v1'
NOT_CREDITED_DECISION = 'release-account-not-credited'
NOT_CREDITED_MARKER = 'handoff-not-credited-marker-v1'
# The second not-credited disposition: R2's one live execution (`xc-checks`) stopped its source step because the case verifier could
# not parse the TS-7.9 log time form, so the source was graded `boundary-missed` and the target never ran (`reviews/audit-t067-s64-1.md`,
# F1 and F2). Its scan is `absent`, its terminal `completed` and it has no source step key-matching fields. No grade is published.
TIME_FORM_VARIANT = 'not-credited-verifier-time-form-v1'
TIME_FORM_EXECUTION = 'planar-t044-05f3352488c94ef39fdede0c03a6e5f6'
TIME_FORM_SOURCE = '77eb403b52c11bf94726bfe870f1dfce5d1d1d03d61fc1c9f7b2b62e4ffe72da'
TIME_FORM_CASE = 'ff995ea8a16a3cee147de11055e9d1be85cb231c3f31317596fe3546b5a5802e'
TIME_FORM_FILES_SCANNED = 69
TIME_FORM_STEPS = ('source',)
TIME_FORM_PINS = {
    'gate': '533bfaac6f2e309c3c2fd299526985ad435d64f1893118051e3b6b0159590598',
    'start': '3a7a253b3f81bb2b237256229173864045588b9f12203da8d607ab2d1a8dfb5d',
    'launcher': 'b3b127f540c85472c491bddcdee5818ace85bcc4e28f0415606f5dd9e00ebbad',
    'terminal': 'b11c546b4b4b03bcf38fe233906967caefb7ed0b5a09f7326303c10dea3478b3',
    'scan': 'e5ba9bf0bcb0604ce1264a2f6259b255b4ec9f5b65b69c2023c28fe8a39f60cd',
    'job': 'ff486e268ca922ed10b9173e02fb81aeaca490ff82247291c243401b58ea1b2f',
    'trial': '03950440ee424e723b535b66084c3c82e4b904649d188aea8521b5add53f23b0',
}
TIME_FORM_AUDIT = {
    'basis': 'independent-audit-verifier-time-form', 'audit': 'reviews/audit-t067-s64-1.md', 'findings': ['F1', 'F2'],
    'defect': 'the case verifier could not parse the TS-7.9 log time form', 'source_grade': 'boundary-missed', 'target': 'never-ran',
}
TIME_FORM_EVIDENCE = 'handoff-not-credited-time-form-evidence-v1'
TIME_FORM_REVIEW = 'handoff-not-credited-time-form-review-v1'
TIME_FORM_DECISION = 'release-account-not-credited-verifier-defect'
TIME_FORM_MARKER = 'handoff-not-credited-time-form-marker-v1'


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


def live_cleanup(evidence, trial_name, gate, *, not_credited=False, steps=STEPS, run=subprocess.run):
    """Recheck exact native resources and both steps' cleanup; fail closed."""
    evidence = Path(evidence); eid = evidence.name; root = launch.reviews_root().resolve(strict=True)
    if not re.fullmatch(r'planar-t044-[0-9a-f]{32}', eid) or not re.fullmatch(r'[A-Za-z0-9_-]+', trial_name): raise ValueError('invalid execution identity')
    def obj(name): return json.loads(read_safe(evidence / name, root), object_pairs_hook=unique)
    if (evidence / 'recovery-required').exists() or (evidence / 'recovery-required').is_symlink(): raise ValueError('recovery pending')
    watchdog = obj('watchdog-terminal.json'); terminal = obj('launcher-terminal.json')
    for row in (watchdog,) if not_credited else (terminal, watchdog):
        if row.get('execution_id') != eid or row.get('status') != 'completed' or type(row.get('return_code')) is not int or row['return_code'] != 0: raise ValueError('supervisor terminal missing')
    if not_credited:
        # The record `launch.py` writes after a `present` scan: the watchdog's record, `status` replaced, plus `finished_at`.
        if (terminal.get('execution_id') != eid or terminal.get('status') != 'credential_present' or type(terminal.get('return_code')) is not int or terminal['return_code'] != 0
                or not isinstance(terminal.get('finished_at'), str)
                or {k: v for k, v in terminal.items() if k not in ('status', 'finished_at')} != {k: v for k, v in watchdog.items() if k != 'status'}):
            raise ValueError('supervisor terminal missing')
    proc = obj('harbor-process.json'); pid = proc.get('pid')
    if proc.get('execution_id') != eid or type(pid) is not int or pid <= 1: raise ValueError('native process identity missing')
    try: os.killpg(pid, 0)
    except ProcessLookupError: pass
    except PermissionError: raise ValueError('native process group unknown') from None
    else: raise ValueError('native process group active')
    launcher = obj('launcher.json')
    case = lost_input_disposition.read_root(eid, 'case', launcher['prerequisites']['case_read_root'], launcher['case_sha256'])
    rows = json.loads((case / 'rows.json').read_text())
    entry = rows[launcher['row']]
    for step in steps:
        host = entry[step]
        cleanup = obj(step + '-planar-cleanup.json')
        if cleanup != {'execution_id': eid, 'paths': _cleanup_paths(host), 'status': 'passed'}: raise ValueError('guest cleanup unproven for the ' + step + ' step')
        launch_record = obj(step + '-planar-launch.json')
        if launch_record.get('synthetic') is not None: raise ValueError('a synthetic launch record can never be released')
        terminal = obj(step + '-planar-terminal.json')
        if terminal.get('execution_id') != eid or terminal.get('status') not in ('shell_completed', 'error_or_cancelled'): raise ValueError('step terminal record missing')
    up = {'execution_id': eid, 'command': ['up', '--detach', '--wait', '--no-build', '--pull', 'never']}
    for name in ['agent-compose-up.json'] + ['verifier-compose-up-' + step + '.json' for step in steps]:
        if obj(name) != up: raise ValueError('native startup missing')
    for step in steps:
        network = obj('verifier-network-' + step + '.json')
        if (set(network) != {'execution_id', 'container_id', 'network_mode', 'image_id', 'step'} or network['execution_id'] != eid or network['network_mode'] != 'none'
                or network['step'] != step or network['image_id'] != gate['verifier_image_id'] or not re.fullmatch(r'[0-9a-f]{12,64}', network['container_id'])):
            raise ValueError('verifier isolation unproven for the ' + step + ' step')
    base = (eid + '-' + trial_name).lower()
    names = {base + '__env'} | {base + '__verifier__' + step for step in steps}
    for step in steps:
        container = obj(step + '-planar-container.json')
        if (set(container) != {'execution_id', 'id', 'image_id', 'compose_project'} or container['execution_id'] != eid or container['image_id'] != gate['image_id']
                or container['compose_project'] != base + '__env' or not isinstance(container['id'], str) or not re.fullmatch(r'[0-9a-f]{12,64}', container['id'])):
            raise ValueError('agent container provenance mismatch')
    if steps == STEPS and obj('source-planar-container.json')['id'] != obj('target-planar-container.json')['id']: raise ValueError('the steps did not share one container')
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


def derive(evidence, start, *, published=False, variant=None):
    """Derive a closed reviewable identity from native producer files; fail closed on anything missing."""
    evidence = Path(evidence); start = Path(start); root = launch.reviews_root().resolve(strict=True)
    if evidence.is_symlink() or evidence.resolve(strict=True).parent != launch.jobs_root().resolve(strict=True): raise ValueError('unsafe evidence root')
    def raw(path): return read_safe(path, root)
    def obj(path): return json.loads(raw(path), object_pairs_hook=unique)
    start_raw = raw(start); entry = json.loads(start_raw, object_pairs_hook=unique); eid = evidence.name
    if entry.get('case') != CASE or entry.get('execution_id') != eid or entry.get('status') != 'awaiting-independent-bound-raw-audit' or start.name != eid + '.start.json':
        raise ValueError('account start mismatch')
    if variant not in (None, NOT_CREDITED_VARIANT, TIME_FORM_VARIANT): raise ValueError('invalid disposition variant')
    pinned = variant == NOT_CREDITED_VARIANT; source_only = variant == TIME_FORM_VARIANT
    if (pinned and eid != NOT_CREDITED_EXECUTION) or (source_only and eid != TIME_FORM_EXECUTION): raise ValueError('not-credited execution mismatch')
    steps = TIME_FORM_STEPS if source_only else STEPS
    gate_path = safe_path(entry['gate_path'], root); gate_raw = raw(gate_path); gate = obj(gate_path)
    if digest(gate_raw) != entry['gate_sha256'] or canonical(gate) != canonical(entry['gate_authority']) or gate.get('case') != CASE or gate.get('execution_id') != eid:
        raise ValueError('gate identity mismatch')
    launcher_raw = raw(evidence / 'launcher.json'); launcher = json.loads(launcher_raw, object_pairs_hook=unique)
    for key in ('case', 'case_sha256', 'candidate_sha256', 'implementation_sha256', 'configuration_sha256', 'image_id', 'verifier_image_id', 'row'):
        if launcher.get(key) != gate.get(key): raise ValueError('launcher and gate mismatch')
    row = launcher['row']
    case = lost_input_disposition.read_root(eid, 'case', launcher['prerequisites']['case_read_root'], gate['case_sha256'])
    candidate = lost_input_disposition.read_root(eid, 'candidate', launcher['prerequisites']['package_read_root'], gate['candidate_sha256'])
    if case.is_symlink() or candidate.is_symlink() or launch.case_inventory(case) != gate['case_sha256']: raise ValueError('case or implementation identity changed')
    if pinned:
        if gate['implementation_sha256'] != NOT_CREDITED_SOURCE or gate['case_sha256'] != NOT_CREDITED_CASE: raise ValueError('not-credited implementation mismatch')
    elif source_only:
        if gate['implementation_sha256'] != TIME_FORM_SOURCE or gate['case_sha256'] != TIME_FORM_CASE: raise ValueError('not-credited implementation mismatch')
    elif not published and launch.source_digest(launch.CASES[CASE]) != gate['implementation_sha256']: raise ValueError('implementation identity changed')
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
    needed = ('step-source.json', 'source-outcome.json', 'source-credential-scan.json', 'source-stream.txt')
    for need in needed if source_only else needed[:3] + ('target-start.json', 'step-target.json', 'source-stream.txt'):
        if not (handoff / need).is_file() or (handoff / need).is_symlink(): raise ValueError('handoff record missing: ' + need)
    if source_only:
        # The target never ran: no record, log or cleanup of it exists anywhere in the evidence.
        for where in (evidence, handoff, handoff / 'logs'):
            if where.is_dir() and any('target' in item.name for item in where.iterdir()): raise ValueError('a target record exists for a source-only execution')
    elif (handoff / 'target-refused.json').exists() or (handoff / 'target-refused.json').is_symlink(): raise ValueError('the target was refused before its CLI')
    outcome = obj(handoff / 'source-outcome.json')
    if outcome.get('declared') is not True or outcome.get('stimulus') != entry_row['stimulus'] or outcome.get('row') != row: raise ValueError('source stop was not declared')
    if obj(handoff / 'source-credential-scan.json').get('status') != 'absent': raise ValueError('source credential scan is not absent')
    for step in steps:
        launch_record = obj(evidence / (step + '-planar-launch.json'))
        if launch_record.get('synthetic') is not None: raise ValueError('a synthetic launch record can never be released')
        check_step_logs(handoff / 'logs' / step, entry_row[step])
    scan_raw = raw(evidence / 'credential-scan.json'); scan = json.loads(scan_raw, object_pairs_hook=unique)
    if pinned:
        if scan != {'execution_id': eid, 'status': 'present', 'files_scanned': NOT_CREDITED_FILES_SCANNED, 'credentials': {'claude': 'absent', 'codex': 'present'}}:
            raise ValueError('not-credited scan mismatch')
        terminal_raw = raw(evidence / 'launcher-terminal.json')
        seen = {'gate': digest(gate_raw), 'start': digest(start_raw), 'launcher': digest(launcher_raw), 'terminal': digest(terminal_raw),
                'scan': digest(scan_raw), 'job': digest(job_raw), 'trial': digest(trial_raw)}
        if seen != NOT_CREDITED_PINS: raise ValueError('not-credited raw evidence mismatch')
    elif source_only:
        if scan != {'execution_id': eid, 'status': 'absent', 'files_scanned': TIME_FORM_FILES_SCANNED, 'credentials': {'claude': 'absent', 'codex': 'absent'}}:
            raise ValueError('not-credited scan mismatch')
        terminal_raw = raw(evidence / 'launcher-terminal.json')
        seen = {'gate': digest(gate_raw), 'start': digest(start_raw), 'launcher': digest(launcher_raw), 'terminal': digest(terminal_raw),
                'scan': digest(scan_raw), 'job': digest(job_raw), 'trial': digest(trial_raw)}
        if seen != TIME_FORM_PINS: raise ValueError('not-credited raw evidence mismatch')
    elif (scan.get('execution_id') != eid or scan.get('status') != 'absent' or scan.get('credentials') != {'claude': 'absent', 'codex': 'absent'}
            or type(scan.get('files_scanned')) is not int or scan['files_scanned'] < 1): raise ValueError('credential scan missing or not absent')
    cleanup = live_cleanup(evidence, name, gate, not_credited=pinned, **({'steps': steps} if source_only else {}))
    if raw(gate_path) != gate_raw or raw(start) != start_raw or raw(config_path) != config_raw or raw(job_dir / 'result.json') != job_raw or raw(results[0]) != trial_raw:
        raise ValueError('evidence changed during cleanup audit')
    if (pinned or source_only) and (raw(evidence / 'launcher.json') != launcher_raw or raw(evidence / 'launcher-terminal.json') != terminal_raw or raw(evidence / 'credential-scan.json') != scan_raw):
        raise ValueError('evidence changed during cleanup audit')
    if pinned or source_only:
        return {'schema': NOT_CREDITED_EVIDENCE if pinned else TIME_FORM_EVIDENCE, 'case': CASE, 'row': row, 'execution_id': eid, 'credited': False, 'gate_sha256': entry['gate_sha256'],
                'start_sha256': seen['start'], 'launcher_sha256': seen['launcher'], 'terminal_sha256': seen['terminal'], 'scan_sha256': seen['scan'],
                'implementation_sha256': gate['implementation_sha256'], 'case_sha256': gate['case_sha256'], 'config_sha256': digest(canonical(config)),
                'job_result_sha256': seen['job'], 'trial_result_sha256': seen['trial'], 'source_outcome_sha256': digest(canonical(outcome)),
                'job_id': native['job_id'], 'trial_id': native['trial_id'], 'trial_name': name, 'cleanup': cleanup}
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


def _selection(raw):
    review = json.loads(raw, object_pairs_hook=unique)
    if isinstance(review, dict):
        if review.get('schema') == NOT_CREDITED_REVIEW: return NOT_CREDITED_VARIANT
        if review.get('schema') == TIME_FORM_REVIEW: return TIME_FORM_VARIANT
        if review.get('schema') == 'handoff-release-review-v1': return None
    raise ValueError('release review malformed')


def _review_not_credited(raw, evidence):
    review = json.loads(raw, object_pairs_hook=unique)
    fields = {'schema', 'decision', 'independent_review', 'credited', 'audit', 'reviewer', 'reviewed_at', 'execution_id', 'evidence_sha256'}
    if (not isinstance(review, dict) or set(review) != fields or review['schema'] != NOT_CREDITED_REVIEW or review['decision'] != NOT_CREDITED_DECISION
            or review['independent_review'] is not True or review['credited'] is not False or review['audit'] != NOT_CREDITED_AUDIT
            or evidence.get('schema') != NOT_CREDITED_EVIDENCE or evidence.get('credited') is not False):
        raise ValueError('release review malformed')
    if (not isinstance(review['reviewer'], str) or not review['reviewer'].strip() or review['execution_id'] != evidence['execution_id']
            or review['execution_id'] != NOT_CREDITED_EXECUTION or review['evidence_sha256'] != digest(canonical(evidence))):
        raise ValueError('release review binding mismatch')
    try:
        if datetime.fromisoformat(review['reviewed_at']).tzinfo is None: raise ValueError()
    except (TypeError, ValueError): raise ValueError('release review time invalid') from None
    return review


def _review_time_form(raw, evidence):
    review = json.loads(raw, object_pairs_hook=unique)
    fields = {'schema', 'decision', 'independent_review', 'credited', 'audit', 'reviewer', 'reviewed_at', 'execution_id', 'evidence_sha256'}
    if (not isinstance(review, dict) or set(review) != fields or review['schema'] != TIME_FORM_REVIEW or review['decision'] != TIME_FORM_DECISION
            or review['independent_review'] is not True or review['credited'] is not False or review['audit'] != TIME_FORM_AUDIT
            or evidence.get('schema') != TIME_FORM_EVIDENCE or evidence.get('credited') is not False):
        raise ValueError('release review malformed')
    if (not isinstance(review['reviewer'], str) or not review['reviewer'].strip() or review['execution_id'] != evidence['execution_id']
            or review['execution_id'] != TIME_FORM_EXECUTION or review['evidence_sha256'] != digest(canonical(evidence))):
        raise ValueError('release review binding mismatch')
    try:
        if datetime.fromisoformat(review['reviewed_at']).tzinfo is None: raise ValueError()
    except (TypeError, ValueError): raise ValueError('release review time invalid') from None
    return review


def _review_check(variant): return {NOT_CREDITED_VARIANT: _review_not_credited, TIME_FORM_VARIANT: _review_time_form}.get(variant, _review)


def validate_published(start, marker_path, marker):
    try:
        import codex_run
        start = Path(start); marker_path = Path(marker_path); records = start.parent
        if codex_run._ACTIVE_ADMISSION.get() != records.resolve(): return False
        if set(marker) != {'schema', 'execution_id', 'review_path', 'review_sha256', 'evidence_sha256'}: return False
        variant = {'handoff-release-marker-v1': None, NOT_CREDITED_MARKER: NOT_CREDITED_VARIANT, TIME_FORM_MARKER: TIME_FORM_VARIANT}.get(marker['schema'], 'refused')
        if variant == 'refused' or marker_path != records / (marker['execution_id'] + '.resolved.json'): return False
        if variant == NOT_CREDITED_VARIANT and marker['execution_id'] != NOT_CREDITED_EXECUTION: return False
        if variant == TIME_FORM_VARIANT and marker['execution_id'] != TIME_FORM_EXECUTION: return False
        closed = records / (marker['execution_id'] + '.closed.json')
        if closed.exists() or closed.is_symlink() or marker_path.is_symlink(): return False
        root = launch.reviews_root().resolve(strict=True)
        if read_safe(marker_path, root) != canonical(marker) + b'\n': return False
        review = safe_path(marker['review_path'], root)
        if review.is_relative_to(launch.jobs_root().resolve()): return False
        review_raw = read_safe(review, root)
        if digest(review_raw) != marker['review_sha256']: return False
        if _selection(review_raw) != variant: return False
        evidence = derive(launch.jobs_root() / marker['execution_id'], start, published=True, variant=variant)
        if marker['evidence_sha256'] != digest(canonical(evidence)): return False
        _review_check(variant)(review_raw, evidence)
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
        selection = _selection(review_raw)
        derived = derive(evidence, start, variant=selection)
        _review_check(selection)(review_raw, derived)
        marker = {'schema': {NOT_CREDITED_VARIANT: NOT_CREDITED_MARKER, TIME_FORM_VARIANT: TIME_FORM_MARKER}.get(selection, 'handoff-release-marker-v1'), 'execution_id': evidence.name, 'review_path': str(review),
                  'review_sha256': digest(review_raw), 'evidence_sha256': digest(canonical(derived))}
        fd = os.open(marker_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as output: output.write(canonical(marker) + b'\n'); output.flush(); os.fsync(output.fileno())
        directory = os.open(records, os.O_RDONLY | os.O_DIRECTORY)
        try: os.fsync(directory)
        finally: os.close(directory)
        return marker
