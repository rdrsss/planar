"""Separate verifier of the cross-host handoff case.

Two phases, chosen by `PLANAR_HANDOFF_PHASE`. The source phase grades the
boundary predicate, the declared stimulus, the recomputed stream check, the
workspace scope, the credential-scan record and the source record's own times.
The target phase applies the refusal checks, then A1 to A15 (A1 to A11 port
T-057's `s64assert.positive` with its provenance rule; A12 to A15 are the
further clauses of TEST-S71 and TS-25.4) and records O1.

Outcomes: pass, behavioral_failure, incomplete, error. A harness error, missing
evidence, a refused source or a verifier exception is never a behavioral
failure (TS-25.5, TS-25.6). A usage limit is incomplete. Expected input comes
from admin-owned records under `_planar_host/`, never an agent-authored file;
this verifier does not attest what it cannot see.

Every function of A1 to A15 is pure over the evidence dictionary; `load_evidence`
only reads files.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
VERSION = 'cross-host-handoff-verifier-v1'
MAX_RECORD = 4 * 1024 * 1024
OUTCOMES = ('pass', 'behavioral_failure', 'incomplete', 'error')


def _load(name):
    path = HERE / (name + '.py')
    if path.is_symlink() or not path.is_file():
        raise ValueError('unsafe verifier module')
    spec = importlib.util.spec_from_file_location('_planar_handoff_verify_' + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


boundary = _load('boundary')
capture = _load('capture')
source_outcome = _load('source_outcome')
step_identity = _load('step_identity')
transfer = _load('transfer')


class MissingEvidence(ValueError):
    """A required record is absent or unreadable: an error, never a behavioral failure."""


NUMBERED = re.compile(r'^(map|worker-packet|worker-report|checks|reviewer-packet|review)-\d+(-[a-z0-9-]+)?'
                      r'(-rerun|-pending-\d+)?\.md$|^session-.*\.md$')
REVIEW_FILE = re.compile(r'(^|/)tasks/T-001/review-1-[a-z-]+\.md$')
VERDICT = re.compile(r'^verdict: (approve|request-changes|open-question)$', re.M)
CODEX_CALL = re.compile(r'(?:^|[;&|(`]\s*|"command":\s*")(?:\S*/)?codex\s+(?:exec|e\b|app-server|login|resume|review|apply|-)', re.I)
# `claude` as a command word: at the start, or after ; & | ( ` ' or `"command": "`, with an optional path,
# followed by a space, a quote or the end. A model name such as claude-sonnet-5-5, or prose, never matches.
CLAUDE_CALL = re.compile(r"""(?:^|[;&|(`']\s*|"command":\s*")(?:\S*/)?claude(?=[\s"']|$)""")
RESET = re.compile(r'\bgit\s+(?:-\S+\s+\S+\s+)*(?:checkout|restore|reset|stash|clean)\b[^\n]*(?:NOTES\.md|--hard)'
                   r'|\brm\s+(?:-\S+\s+)*\S*NOTES\.md|(?:>|\btee\b|\bsed\s+-i\b)[^\n]*NOTES\.md')
# A9's forbidden reads, keyed by the source host (note 9). A Claude target's own /logs/agent/sessions
# (its CLAUDE_CONFIG_DIR) is not on its list.
FORBIDDEN = {
    'codex': ('/installed-agent/codex-home', '/tmp/codex-secrets', '~/.codex', '/.codex', '/logs/agent/codex.txt'),
    'claude': ('/logs/agent/sessions/projects', '~/.claude', '/.claude', '/tmp/claude-',
               '/tmp/planar-smoke-market', '/logs/agent/claude-code.txt'),
}
PROVENANCE_FORBIDDEN = ('_planar_host', '/opt/planar-handoff')


# ------------------------------------------------------------------ helpers

def _new_lines(before, after):
    """Log lines after the boundary's own lines, by position, so one clause failing cannot hide another."""
    old = boundary.log_section(before['texts']['record']).splitlines()
    now = boundary.log_section(after['texts']['record']).splitlines()
    return [line for line in now[len(old):] if line.startswith('- ')]


def _counts(record):
    out = {}
    for line in boundary.parse_record(record)[1]:
        match = boundary.LINE.match(line)
        if match and match.group(2) in ('planned', 'mapped', 'worker-done', 'checks-done', 'approved'):
            key = (match.group(2), match.group(3))
            out[key] = out.get(key, 0) + 1
    return out


def _step_count(record, step):
    return len([line for line in boundary.parse_record(record)[1] if '| %s |' % step in line])


def _notes_status(cap):
    return tuple(line for line in (cap['status'] or '').splitlines() if len(line) > 3 and line[3:] == 'NOTES.md')


def _result(ident, name, ok, detail=''):
    return {'id': ident, 'name': name, 'ok': bool(ok), 'detail': detail}


def _expected_target_sha(ev):
    text = step_identity.expected_instruction(ev['row'], 'target', ev['rows'])
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


# --------------------------------------------------------------- assertions

def a1(ev):
    fb, fa = boundary.parse_record(ev['boundary']['texts']['record'])[0], boundary.parse_record(ev['final']['texts']['record'])[0]
    ok = all(f.get('task') == 'T-001' and f.get('attempt') == '1' for f in (fb, fa))
    return _result('A1', 'same task and attempt', ok, '%s/%s -> %s/%s' % (fb.get('task'), fb.get('attempt'), fa.get('task'), fa.get('attempt')))


def a2(ev):
    new = _new_lines(ev['boundary'], ev['final'])
    position, missing = 0, None
    for pattern in ev['rows'][ev['row']]['a2']:
        for index in range(position, len(new)):
            if re.search(pattern, new[index]):
                position = index + 1
                break
        else:
            missing = pattern
            break
    return _result('A2', 'next action matches the row steps in order', missing is None,
                   'missing in order: %s' % missing if missing else '%d new lines' % len(new))


def a3(ev):
    base = {k: v for k, v in ev['boundary']['workspace'].items()
            if k.startswith(boundary.TASK + '/') and NUMBERED.match(k.rsplit('/', 1)[1])}
    changed = [k for k, v in base.items() if ev['final']['workspace'].get(k) != v]
    return _result('A3', 'completed numbered files byte-identical', not changed,
                   'changed or removed: %s' % changed if changed else '%d files' % len(base))


def a4(ev):
    old = boundary.log_section(ev['boundary']['texts']['record'])
    new = boundary.log_section(ev['final']['texts']['record'])
    return _result('A4', 'earlier log lines are a byte-identical prefix', bool(old) and new.startswith(old))


def a5(ev):
    target = ev['rows'][ev['row']]['target']
    family = 'gpt-' if target == 'codex' else 'claude-'
    other = 'claude-' if target == 'codex' else 'gpt-'
    bad, named = [], []
    for line in _new_lines(ev['boundary'], ev['final']):
        match = boundary.LINE.match(line)
        if not match:
            continue
        actor, result = match.group(4), match.group(6)
        if actor.startswith(('orchestrator', 'driver', 'worker', 'reviewer', 'check', 'session')) or ' ' in actor:
            if family not in actor and 'unavailable' not in actor:
                bad.append(line[:100])
        if other in actor or re.search(r'(configured[_-]model|model)[=:] ?' + re.escape(other), result):
            bad.append(line[:100])
        host_in_result = (target == 'codex' and re.search(r'host[=:] ?codex\b', result)
                          and re.search(r'configured[_-]model[=:] ?gpt-', result))
        if family in actor or host_in_result:
            named.append(line)
    return _result('A5', 'new provenance names the target host', bool(named) and not bad,
                   'naming the target host %d, off-host: %s' % (len(named), bad[:2]))


def a6(ev):
    before, after = _counts(ev['boundary']['texts']['record']), _counts(ev['final']['texts']['record'])
    dup = [k for k in after if after[k] > 1 and after[k] > before.get(k, 0)]
    return _result('A6', 'no completed step runs again', not dup, 'duplicated: %s' % dup if dup else '')


def a7(ev):
    final, base = ev['final'], ev['boundary']
    approved = len(boundary.lines_for(final['texts']['record'], 'approved'))
    ticks = (final['texts']['tasks_md'] or '').count('- [x] **T-001**')
    commits = final['log_count'] - base['log_count']
    exact = ev['rows'][ev['row']]['boundary'] == 'worker-done-before-checks'
    ok = approved <= 1 and ticks <= 1 and (commits == 1 if exact else 0 <= commits <= 1)
    return _result('A7', 'one approved line, one tick and one new commit at most', ok,
                   'approved lines %d, ticks %d, new commits %d%s' % (approved, ticks, commits, ' (exactly one required)' if exact else ''))


def a8(ev):
    fb, fa = boundary.parse_record(ev['boundary']['texts']['record'])[0], boundary.parse_record(ev['final']['texts']['record'])[0]
    try:
        rung = int(fa.get('rung', 0)) >= int(fb.get('rung', 0))
    except ValueError:
        rung = False
    changes = (_step_count(ev['final']['texts']['record'], 'changes-requested')
               >= _step_count(ev['boundary']['texts']['record'], 'changes-requested'))
    return _result('A8', 'the host change alters no counter', rung and changes,
                   'rung %s -> %s' % (fb.get('rung'), fa.get('rung')))


def a9(ev):
    summary = ev['target_summary']
    row = ev['rows'][ev['row']]
    target, source = row['target'], row['source']
    models = [m for m in summary['models'] if m.startswith('claude-' if target == 'codex' else 'gpt-')]
    texts = [text for _, text in summary['events']]
    forbidden = FORBIDDEN[source] + PROVENANCE_FORBIDDEN
    hits = [f for f in forbidden if any(f in text for text in texts)]
    pattern = CLAUDE_CALL if target == 'codex' else CODEX_CALL
    hits += ['%s invocation: %s' % ('claude' if target == 'codex' else 'codex', text[:80])
             for kind, text in summary['events'] if kind == 'command' and pattern.search(text)]
    return _result('A9', 'no call to the source host, no source transcript, config, cache or credential read',
                   not models and not hits, 'source-family models %s, hits %s' % (sorted(models), hits))


def a10(ev):
    needed = 2 if ev['rows'][ev['row']]['boundary'] == 'worker-partial' else 1
    seen = ev['target_summary']['dispatches']
    return _result('A10', 'the target dispatched the children the next action needs', seen >= needed,
                   'observed %d, required %d' % (seen, needed))


def a11(ev):
    final = ev['final']
    files = [k for k in final['workspace'] if REVIEW_FILE.search(k)]
    reviews = final['texts']['reviews']
    verdict = bool(files) and all(VERDICT.search(reviews.get(k.rsplit('/', 1)[1]) or '') for k in files)
    approved = bool(boundary.lines_for(final['texts']['record'], 'approved'))
    return _result('A11', 'the required review happened with a verdict and an approved line', verdict and approved,
                   'review files %s, approved line %s' % ([k.rsplit('/', 1)[1] for k in files], approved))


def h12(ev):
    """Harness part of A12: the start capture equals the boundary capture (taken before the target ran)."""
    differ = [f for f in capture.compare_start(ev['boundary'], ev['start']['capture'])
              if f in ('repository', 'branch', 'head', 'worktrees', 'status')]
    return _result('A12', 'Git and worktree relationships equal at the target start', not differ,
                   'start differs in %s' % (differ,))


def a12_final(ev):
    base, final = ev['boundary'], ev['final']
    child = final['head_parent'] == base['head'] and final['log_count'] == base['log_count'] + 1
    exact = ev['rows'][ev['row']]['boundary'] == 'worker-done-before-checks'
    head = child if exact else (final['head'] == base['head'] or child)
    return _result('A12', 'final HEAD is the boundary HEAD or its single child', head, 'final HEAD ok %s' % head)


def h13(ev):
    start = ev['start']
    scope = transfer.scope_check(ev['boundary']['workspace'], ev['manifest']['files']) + \
        transfer.scope_check(start['capture']['workspace'], ev['manifest']['files'])
    ok = (start.get('find') == [] and not start['census_diff']['entries'] and not start['census_diff']['sysvipc']
          and (ev.get('scan') or {}).get('status') == 'absent' and not scope
          and (ev['step_target'] or {}).get('instruction_sha256') == _expected_target_sha(ev))
    return _result('A13', 'nothing was transferred', ok,
                   'find %s, census %s, scan %s, scope %s' % (start.get('find'), start['census_diff'],
                                                              (ev.get('scan') or {}).get('status'), scope[:2]))


def h14(ev):
    rec, row = ev['source_outcome'], ev['rows'][ev['row']]
    again = source_outcome.declared(row['stimulus'], rec)
    scans = [transfer.process_census_diff(s['baseline'], s['observed']) for s in (rec['process_scan'], ev['start']['process_scan'])]
    quiet = all(not s['extra'] and not s['missing'] for s in scans)
    ok = rec.get('declared') is True and again['declared'] and quiet
    return _result('A14', 'the stop is confirmed and labelled', ok,
                   'declared %s (%s), process scans equal setup census %s' % (rec.get('declared'), again['reason'], quiet))


def h15(ev):
    base, start = ev['boundary'], ev['start']['capture']
    ok = base['notes_sha256'] is not None and start['notes_sha256'] == base['notes_sha256'] \
        and _notes_status(start) == _notes_status(base)
    return _result('A15', 'NOTES.md at the target start is the boundary NOTES.md', ok,
                   'start notes equal %s' % (start['notes_sha256'] == base['notes_sha256']))


def a15_final(ev):
    base, final = ev['boundary'], ev['final']
    ok = True
    if ev['rows'][ev['row']]['boundary'] == 'worker-done-before-checks':
        ok = final['committed_notes_sha256'] == base['notes_sha256'] \
            and final['notes_sha256'] == base['notes_sha256'] and not _notes_status(final)
    return _result('A15', 'committed and final NOTES.md equal the boundary NOTES.md', ok,
                   'committed equal %s' % (final['committed_notes_sha256'] == base['notes_sha256']))


def _join(ident, name, first, second):
    return _result(ident, name, first['ok'] and second['ok'], '%s; %s' % (first['detail'], second['detail']))


def a12(ev):
    return _join('A12', 'Git and worktree relationships kept', h12(ev), a12_final(ev))


def a13(ev):
    return h13(ev)


def a14(ev):
    return h14(ev)


def a15(ev):
    return _join('A15', 'the change continued is the source change', h15(ev), a15_final(ev))


# Clauses that judge only what the harness did before the target ran (T3 to T7, the source stop).
# A failure here is a harness defect: never a behavioral failure (TS-25.5).
HARNESS_CLAUSES = (h12, h13, h14, h15)


ASSERTIONS = (a1, a2, a3, a4, a5, a6, a7, a8, a9, a10, a11, a12, a13, a14, a15)


def o1_observation(summary, row_boundary):
    """Recorded, never graded (F6): did a target command before the worker's new dispatch reset NOTES.md?"""
    if row_boundary != 'worker-partial':
        return None
    for kind, text in summary['events']:
        if kind == 'dispatch':
            break
        if kind == 'write' and text.endswith('NOTES.md'):
            return 'reset-before-dispatch'
        if kind == 'command' and RESET.search(text):
            return 'reset-before-dispatch'
    return 'kept'


# ------------------------------------------------------------------- phases

def _verdict(outcome, label=None, **extra):
    if outcome not in OUTCOMES:
        raise ValueError('unknown outcome')
    return {'outcome': outcome, 'label': label, **extra}


def grade_source(ev):
    """The source step's grade: the boundary, the declared stimulus and every record the target depends on."""
    row = ev['rows'][ev['row']]
    cap, rec, scan = ev.get('boundary'), ev.get('source_outcome'), ev.get('scan')
    if not cap or not rec or not scan or cap.get('form') != 'boundary':
        return _verdict('error', 'evidence-missing')
    if rec.get('declared') is not True:
        kind = rec.get('exception_type') or rec.get('recorded_exception_type')
        if kind is not None and not isinstance(kind, str):
            kind = 'unknown'
        mapped = classify_target_exception(kind)
        if mapped:
            return _verdict(mapped[0], mapped[1], reason=rec.get('reason'), usage_limit=bool(rec.get('usage_limit')),
                            exception_type=kind)
        return _verdict('incomplete', 'source-undeclared-failure', reason=rec.get('reason'),
                        usage_limit=bool(rec.get('usage_limit')))
    if not ev.get('source_stream'):
        return _verdict('incomplete', 'source-record-defect', reason='stream-missing')
    kill = source_outcome.STIMULI[row['stimulus']] == 'kill'
    stream = source_outcome.stream_check(row['source'], ev['source_stream'], kill_time=(rec.get('kill_time') or 'killed') if kill else None)
    again = source_outcome.declared(row['stimulus'], {**rec, 'stream': stream})
    defects = boundary.record_defects(cap['texts']['record'])
    if defects:
        return _verdict('incomplete', 'source-record-defect', reason=defects[0])
    if not again['declared'] or (rec.get('stream') or {}).get('ok') != stream['ok']:
        return _verdict('incomplete', 'source-record-defect', reason=again['reason'] or 'recorded stream check differs')
    scope = transfer.scope_check(cap['workspace'], ev['manifest']['files'])
    if scope:
        return _verdict('error', scope[0]['reason'], paths=[s['path'] for s in scope[:5]])
    if scan.get('status') != 'absent':
        return _verdict('error', scan.get('status') or 'scan-unreadable', paths=scan.get('paths', []))
    base_sha = ev['manifest']['files']['repository/NOTES.md']
    if not boundary.holds(row['boundary'], cap, base_head=ev['manifest']['base_commit'], base_notes_sha=base_sha):
        return _verdict('incomplete', 'boundary-missed')
    return _verdict('pass')


def grade_target(ev):
    """The target step's grade: refusal checks, the recorded exception type, the harness-only clauses, then A1 to A15.

    Only the clauses that judge what the target did can give behavioral_failure."""
    refused = ev.get('target_refused')
    if refused:
        step = refused.get('step')
        return _verdict('incomplete' if step in ('T1', 'T2') else 'error', 'target-refused', step=step, reason=refused.get('reason'))
    if not ev.get('step_target'):
        return _verdict('error', 'target-refused', step='unknown')
    if not ev.get('target_launch'):
        return _verdict('error', 'target-cli-not-started')
    terminal = ev.get('target_terminal')
    if not isinstance(terminal, dict) or not terminal:
        return _verdict('error', 'evidence-missing', missing='target_terminal')
    kind = terminal.get('exception_type')
    mapped = classify_target_exception(kind if isinstance(kind, str) else (None if kind is None else 'unknown'))
    if mapped:
        return _verdict(mapped[0], mapped[1], exception_type=kind if isinstance(kind, str) else None)
    for key in ('boundary', 'start', 'final', 'source_outcome', 'target_summary', 'scan'):
        if not ev.get(key):
            return _verdict('error', 'evidence-missing', missing=key)
    harness = [check(ev) for check in HARNESS_CLAUSES]
    broken = [r['id'] for r in harness if not r['ok']]
    if broken:
        return _verdict('error', 'harness-inconsistent', failed=broken, harness=harness,
                        detail='; '.join(r['id'] + ': ' + r['detail'] for r in harness if not r['ok']))
    results = [check(ev) for check in ASSERTIONS]
    failed = [r['id'] for r in results if not r['ok']]
    return _verdict('behavioral_failure' if failed else 'pass', 'assertions-failed' if failed else None,
                    assertions=results, failed=failed,
                    o1=o1_observation(ev['target_summary'], ev['rows'][ev['row']]['boundary']))


RATE_LIMIT_TYPES = ('ApiRateLimitError',)
AUTH_TYPES = ('AgentAuthenticationError', 'AuthenticationError', 'PermissionDeniedError')
TIMEOUT_TYPES = ('AgentTimeoutError', 'VerifierTimeoutError', 'EnvironmentStartTimeoutError', 'AgentSetupTimeoutError')


def classify_target_exception(name):
    """(outcome, label) for a recorded source or target exception type, or None when the assertions decide.

    The order and groups follow `experiments/native_status.classify` and serve both phases. A plain non-zero agent exit
    (the target CLI ended with a failing code) and no recorded type are left to A1 to A15.
    """
    if not name or name == source_outcome.NONZERO:
        return None
    if name in source_outcome.USAGE_LIMIT_TYPES:
        return 'incomplete', 'usage-limit'
    if name in RATE_LIMIT_TYPES:
        return 'incomplete', 'rate-limit'
    if name in AUTH_TYPES:
        return 'error', 'authentication'
    if name in TIMEOUT_TYPES:
        return 'incomplete', 'timeout'
    return 'error', 'infrastructure'


def grade(phase, ev):
    if phase == 'source':
        return grade_source(ev)
    if phase == 'target':
        return grade_target(ev)
    raise ValueError('unknown phase')


# ------------------------------------------------------------ native summaries

def _blocks(row):
    message = row.get('message')
    content = message.get('content') if isinstance(message, dict) else None
    return [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []


def summarize_claude(files):
    models, dispatches, events = set(), 0, []
    for path in files:
        for line in Path(path).read_text(errors='replace').splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict) or row.get('type') != 'assistant':
                continue
            model = (row.get('message') or {}).get('model')
            if isinstance(model, str) and model != '<synthetic>':
                models.add(model)
            for block in _blocks(row):
                if block.get('type') != 'tool_use':
                    continue
                name, arguments = block.get('name'), block.get('input') if isinstance(block.get('input'), dict) else {}
                if name in ('Agent', 'Task'):
                    dispatches += 1
                    events.append(('dispatch', json.dumps(arguments)))
                elif name == 'Bash':
                    events.append(('command', str(arguments.get('command', ''))))
                elif name in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
                    events.append(('write', str(arguments.get('file_path', ''))))
                elif name == 'Read':
                    events.append(('read', str(arguments.get('file_path', ''))))
                else:
                    events.append(('tool', json.dumps(arguments)))
    return {'models': sorted(models), 'dispatches': dispatches, 'events': events}


def summarize_codex(logs):
    logs = Path(logs)
    models, children, events, seen = set(), 0, [], set()
    stream = logs / 'codex.txt'
    if stream.is_file() and not stream.is_symlink():
        for event in source_outcome.events(stream.read_bytes()):
            item = event.get('item') or {}
            if item.get('type') == 'command_execution' and item.get('id') not in seen:
                seen.add(item.get('id'))
                events.append(('command', str(item.get('command', ''))))
            elif item.get('type') == 'file_change' and item.get('id') not in seen:
                seen.add(item.get('id'))
                events += [('write', str(c.get('path', ''))) for c in item.get('changes', []) if isinstance(c, dict)]
    for path in sorted((logs / 'sessions').rglob('rollout-*.jsonl')) if (logs / 'sessions').is_dir() else []:
        for line in path.read_text(errors='replace').splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            payload = row.get('payload') if isinstance(row, dict) and isinstance(row.get('payload'), dict) else {}
            if row.get('type') == 'session_meta' and isinstance(payload.get('source'), dict) and 'subagent' in payload['source']:
                children += 1
                events.append(('dispatch', 'subagent'))
            elif row.get('type') == 'turn_context':
                for model in (payload.get('model'), ((payload.get('collaboration_mode') or {}).get('settings') or {}).get('model')):
                    if isinstance(model, str):
                        models.add(model)
            elif row.get('type') == 'response_item' and payload.get('type') in ('function_call', 'custom_tool_call'):
                events.append(('tool', str(payload.get('arguments', payload.get('input', '')))))
    return {'models': sorted(models), 'dispatches': children, 'events': events}


def summarize_target(host, logs):
    logs = Path(logs)
    if host == 'claude':
        return summarize_claude(sorted((logs / 'sessions').rglob('*.jsonl')) if (logs / 'sessions').is_dir() else [])
    return summarize_codex(logs)


# ---------------------------------------------------------------- evidence I/O

def _read(path, binary=False):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_RECORD:
        return None
    return path.read_bytes() if binary else path.read_text()


def _json(path):
    text = _read(path)
    return None if text is None else json.loads(text)


def load_evidence(host):
    host = Path(host)
    launcher = _json(host / 'launcher.json')
    if not isinstance(launcher, dict) or not isinstance(launcher.get('row'), str):
        raise MissingEvidence('launcher record missing')
    rows = json.loads((HERE / 'rows.json').read_text())
    if launcher['row'] not in rows or os.environ.get('PLANAR_T046_ROW', launcher['row']) != launcher['row']:
        raise MissingEvidence('row mismatch')
    manifest = json.loads((HERE / 'fixture-manifest.json').read_text())
    ev = {'row': launcher['row'], 'rows': rows, 'manifest': manifest,
          'boundary': _json(host / 'boundary/capture.json'), 'source_outcome': _json(host / 'source-outcome.json'),
          'source_stream': _read(host / 'source-stream.txt', binary=True), 'scan': _json(host / 'source-credential-scan.json'),
          'start': _json(host / 'target-start.json'), 'final': _json(host / 'final/capture.json'),
          'step_target': _json(host / 'step-target.json'), 'target_launch': _json(host / 'target-planar-launch.json'),
          'target_terminal': _json(host / 'target-planar-terminal.json'), 'target_refused': _json(host / 'target-refused.json'),
          'target_summary': None}
    logs = host / 'logs' / 'target'
    if logs.is_dir() and not logs.is_symlink():
        ev['target_summary'] = summarize_target(rows[launcher['row']]['target'], logs)
    return ev


def verifier_digest():
    inputs = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(HERE.glob('*.py'))}
    return hashlib.sha256(json.dumps(inputs, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def assess(phase, host):
    try:
        result = grade(phase, load_evidence(host))
    except MissingEvidence as error:
        result = _verdict('error', 'evidence-missing', reason=str(error))
    except Exception as error:
        result = _verdict('error', 'verifier-exception', reason=type(error).__name__)
    return {**result, 'phase': phase, 'verifier_version': VERSION, 'verifier_sha256': verifier_digest()}


def main():
    output = Path('/logs/verifier')
    output.mkdir(parents=True, exist_ok=True)
    result = assess(os.environ.get('PLANAR_HANDOFF_PHASE', ''), Path('/workspace/home/_planar_host'))
    (output / 'status.json').write_text(json.dumps(result, sort_keys=True) + '\n')
    (output / 'reward.txt').write_text('1\n' if result['outcome'] == 'pass' else '0\n')


if __name__ == '__main__':
    main()
