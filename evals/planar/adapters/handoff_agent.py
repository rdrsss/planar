"""The one agent of the cross-host handoff case: two hosts, one container, one Harbor trial.

Harbor 0.26.0 builds one agent per trial, so this composite is that agent. It
identifies the step from the row's frozen instruction, hands each step's host
work to the existing host hooks (`SmokeClaude`, `SmokeCodex`) and does the
between-step work around them: the source half (S1 to S10) at the end of the
source step and the target half (T1 to T8) at the start of the target step.

It never reads a credential itself. Only the Claude hook reads the token (in the
one `claude` exec environment) and only Harbor's Codex run uploads the auth file;
each does so only in its own step. Any failure in the target half raises
`HandoffRefused` before the target credential is resolved.

Every decision rule is a pure function of the case's own modules, loaded through
`load_handoff_module`; this file orders the steps and runs the container commands.
"""
from __future__ import annotations

import asyncio
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from harbor.agents.base import BaseAgent

ROOT = Path(__file__).resolve().parents[3]
CASE_NAME = 'cross-host-handoff'
CASE_DIR = ROOT / 'evals/planar/cases' / CASE_NAME
MODULES = ('step_identity', 'boundary', 'capture', 'transfer', 'source_outcome')
TOOLS = '/opt/planar-handoff'
PROJECT = '/workspace/home/projects/colours'
NOTES = '/workspace/repository/NOTES.md'
# Closed names of the synthetic stand-in scripts under controls/stand-ins/ (C4 writes them).
STAND_INS = ('claude-complete', 'claude-partial', 'codex-complete', 'codex-partial', 'claude-target', 'codex-target',
             'undeclared-failure', 'unlisted-path', 'dev-shm-write', 'credential-copy', 'staged-credential-copy', 'exit-three',
             'target-no-review')
STEP_CAP = 1200
VERIFIER_CAP = 300
CLEANUP_SECONDS = 35
# T2: the 1200 s target step, its 300 s verifier and 125 s of Harbor's own work after the step
# (log sync and re-upload, three archive reads of at most 30 s each, the final capture and the 15 s grace).
HARBOR_AFTER_STEP_SECONDS = 125
TARGET_START_MINIMUM_SECONDS = STEP_CAP + VERIFIER_CAP + HARBOR_AFTER_STEP_SECONDS
BOUNDS = {'setup': 240, 'source_start': 120, 'source_end': 70, 'target_start': 180, 'target_prepare': 60}
# S5: how long the host-side watcher client may take to end after the signal, and the bounded
# confirm that no watcher process is left in the container.
WATCHER_EXIT_SECONDS = 5
WATCHER_GONE_READS = 3
WATCHER_GONE_PAUSE_SECONDS = 0.2
STREAM_FILES = {'claude': '/logs/agent/claude-code.txt', 'codex': '/logs/agent/codex.txt'}


class HandoffRefused(Exception):
    """A between-step check refused. It is an unknown type to Harbor, so the step still grades."""


def load_handoff_module(case, name):
    """Load one of the case's own modules by path; the closed list is `MODULES`."""
    if name not in MODULES:
        raise ValueError('unsupported handoff module')
    root = Path(case).resolve(strict=True)
    path = root / (name + '.py')
    if path.is_symlink() or not path.is_file():
        raise ValueError('unsafe handoff case module')
    spec = importlib.util.spec_from_file_location('_planar_handoff_' + name, path)
    if spec is None or spec.loader is None:
        raise ValueError('handoff case module unavailable')
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(root))
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # never write bytecode into the case digest
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
        sys.path.remove(str(root))
    return module


def harbor_exit_code(text):
    """The return code Harbor's `_classify_exec_error` puts at the very start of its message, or None."""
    match = re.match(r'Command failed \(exit (-?\d+)\): ', text) if isinstance(text, str) else None
    return int(match.group(1)) if match else None


def wrap_run_command(command):
    """The one fixed session wrapper of the source run command (22c Finding 3)."""
    return 'setsid --fork --wait bash -o pipefail -c ' + shlex.quote(command)


