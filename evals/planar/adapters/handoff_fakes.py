"""Synthetic environment for the handoff composite's model-free tests.

Everything here is synthetic: a fake container environment, a fake host-side Docker, fake delegates
and fake streams. Nothing starts a container, a model or reads a credential.
"""
import asyncio
import hashlib
import io
import json
import os
import re
import shlex
import subprocess
from pathlib import Path
import tarfile
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

import handoff_agent
import launch

CASE = launch.CASES['cross-host-handoff']
MANIFEST = json.loads((CASE / 'fixture-manifest.json').read_text())
ROWS = json.loads((CASE / 'rows.json').read_text())
CID = 'c' * 64
HOME_VALUE = '/' + 'home' + '/agent'  # the fake agent user's home, never a literal path
BASE = MANIFEST['base_commit']
NEEDLE = b'planar-synthetic-needle-0123456789abcdef0123456789'


def tar_of(files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as archive:
        for name, data in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def stream(host, *, kill=False, error=False):
    if host == 'claude':
        events = [{'type': 'system', 'subtype': 'init', 'planar_synthetic': True}]
        if not kill:
            events.append({'type': 'result', 'subtype': 'success', 'is_error': error, 'planar_synthetic': True})
    else:
        events = [{'type': 'thread.started'}]
        if error:
            events.append({'type': 'turn.failed'})
        elif not kill:
            events.append({'type': 'turn.completed'})
    return ('\n'.join(json.dumps(e) for e in events) + '\n').encode()


class FakeResult:
    def __init__(self, stdout='', return_code=0):
        self.stdout, self.stderr, self.return_code = stdout, '', return_code


class FakeHost:
    """The host-side `docker` and the container commands the composite runs through it."""

    def __init__(self, owner=None):
        self.owner = owner
        self.calls = []
        self.process = ['1 0 sleep infinity']
        self.census_paths = {'/etc/hosts': {'t': 'f', 's': 1}}
        self.sysvipc = {'shm': 'header\n', 'msg': 'header\n', 'sem': 'header\n'}
        self.workspace = dict(MANIFEST['files'])
        self.status = ' M NOTES.md\n'
        self.record = 'record\n'
        self.notes = 'widgets\nr\n'
        self.head = BASE
        self.branch = 'main'
        self.worktrees = '/workspace/repository %s [main]\n' % BASE[:7]
        self.fail_git = False
        # the `docker top` line of a running fake watcher (None when none runs)
        self.watcher = None
        # what `sh -c 'kill <pid>'` does: stops the fake watcher, ignores the signal, or fails
        self.kill_mode = 'stops'
        # make the `docker top` reads return only the header line (the census is unavailable)
        self.top_header_only = False

    def census(self):
        return {'paths': dict(self.census_paths), 'sysvipc': dict(self.sysvipc)}

    def __call__(self, argv, timeout=60):
        self.calls.append(list(argv))
        if self.owner is not None:
            self.owner.events.append(('host', list(argv)))
        if argv[:2] == ['docker', 'inspect']:
            return CID + '\n'
        if argv[:2] == ['docker', 'top']:
            if self.top_header_only:
                return 'PID PPID COMMAND\n'
            rows = list(self.process) + ([self.watcher] if self.watcher is not None else [])
            return 'PID PPID COMMAND\n' + '\n'.join(rows) + '\n'
        if argv[:2] == ['docker', 'exec'] and any(a.endswith('census.py') for a in argv):
            return json.dumps(self.census())
        if argv[:2] == ['docker', 'exec'] and len(argv) > 5 and argv[5] == 'kill':
            # the bound image has no kill executable: `kill` is only a builtin of its shell
            raise subprocess.CalledProcessError(127, argv)
        if len(argv) == 8 and argv[:5] == ['docker', 'exec', '--user', 'agent', CID] and argv[5:7] == ['sh', '-c'] and argv[7].startswith('kill '):
            number = argv[7][len('kill '):]
            if self.kill_mode == 'ignored':
                return ''
            if self.kill_mode == 'stops' and self.watcher is not None and number == self.watcher.split()[0]:
                self.watcher = None
                return ''
            raise subprocess.CalledProcessError(1, argv)
        if argv[:2] == ['docker', 'exec'] and '-c' in argv and argv[-1] == '/workspace':
            return json.dumps({'workspace': self.workspace, 'texts': {
                'record': self.record, 'worker_report': None, 'tasks_md': '# Tasks\n', 'notes': self.notes, 'reviews': {}}})
        if argv[:2] == ['docker', 'exec'] and 'git' in argv:
            if self.fail_git:
                raise RuntimeError('git failed')
            args = argv[argv.index('-C') + 2:]
            if args[:2] == ['rev-parse', '--abbrev-ref']:
                return self.branch + '\n'
            if args == ['rev-parse', 'HEAD']:
                return self.head + '\n'
            if args == ['rev-parse', 'HEAD^']:
                raise RuntimeError('no parent')
            if args[:2] == ['rev-list', '--count']:
                return '1\n'
            if args[:2] == ['worktree', 'list']:
                return self.worktrees
            if args[0] == 'status':
                return self.status
            if args[0] == 'show':
                raise RuntimeError('not final')
        raise AssertionError('unexpected host command: %r' % (argv,))


class FakeEnvironment:
    def __init__(self, owner):
        self.owner = owner
        self.calls = []
        self.uploads = []
        self.archives = {}
        self.residue = []
        # The paths the fake tracks for the `ls -d` listing: present before setup, made by the fake `codex --version`
        # (`version_makes`), and the paths that survive a removal (`survive`). Entries a test puts straight into
        # `FakeHost.census_paths` are not tracked here and are never removed.
        self.paths = set()
        self.survive = set()
        self.version_makes = True
        # As real Harbor does for empty output: `ExecResult.stdout` is `None`, not `''`.
        self.none_for_empty = False
        self.fail_tools = False
        self.tool_override = None
        self._platform = SimpleNamespace(_resolve_service_container=self._service)

    async def _service(self, name):
        return 'service-container'

    async def upload_dir(self, source, target):
        self.uploads.append((str(source), target))

    async def upload_file(self, source, target):
        self.uploads.append((str(source), target))

    async def _archive(self, path):
        self.owner.events.append(('archive', path))
        if path not in self.archives:
            raise RuntimeError('no such path')
        return self.archives[path]

    async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
        self.calls.append({'command': command, 'user': user, 'env': env})
        self.owner.events.append(('exec', user, command))
        agent = self.owner.agent
        if command == 'printf %s "$HOME"':
            return FakeResult(HOME_VALUE)
        if command.endswith('--version') and user == 'agent':
            if command.startswith('codex') and self.version_makes:
                self._make_version_paths()
            return FakeResult('2.1.329 (Claude Code)\n' if command.startswith('claude') else 'codex-cli 0.172.0\n')
        if 'install_fixture' in command:
            return FakeResult(json.dumps({'case': MANIFEST['case'], 'fixture_version': MANIFEST['fixture_version'],
                                          'base_commit': BASE, 'file_count': 12, 'task_evidence': 'absent'}))
        if '/opt/planar-handoff && find' in command:
            hashes = self.tool_override if self.tool_override is not None else agent._tool_hashes
            return FakeResult(''.join('%s  ./%s\n' % (digest, name) for name, digest in hashes.items()))
        script = self._script(command)
        if 'rm -rf' in script:
            self._remove(script)
            return FakeResult('')
        if 'ls -d' in script:
            lines = self._listing(script) + self.residue
            if self.none_for_empty and not lines:
                return FakeResult(None)
            return FakeResult(''.join(line + '\n' for line in lines))
        return FakeResult('')

    SYNTHETIC_ARG0 = '/.codex/tmp/arg0-linux/codex-arg0synthetic'

    def _make_version_paths(self):
        # What the real `codex --version` leaves under `~/.codex`, labelled synthetic (never a real random name).
        base = HOME_VALUE + '/.codex'
        made = {base: 'd', base + '/tmp': 'd', base + '/tmp/arg0-linux': 'd', HOME_VALUE + self.SYNTHETIC_ARG0: 'd'}
        for name in ('.lock', 'codex-linux-sandbox', 'apply_patch', 'applypatch'):
            made[HOME_VALUE + self.SYNTHETIC_ARG0 + '/' + name] = 'f'
        for path, kind in made.items():
            self.paths.add(path)
            self.owner.host.census_paths[path] = {'t': kind, 's': 1}

    @staticmethod
    def _script(command):
        parts = shlex.split(command)
        return parts[-1] if len(parts) >= 3 and parts[:2] == ['bash', '-c'] else command

    @staticmethod
    def _glob(pattern):
        # A shell glob: `*` and `?` do not cross a slash.
        return re.compile(''.join('[^/]*' if c == '*' else '[^/]' if c == '?' else re.escape(c) for c in pattern) + r'\Z')

    DIRECTORIES = ('/logs/agent', '/dev/shm', '/dev/mqueue')

    def _listing(self, script):
        # As the real confirm script prints: each listed pattern that exists as itself (never a path because
        # something lies under it), then every entry strictly under the emptied directories.
        out = []
        for line in script.splitlines():
            if line.startswith('for p in '):
                for pattern in line[len('for p in '):line.index('; do')].split():
                    out.extend(sorted(p for p in self.paths if self._glob(pattern).match(p)))
        out.extend(sorted(p for p in self.paths if any(p.startswith(d + '/') for d in self.DIRECTORIES)))
        return out

    def _remove(self, script):
        listed, directories = [], []
        for line in script.splitlines():
            if line.startswith('rm -rf -- '):
                listed.extend(line[len('rm -rf -- '):].split())
            elif line.startswith('find ') and '-delete' in line:
                directories.append(line.split()[1])
        gone = set()
        for path in self.paths:
            kept = path in self.survive or any(s.startswith(path + '/') for s in self.survive)
            under = any(path.startswith(d + '/') for d in directories)
            hit = any(self._glob(pattern).match(path) or path.startswith(pattern.rstrip('/') + '/') for pattern in listed)
            if (hit or under) and not kept:
                gone.add(path)
        self.paths -= gone
        for path in gone:
            self.owner.host.census_paths.pop(path, None)


class FakeProcess:
    def __init__(self, lines, host):
        self.lines = [json.dumps(row).encode() + b'\n' for row in lines]
        self.host = host
        self.returncode = None
        self.stdout = self
        self.killed = False

    async def readline(self):
        if self.lines:
            return self.lines.pop(0)
        await asyncio.sleep(0)
        return b''

    async def wait(self):
        # the real host-side client stays while the in-container process runs
        while self.host.watcher is not None and not self.killed:
            await asyncio.sleep(0.01)
        if not self.killed:
            self.returncode = 0
        return self.returncode

    def kill(self):
        self.killed = True
        self.returncode = -9


class FakeDelegate:
    def __init__(self, host, harness):
        self.host, self.harness = host, harness
        self._step_prefix = None
        self.on_run = None

    async def setup(self, environment):
        self.harness.sequence.append((self.host, 'setup', self._step_prefix))

    async def run(self, instruction, environment, context):
        self.harness.sequence.append((self.host, 'run', self._step_prefix))
        if self.on_run:
            return self.on_run(self, instruction)


class Harness:
    """One agent, one fake environment and one fake host, for one row."""

    def __init__(self, test, row='cx-partial', *, noauth=True, extra_env=None):
        tmp = tempfile.TemporaryDirectory()
        test.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.evidence = self.root / ('planar-t044-' + 'a' * 32)
        self.evidence.mkdir()
        self.row, self.entry = row, ROWS[row]
        absolute = '2100-01-01T00:00:00+00:00'
        env = {'PLANAR_T044_EVIDENCE_DIR': str(self.evidence), 'PLANAR_T044_CASE': 'cross-host-handoff', 'PLANAR_T044_HOST': 'handoff',
               'PLANAR_T046_ROW': row, 'PLANAR_T044_ABSOLUTE_DEADLINE': absolute, 'PLANAR_T044_DEADLINE_SECONDS': '3600'}
        if noauth:
            env['PLANAR_T045_NOAUTH_CONTROL'] = '1'
        env.update(extra_env or {})
        patcher = patch.dict(os.environ, env, clear=True)
        patcher.start(); test.addCleanup(patcher.stop)
        for target in ('recover.jobs_root', 'smoke_claude.jobs_root', 'smoke_codex.jobs_root'):
            p = patch(target, return_value=self.root); p.start(); test.addCleanup(p.stop)
        config = launch.config_for(self.evidence.name, self.root / 'jobs', CASE, 'medium', 'handoff', row)
        (self.evidence / 'job-config.json').write_text(json.dumps(config))
        self.absolute = absolute
        self.sequence = []
        self.events = []
        self.agent = handoff_agent.HandoffAgent(logs_dir=self.evidence / 'logs', model_name='planar-handoff', skip_model_parsing=True, row=row)
        self.host = FakeHost(self)
        self.env = FakeEnvironment(self)
        self.agent._host_run = self.host
        _write = self.agent._write

        def write(name, value, directory=None):
            self.events.append(('write', name))
            return _write(name, value, directory)
        self.agent._write = write
        self.watcher_lines = [{'event': 'ready', 'pid': 99}]
        self.spawned = []
        self.processes = []

        async def spawn(argv):
            self.spawned.append(argv)
            process = FakeProcess(self.watcher_lines, self.host)
            self.processes.append(process)
            events = [row.get('event') for row in self.watcher_lines]
            if 'kill' not in events and 'session-ambiguous' not in events:
                # a watcher that has not fired keeps running in the container
                self.host.watcher = '%d 1 python3 -I -S %s/watch_boundary.py ...' % (self.watcher_lines[0]['pid'], handoff_agent.TOOLS)
            return process
        self.agent._spawn = spawn
        self.delegates = {'claude': FakeDelegate('claude', self), 'codex': FakeDelegate('codex', self)}
        self.real = dict(self.agent._delegates)
        self.agent._delegates = self.delegates
        # the bound return code of a killed session (C4 measures the real value)
        self.agent._modules['source_outcome'].KILLED_RETURN_CODES = (137,)
        self.set_time(elapsed=100)
        self.stream(self.entry['source'])

    def set_time(self, *, elapsed):
        import time
        (self.evidence / 'harbor-process.json').write_text(json.dumps({
            'execution_id': self.evidence.name, 'started_monotonic_ns': time.monotonic_ns() - int(elapsed * 1e9),
            'deadline_seconds': 3600, 'absolute_deadline': self.absolute}))

    def stream(self, host, **kw):
        path = handoff_agent.STREAM_FILES[host]
        self.env.archives[path] = tar_of({path.rsplit('/', 1)[1]: stream(host, **kw)})

    def workspace_archive(self, extra=None):
        files = {name: b'x' for name in MANIFEST['files']}
        files.update(extra or {})
        self.env.archives['/workspace/.'] = tar_of(files)

    def terminal(self, prefix, **value):
        (self.evidence / (prefix + 'planar-terminal.json')).write_text(json.dumps({'execution_id': self.evidence.name, **value}))

    def text(self, step):
        return handoff_agent.load_handoff_module(CASE, 'step_identity').expected_instruction(self.row, step, ROWS)

    async def setup(self):
        self.workspace_archive()
        await self.agent.setup(self.env)

    async def source(self, *, code=None, raised=None, exception_type=None, fired=True):
        kill = self.entry['stimulus'] == 'controlled-crash-sigkill'
        source_host = self.entry['source']

        def on_run(delegate, instruction):
            value = {'status': 'shell_completed', 'return_code': 0 if code is None else code}
            if raised is not None:
                value = {'status': 'error_or_cancelled', 'exception_type': exception_type or type(raised).__name__, 'return_code': code}
            self.terminal(delegate._step_prefix, **value)
            if raised is not None:
                raise raised
        self.delegates[source_host].on_run = on_run
        if kill and fired:
            self.watcher_lines = [{'event': 'ready', 'pid': 99}, {'event': 'kill', 'time': '2026-11-22T21:00:05.000000Z', 'session': 5, 'killed': [5], 'predicate_held': True}]
        await self.agent.run(self.text('source'), self.env, object())

    async def target(self, on_run=None):
        self.delegates[self.entry['target']].on_run = on_run
        await self.agent.run(self.text('target'), self.env, object())

    def provenance(self, name):
        return json.loads((self.evidence / 'handoff' / name).read_text())


AGENT_IMAGE = 'sha256:' + 'a1' * 32
VERIFIER_IMAGE = 'sha256:' + 'b2' * 32


def _copy_case(root):
    import shutil
    target = Path(root) / 'case'
    shutil.copytree(CASE, target, ignore=shutil.ignore_patterns('__pycache__'))
    return target


def _set_images(target, agent, verifier):
    """Replace the two `docker_image` values of every row's task.toml, whatever they hold now."""
    import re
    for row in ROWS:
        path = target / 'rows' / row / 'task.toml'
        values = iter((agent, verifier))
        text, count = re.subn(r'(?m)^docker_image = "[^"]*"$', lambda match: 'docker_image = "%s"' % next(values), path.read_text())
        assert count == 2, 'a task.toml must have exactly two docker_image lines'
        path.write_text(text)


def bound_case(root, *, codes=False):
    """A synthetic copy of the case whose four task.toml files carry made-up image identities.

    C4 bound the real case to real images and the measured `KILLED_RETURN_CODES`; the copy carries made-up
    identities so a test never depends on them. `codes=False` leaves the copy's `source_outcome.py` with the
    empty tuple (no SIGKILL row declarable); `codes=True` binds the synthetic `(137,)`.
    """
    import re
    target = _copy_case(root)
    _set_images(target, AGENT_IMAGE, VERIFIER_IMAGE)
    path = target / 'source_outcome.py'
    text, count = re.subn(r'(?m)^KILLED_RETURN_CODES = \(.*\)$', 'KILLED_RETURN_CODES = ' + ('(137,)' if codes else '()'), path.read_text())
    assert count == 1, 'source_outcome.py must have exactly one KILLED_RETURN_CODES line'
    path.write_text(text)
    return target


def unbound_case(root):
    """A copy of the case with the two image fields restored to the placeholders the case carried before C4."""
    target = _copy_case(root)
    _set_images(target, 'unbound:c4-binds-the-agent-image', 'unbound:c4-binds-the-verifier-image')
    return target
