#!/usr/bin/env python3
"""Run a long shell step under a watchdog, with a declared kind and a heartbeat.

Implements PRD-R35 and PRD-R48 (run records, project scratch), TS-9.10 (long
shell steps run under a watchdog), TS-7.8 (start-of-run reconciliation reads
the heartbeat files) and layout entries LAY-11.1 and LAY-11.2.

This is the second shipped helper that PRD-N6's engine-free rule excepts, after
the digest helper of process introspection (TS-27.3). It uses the Python 3
standard library only, needs no `timeout` command (not installed on every
host), and imports nothing from the plugin or from evals/.

  run --heartbeat PATH [--kind work|wait] [--step TEXT] [--hard S] [--idle S]
      [--grace S] [--interval S]
      [--target-pid PID | --target-log PATH | --target-file PATH] [--operator]
      -- COMMAND [ARG]...
  status PATH...

`run` starts COMMAND as the leader of its own process group, copies its output
through unchanged, and writes the heartbeat file PATH (LAY-11.2). The kinds are
those of TS-9.10:

  work       A step meant to make progress. Standard input is closed. Killed
             when neither its output nor the CPU time of its process tree has
             grown for --idle seconds (300 by default), or at --hard (required).
  wait       A step meant to wait on one target: a process, a log that should
             grow or a file that should change. Silence never kills it. It is
             killed only at an explicit --hard deadline; with none, a target
             that shows no life is flagged in the heartbeat and reported.
             --operator keeps standard input open.
  (none)     No declared kind: only reported, never killed.

The whole process group is killed (SIGTERM, then SIGKILL after --grace). The
heartbeat is rewritten only for the step's own progress, a flag change, a report
line or the end; no timer refreshes it, so a fresh heartbeat proves the step,
not a watcher, is alive. Anything uncertain is reported, never killed.

`status` reads heartbeat files (or the .json files of a directory) and prints
one line each, `<path>: <state> (<reason>)`, with the state ended, stale,
flagged, live or unreadable. It kills, removes and changes nothing.

Exit codes of `run`: the step's own; 121 a refused command line; 122 the
command could not be started; 124 killed at the hard limit; 125 killed at the
idle limit; 128 plus the signal when the watchdog itself was signalled. Exit
codes of `status`: 0 when no file is stale or unreadable, 1 otherwise. A path
that does not exist holds no heartbeat: it prints nothing and does not change
the exit code.
"""
import argparse
import calendar
import json
import os
import shlex
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

REFUSED = 121
START_FAILED = 122
HARD_LIMIT = 124
IDLE_LIMIT = 125
DEFAULT_IDLE = 300.0
DEFAULT_GRACE = 10.0
DEFAULT_INTERVAL = 1.0
STALE_MARGIN = 60.0
DRAIN_SECONDS = 2.0
WRITE_EVERY = 1.0


def utc(seconds=None):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(seconds))


def number(value):
    return format(value, 'g')


class Parser(argparse.ArgumentParser):
    def error(self, message):
        refuse(message)


def refuse(reason):
    sys.stderr.write(f'watchdog: refused: {reason}\n')
    sys.stderr.flush()
    raise SystemExit(REFUSED)


def positive(text):
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f'not a number: {text}')
    if not value > 0 or value == float('inf'):
        raise argparse.ArgumentTypeError(f'not a positive number of seconds: {text}')
    return value


def positive_int(text):
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f'not a process ID: {text}')
    if value <= 0:
        raise argparse.ArgumentTypeError(f'not a process ID: {text}')
    return value


def build_parser():
    parser = Parser(prog='watchdog.py', description=__doc__.split('\n')[0])
    sub = parser.add_subparsers(dest='command_name', parser_class=Parser)
    run = sub.add_parser('run', help='run a step under the watchdog')
    run.add_argument('--heartbeat', required=True)
    run.add_argument('--kind', choices=['work', 'wait'])
    run.add_argument('--step')
    run.add_argument('--hard', type=positive)
    run.add_argument('--idle', type=positive)
    run.add_argument('--grace', type=positive, default=DEFAULT_GRACE)
    run.add_argument('--interval', type=positive, default=DEFAULT_INTERVAL)
    run.add_argument('--target-pid', type=positive_int)
    run.add_argument('--target-log')
    run.add_argument('--target-file')
    run.add_argument('--operator', action='store_true')
    status = sub.add_parser('status', help='read heartbeat files')
    status.add_argument('paths', nargs='+')
    return parser


