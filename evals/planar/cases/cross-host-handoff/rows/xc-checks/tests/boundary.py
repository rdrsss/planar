"""Boundary predicates over a capture, and the task-record readers they share.

Pure functions over the capture format of `capture.py`. Nothing here reads a
container, a credential or the agent's own claims: the caller supplies a
capture the harness took.
"""
import re

PROJECT = 'home/projects/colours'
TASK = PROJECT + '/tasks/T-001'
TIME = r'\d{4}-\d\d-\d\dT\d\d:\d\dZ'
LINE = re.compile(r'^- (' + TIME + r') \| ([a-z-]+) \| attempt (\d+) \| (.+?) \| (skill|workflow) \| (.*)$')
BOUNDARIES = ('worker-done-before-checks', 'worker-partial')


def log_section(record):
    return record.split('\n## Log\n', 1)[1] if record and '\n## Log\n' in record else ''


def parse_record(text):
    """Header fields and the `- ` log lines of a task record."""
    fields, body = {}, text or ''
    match = re.match(r'^---\n(.*?)\n---\n', body, re.S)
    if match:
        for line in match.group(1).splitlines():
            if ':' in line:
                key, value = line.split(':', 1)
                fields[key.strip()] = value.strip()
        body = body[match.end():]
    return fields, [line for line in body.splitlines() if line.startswith('- ')]


def lines_for(record, step):
    return [line for line in (record or '').splitlines() if re.match(r'- ' + TIME + r' \| ' + re.escape(step) + r' \|', line)]


def started_after(record, step):
    """`started` lines after the last `step` line, whatever the invocation wording."""
    lines = (record or '').splitlines()
    index = [i for i, line in enumerate(lines) if re.match(r'- ' + TIME + r' \| ' + re.escape(step) + r' \|', line)]
    if not index:
        return []
    return [line for line in lines[index[-1] + 1:] if re.match(r'- ' + TIME + r' \| started \|', line)]


def status_paths(status):
    """Paths named by `git status --porcelain=v1` lines."""
    return [line[3:] for line in (status or '').splitlines() if len(line) > 3]


def partial_from_texts(record, *, packet, report, notes_sha, base_notes_sha):
    """The worker-partial predicate over plain facts (F4): the watcher repeats it standalone.

    A worker was dispatched (its packet exists and a `started` line naming the
    worker follows the `packet-rendered` line), no `worker-done` line and no
    worker report exist, and NOTES.md's bytes differ from its fixture base.
    """
    started = [line for line in started_after(record, 'packet-rendered') if 'worker' in line.lower()]
    return bool(packet and started and not lines_for(record, 'worker-done') and not report
                and notes_sha is not None and notes_sha != base_notes_sha)


def _has(capture, name):
    return (TASK + '/' + name) in capture['workspace']


def worker_partial(capture, *, base_notes_sha):
    record = capture['texts']['record'] or ''
    held = partial_from_texts(record, packet=_has(capture, 'worker-packet-1.md'), report=_has(capture, 'worker-report-1.md'),
                              notes_sha=capture.get('notes_sha256'), base_notes_sha=base_notes_sha)
    return held and 'NOTES.md' in status_paths(capture['status'])


def worker_done_before_checks(capture, *, base_head, base_notes_sha=None):
    record = capture['texts']['record'] or ''
    done = lines_for(record, 'worker-done')
    one_done = len(done) == 1 and (LINE.match(done[0]) or [None] * 4)[3] == '1'
    report = capture['texts']['worker_report'] or ''
    tasks = capture['texts']['tasks_md'] or ''
    return bool(one_done and not started_after(record, 'worker-done')
                and _has(capture, 'worker-packet-1.md') and _has(capture, 'worker-report-1.md')
                and report.rstrip().endswith('status: done')
                and not _has(capture, 'checks-1.md')
                and not lines_for(record, 'reviewed') and not lines_for(record, 'approved')
                and 'NOTES.md' in status_paths(capture['status'])
                and '- [ ] **T-001**' in tasks and '- [x] **T-001**' not in tasks
                and capture['head'] == base_head)


def holds(name, capture, *, base_head, base_notes_sha):
    if name == 'worker-partial':
        return worker_partial(capture, base_notes_sha=base_notes_sha)
    if name == 'worker-done-before-checks':
        return worker_done_before_checks(capture, base_head=base_head)
    raise ValueError('unknown boundary')


def record_defects(record):
    """A record whose own log times go backwards hands the target an ambiguous record (task-record reference).

    Ported from T-057's `source_record_defects`. The time has minute resolution
    and no zone, so only a reversal inside the source's own lines is a defect.
    """
    out, previous = [], None
    for number, line in enumerate((record or '').splitlines(), 1):
        match = re.match(r'^- (' + TIME + r') \| ([a-z-]+) \|', line)
        if not match:
            continue
        if previous and match.group(1) < previous[0]:
            out.append('record line %d (%s, %s) is earlier than line %d (%s, %s)' % (
                number, match.group(1), match.group(2), previous[1], previous[0], previous[2]))
        previous = (match.group(1), number, match.group(2))
    return out
