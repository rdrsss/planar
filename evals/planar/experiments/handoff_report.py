"""Local JSON and Markdown comparison for the four cross-host handoff rows (TS-25.5).

Reads retained structured fields only, from the evidence jobs root and the account records.
It makes no model call, no docker call and no network call, and it starts no new live run.
It never reads a reviewed record, a start record, the launcher's prerequisites or any
authentication or credential file. Evidence links are paths relative to the output root.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'adapters'))

SCHEMA = 'handoff-report-v1'
CASE = 'cross-host-handoff'
ROWS = ('cx-checks', 'xc-checks', 'cx-partial', 'xc-partial')
# Row to its executions, in start order: (execution id, credited).
EXECUTIONS = {
    'cx-checks': (('planar-t044-ccc2439cd85a4856a36dabb31c3ded14', False), ('planar-t044-3c2ad4dc92c24c7193131b6a09447498', True)),
    'xc-checks': (('planar-t044-9086a6947c7b4b36be4f935922a82758', True),),
    'cx-partial': (('planar-t044-4ee7ab19eb1d46feabf1392432d5e1a9', True),),
    'xc-partial': (('planar-t044-0e8cad4593e5410087470bde6fe539bc', True),),
}
RECORDS = 'planar-account-admission-v1'
OUTCOMES = ('pass', 'behavioral_failure', 'incomplete', 'error')


def _json(path):
    """A closed read: a missing, unsafe or malformed file is None, never an exception."""
    path = Path(path)
    try:
        if path.is_symlink() or not path.is_file(): return None
        value = json.loads(path.read_text())
    except (OSError, ValueError): return None
    return value if isinstance(value, dict) else None


def _seconds(begin, end):
    try:
        value = (datetime.fromisoformat(end) - datetime.fromisoformat(begin)).total_seconds()
    except (TypeError, ValueError): return None
    return round(value, 3) if value >= 0 else None


def _reward(job):
    """The one graded reward of the job, or None."""
    stats = job.get('stats') if isinstance(job, dict) else None
    evals = stats.get('evals') if isinstance(stats, dict) else None
    if not isinstance(evals, dict) or len(evals) != 1: return None
    value = next(iter(evals.values()))
    stats = value.get('reward_stats') if isinstance(value, dict) else None
    scores = stats.get('reward') if isinstance(stats, dict) else None
    if not isinstance(scores, dict) or len(scores) != 1: return None
    try: return float(next(iter(scores)))
    except (TypeError, ValueError): return None


def execution(jobs, records, eid, *, credited):
    """Classify one execution from its structured fields. Never raises on missing evidence."""
    jobs = Path(jobs); records = Path(records)
    base = jobs / eid
    item = {'execution_id': eid, 'credited': credited, 'outcome': None, 'reasons': [], 'elapsed_seconds': None,
            'evidence': {'jobs': f'jobs/{eid}/', 'record': f'{RECORDS}/records/{eid}.resolved.json'}}
    launcher = _json(base / 'launcher.json')
    if launcher is None:
        item['outcome'] = 'not_started'
        item['reasons'].append('no launcher record for the execution')
        return item
    item['row'] = launcher.get('row') if isinstance(launcher.get('row'), str) else None
    item['started_at'] = launcher.get('started_at') if isinstance(launcher.get('started_at'), str) else None
    marker = _json(records / f'{eid}.resolved.json')
    item['record_schema'] = marker.get('schema') if marker and isinstance(marker.get('schema'), str) else None
    terminal = _json(base / 'launcher-terminal.json') or {}
    status = terminal.get('status') if isinstance(terminal.get('status'), str) else None
    # One clock source for every execution: launcher start to launcher-terminal finish.
    item['elapsed_seconds'] = _seconds(item['started_at'], terminal.get('finished_at'))
    item['terminal'] = {'status': status, 'return_code': terminal.get('return_code') if type(terminal.get('return_code')) is int else None}
    scan = _json(base / 'credential-scan.json') or {}
    item['credential_scan'] = {'status': scan.get('status') if isinstance(scan.get('status'), str) else None,
                               'files_scanned': scan.get('files_scanned') if type(scan.get('files_scanned')) is int else None}
    if not credited:
        # No reward, verifier status or grade is stated for a not-credited execution.
        item['outcome'] = 'not_credited'
        item['reasons'].append('released as not credited; no reward or grade is stated')
        return item
    outcome = _json(base / 'handoff' / 'source-outcome.json') or {}
    item['source_stop'] = {'declared': outcome.get('declared') if type(outcome.get('declared')) is bool else None,
                           'usage_limit': outcome.get('usage_limit') if type(outcome.get('usage_limit')) is bool else None,
                           'return_code': outcome.get('return_code') if type(outcome.get('return_code')) is int else None}
    job = _json(base / eid / 'result.json')
    trial_files = sorted((base / eid).glob('*/result.json')) if (base / eid).is_dir() else []
    if job is None:
        item['outcome'] = 'error'
        item['reasons'].append('job result.json missing or malformed')
        return item
    trial = _json(trial_files[0]) if len(trial_files) == 1 else None
    if trial is None:
        item['outcome'] = 'error'
        item['reasons'].append('trial result.json missing, malformed or ambiguous')
        return item
    stats = job.get('stats') if isinstance(job.get('stats'), dict) else {}
    counts = {k: stats.get(k) if type(stats.get(k)) is int else None
              for k in ('n_completed_trials', 'n_errored_trials', 'n_pending_trials', 'n_cancelled_trials', 'n_retries')}
    item['harbor'] = counts
    reward = _reward(job)
    item['reward'] = reward
    if item['source_stop']['usage_limit'] is True:
        item['outcome'] = 'incomplete'; item['reasons'].append('a usage limit stopped the run')
    elif status != 'completed' or counts['n_pending_trials'] or counts['n_cancelled_trials']:
        item['outcome'] = 'incomplete'; item['reasons'].append('the run did not complete')
    elif counts['n_errored_trials'] or trial.get('exception_info') is not None:
        item['outcome'] = 'error'; item['reasons'].append('the harness reported an error')
    elif trial.get('reward_valid') is not True or reward is None or scan.get('status') != 'absent':
        item['outcome'] = 'error'; item['reasons'].append('the reward was invalid or the credential scan was not absent')
    elif reward == 1.0:
        item['outcome'] = 'pass'; item['reasons'].append('reward 1.0, valid, credential scan absent')
    else:
        item['outcome'] = 'behavioral_failure'; item['reasons'].append(f'valid reward {reward}')
    return item


def row_summary(row, executions):
    """Counts for one row. A not-credited execution is started but in none of the four outcome classes."""
    counts = {k: 0 for k in ('pass', 'behavioral_failure', 'incomplete', 'error', 'not_credited', 'not_started')}
    started = 0
    for item in executions:
        if item['outcome'] == 'not_started': counts['not_started'] += 1; continue
        started += 1
        counts[item['outcome']] += 1
    # A row is planned for one credited evaluation; a started-nowhere row counts as not started.
    credited = [i for i in executions if i['credited']]
    not_started = 1 if credited and all(i['outcome'] == 'not_started' for i in credited) else 0
    counts['not_started'] = not_started
    completed = sum(1 for i in credited if i['outcome'] in ('pass', 'behavioral_failure'))
    graded = counts['pass'] + counts['behavioral_failure']
    elapsed = [i['elapsed_seconds'] for i in executions if i['elapsed_seconds'] is not None]
    reasons = [f"{i['execution_id']}: {r}" for i in executions for r in i['reasons']]
    return {'row': row, 'planned': 1, 'started': started, **counts, 'coverage': completed / 1,
            'pass_rate': (counts['pass'] / graded) if graded else None, 'reasons': reasons,
            'elapsed_seconds': round(sum(elapsed), 3) if elapsed else None,
            'evidence': [i['evidence'] for i in executions],
            'executions': [{'execution_id': i['execution_id'], 'credited': i['credited'], 'outcome': i['outcome'],
                            'elapsed_seconds': i['elapsed_seconds']} for i in executions]}


def build(jobs, records):
    rows, details = [], {}
    for row in ROWS:
        items = [execution(jobs, records, eid, credited=credited) for eid, credited in EXECUTIONS[row]]
        details[row] = items
        rows.append(row_summary(row, items))
    totals = {k: sum(r[k] for r in rows) for k in ('planned', 'started', 'pass', 'behavioral_failure', 'incomplete', 'error', 'not_credited', 'not_started')}
    totals['coverage'] = sum(r['coverage'] for r in rows) / totals['planned']
    return {'schema': SCHEMA, 'case': CASE, 'new_live_execution': False, 'rows': rows, 'totals': totals,
            'executions': [i for row in ROWS for i in details[row]]}


def _cell(value):
    return '-' if value is None else str(value)


def markdown(report):
    lines = [f'# Cross-host handoff report ({report["schema"]})', '',
             'Local summary of retained evidence. No new live run. A not-credited execution is started but is in none of the four outcome classes.', '',
             '| Row | Planned | Started | Pass | Behavioral failure | Incomplete | Error | Not credited | Not started | Coverage | Pass rate | Elapsed (s) | Evidence |',
             '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for r in report['rows']:
        links = ', '.join(f'`{e["jobs"]}`' for e in r['evidence'])
        lines.append('| ' + ' | '.join([f'`{r["row"]}`', *(str(r[k]) for k in ('planned', 'started', 'pass', 'behavioral_failure', 'incomplete', 'error', 'not_credited', 'not_started')),
                                         f'{r["coverage"]:.2f}', _cell(r['pass_rate']), _cell(r['elapsed_seconds']), links]) + ' |')
    t = report['totals']
    lines += ['', f'Totals: planned {t["planned"]}, started {t["started"]}, pass {t["pass"]}, behavioral failure {t["behavioral_failure"]}, incomplete {t["incomplete"]}, error {t["error"]}, not credited {t["not_credited"]}, not started {t["not_started"]}, coverage {t["coverage"]:.2f}.',
              '', '## Executions', '', '| Execution | Row | Credited | Outcome | Elapsed (s) | Reasons | Evidence |', '| --- | --- | --- | --- | --- | --- | --- |']
    for i in report['executions']:
        label = 'no (not credited)' if not i['credited'] else 'yes'
        lines.append(f'| `{i["execution_id"]}` | `{_cell(i.get("row"))}` | {label} | {i["outcome"]} | {_cell(i["elapsed_seconds"])} | {"; ".join(i["reasons"])} | `{i["evidence"]["jobs"]}`, `{i["evidence"]["record"]}` |')
    return '\n'.join(lines) + '\n'


def write(report, root):
    """Create <root>/cross-host-handoff/ and write both files, new files only."""
    outdir = Path(root) / CASE
    outdir.mkdir(parents=True, exist_ok=True)
    for name, content in (('report-v1.json', json.dumps(report, indent=2, sort_keys=True) + '\n'), ('report-v1.md', markdown(report))):
        try: output = (outdir / name).open('x')
        except FileExistsError:
            raise FileExistsError(f'{CASE}/{name} already exists; move it aside, the report is never overwritten') from None
        with output: output.write(content)
    return outdir


def main():
    import launch
    import recover
    root = launch.reviews_root().resolve(strict=True)
    report = build(recover.jobs_root(), root / RECORDS / 'records')
    outdir = write(report, root)
    rel = outdir.relative_to(root)
    print(json.dumps({'written': [str(rel / 'report-v1.json'), str(rel / 'report-v1.md')]}, indent=2))


if __name__ == '__main__':
    main()