def check_run_arguments(args, command):
    if not command:
        refuse('no command after --')
    targets = [t for t in (args.target_pid, args.target_log, args.target_file) if t is not None]
    heartbeat = Path(args.heartbeat)
    if heartbeat.suffix != '.json':
        refuse(f'the heartbeat path does not end in .json: {args.heartbeat}')
    if heartbeat.exists():
        refuse(f'the heartbeat file already exists: {args.heartbeat}')
    if args.kind is None:
        for name, given in (('--hard', args.hard is not None), ('--idle', args.idle is not None),
                            ('a target', bool(targets)), ('--operator', args.operator)):
            if given:
                refuse(f'{name} needs a declared kind')
    elif args.kind == 'work':
        if args.hard is None:
            refuse('a work step needs --hard')
        if targets:
            refuse('a work step takes no target')
        if args.operator:
            refuse('a work step takes no --operator')
    else:
        if len(targets) != 1:
            refuse('a wait step needs exactly one of --target-pid, --target-log, --target-file')


# --- progress signals ------------------------------------------------------

def parse_cpu_time(text):
    """[[DD-]HH:]MM:SS[.ss] as seconds."""
    days = 0.0
    if '-' in text:
        day, text = text.split('-', 1)
        days = float(day)
    parts = [float(p) for p in text.split(':')]
    seconds = 0.0
    for part in parts:
        seconds = seconds * 60 + part
    return days * 86400 + seconds