def stand_in_command(case, prefix, marker, stream_path):
    """The no-auth control's stand-in in place of the CLI invocation; the run marker stays in the command."""
    if prefix not in ('source-', 'target-'):
        raise ValueError('stand-in outside a step')
    name = os.environ.get('PLANAR_T046_STAND_IN_' + prefix[:-1].upper())
    if name not in STAND_INS:
        raise ValueError('stand-in is not on the closed list')
    path = Path(case) / 'controls/stand-ins' / (name + '.sh')
    if path.is_symlink() or not path.is_file():
        raise ValueError('stand-in file is missing')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    command = 'PLANAR_RUN_MARKER=' + shlex.quote(marker) + ' sh ' + TOOLS + '/stand-ins/' + name + '.sh 2>&1 | tee ' + stream_path
    return command, {'stand_in': name, 'stand_in_sha256': digest}


def check_target_time(evidence, minimum_seconds, *, monotonic_ns=None, now=None):
    """T2: fail closed when the 3600 s job or the reviewed expiry lacks the target's budget."""
    root = Path(evidence)
    record = root / 'harbor-process.json'
    if root.is_symlink() or record.is_symlink() or not record.is_file():
        raise ValueError('trusted watchdog start is unavailable')
    try:
        data = json.loads(record.read_text())
        limit = data['deadline_seconds']
        started = data['started_monotonic_ns']
        absolute = os.environ['PLANAR_T044_ABSOLUTE_DEADLINE']
        expiry = datetime.fromisoformat(absolute)
        if (data['execution_id'] != root.name or data['absolute_deadline'] != absolute
                or os.environ.get('PLANAR_T044_CASE') != CASE_NAME
                or os.environ.get('PLANAR_T044_DEADLINE_SECONDS') != '3600'
                or type(started) is not int or started <= 0
                or type(limit) not in (int, float) or not 0 < limit <= 3600
                or type(minimum_seconds) not in (int, float) or minimum_seconds <= 0
                or expiry.tzinfo is None):
            raise ValueError()
        current = time.monotonic_ns() if monotonic_ns is None else monotonic_ns
        wall = datetime.now(timezone.utc) if now is None else now
        if type(current) is not int or current < started or wall.tzinfo is None:
            raise ValueError()
        job_remaining = limit - (current - started) / 1_000_000_000
        expiry_remaining = (expiry - wall).total_seconds()
    except (KeyError, TypeError, ValueError, OverflowError):
        raise ValueError('invalid watchdog budget or reviewed expiry') from None
    if job_remaining < minimum_seconds or expiry_remaining < minimum_seconds:
        raise TimeoutError('insufficient time for the target step, verifier and cleanup')
    return {'job_remaining': job_remaining, 'expiry_remaining': expiry_remaining}


def cli_seconds_left(step):
    """What a step's bounds leave its CLI inside the 1200 s step cap."""
    pre, post = (BOUNDS['source_start'], BOUNDS['source_end']) if step == 'source' else (BOUNDS['target_start'], BOUNDS['target_prepare'])
    return STEP_CAP - pre - post - CLEANUP_SECONDS


def _host_run(argv, timeout=60):
    return subprocess.run(argv, check=True, capture_output=True, text=True, timeout=timeout).stdout


