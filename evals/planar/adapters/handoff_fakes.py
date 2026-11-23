"""Synthetic environment for the handoff composite's model-free tests.

Everything here is synthetic: a fake container environment, a fake host-side Docker, fake delegates
and fake streams. Nothing starts a container, a model or reads a credential.
"""
import asyncio
import hashlib
import io
import json
import os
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

    def census(self):
        return {'paths': dict(self.census_paths), 'sysvipc': dict(self.sysvipc)}

    def __call__(self, argv, timeout=60):
        self.calls.append(list(argv))
        if self.owner is not None:
            self.owner.events.append(('host', list(argv)))
        if argv[:2] == ['docker', 'inspect']:
            return CID + '\n'
        if argv[:2] == ['docker', 'top']:
            return 'PID PPID COMMAND\n' + '\n'.join(self.process) + '\n'
        if argv[:2] == ['docker', 'exec'] and any(a.endswith('census.py') for a in argv):
            return json.dumps(self.census())
        if 'kill' in argv and argv[-2] == 'kill':
            return ''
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
            return FakeResult('2.1.329 (Claude Code)\n' if command.startswith('claude') else 'codex-cli 0.171.0\n')
        if 'install_fixture' in command:
            return FakeResult(json.dumps({'case': MANIFEST['case'], 'fixture_version': MANIFEST['fixture_version'],
                                          'base_commit': BASE, 'file_count': 12, 'task_evidence': 'absent'}))
        if '/opt/planar-handoff && find' in command:
            hashes = self.tool_override if self.tool_override is not None else agent._tool_hashes
            return FakeResult(''.join('%s  ./%s\n' % (digest, name) for name, digest in hashes.items()))
        if 'ls -d' in command:
            return FakeResult(''.join(line + '\n' for line in self.residue))
        return FakeResult('')


class FakeProcess:
    def __init__(self, lines):
        self.lines = [json.dumps(row).encode() + b'\n' for row in lines]
        self.returncode = None
        self.stdout = self

    async def readline(self):
        if self.lines:
            return self.lines.pop(0)
        await asyncio.sleep(0)
        return b''

    async def wait(self):
        self.returncode = 0
        return 0

    def kill(self):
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

        async def spawn(argv):
            self.spawned.append(argv)
            return FakeProcess(self.watcher_lines)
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

    async def source(self, *, code=None, raised=None, exception_type=None):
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
        if kill:
            self.watcher_lines = [{'event': 'ready', 'pid': 99}, {'event': 'kill', 'time': '2026-11-22T21:00:05.000000Z', 'session': 5, 'killed': [5], 'predicate_held': True}]
        await self.agent.run(self.text('source'), self.env, object())

    async def target(self, on_run=None):
        self.delegates[self.entry['target']].on_run = on_run
        await self.agent.run(self.text('target'), self.env, object())

    def provenance(self, name):
        return json.loads((self.evidence / 'handoff' / name).read_text())


AGENT_IMAGE = 'sha256:' + 'a1' * 32
VERIFIER_IMAGE = 'sha256:' + 'b2' * 32


def bound_case(root, *, codes=False):
    """A synthetic copy of the case whose four task.toml files carry made-up image identities.

    The real case keeps unbound placeholders until C4 binds real images. `codes` also binds a synthetic
    KILLED_RETURN_CODES in the copy's source_outcome.py (C4 measures the real value).
    """
    import shutil
    target = Path(root) / 'case'
    shutil.copytree(CASE, target, ignore=shutil.ignore_patterns('__pycache__'))
    for row in ROWS:
        path = target / 'rows' / row / 'task.toml'
        path.write_text(path.read_text().replace('unbound:c4-binds-the-agent-image', AGENT_IMAGE)
                        .replace('unbound:c4-binds-the-verifier-image', VERIFIER_IMAGE))
    if codes:
        path = target / 'source_outcome.py'
        text = path.read_text()
        assert 'KILLED_RETURN_CODES = ()' in text
        path.write_text(text.replace('KILLED_RETURN_CODES = ()', 'KILLED_RETURN_CODES = (137,)'))
    return target