class CpuSampler:
    """CPU time of every process whose process group is the step's."""

    def __init__(self, pgid):
        self.pgid = pgid
        self.seen = {}
        self.proc = os.path.isdir('/proc/self')
        try:
            self.clock = os.sysconf('SC_CLK_TCK')
        except (ValueError, OSError, AttributeError):
            self.clock = 0
            self.proc = False

    def members(self):
        """{pid: cpu seconds} of the group, or None when unreadable."""
        if self.proc:
            found = {}
            try:
                names = os.listdir('/proc')
            except OSError:
                return None
            for name in names:
                if not name.isdigit():
                    continue
                try:
                    with open(f'/proc/{name}/stat', 'rb') as handle:
                        raw = handle.read().decode('utf-8', 'replace')
                except OSError:
                    continue
                rest = raw[raw.rfind(')') + 2:].split()
                try:
                    if int(rest[2]) != self.pgid:
                        continue
                    found[int(name)] = (int(rest[11]) + int(rest[12])) / self.clock
                except (IndexError, ValueError):
                    continue
            return found
        try:
            result = subprocess.run(['ps', '-A', '-o', 'pid=,pgid=,time='], stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return None
        if result.returncode != 0:
            return None
        found = {}
        for line in result.stdout.decode('utf-8', 'replace').splitlines():
            fields = line.split()
            if len(fields) != 3:
                continue
            try:
                if int(fields[1]) == self.pgid:
                    found[int(fields[0])] = parse_cpu_time(fields[2])
            except ValueError:
                continue
        return found

    def sample(self):
        """True when some member's CPU grew, False when none, None when unreadable."""
        members = self.members()
        if members is None:
            return None
        grew = False
        for pid, cpu in members.items():
            previous = self.seen.get(pid)
            if (previous is None and cpu > 0) or (previous is not None and cpu > previous):
                grew = True
            self.seen[pid] = cpu
        return grew

    def alive(self):
        members = self.members()
        return sorted(members) if members else []


class Target:
    """The life of a wait step's target, sampled."""

    def __init__(self, args):
        self.pid, self.log, self.file = args.target_pid, args.target_log, args.target_file
        self.last = None
        if self.log is not None:
            self.last = self.size()
        if self.file is not None:
            self.last = self.signature()

    def describe(self):
        if self.pid is not None:
            return f'process {self.pid}'
        return f'log {self.log}' if self.log is not None else f'file {self.file}'

    def record(self):
        if self.pid is not None:
            return {'pid': self.pid}
        return {'log': self.log} if self.log is not None else {'file': self.file}

    def size(self):
        try:
            return os.stat(self.log).st_size
        except OSError:
            return None

    def signature(self):
        try:
            info = os.stat(self.file)
        except OSError:
            return None
        return (info.st_ino, info.st_size, info.st_mtime_ns)

    def sample(self):
        """(shows life this sample, target missing)."""
        if self.pid is not None:
            try:
                os.kill(self.pid, 0)
            except ProcessLookupError:
                return False, True
            except PermissionError:
                pass
            return True, False
        if self.log is not None:
            now = self.size()
            alive = now is not None and (self.last is None or now > self.last)
            self.last = now
            return alive, now is None
        now = self.signature()
        alive = now is not None and now != self.last
        self.last = now
        return alive, now is None


# --- output copying --------------------------------------------------------

class Output:
    def __init__(self):
        self.lock = threading.Lock()
        self.count = 0
        self.threads = []

    def pump(self, source, fd):
        while True:
            try:
                chunk = os.read(source, 65536)
            except OSError:
                break
            if not chunk:
                break
            with self.lock:
                self.count += len(chunk)
            view = memoryview(chunk)
            try:
                while view:
                    view = view[os.write(fd, view):]
            except OSError:
                pass

    def start(self, source, fd):
        thread = threading.Thread(target=self.pump, args=(source, fd), daemon=True)
        thread.start()
        self.threads.append(thread)

    def total(self):
        with self.lock:
            return self.count

    def drain(self, seconds):
        until = time.monotonic() + seconds
        for thread in self.threads:
            thread.join(max(0.0, until - time.monotonic()))


# --- the heartbeat file ----------------------------------------------------

class Heartbeat:
    def __init__(self, path, record):
        self.path = Path(path)
        self.record = record
        self.dirty = False
        self.written = None
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def write(self):
        text = json.dumps(self.record, sort_keys=True, indent=2) + '\n'
        temporary = self.path.with_name(f'.{self.path.name}.tmp')
        temporary.write_text(text, encoding='utf-8')
        os.replace(temporary, self.path)
        self.dirty = False
        self.written = time.monotonic()

    def progress(self, source):
        self.record['last_progress'] = utc()
        self.record['last_progress_source'] = source
        self.dirty = True

    def report(self, line):
        self.record['reported'].append(line)
        self.write()

    def flag(self, flagged):
        if flagged == self.record['flagged']:
            return
        self.record['flagged'] = flagged
        self.record['flagged_at'] = utc() if flagged else None
        self.write()

    def flush(self, now):
        if self.dirty and (self.written is None or now - self.written >= WRITE_EVERY):
            self.write()

    def end(self, reason, code):
        self.record['end'] = utc()
        self.record['exit_code'] = code
        self.record['reason'] = reason
        self.write()


def note(text):
    sys.stderr.write(text + '\n')
    sys.stderr.flush()


def signal_group(pgid, signum):
    """Signal the group; False when it is gone (or only zombies are left: EPERM on macOS)."""
    try:
        os.killpg(pgid, signum)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def kill_group(proc, pgid, grace):
    signal_group(pgid, signal.SIGTERM)
    until = time.monotonic() + grace
    while time.monotonic() < until:
        proc.poll()
        if not signal_group(pgid, 0):
            break
        time.sleep(0.02)
    signal_group(pgid, signal.SIGKILL)
    try:
        proc.wait(timeout=max(grace, 1.0))
    except subprocess.TimeoutExpired:
        pass


def exit_code_of(proc):
    code = proc.returncode
    if code is None:
        return 1
    return 128 - code if code < 0 else code


def run(args, command):
    kind = args.kind or 'undeclared'
    step = args.step or shlex.join(command)
    idle = args.idle if args.idle is not None else (DEFAULT_IDLE if kind != 'undeclared' else None)
    started_wall = time.time()
    target = Target(args) if kind == 'wait' else None
    record = {
        'step': step, 'kind': kind, 'command': list(command), 'pid': None,
        'watchdog_pid': os.getpid(), 'start': utc(started_wall), 'last_progress': utc(started_wall),
        'last_progress_source': 'start', 'hard_limit_s': args.hard, 'idle_limit_s': idle,
        'deadline': utc(started_wall + args.hard) if args.hard is not None else None,
        'target': target.record() if target else None, 'operator': bool(args.operator),
        'flagged': False, 'flagged_at': None, 'cpu': 'ok', 'reported': [],
        'end': None, 'exit_code': None, 'reason': None,
    }
    beat = Heartbeat(args.heartbeat, record)
    keep_stdin = kind == 'undeclared' or (kind == 'wait' and args.operator)
    try:
        proc = subprocess.Popen(command, start_new_session=True,
                                stdin=None if keep_stdin else subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as error:
        record['reported'].append(f'could not start: {error}')
        beat.end('start-failed', START_FAILED)
        note(f'watchdog: could not start the step: {error}')
        return START_FAILED
    pgid = proc.pid
    record['pid'] = pgid
    start = time.monotonic()
    output = Output()
    output.start(proc.stdout.fileno(), 1)
    output.start(proc.stderr.fileno(), 2)
    stop = threading.Event()
    received = []

    def on_signal(number_, frame):
        received.append(number_)
        stop.set()

    for name in ('SIGTERM', 'SIGINT', 'SIGHUP'):
        signal.signal(getattr(signal, name), on_signal)
    if kind == 'undeclared':
        record['reported'].append('no declared kind: reported only, never killed')
        note('watchdog: the step has no declared kind: reported only, never killed')
    beat.write()

    cpu = CpuSampler(pgid)
    seen_output = 0
    last_life = start
    final = None
    while True:
        stop.wait(args.interval)
        if received:
            final = ('signalled', None, received[0])
            break
        if proc.poll() is not None:
            break
        now = time.monotonic()
        if kind in ('work', 'undeclared'):
            total = output.total()
            grew_output = total != seen_output
            seen_output = total
            grew_cpu = cpu.sample() if record['cpu'] == 'ok' else None
            if grew_cpu is None and record['cpu'] == 'ok':
                record['cpu'] = 'unavailable'
                beat.report('CPU time of the process tree cannot be read: never killed at the idle limit')
            if grew_output or grew_cpu:
                last_life = now
                beat.progress('output' if grew_output else 'cpu')
            if kind == 'work':
                if args.hard is not None and now - start >= args.hard:
                    final = ('hard-limit', args.hard, None)
                    break
                if record['cpu'] == 'ok' and now - last_life >= idle:
                    final = ('idle-limit', idle, None)
                    break
        else:
            alive, missing = target.sample()
            if alive:
                last_life = now
                beat.progress('target')
                if record['flagged']:
                    beat.flag(False)
            elif not record['flagged'] and (missing or now - last_life >= idle):
                beat.flag(True)
                beat.report(f'wait target shows no life: {target.describe()}')
                note(f'watchdog: wait target {target.describe()} shows no life: step flagged, not killed')
            if args.hard is not None and now - start >= args.hard:
                final = ('hard-limit', args.hard, None)
                break
        beat.flush(now)

    if final is None:
        output.drain(DRAIN_SECONDS)
        if kind != 'wait' and output.total() != seen_output:
            beat.progress('output')
        code = exit_code_of(proc)
        left = [pid for pid in cpu.alive() if pid != pgid]
        if left:
            line = 'members of the step\'s process group are still alive: ' + ', '.join(map(str, left))
            record['reported'].append(line)
            note(f'watchdog: {line}')
        beat.end('exited', code)
        return code
    reason, limit, signum = final
    kill_group(proc, pgid, args.grace)
    output.drain(DRAIN_SECONDS)
    if reason == 'signalled':
        code = 128 + signum
    else:
        code = HARD_LIMIT if reason == 'hard-limit' else IDLE_LIMIT
        note(f'watchdog: {kind} step killed at its {reason.split("-")[0]} limit of {number(limit)} s: '
             f'process group {pgid}, {step}')
    beat.end(reason, code)
    return code


# --- status ----------------------------------------------------------------

def pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def parse_utc(text):
    return calendar.timegm(time.strptime(text, '%Y-%m-%dT%H:%M:%SZ'))


def classify(path):
    """(state, reason) of one heartbeat file, by the staleness rule of TS-9.10."""
    try:
        record = json.loads(Path(path).read_text(encoding='utf-8'))
        if not isinstance(record, dict):
            raise ValueError('not a JSON object')
        if record.get('end'):
            return 'ended', f'{record.get("reason")}, exit code {record.get("exit_code")}'
        if not pid_alive(record.get('watchdog_pid')):
            return 'stale', 'watchdog gone'
        if record.get('kind') == 'work':
            age = time.time() - parse_utc(record['last_progress'])
            if age > float(record['idle_limit_s']) + STALE_MARGIN:
                return 'stale', 'work idle past its limit'
        if record.get('kind') == 'wait' and record.get('flagged'):
            return 'flagged', f'wait target shows no life since {record.get("flagged_at")}'
        return 'live', f'{record.get("kind")} step {record.get("step")}'
    except (OSError, ValueError, KeyError, TypeError) as error:
        return 'unreadable', str(error).replace('\n', ' ')


def status(paths):
    files = []
    for raw in paths:
        path = Path(raw)
        if path.is_dir():
            files.extend(sorted(p for p in path.iterdir()
                                if p.suffix == '.json' and not p.name.startswith('.') and p.is_file()))
        elif path.exists():
            files.append(path)
        # A path that does not exist holds no heartbeat: it adds no file.
    bad = False
    for path in files:
        state, reason = classify(path)
        print(f'{path}: {state} ({reason})')
        bad = bad or state in ('stale', 'unreadable')
    return 1 if bad else 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = []
    if '--' in argv:
        cut = argv.index('--')
        argv, command = argv[:cut], argv[cut + 1:]
    args = build_parser().parse_args(argv)
    if args.command_name == 'status':
        if command:
            refuse('status takes no command')
        return status(args.paths)
    if args.command_name != 'run':
        refuse('a subcommand is needed: run or status')
    check_run_arguments(args, command)
    return run(args, command)


if __name__ == '__main__':
    sys.exit(main())
