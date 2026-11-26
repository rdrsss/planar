"""The in-container partial-boundary watcher.

Uploaded to /opt/planar-handoff/ and started by the composite as a long-running
`docker exec --user agent` child. Standard library only. It polls every 0.05 s,
runs no Git, writes no file (its records are JSON lines on standard output, which
the composite saves on the host) and reads under /proc only `stat`, `status` and
`cmdline`. When the partial-worker predicate holds it sends SIGKILL to the
recorded source session and to every descendant of its processes, in any
session, never to the wrapper, the `docker exec` shell or itself.

Usage: watch_boundary.py PROJECT_DIR NOTES_PATH BASE_NOTES_SHA256 RUN_MARKER
"""
from datetime import datetime, timezone
import hashlib
import json
import os
import re
import signal
import sys
import time

POLL_SECONDS = 0.05
KILL_SECONDS = 2.0
PROC = '/proc'
PROC_FILES = ('stat', 'status', 'cmdline')
WRAPPER = 'setsid --fork --wait bash -o pipefail -c '
INNER = 'bash -o pipefail -c '


def read_proc(pid, name, root=PROC):
    if name not in PROC_FILES:
        raise ValueError('unsupported /proc file')
    with open(os.path.join(root, str(int(pid)), name), 'rb') as handle:
        return handle.read()


def process_table(root=PROC):
    """[(pid, ppid, sid, command line)] for every readable process."""
    table = []
    for entry in os.listdir(root):
        if not entry.isdigit():
            continue
        pid = int(entry)
        try:
            stat = read_proc(pid, 'stat', root).decode('utf-8', 'replace')
            command = read_proc(pid, 'cmdline', root).replace(b'\0', b' ').decode('utf-8', 'replace').strip()
        except OSError:
            continue
        fields = stat[stat.rindex(')') + 2:].split()
        table.append((pid, int(fields[1]), int(fields[3]), command))
    return table


def identify_session(table, marker):
    """The one forked child of the fixed wrapper that leads its own session and carries the run marker.

    P is the process whose session ID equals its process ID, whose command line is
    `bash -o pipefail -c <command>` with the marker in `<command>`, and whose parent's
    command line is `setsid --fork --wait bash -o pipefail -c <command>` with the same
    `<command>`. The wrapper never matches: its command line starts with `setsid`.
    Returns (pid, None), or (None, 'session-ambiguous') for none or several.
    """
    by_pid = {row[0]: row for row in table}
    found = []
    for pid, ppid, sid, command in table:
        if sid != pid or not command.startswith(INNER):
            continue
        body = command[len(INNER):]
        if marker not in body:
            continue
        parent = by_pid.get(ppid)
        if parent and parent[3] == WRAPPER + body:
            found.append(pid)
    if len(found) != 1:
        return None, 'session-ambiguous'
    return found[0], None


def kill_set(table, session, exclude=()):
    """Every process of the session and every descendant of those processes, in any session."""
    kids = {}
    for pid, ppid, sid, command in table:
        kids.setdefault(ppid, []).append(pid)
    members = [pid for pid, ppid, sid, command in table if sid == session]
    out, todo = set(), list(members)
    while todo:
        pid = todo.pop()
        if pid in out:
            continue
        out.add(pid)
        todo.extend(kids.get(pid, []))
    return sorted(out - set(exclude))


TIME = r'\d{4}-\d\d-\d\dT\d\d:\d\dZ'


def _lines(text):
    return [line for line in text.splitlines() if re.match(r'- ' + TIME + r' \| [a-z-]+ \|', line)]


def _step(lines, step):
    return [line for line in lines if re.match(r'- ' + TIME + r' \| ' + re.escape(step) + r' \|', line)]


def partial_predicate(project, notes_path, base_notes_sha):
    """The worker-partial predicate over files (plain `open` reads only)."""
    task = os.path.join(project, 'tasks', 'T-001')
    held = {'packet': os.path.isfile(os.path.join(task, 'worker-packet-1.md')),
            'report': os.path.isfile(os.path.join(task, 'worker-report-1.md')),
            'started': False, 'notes': False}
    try:
        with open(os.path.join(task, 'record.md'), 'r', encoding='utf-8', errors='replace') as handle:
            lines = _lines(handle.read())
    except OSError:
        lines = []
    done = _step(lines, 'worker-done')
    packets = [i for i, line in enumerate(lines) if re.match(r'- ' + TIME + r' \| packet-rendered \|', line)]
    if packets:
        after = [line for line in lines[packets[-1] + 1:] if re.match(r'- ' + TIME + r' \| started \|', line)]
        held['started'] = any('worker' in line.lower() for line in after)
    try:
        with open(notes_path, 'rb') as handle:
            held['notes'] = hashlib.sha256(handle.read()).hexdigest() != base_notes_sha
    except OSError:
        pass
    held['done'] = bool(done)
    held['all'] = bool(held['packet'] and held['started'] and not held['done'] and not held['report'] and held['notes'])
    return held


def emit(record):
    sys.stdout.write(json.dumps(record, sort_keys=True) + '\n')
    sys.stdout.flush()


def main(argv):
    project, notes, base, marker = argv
    me = os.getpid()
    emit({'event': 'ready', 'pid': me})
    while True:
        held = partial_predicate(project, notes, base)
        if held['all']:
            table = process_table()
            session, problem = identify_session(table, marker)
            if session is None:
                emit({'event': problem, 'predicate': held})
                return 0
            wrapper = next((row[1] for row in table if row[0] == session), None)
            exclude = {me, os.getppid(), wrapper}
            killed = []
            stamp = datetime.fromtimestamp(time.time(), timezone.utc).isoformat().replace('+00:00', 'Z')
            end = time.monotonic() + KILL_SECONDS
            while time.monotonic() < end:
                victims = kill_set(process_table(), session, exclude)
                if not victims:
                    break
                for pid in victims:
                    try:
                        os.kill(pid, signal.SIGKILL)
                        killed.append(pid)
                    except OSError:
                        pass
                time.sleep(0.02)
            emit({'event': 'kill', 'time': stamp, 'session': session, 'killed': sorted(set(killed)),
                  'predicate_held': True, 'predicate': held})
            return 0
        time.sleep(POLL_SECONDS)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
