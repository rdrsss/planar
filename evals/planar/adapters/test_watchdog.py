"""Model-free tests of the Planar watchdog script (TEST-I39, TS-9.10).

The script, plugins/planar/scripts/watchdog.py, is run only in a subprocess
with -B and is never imported into the test process. A bare `import watchdog`
here would resolve to evals/planar/adapters/watchdog.py, the eval harness's
whole-job supervisor, and an import of the plugin script would write a
__pycache__ under plugins/planar and change the candidate inventory that the
handoff case pins. One helper runs the script through `runpy.run_path` in such
a subprocess, to simulate CPU time that cannot be read.

Every fixture command is a short python -c one-liner under a temporary
directory, and every limit is a second or two. No test skips.
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[3] / 'plugins/planar/scripts/watchdog.py'
PY = sys.executable
FAST = ['--interval', '0.1', '--grace', '1']
FIELDS = {
    'step', 'kind', 'command', 'pid', 'watchdog_pid', 'start', 'last_progress',
    'last_progress_source', 'hard_limit_s', 'idle_limit_s', 'deadline', 'target',
    'operator', 'flagged', 'flagged_at', 'cpu', 'reported', 'end', 'exit_code', 'reason'}
SLEEP = 'import time; time.sleep({})'
HARNESS = (
    'import runpy, sys\n'
    'module = runpy.run_path(sys.argv[1], run_name="watchdog_under_test")\n'
    'module["ProcessTree"].cpu = lambda self, pids: None\n'
    'sys.exit(module["main"](sys.argv[2:]))')
LINUX_RACE = (
    'import os, runpy, sys\n'
    'module = runpy.run_path(sys.argv[1], run_name="watchdog_under_test")\n'
    'tree = module["ProcessTree"](os.getpid())\n'
    'tree.proc = True\n'
    'tree.clock = 100\n'
    'real = open\n'
    'def racing(path, *args, **kwargs):\n'
    '    if str(path) == "/proc/%d/stat" % os.getpid():\n'
    '        raise ProcessLookupError(3, "No such process")\n'
    '    return real(path, *args, **kwargs)\n'
    'module["ProcessTree"].cpu.__globals__["open"] = racing\n'
    'print(repr(tree.cpu([os.getpid()])))')


def utc(seconds):
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(seconds))


class WatchdogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.pids = []
        self.counter = 0
        self.procs = []

    def tearDown(self):
        for proc in self.procs:
            if proc.poll() is None:
                proc.kill()
            proc.wait()
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream is not None and not stream.closed:
                    stream.close()
        for pid in self.pids:
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        self.tmp.cleanup()

    # --- helpers -----------------------------------------------------------

    def heartbeat_path(self):
        self.counter += 1
        return self.dir / 'scratch-watchdog' / f'inv-{self.counter}.json'

    def argv(self, heartbeat, options, command):
        return [PY, '-B', str(SCRIPT), 'run', '--heartbeat', str(heartbeat), *options, '--', *command]

    def start(self, options, command, heartbeat=None, stdin=subprocess.DEVNULL):
        heartbeat = heartbeat or self.heartbeat_path()
        proc = subprocess.Popen(self.argv(heartbeat, options, command), stdin=stdin,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.procs.append(proc)
        return proc, heartbeat

    def start_unmeasured(self, options, command):
        """Run the script with ProcessTree.cpu simulated as unreadable."""
        heartbeat = self.heartbeat_path()
        proc = subprocess.Popen(
            [PY, '-B', '-c', HARNESS, str(SCRIPT), 'run', '--heartbeat', str(heartbeat), *options, '--', *command],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.procs.append(proc)
        return proc, heartbeat

    def run_wd(self, options, command, timeout=20):
        proc, heartbeat = self.start(options, command)
        out, err = proc.communicate(timeout=timeout)
        return proc.returncode, out, err, heartbeat

    def beat(self, heartbeat):
        return json.loads(Path(heartbeat).read_text(encoding='utf-8'))

    def wait_for(self, check, seconds=10):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            value = check()
            if value:
                return value
            time.sleep(0.05)
        self.fail('condition not reached')

    def sleeper(self, seconds=30):
        proc = subprocess.Popen([PY, '-c', SLEEP.format(seconds)])
        self.procs.append(proc)
        return proc

    def gone(self, pid, seconds=3):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            time.sleep(0.05)
        return False

    def status(self, *paths):
        result = subprocess.run([PY, '-B', str(SCRIPT), 'status', *map(str, paths)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
        return result.returncode, result.stdout

    def write_beat(self, name, **changes):
        record = {
            'step': 'fixture', 'kind': 'work', 'command': ['x'], 'pid': 1, 'watchdog_pid': os.getpid(),
            'start': utc(time.time()), 'last_progress': utc(time.time()), 'last_progress_source': 'start',
            'hard_limit_s': 100.0, 'idle_limit_s': 5.0, 'deadline': None, 'target': None,
            'operator': False, 'flagged': False, 'flagged_at': None, 'cpu': 'ok', 'reported': [],
            'end': None, 'exit_code': None, 'reason': None}
        record.update(changes)
        path = self.dir / name
        path.write_text(json.dumps(record), encoding='utf-8')
        return path

    # --- work steps ----------------------------------------------------------

    def test_work_that_only_prints_is_not_killed(self):
        code = 'import time\nfor i in range(10):\n time.sleep(0.3)\n print(i, flush=True)'
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'work', '--hard', '30', '--idle', '1', *FAST], [PY, '-c', code])
        self.assertEqual(status, 0, err)
        self.assertIn('9', out)
        record = self.beat(heartbeat)
        self.assertEqual(record['last_progress_source'], 'output')
        self.assertEqual(record['reason'], 'exited')

    def test_work_that_only_uses_cpu_is_not_killed(self):
        code = 'import time\nend = time.time() + 3\nwhile time.time() < end:\n pass'
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'work', '--hard', '30', '--idle', '1', *FAST], [PY, '-c', code])
        self.assertEqual(status, 0, err)
        self.assertEqual(out, '')
        record = self.beat(heartbeat)
        self.assertEqual(record['last_progress_source'], 'cpu')
        self.assertEqual(record['cpu'], 'ok')

    def test_work_without_idle_limit_records_300_seconds(self):
        status, out, err, heartbeat = self.run_wd(['--kind', 'work', '--hard', '30', *FAST], [PY, '-c', 'pass'])
        self.assertEqual(status, 0, err)
        self.assertEqual(self.beat(heartbeat)['idle_limit_s'], 300)

    def test_idle_work_is_killed_with_its_children_and_a_message(self):
        marks = self.dir / 'pids'
        code = ('import os, subprocess, sys, time\n'
                'child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])\n'
                f'open({str(marks)!r}, "w").write("%d %d" % (os.getpid(), child.pid))\n'
                'time.sleep(60)')
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'work', '--hard', '30', '--idle', '1', *FAST], [PY, '-c', code])
        pids = [int(p) for p in marks.read_text().split()]
        self.pids.extend(pids)
        self.assertEqual(status, 125, err)
        line = [l for l in err.splitlines() if l.startswith('watchdog:')][0]
        self.assertIn('work', line)
        self.assertIn('idle', line)
        self.assertIn('limit of 1 s', line)
        self.assertIn(f'process tree of {self.beat(heartbeat)["pid"]}', line)
        for pid in pids:
            self.assertTrue(self.gone(pid), f'process {pid} survived the kill')
        record = self.beat(heartbeat)
        self.assertEqual(record['reason'], 'idle-limit')
        self.assertEqual(record['exit_code'], 125)
        self.assertIsNotNone(record['end'])

    def test_work_last_progress_does_not_advance_without_progress(self):
        proc, heartbeat = self.start(['--kind', 'work', '--hard', '30', '--idle', '10', *FAST],
                                     [PY, '-c', SLEEP.format(4)])
        self.wait_for(lambda: heartbeat.exists())
        time.sleep(1.5)
        first = self.beat(heartbeat)['last_progress']
        time.sleep(2)
        second = self.beat(heartbeat)['last_progress']
        self.assertEqual(first, second)
        self.assertEqual(proc.wait(timeout=20), 0)

    def test_work_is_killed_at_its_hard_limit_while_busy(self):
        code = 'while True:\n pass'
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'work', '--hard', '2', '--idle', '30', *FAST], [PY, '-c', code])
        self.assertEqual(status, 124, err)
        self.assertIn('hard limit of 2 s', err)
        record = self.beat(heartbeat)
        self.assertEqual(record['reason'], 'hard-limit')
        self.assertEqual(record['exit_code'], 124)

    def test_work_reads_end_of_file_on_standard_input(self):
        proc, heartbeat = self.start(['--kind', 'work', '--hard', '30', *FAST],
                                     [PY, '-c', 'import sys; print(repr(sys.stdin.read()))'],
                                     stdin=subprocess.PIPE)
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(out.strip(), "''")

    def test_work_exit_code_is_the_steps_own(self):
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'work', '--hard', '30', *FAST], [PY, '-c', 'import sys; sys.exit(7)'])
        self.assertEqual(status, 7)
        record = self.beat(heartbeat)
        self.assertEqual((record['reason'], record['exit_code']), ('exited', 7))

    def test_work_done_by_short_lived_children_is_progress(self):
        spin = 'import time\nend = time.time() + 0.15\nwhile time.time() < end:\n pass'
        code = ('import subprocess, sys, time\n'
                'for i in range(8):\n'
                f' subprocess.run([sys.executable, "-c", {spin!r}])\n'
                ' time.sleep(0.4)')
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'work', '--hard', '30', '--idle', '1.5', '--interval', '1', '--grace', '1'],
            [PY, '-c', code], timeout=40)
        self.assertEqual(status, 0, err)
        self.assertEqual(out, '')
        record = self.beat(heartbeat)
        self.assertEqual(record['reason'], 'exited')
        self.assertEqual(record['last_progress_source'], 'cpu')

    def test_work_in_a_descendant_with_its_own_session_is_progress_and_is_killed(self):
        marks = self.dir / 'detached'
        spin = 'while True:\n pass'
        code = ('import os, subprocess, sys, time\n'
                f'child = subprocess.Popen([sys.executable, "-c", {spin!r}], start_new_session=True)\n'
                f'open({str(marks)!r}, "w").write(str(child.pid))\n'
                'time.sleep(60)')
        proc, heartbeat = self.start(['--kind', 'work', '--hard', '4', '--idle', '1', *FAST], [PY, '-c', code])
        pid = int(self.wait_for(lambda: marks.exists() and marks.read_text()))
        self.pids.append(pid)
        out, err = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 124, err)
        record = self.beat(heartbeat)
        self.assertEqual(record['reason'], 'hard-limit')
        self.assertTrue(self.gone(pid), f'process {pid} survived the kill')

    def test_work_whose_cpu_time_cannot_be_read_is_never_idle_killed(self):
        proc, heartbeat = self.start_unmeasured(
            ['--kind', 'work', '--hard', '30', '--idle', '1', *FAST], [PY, '-c', SLEEP.format(4)])
        self.wait_for(lambda: heartbeat.exists() and self.beat(heartbeat)['cpu'] == 'unavailable')
        code, out = self.status(heartbeat)
        self.assertEqual(code, 0, out)
        self.assertIn('unmeasured', out)
        self.assertNotIn('stale', out)
        stdout, stderr = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 0, stderr)
        record = self.beat(heartbeat)
        self.assertEqual(record['reason'], 'exited')
        self.assertEqual(record['cpu'], 'unavailable')
        self.assertTrue(record['reported'])

    def test_work_cpu_read_skips_a_member_that_exits_mid_read(self):
        result = subprocess.run(
            [PY, '-B', '-c', LINUX_RACE, str(SCRIPT)], stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), '{}')

    # --- wait steps ------------------------------------------------------------

    def advancing(self, options, command):
        proc, heartbeat = self.start(options, command)
        self.wait_for(lambda: heartbeat.exists())
        time.sleep(1.5)
        first = self.beat(heartbeat)['last_progress']
        time.sleep(2)
        second = self.beat(heartbeat)['last_progress']
        self.assertEqual(proc.wait(timeout=20), 0, proc.stderr.read())
        self.assertLess(first, second)
        record = self.beat(heartbeat)
        self.assertFalse(record['flagged'])
        self.assertEqual(record['last_progress_source'], 'target')
        return record

    def test_wait_on_a_live_process_is_not_killed(self):
        target = self.sleeper()
        self.advancing(['--kind', 'wait', '--idle', '1', '--target-pid', str(target.pid), *FAST],
                       [PY, '-c', SLEEP.format(4)])

    def test_wait_on_a_growing_log_is_not_killed(self):
        log = self.dir / 'log.txt'
        log.write_text('start\n')
        done = threading.Event()

        def grow():
            while not done.is_set():
                with open(log, 'a') as handle:
                    handle.write('line\n')
                time.sleep(0.3)
        thread = threading.Thread(target=grow, daemon=True)
        thread.start()
        try:
            self.advancing(['--kind', 'wait', '--idle', '1', '--target-log', str(log), *FAST],
                           [PY, '-c', SLEEP.format(4)])
        finally:
            done.set()
            thread.join()

    def test_wait_on_a_changing_file_is_not_killed(self):
        path = self.dir / 'state.txt'
        path.write_text('0')
        done = threading.Event()

        def change():
            count = 0
            while not done.is_set():
                count += 1
                temporary = self.dir / 'state.tmp'
                temporary.write_text(str(count))
                os.replace(temporary, path)
                time.sleep(0.3)
        thread = threading.Thread(target=change, daemon=True)
        thread.start()
        try:
            self.advancing(['--kind', 'wait', '--idle', '1', '--target-file', str(path), *FAST],
                           [PY, '-c', SLEEP.format(4)])
        finally:
            done.set()
            thread.join()

    def test_wait_with_a_dead_target_is_flagged_not_killed(self):
        target = self.sleeper()
        target.kill()
        target.wait()
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'wait', '--idle', '1', '--target-pid', str(target.pid), *FAST],
            [PY, '-c', SLEEP.format(2)])
        self.assertEqual(status, 0, err)
        record = self.beat(heartbeat)
        self.assertTrue(record['flagged'])
        self.assertIsNotNone(record['flagged_at'])
        self.assertIn('not killed', err)
        self.assertTrue(record['reported'])
        self.assertEqual(record['reason'], 'exited')

    def test_wait_on_a_still_log_is_flagged_not_killed(self):
        log = self.dir / 'still.txt'
        log.write_text('nothing more\n')
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'wait', '--idle', '1', '--target-log', str(log), *FAST],
            [PY, '-c', SLEEP.format(2.5)])
        self.assertEqual(status, 0, err)
        self.assertTrue(self.beat(heartbeat)['flagged'])

    def test_wait_on_a_missing_file_is_flagged_not_killed(self):
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'wait', '--idle', '1', '--target-file', str(self.dir / 'absent'), *FAST],
            [PY, '-c', SLEEP.format(1.5)])
        self.assertEqual(status, 0, err)
        self.assertTrue(self.beat(heartbeat)['flagged'])

    def test_wait_is_killed_at_an_explicit_deadline(self):
        target = self.sleeper()
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'wait', '--hard', '2', '--idle', '30', '--target-pid', str(target.pid), *FAST],
            [PY, '-c', SLEEP.format(60)])
        self.assertEqual(status, 124, err)
        self.assertIn('wait step killed at its hard limit of 2 s', err)
        self.assertEqual(self.beat(heartbeat)['reason'], 'hard-limit')

    def test_wait_on_the_operator_keeps_standard_input_open(self):
        target = self.sleeper()
        proc, heartbeat = self.start(
            ['--kind', 'wait', '--operator', '--target-pid', str(target.pid), *FAST],
            [PY, '-c', 'import sys; print("got", sys.stdin.readline().strip())'],
            stdin=subprocess.PIPE)
        self.wait_for(lambda: heartbeat.exists())
        time.sleep(0.5)
        self.assertIsNone(proc.poll())
        proc.stdin.write('hello\n')
        proc.stdin.flush()
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 0, err)
        self.assertIn('got hello', out)
        self.assertTrue(self.beat(heartbeat)['operator'])

    # --- undeclared steps -------------------------------------------------------

    def test_undeclared_step_is_reported_never_killed(self):
        status, out, err, heartbeat = self.run_wd(
            FAST, [PY, '-c', 'import time, sys; time.sleep(1.5); sys.exit(3)'])
        self.assertEqual(status, 3)
        record = self.beat(heartbeat)
        self.assertEqual(record['kind'], 'undeclared')
        self.assertTrue(record['reported'])
        self.assertEqual(record['reason'], 'exited')

    def test_undeclared_step_refuses_limits(self):
        heartbeat = self.heartbeat_path()
        result = subprocess.run(self.argv(heartbeat, ['--hard', '5'], [PY, '-c', 'pass']),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
        self.assertEqual(result.returncode, 121)
        self.assertIn('refused', result.stderr)
        self.assertFalse(heartbeat.exists())

    # --- the heartbeat and the ends -----------------------------------------------

    def test_a_command_line_is_refused_before_anything_starts(self):
        marks = self.dir / 'ran'
        command = [PY, '-c', f'open({str(marks)!r}, "w").write("x")']
        for options in (['--kind', 'work'], ['--kind', 'wait'],
                        ['--kind', 'work', '--hard', '5', '--operator'],
                        ['--kind', 'wait', '--target-pid', '1', '--target-log', 'x']):
            heartbeat = self.heartbeat_path()
            result = subprocess.run(self.argv(heartbeat, options, command), stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, timeout=20)
            self.assertEqual(result.returncode, 121, options)
            self.assertFalse(heartbeat.exists())
        self.assertFalse(marks.exists())
        existing = self.dir / 'there.json'
        existing.write_text('{}')
        result = subprocess.run(self.argv(existing, ['--kind', 'work', '--hard', '5'], command),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
        self.assertEqual(result.returncode, 121)
        result = subprocess.run(self.argv(self.dir / 'beat.txt', ['--kind', 'work', '--hard', '5'], command),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
        self.assertEqual(result.returncode, 121)

    def test_a_command_that_cannot_start_exits_122(self):
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'work', '--hard', '5', *FAST], [str(self.dir / 'no-such-command')])
        self.assertEqual(status, 122)
        record = self.beat(heartbeat)
        self.assertEqual((record['reason'], record['exit_code']), ('start-failed', 122))

    def test_the_heartbeat_names_the_step_and_every_end_is_recorded(self):
        status, out, err, heartbeat = self.run_wd(
            ['--kind', 'work', '--hard', '30', '--step', 'a named step', *FAST], [PY, '-c', 'print("x")'])
        record = self.beat(heartbeat)
        self.assertEqual(set(record), FIELDS)
        self.assertEqual(record['step'], 'a named step')
        self.assertEqual(record['kind'], 'work')
        self.assertIsInstance(record['pid'], int)
        self.assertEqual(record['hard_limit_s'], 30)
        self.assertTrue(record['deadline'].endswith('Z'))
        for name in ('start', 'last_progress', 'end'):
            self.assertRegex(record[name], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$')
        self.assertEqual((record['reason'], record['exit_code']), ('exited', 0))

    def test_signalling_the_watchdog_kills_the_group_and_records_the_end(self):
        marks = self.dir / 'pid'
        code = f'import os, time; open({str(marks)!r}, "w").write(str(os.getpid())); time.sleep(60)'
        proc, heartbeat = self.start(['--kind', 'work', '--hard', '60', '--idle', '60', *FAST], [PY, '-c', code])
        pid = int(self.wait_for(lambda: marks.exists() and marks.read_text()))
        self.pids.append(pid)
        proc.send_signal(signal.SIGTERM)
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 128 + signal.SIGTERM, err)
        self.assertTrue(self.gone(pid))
        record = self.beat(heartbeat)
        self.assertEqual((record['reason'], record['exit_code']), ('signalled', 143))

    # --- staleness, through status ---------------------------------------------------

    def test_status_reports_a_heartbeat_whose_watchdog_is_gone_as_stale(self):
        dead = subprocess.Popen([PY, '-c', 'pass'])
        dead.wait()
        path = self.write_beat('gone.json', watchdog_pid=dead.pid)
        code, out = self.status(path)
        self.assertEqual(code, 1)
        self.assertIn('gone.json: stale (watchdog gone)', out)

    def test_status_reports_a_work_heartbeat_idle_past_its_limit_as_stale(self):
        old = self.write_beat('old.json', last_progress=utc(time.time() - 5 - 70))
        fresh = self.write_beat('fresh.json', last_progress=utc(time.time() - 5 - 30))
        code, out = self.status(old)
        self.assertEqual(code, 1)
        self.assertIn('old.json: stale (work idle past its limit)', out)
        code, out = self.status(fresh)
        self.assertEqual(code, 0)
        self.assertIn('fresh.json: live', out)

    def test_status_reports_unmeasured_cpu_as_not_stale_while_the_watchdog_lives(self):
        old = time.time() - 5 - 70
        live = self.write_beat('unmeasured.json', cpu='unavailable', last_progress=utc(old))
        code, out = self.status(live)
        self.assertEqual(code, 0)
        self.assertIn('unmeasured.json: unmeasured', out)
        self.assertNotIn('stale', out)
        dead = subprocess.Popen([PY, '-c', 'pass'])
        dead.wait()
        gone = self.write_beat('unmeasured-gone.json', cpu='unavailable', last_progress=utc(old),
                               watchdog_pid=dead.pid)
        code, out = self.status(gone)
        self.assertEqual(code, 1)
        self.assertIn('unmeasured-gone.json: stale (watchdog gone)', out)

    def test_status_does_not_call_a_flagged_wait_stale(self):
        path = self.write_beat('flagged.json', kind='wait', flagged=True,
                               flagged_at=utc(time.time() - 600), last_progress=utc(time.time() - 600))
        code, out = self.status(path)
        self.assertEqual(code, 0)
        self.assertIn('flagged.json: flagged', out)
        self.assertNotIn('stale', out)

    def test_status_reads_an_ended_file_and_a_directory_and_changes_nothing(self):
        directory = self.dir / 'beats'
        directory.mkdir()
        ended = self.write_beat('ended.json', end=utc(time.time()), exit_code=124, reason='hard-limit')
        os.replace(ended, directory / 'ended.json')
        (directory / '.hidden.json').write_text('not json')
        (directory / 'broken.json').write_text('not json')
        before = sorted(p.name for p in directory.iterdir())
        code, out = self.status(directory)
        self.assertIn('ended.json: ended (hard-limit, exit code 124)', out)
        self.assertIn('broken.json: unreadable', out)
        self.assertNotIn('.hidden', out)
        self.assertEqual(code, 1)
        self.assertEqual(before, sorted(p.name for p in directory.iterdir()))

    def test_status_on_a_missing_path_or_directory_holds_no_heartbeat(self):
        for missing in (self.dir / 'nothing.json', self.dir / 'no-such-directory'):
            code, out = self.status(missing)
            self.assertEqual(code, 0)
            self.assertEqual(out.strip(), '')


if __name__ == '__main__':
    unittest.main()