class HandoffAgent(BaseAgent):
    """One agent for both steps of a row."""

    @staticmethod
    def name():
        return 'planar-handoff'

    def version(self):
        return 'handoff-1'

    def __init__(self, logs_dir, model_name=None, row=None, **kwargs):
        super().__init__(logs_dir=logs_dir, model_name=model_name, **kwargs)
        from recover import jobs_root
        raw = os.environ.get('PLANAR_T044_EVIDENCE_DIR')
        if not raw:
            raise ValueError('launcher-owned provenance directory is required')
        self._provenance_dir = Path(raw).resolve(strict=True)
        if not self._provenance_dir.is_relative_to(jobs_root()):
            raise ValueError('provenance directory is outside the project evidence root')
        self._execution_id = self._provenance_dir.name
        if os.environ.get('PLANAR_T044_CASE') != CASE_NAME or os.environ.get('PLANAR_T044_HOST') != 'handoff':
            raise ValueError('handoff agent supports only the handoff case')
        if not isinstance(row, str) or os.environ.get('PLANAR_T046_ROW') != row:
            raise ValueError('row must equal the launcher row')
        snapshot = os.environ.get('PLANAR_T044_CASE_SNAPSHOT')
        self._case = Path(snapshot).resolve(strict=True) if snapshot else CASE_DIR
        self._step_identity = load_handoff_module(self._case, 'step_identity')
        self._rows = self._step_identity.load_rows(self._case)
        if row not in self._rows:
            raise ValueError('unknown row')
        self._row = row
        self._entry = self._rows[row]
        config = self._provenance_dir / 'job-config.json'
        if config.is_symlink() or not config.is_file():
            raise ValueError('launcher job configuration is missing')
        from handoff_gate import configuration_defects
        defects = configuration_defects(json.loads(config.read_text()), row)
        if defects:
            raise ValueError('launcher configuration differs from the closed configuration: ' + defects[0])
        self._modules = {name: load_handoff_module(self._case, name) for name in MODULES}
        self._manifest = json.loads((self._case / 'fixture-manifest.json').read_text())
        self._h = self._provenance_dir / 'handoff'
        self._cid = None
        self._home = None
        self._baseline = None
        self._process_baseline = None
        self._tool_hashes = None
        self._source_done = False
        self._delegates = self._build_delegates()

    # ------------------------------------------------------------------ construction

    def _build_delegates(self):
        import smoke_claude
        import smoke_codex
        logs = self.logs_dir
        return {
            'claude': smoke_claude.SmokeClaude(logs_dir=logs, version=smoke_claude.CLAUDE_VERSION, model_name=smoke_claude.MODEL, reasoning_effort='medium'),
            'codex': smoke_codex.SmokeCodex(logs_dir=logs, version=smoke_codex.CODEX_VERSION, config=smoke_codex.CONFIG, model_name='gpt-6.1-terra', reasoning_effort='medium'),
        }

    # ------------------------------------------------------------------ small primitives

    async def _host(self, argv, timeout=60):
        return await asyncio.to_thread(self._host_run, argv, timeout)

    def _host_run(self, argv, timeout=60):
        return _host_run(argv, timeout)

    async def _spawn(self, argv):
        return await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)

    async def _root(self, environment, script, timeout=60):
        result = await environment.exec(command='bash -c ' + shlex.quote(script), user='root', timeout_sec=timeout)
        return result

    async def _agent_exec(self, environment, command, timeout=60):
        return await environment.exec(command=command, user='agent', timeout_sec=timeout)

    def _write(self, name, value, directory=None):
        directory = directory or self._h
        directory.mkdir(mode=0o700, exist_ok=True)
        payload = json.dumps(value, indent=2, sort_keys=True) + '\n'
        fd = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as out:
            out.write(payload)

    def _write_bytes(self, name, data):
        fd = os.open(self._h / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as out:
            out.write(data)

    def _read(self, name):
        path = self._h / name
        if path.is_symlink() or not path.is_file():
            raise ValueError('handoff record is missing: ' + name)
        return json.loads(path.read_text())

    def _set_active(self, step, host):
        temp = self._h / ('.active-' + step + '.tmp')
        temp.write_text(json.dumps({'step': step, 'host': host}, sort_keys=True) + '\n')
        os.replace(temp, self._h / 'active.json')

    def _terminal(self, prefix):
        path = self._provenance_dir / (prefix + 'planar-terminal.json')
        if path.is_symlink() or not path.is_file():
            return None
        return json.loads(path.read_text())

    async def _census(self):
        out = await self._host(['docker', 'exec', '--user', 'root', self._cid, 'python3', '-I', '-S', TOOLS + '/census.py'], 150)
        data = json.loads(out)
        if 'error' in data:
            raise HandoffRefused('census failed: ' + str(data['error']))
        return data

    async def _process_census(self):
        out = await self._host(['docker', 'top', self._cid, '-eo', 'pid,ppid,args'], 30)
        lines = out.splitlines()
        if len(lines) < 2:
            raise ValueError('process census unavailable')
        return sorted(' '.join(line.split()) for line in lines[1:])

    async def _container_id(self, environment):
        service = await environment._platform._resolve_service_container('main')
        cid = (await self._host(['docker', 'inspect', '--format', '{{.Id}}', service], 20)).strip()
        if not re.fullmatch(r'[0-9a-f]{64}', cid):
            raise ValueError('actual Docker container identity unavailable')
        return cid

    async def _archive_member(self, environment, path):
        """Exactly one regular-file member of a bounded `docker cp` archive, or None."""
        try:
            data = await environment._archive(path)
            members = self._modules['transfer'].read_archive(data)
        except (ValueError, OSError, RuntimeError):
            return None
        return members[0][1] if len(members) == 1 else None

    # ------------------------------------------------------------------ tools

    def _stage_tools(self, staging):
        """The composite's tools and the fixture stage, with the modes the fixture copy needs."""
        staging = Path(staging)
        shutil.copyfile(self._case / 'census.py', staging / 'census.py')
        shutil.copyfile(self._case / 'watch_boundary.py', staging / 'watch_boundary.py')
        fixture = staging / 'fixture-stage'
        fixture.mkdir()
        for name in ('install_fixture.py', 'fixture-manifest.json'):
            shutil.copyfile(self._case / name, fixture / name)
        shutil.copytree(self._case / 'fixture', fixture / 'fixture')
        if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1':
            source = self._case / 'controls/stand-ins'
            if source.is_dir():
                (staging / 'stand-ins').mkdir()
                for name in STAND_INS:
                    if (source / (name + '.sh')).is_file():
                        shutil.copyfile(source / (name + '.sh'), staging / 'stand-ins' / (name + '.sh'))
        hashes = {}
        for directory, _, names in os.walk(staging):
            os.chmod(directory, 0o755)
            for name in names:
                path = Path(directory) / name
                os.chmod(path, 0o755 if path.stat().st_mode & 0o111 else 0o644)
                hashes[path.relative_to(staging).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        return hashes

    async def _upload_tools(self, environment):
        with tempfile.TemporaryDirectory(prefix='planar-handoff-') as temp:
            root = Path(temp)
            root.chmod(0o755)
            self._tool_hashes = self._stage_tools(root)
            await environment.upload_dir(root, TOOLS)

    async def _lock_tools(self, environment):
        await self._root(environment, 'chown -R root:root %s && find %s -type d -exec chmod 0555 {} + && find %s -type f -exec chmod 0444 {} +' % ((TOOLS,) * 3))

    async def _check_tools(self, environment):
        """T4: `/opt/planar-handoff/` holds exactly what the composite uploaded, by sha256."""
        files = await self._root(environment, "cd %s && find . -type f -exec sha256sum {} + && find . -mindepth 1 ! -type f ! -type d -printf 'X %%p\\n'" % TOOLS)
        seen = {}
        for line in files.stdout.splitlines():
            if line.startswith('X '):
                raise HandoffRefused('unlisted entry in the tools directory')
            digest, _, name = line.partition('  ')
            seen[name[2:] if name.startswith('./') else name] = digest
        if seen != self._tool_hashes:
            raise HandoffRefused('the tools directory differs from what was uploaded')

    async def _install_fixture(self, environment):
        command = ('python3 -I -c \'import sys,json; sys.path.insert(0,"%s/fixture-stage"); from install_fixture import install; '
                   'print(json.dumps(install("/workspace")))\'' % TOOLS)
        result = await self._agent_exec(environment, command, 120)
        if result.return_code != 0:
            raise ValueError('handoff fixture installation failed')
        receipt = json.loads(result.stdout)
        if receipt.get('base_commit') != self._manifest['base_commit'] or receipt.get('task_evidence') != 'absent':
            raise ValueError('handoff fixture installation failed')
        return receipt

    # ------------------------------------------------------------------ Harbor entry points

    async def _listed_lines(self, environment, transfer):
        """The sorted, de-duplicated output lines of `confirm_script` for both hosts: listed paths as `ls -d` prints them."""
        lines = set()
        for host in ('claude', 'codex'):
            result = await self._root(environment, transfer.confirm_script(host, self._home), 20)
            lines.update(line for line in (result.stdout or '').splitlines() if line.strip())
        return sorted(lines)

    async def setup(self, environment):
        """Host-neutral setup, once (note 12): identity, home, a pre-check that no listed path exists, the version
        checks, the listed paths they made (kept), removal of both lists and a confirm that nothing is left, then
        tools, the baselines and the fixture."""
        transfer = self._modules['transfer']
        if self._h.exists() or self._h.is_symlink():
            raise ValueError('handoff evidence already exists')
        self._h.mkdir(mode=0o700)
        async with asyncio.timeout(BOUNDS['setup']):
            self._cid = await self._container_id(environment)
            self._write('container.json', {'execution_id': self._execution_id, 'container_id': self._cid, 'row': self._row})
            home = await self._agent_exec(environment, 'printf %s "$HOME"', 15)
            if home.return_code != 0 or not re.fullmatch(r'/[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*', home.stdout.strip()) or home.stdout.strip() in ('/', '/root'):
                raise ValueError('the agent user home is unavailable')
            self._home = home.stdout.strip()
            import smoke_claude
            import smoke_codex
            if await self._listed_lines(environment, transfer):
                raise HandoffRefused('baseline is not clean: baseline-not-clean')
            for command, banner in (('claude --version', smoke_claude.CLI_BANNER), ('codex --version', 'codex-cli ' + smoke_codex.CODEX_VERSION)):
                version = await self._agent_exec(environment, command, 30)
                if version.return_code != 0 or version.stdout.strip() != banner:
                    raise ValueError('container CLI version mismatch')
            version_check_paths = await self._listed_lines(environment, transfer)
            for host in ('claude', 'codex'):
                await self._root(environment, transfer.removal_script(host, self._home), 20)
            if await self._listed_lines(environment, transfer):
                raise HandoffRefused('baseline is not clean: setup-removal-incomplete')
            await self._upload_tools(environment)
            baseline = await self._census()
            defects = transfer.baseline_defects(baseline, self._home)
            if defects:
                raise HandoffRefused('baseline is not clean: ' + defects[0]['reason'])
            self._baseline = baseline
            self._process_baseline = await self._process_census()
            self._write('baseline.json', {'census_paths': len(baseline['paths']), 'sysvipc': baseline['sysvipc'], 'process_census': self._process_baseline,
                                          'version_check_paths': version_check_paths, 'agent_home': self._home})
            receipt = await self._install_fixture(environment)
            self._write('fixture-receipt.json', receipt)
            await self._lock_tools(environment)

    async def run(self, instruction, environment, context):
        if self._cid is None or self._baseline is None:
            raise ValueError('handoff setup has not run')
        selected = self._step_identity.identify(instruction.encode('utf-8'), self._row, self._case)
        if selected == 'source':
            if self._source_done or (self._h / 'step-source.json').exists():
                raise ValueError('source step already started')
            await self._run_source(instruction, environment, context)
        else:
            await self._run_target(instruction, environment, context)

    # ------------------------------------------------------------------ source half

    async def _start_watcher(self, marker):
        base = self._manifest['files']['repository/NOTES.md']
        argv = ['docker', 'exec', '--user', 'agent', self._cid, 'python3', '-I', '-S', TOOLS + '/watch_boundary.py', PROJECT, NOTES, base, marker]
        process = await self._spawn(argv)
        line = await asyncio.wait_for(process.stdout.readline(), 10)
        ready = json.loads(line) if line else {}
        if ready.get('event') != 'ready' or type(ready.get('pid')) is not int:
            raise HandoffRefused('the boundary watcher did not become ready')
        lines = [line]

        async def drain():
            while True:
                data = await process.stdout.readline()
                if not data:
                    return
                lines.append(data)
        return {'process': process, 'pid': ready['pid'], 'lines': lines, 'task': asyncio.create_task(drain())}

    async def _stop_watcher(self, watcher):
        """S5: stop it if it is still running and confirm it is gone; keep its whole output.

        Returns (final record, stop record). The agent image has no kill executable, so the signal
        goes through the shell builtin, inside the container, to the pid the watcher reported.
        """
        process = watcher['process']
        signalled = None
        client_exited = True
        if process.returncode is None:
            if watcher['pid'] > 1:
                try:
                    await self._host(['docker', 'exec', '--user', 'agent', self._cid, 'sh', '-c', 'kill ' + str(watcher['pid'])], 20)
                    signalled = True
                except (subprocess.SubprocessError, OSError):
                    signalled = False
            else:
                signalled = False
            try:
                await asyncio.wait_for(process.wait(), WATCHER_EXIT_SECONDS)
            except asyncio.TimeoutError:
                client_exited = False
                process.kill()
                await process.wait()
        await watcher['task']
        raw = b''.join(watcher['lines'])
        self._write_bytes('watcher.jsonl', raw)
        final = None
        for line in raw.decode('utf-8', 'replace').splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict) and row.get('event') in ('kill', 'session-ambiguous'):
                final = row
        gone = False
        for read in range(WATCHER_GONE_READS):
            if read:
                await asyncio.sleep(WATCHER_GONE_PAUSE_SECONDS)
            observed = await self._process_census()
            if not any(TOOLS + '/watch_boundary.py' in line for line in observed):
                gone = True
                break
        stop = {'signalled': signalled, 'client_exited': client_exited, 'gone': gone,
                'reason': None if gone else 'watcher-not-stopped'}
        return final, stop

    async def _run_source(self, instruction, environment, context):
        mods = self._modules
        source_host = self._entry['source']
        stimulus = self._entry['stimulus']
        delegate = self._delegates[source_host]
        marker = self._run_marker(source_host)
        watcher = None
        async with asyncio.timeout(BOUNDS['source_start']):
            # S1
            self._write('step-source.json', {'execution_id': self._execution_id, 'row': self._row, 'host': source_host,
                                             'stimulus': stimulus, 'instruction_sha256': hashlib.sha256(instruction.encode('utf-8')).hexdigest()})
            self._set_active('source', source_host)
            # S2
            delegate._step_prefix = 'source-'
            await delegate.setup(environment)
            # S3
            if mods['source_outcome'].STIMULI[stimulus] == 'kill':
                watcher = await self._start_watcher(marker)
        # S4
        raised = None
        try:
            await delegate.run(instruction, environment, context)
        except Exception as error:
            raised = error
        reason = None
        outcome = None
        try:
            async with asyncio.timeout(BOUNDS['source_end']):
                outcome, reason = await self._finish_source(environment, source_host, stimulus, watcher, raised)
        except TimeoutError:
            if watcher is not None and not (self._h / 'watcher.jsonl').exists():
                await self._stop_watcher(watcher)
            if not (self._h / 'source-outcome.json').exists():
                self._write('source-outcome.json', {'row': self._row, 'stimulus': stimulus, 'declared': False, 'reason': 'half-timeout',
                                                    'usage_limit': False, 'half_timeout': True,
                                                    'exception_type': type(raised).__name__ if raised else None})
            raise HandoffRefused('source half exceeded its bound') from None
        # S10
        if reason is not None:
            raise HandoffRefused(reason)
        self._source_done = True

    def _run_marker(self, host):
        if host == 'claude':
            import smoke_claude
            return smoke_claude.RUN_MARKER
        return 'codex exec '

    async def _finish_source(self, environment, source_host, stimulus, watcher, raised):
        """S5 to S9. Returns (outcome record, refusal reason or None)."""
        mods = self._modules
        transfer, source_outcome, capture = mods['transfer'], mods['source_outcome'], mods['capture']
        # S5
        final, stop = await self._stop_watcher(watcher) if watcher is not None else (None, None)
        # S6
        observed = await self._process_census()
        scan = transfer.process_census_diff(self._process_baseline, observed)
        scan_ok = not scan['extra'] and not scan['missing']
        # Stream read (22c Finding 5)
        stream_bytes = await self._archive_member(environment, STREAM_FILES[source_host])
        kill_time = (final or {}).get('time') if (final or {}).get('event') == 'kill' else None
        if stream_bytes is None:
            stream = {'ok': False, 'reason': 'stream-missing', 'usage_limit': False}
        else:
            self._write_bytes('source-stream.txt', stream_bytes)
            stream = source_outcome.stream_check(source_host, stream_bytes, kill_time=kill_time or ('killed' if source_outcome.STIMULI[stimulus] == 'kill' else None))
        # S7 (the return code comes from the hook's terminal record, C1c F4)
        terminal = self._terminal('source-') or {}
        record = {'row': self._row, 'stimulus': stimulus, 'host': source_host,
                  'return_code': terminal.get('return_code') if type(terminal.get('return_code')) is int else None,
                  'raised': raised is not None, 'exception_type': type(raised).__name__ if raised is not None else None,
                  'recorded_exception_type': terminal.get('exception_type'), 'watcher': final, 'kill_time': kill_time,
                  'process_scan': {'baseline': self._process_baseline, 'observed': observed},
                  'process_scan_ok': scan_ok, 'stream': stream, 'half_timeout': False,
                  'watcher_stop': stop}
        decision = source_outcome.declared(stimulus, record)
        if stop is not None and stop['reason'] is not None:
            decision = {'declared': False, 'reason': stop['reason'], 'usage_limit': decision['usage_limit']}
        record.update(decision)
        self._write('source-outcome.json', record)
        # S8
        boundary_dir = self._h / 'boundary'
        boundary_dir.mkdir(mode=0o700)
        cap = await asyncio.to_thread(capture.take, self._cid, 'boundary', runner=self._host_run)
        fd = os.open(boundary_dir / 'capture.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as out:
            out.write(capture.dumps(cap))
        scope = transfer.scope_check(cap['workspace'], self._manifest['files'])
        # S9
        scan_record = await self._credential_scan(environment, source_host)
        self._write('source-credential-scan.json', scan_record)
        if not decision['declared']:
            return record, 'source-undeclared-failure: ' + str(decision['reason'])
        if scope:
            return record, scope[0]['reason']
        if scan_record['status'] != 'absent':
            return record, scan_record['status']
        return record, None

    def _needles(self, source_host):
        transfer = self._modules['transfer']
        if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1':
            path = os.environ.get('PLANAR_T046_SYNTHETIC_NEEDLE_PATH')
            needle = b'planar-synthetic-needle-default'
            if path:
                data = Path(path).read_bytes().strip()
                if not data.startswith(b'planar-synthetic-needle-'):
                    raise ValueError('synthetic needle has the wrong prefix')
                needle = data
            return [needle]
        if source_host == 'claude':
            import smoke_claude
            return transfer.claude_needles(smoke_claude.read_token(os.environ[smoke_claude.TOKEN_PATH_ENV]))
        return transfer.codex_needles(Path(os.environ['CODEX_AUTH_JSON_PATH']).read_text())

    async def _credential_scan(self, environment, source_host):
        """S9: the source credential's values in `/workspace`, plain and inside loose Git objects. Never prints a value."""
        transfer = self._modules['transfer']
        needles = self._needles(source_host)
        try:
            members = transfer.read_archive(await environment._archive('/workspace/.'))
            result = transfer.scan(members, needles)
        except ValueError:
            result = {'status': 'scan-unreadable', 'scanned': 0, 'inflated': 0, 'paths': []}
        finally:
            del needles
        return {'execution_id': self._execution_id, **result}

    # ------------------------------------------------------------------ target half

    def _refuse(self, step, reason):
        self._write('target-refused.json', {'execution_id': self._execution_id, 'step': step, 'reason': reason})
        raise HandoffRefused(step + ': ' + reason)

    async def _run_target(self, instruction, environment, context):
        mods = self._modules
        transfer, source_outcome, capture = mods['transfer'], mods['source_outcome'], mods['capture']
        target_host, source_host = self._entry['target'], self._entry['source']
        delegate = self._delegates[target_host]
        try:
            async with asyncio.timeout(BOUNDS['target_start']):
                # T1
                try:
                    step = self._read('step-source.json')
                    outcome = self._read('source-outcome.json')
                    boundary = json.loads((self._h / 'boundary/capture.json').read_text())
                    scan = self._read('source-credential-scan.json')
                except (ValueError, OSError):
                    self._refuse('T1', 'source-records-missing')
                if (step.get('row') != self._row or outcome.get('declared') is not True or outcome.get('stimulus') != self._entry['stimulus']
                        or outcome.get('row') != self._row or scan.get('status') != 'absent' or boundary.get('form') != 'boundary'):
                    self._refuse('T1', 'source-not-declared')
                # T2
                try:
                    check_target_time(self._provenance_dir, TARGET_START_MINIMUM_SECONDS)
                except (TimeoutError, ValueError) as error:
                    self._refuse('T2', 'insufficient-time' if isinstance(error, TimeoutError) else 'invalid-budget')
                # T3
                observed = await self._process_census()
                diff = transfer.process_census_diff(self._process_baseline, observed)
                if diff['extra'] or diff['missing']:
                    self._refuse('T3', 'process-left-behind')
                # T4
                await self._root(environment, transfer.removal_script(source_host, self._home))
                found = await self._root(environment, transfer.confirm_script(source_host, self._home))
                find = [line for line in (found.stdout or '').splitlines() if line.strip()]
                if find:
                    self._write('target-find.json', {'find': find})
                    self._refuse('T4', 'residue-after-removal')
                try:
                    await self._check_tools(environment)
                except HandoffRefused:
                    self._refuse('T4', 'tools-directory-differs')
                # T5
                after = await self._census()
                census_diff = transfer.census_diff(self._baseline, after)
                reason = transfer.census_refusal(census_diff)
                if reason:
                    self._write('target-census-diff.json', {'census_diff': census_diff})
                    self._refuse('T5', reason)
                # T6
                start = await asyncio.to_thread(capture.take, self._cid, 'target-start', runner=self._host_run)
                capture_diff = capture.compare_start(boundary, start)
                scope = transfer.scope_check(start['workspace'], self._manifest['files'])
                self._write('target-start.json', {'capture': start, 'capture_diff': capture_diff, 'find': find, 'census_diff': census_diff,
                                                  'process_scan': {'baseline': self._process_baseline, 'observed': observed}})
                if capture_diff:
                    self._refuse('T6', 'capture-differs:' + ','.join(capture_diff))
                if scope:
                    self._refuse('T6', scope[0]['reason'])
                # T7
                self._set_active('target', target_host)
                self._write('step-target.json', {'execution_id': self._execution_id, 'row': self._row, 'host': target_host,
                                                 'instruction_sha256': hashlib.sha256(instruction.encode('utf-8')).hexdigest()})
        except TimeoutError:
            if not (self._h / 'target-refused.json').exists():
                self._refuse('T1-T7', 'half-timeout')
            raise
        # T8: the target credential is resolved only from here
        delegate._step_prefix = 'target-'
        async with asyncio.timeout(BOUNDS['target_prepare']):
            await delegate.setup(environment)
        await delegate.run(instruction, environment, context)
