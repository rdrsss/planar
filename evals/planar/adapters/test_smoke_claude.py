"""Model-free controls for the Claude hook. Fake CLIs and a fake token only."""
import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from harbor.agents.installed.base import BaseInstalledAgent
from harbor.agents.installed.claude_code import ClaudeCode
import smoke_claude
from smoke_claude import SmokeClaude

TOKEN = 'sk-ant-oat01-' + 'x' * 40
CASE_ENV = {'PLANAR_T044_CASE': 'installed-role-smoke-v2', 'PLANAR_T044_HOST': 'claude'}


class Base(unittest.IsolatedAsyncioTestCase):
    def make(self, noauth=True, extra=None):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.evidence = self.root / ('planar-t044-noauth-' + 'a' * 32); self.evidence.mkdir()
        env = {'PLANAR_T044_EVIDENCE_DIR': str(self.evidence), **CASE_ENV}
        if noauth: env['PLANAR_T045_NOAUTH_CONTROL'] = '1'
        env.update(extra or {})
        patcher = patch.dict(os.environ, env, clear=True); patcher.start(); self.addCleanup(patcher.stop)
        jobs = patch('smoke_claude.jobs_root', return_value=self.root); jobs.start(); self.addCleanup(jobs.stop)
        agent = SmokeClaude(logs_dir=self.evidence / 'logs', version=smoke_claude.CLAUDE_VERSION, model_name=smoke_claude.MODEL, reasoning_effort='medium')
        agent.exec_as_root = AsyncMock()
        return agent

    def token_file(self, text=TOKEN + '\n', mode=0o600):
        path = self.root / 'token'
        path.write_text(text); path.chmod(mode)
        return path


class CleanupTests(Base):
    async def asyncSetUp(self):
        self.agent = self.make()

    def record(self): return json.loads((self.evidence / 'planar-cleanup.json').read_text())

    async def test_setup_failure_cleans_fixed_paths(self):
        with patch.object(ClaudeCode, 'run', new=AsyncMock(side_effect=RuntimeError('hook failure'))):
            with self.assertRaisesRegex(RuntimeError, 'hook failure'):
                await self.agent.run('test', object(), object())
        self.assertEqual(self.agent.exec_as_root.call_args.kwargs['command'], smoke_claude.CLEANUP_COMMAND)
        self.assertEqual(self.record()['status'], 'passed')
        self.assertEqual(self.record()['paths'], smoke_claude.CLEANUP_PATHS)

    async def test_staged_fixture_is_owner_writable_from_a_read_only_snapshot(self):
        import shutil
        import stat
        import subprocess
        case = self.root / 'case'
        (case / 'fixture/repository/sub').mkdir(parents=True)
        for name in ('install_fixture.py', 'fixture_check.py', 'fixture-manifest.json'):
            (case / name).write_text('x')
        (case / 'fixture/repository/README.md').write_text('readme')
        (case / 'fixture/repository/sub/tool.sh').write_text('#!/bin/sh\n')
        (case / 'fixture/repository/sub/tool.sh').chmod(0o555)
        modes = []
        for directory in (case / 'fixture/repository/sub', case / 'fixture/repository', case / 'fixture'):
            directory.chmod(0o555)
        (case / 'fixture/repository/README.md').chmod(0o444)
        self.addCleanup(lambda: [os.chmod(p, 0o755) for p in (case / 'fixture', case / 'fixture/repository', case / 'fixture/repository/sub')])
        staged = self.root / 'copy'

        async def upload(source, target):
            for directory, names, files in os.walk(source):
                for name in names + files:
                    modes.append((Path(directory) / name, os.stat(Path(directory) / name).st_mode))
                modes.append((Path(directory), os.stat(directory).st_mode))
            shutil.copytree(source, staged)
        self.agent._case = case
        self.agent.exec_as_agent = AsyncMock(side_effect=RuntimeError('stop after staging'))
        environment = SimpleNamespace(upload_dir=AsyncMock(side_effect=upload))
        with self.assertRaisesRegex(RuntimeError, 'stop after staging'):
            await self.agent._install_installed_role_fixture(environment)
        self.assertTrue(modes)
        for path, mode in modes:
            self.assertTrue(mode & stat.S_IWUSR, path)
        self.assertTrue(any(path.name == 'tool.sh' and mode & 0o111 for path, mode in modes))
        self.assertFalse(any(path.name == 'README.md' and mode & 0o111 for path, mode in modes))
        # The unprivileged install can write into the copy it makes of the stage.
        repository = self.root / 'installed'
        shutil.copytree(staged / 'case/fixture/repository', repository)
        done = subprocess.run(['git', 'init', str(repository)], capture_output=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    async def test_cancellation_waits_for_cleanup(self):
        started = asyncio.Event()
        async def pending(*args, **kwargs):
            started.set()
            await asyncio.Event().wait()
        with patch.object(ClaudeCode, 'run', new=pending):
            task = asyncio.create_task(self.agent.run('test', object(), object()))
            await asyncio.wait_for(started.wait(), 3)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError): await task
        self.agent.exec_as_root.assert_awaited_once()
        self.assertEqual(self.record()['status'], 'passed')

    async def test_timeout_still_cleans(self):
        async def pending(*args, **kwargs): await asyncio.Event().wait()
        with patch.object(ClaudeCode, 'run', new=pending):
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(self.agent.run('test', object(), object()), 0.02)
        self.agent.exec_as_root.assert_awaited_once()
        self.assertEqual(self.record()['status'], 'passed')

    async def test_cleanup_failure_is_not_suppressed(self):
        self.agent.exec_as_root.side_effect = RuntimeError('cleanup failed')
        with patch.object(ClaudeCode, 'run', new=AsyncMock()):
            with self.assertRaisesRegex(RuntimeError, 'cleanup failed'): await self.agent.run('test', object(), object())
        self.assertEqual(self.record()['status'], 'failed')

    async def test_unexpected_version_model_or_effort_stops_before_the_cli(self):
        for attribute, value in (('_version', '2.1.0'), ('model_name', 'claude-opus-5-5')):
            agent = self.make()
            setattr(agent, attribute, value)
            with self.subTest(attribute=attribute), patch.object(ClaudeCode, 'run', new=AsyncMock()) as run:
                with self.assertRaisesRegex(ValueError, 'unexpected'): await agent.run('test', object(), object())
                run.assert_not_awaited()
        agent = self.make(); agent.options.reasoning_effort = 'high'
        with self.assertRaisesRegex(ValueError, 'unexpected'): await agent.run('test', object(), object())
        agent = self.make(); agent._resume = True
        with self.assertRaisesRegex(ValueError, 'fresh'): await agent.run('test', object(), object())


class ConstructionTests(Base):
    def test_no_auth_control_refuses_every_credential_variable(self):
        for key in smoke_claude.NOAUTH_REFUSED:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'no-auth control'):
                self.make(extra={key: 'present'})

    def test_other_cases_hosts_and_injection_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'installed-role case'): self.make(extra={'PLANAR_T044_CASE': 'plugin-smoke'})
        with self.assertRaisesRegex(ValueError, 'claude host'): self.make(extra={'PLANAR_T044_HOST': 'codex'})
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        evidence = Path(tmp.name).resolve() / ('planar-t044-noauth-' + 'b' * 32); evidence.mkdir()
        env = {'PLANAR_T044_EVIDENCE_DIR': str(evidence), 'PLANAR_T045_NOAUTH_CONTROL': '1', **CASE_ENV}
        for name, value in (('config', {'enabled': True}), ('skills_dir', '/skills'), ('memory_dir', '/memory')):
            with self.subTest(name=name), patch.dict(os.environ, env, clear=True), patch('smoke_claude.jobs_root', return_value=evidence.parent):
                with self.assertRaisesRegex(ValueError, 'fresh run without'):
                    SmokeClaude(logs_dir=evidence / 'logs', version=smoke_claude.CLAUDE_VERSION, model_name=smoke_claude.MODEL, reasoning_effort='medium', **{name: value})

    def test_live_construction_rechecks_frozen_admission(self):
        with patch('installed_role_gate.verify_runtime') as verify:
            with self.assertRaisesRegex(ValueError, 'frozen admission missing'): self.make(noauth=False)
            verify.assert_not_called()


class AuthTests(Base):
    async def test_exact_auth_environment_and_refusals(self):
        agent = self.make()
        path = self.token_file()
        with patch.dict(os.environ, {smoke_claude.TOKEN_PATH_ENV: str(path)}):
            self.assertEqual(agent._resolve_auth_env(), {'CLAUDE_CODE_OAUTH_TOKEN': TOKEN, 'ANTHROPIC_API_KEY': '', 'ANTHROPIC_AUTH_TOKEN': ''})
        with self.assertRaisesRegex(ValueError, 'authentication is required'): agent._resolve_auth_env()
        link = self.root / 'link'; link.symlink_to(path)
        for label, value, message in (('relative', 'token', 'canonical'), ('link', str(link), 'canonical'),
                                      ('api key', None, 'unsupported shape'), ('two lines', None, 'unsupported shape'),
                                      ('spaces', None, 'unsupported shape'), ('empty', None, 'unsupported shape')):
            if label == 'api key': value = str(self.token_file('sk-ant-api03-' + 'x' * 40 + '\n'))
            if label == 'two lines': value = str(self.token_file(TOKEN + '\nsecond\n'))
            if label == 'spaces': value = str(self.token_file('sk-ant-oat01-' + 'x' * 5 + ' ' + 'y' * 5))
            if label == 'empty': value = str(self.token_file(''))
            with self.subTest(label=label), patch.dict(os.environ, {smoke_claude.TOKEN_PATH_ENV: value}):
                with self.assertRaisesRegex(ValueError, message) as caught: agent._resolve_auth_env()
                self.assertNotIn('xxxxx', str(caught.exception))

    async def test_no_model_exec_under_no_auth_control(self):
        agent = self.make()
        with patch.object(BaseInstalledAgent, 'exec_as_agent', new=AsyncMock()) as execute:
            with self.assertRaisesRegex(ValueError, 'cannot dispatch a model'):
                await agent.exec_as_agent(object(), 'claude --verbose --output-format=stream-json --print')
            execute.assert_not_awaited()
        self.assertFalse((self.evidence / 'planar-launch.json').exists())

    async def test_token_is_read_only_in_run_and_never_recorded(self):
        # Live-like call without admission: construct under no-auth, then lift the control for the call.
        agent = self.make()
        path = self.token_file()
        calls = []
        real = smoke_claude.read_token
        def spy(value): calls.append(value); return real(value)
        captured = []
        async def fake(self_, environment, command, env=None, cwd=None, timeout_sec=None):
            captured.append((command, dict(env or {})))
            return SimpleNamespace(return_code=0, stdout='', stderr='')
        with patch.dict(os.environ, {smoke_claude.TOKEN_PATH_ENV: str(path)}), patch('smoke_claude.read_token', side_effect=spy), \
                patch('installed_role_gate.verify_runtime'), patch.object(BaseInstalledAgent, 'exec_as_agent', new=fake):
            os.environ.pop('PLANAR_T045_NOAUTH_CONTROL')
            await agent.exec_as_agent(object(), 'claude --version')
            self.assertEqual(calls, [])
            await agent.run('instruction text', object(), SimpleNamespace())
        self.assertEqual(len(calls), 1)
        command, env = captured[-1]
        self.assertIn('claude --verbose --output-format=stream-json', command)
        self.assertIn('--effort medium', command)
        self.assertIn('--permission-mode=bypassPermissions', command)
        self.assertEqual(env['ANTHROPIC_MODEL'], smoke_claude.MODEL)
        self.assertEqual(env['CLAUDE_CODE_OAUTH_TOKEN'], TOKEN)
        self.assertEqual(env['PLANAR_HOME'], '/workspace/home')
        self.assertEqual(env['CLAUDE_CONFIG_DIR'], smoke_claude.CONFIG_DIR)
        self.assertEqual((env.get('ANTHROPIC_API_KEY', ''), env.get('ANTHROPIC_AUTH_TOKEN', '')), ('', ''))
        self.assertNotIn('CLAUDE_CODE_USE_BEDROCK', env)
        self.assertNotIn('ANTHROPIC_BASE_URL', env)
        for record in self.evidence.iterdir():
            if record.is_file(): self.assertNotIn(TOKEN, record.read_text(), record.name)
        launch_record = json.loads((self.evidence / 'planar-launch.json').read_text())
        self.assertEqual(launch_record['status'], 'started')
        self.assertEqual(json.loads((self.evidence / 'planar-terminal.json').read_text())['status'], 'shell_completed')


class SetupOrder(Base):
    async def asyncSetUp(self):
        self.agent = self.make()
        self.manifest = json.loads((Path(smoke_claude.ROOT) / 'evals/planar/cases/installed-role-smoke-v2/claude/candidate.json').read_text())
        self.events = []
        self.outputs = {'claude --version': smoke_claude.CLI_BANNER, 'plugin list': json.dumps(['planar@planar-smoke-market']),
                        'planar-inventory.py': json.dumps(self.manifest)}
        self.fail = {}
        async def execute(environment, command, env=None, **kwargs):
            self.events.append(command)
            for key, code in self.fail.items():
                if key in command: return SimpleNamespace(stdout='', return_code=code)
            for key, value in self.outputs.items():
                if key in command: return SimpleNamespace(stdout=value, return_code=0)
            return SimpleNamespace(stdout='', return_code=0)
        self.agent.exec_as_agent = execute
        self.agent._image_identity = lambda environment: {'name': 'test', 'id': 'sha256:' + 'a' * 64}
        self.agent._install_installed_role_fixture = AsyncMock(side_effect=lambda environment: self.events.append('fixture install'))
        self.environment = SimpleNamespace(auto_mounting=False, upload_dir=AsyncMock(), upload_file=AsyncMock(),
                                           _platform=SimpleNamespace(_resolve_service_container=AsyncMock(return_value='container')))
        inspect = SimpleNamespace(stdout=json.dumps({'Id': 'a' * 64, 'Image': 'sha256:' + 'b' * 64, 'Config': {'Labels': {'com.docker.compose.project': 'project'}}}), returncode=0)
        for patcher in (patch.object(ClaudeCode, 'setup', new=AsyncMock()), patch('smoke_claude.inventory', return_value=self.manifest),
                        patch('smoke_claude.subprocess.run', return_value=inspect)):
            patcher.start(); self.addCleanup(patcher.stop)

    async def test_setup_order_and_non_secret_records(self):
        await self.agent.setup(self.environment)
        steps = ['os.listdir', 'test -O', 'test ! -e "$HOME/.claude"', 'marketplace add', 'plugin install planar@planar-smoke-market', 'plugin list', 'planar-inventory.py', 'fixture install']
        positions = [next(i for i, event in enumerate(self.events) if step in event) for step in steps]
        self.assertEqual(positions, sorted(positions)); self.assertEqual(len(self.events), len(steps))
        self.environment.upload_dir.assert_awaited_once()
        for name in ('planar-container.json', 'planar-image.json', 'planar-preauth.json', 'planar-workspace-preflight.json', 'planar-install-provenance.json'):
            self.assertTrue((self.evidence / name).is_file(), name)
        self.assertEqual(json.loads((self.evidence / 'planar-install-provenance.json').read_text())['installed_path'], smoke_claude.PLUGIN_PATH)

    async def test_network_installer_is_never_used_and_version_is_checked(self):
        with patch.object(ClaudeCode, 'install', new=AsyncMock()) as network:
            await self.agent.install(self.environment)
        network.assert_not_awaited()
        self.assertEqual(self.events, ['claude --version'])
        self.outputs['claude --version'] = '2.1.0 (Claude Code)'
        with self.assertRaisesRegex(ValueError, 'version mismatch'): await self.agent.install(self.environment)

    async def test_preseeded_workspace_blocks_before_plugin_install(self):
        self.fail['os.listdir'] = 1
        with self.assertRaisesRegex(ValueError, 'workspace must be an empty'): await self.agent.setup(self.environment)
        self.assertEqual(len(self.events), 1)
        self.assertFalse((self.evidence / 'planar-workspace-preflight.json').exists())

    async def test_config_dir_and_home_checks_block_before_plugin_install(self):
        for key, message in (('test -O', 'config directory'), ('test ! -e "$HOME/.claude"', 'unexpected configuration')):
            self.events.clear(); self.fail = {key: 1}
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, message): await self.agent.setup(self.environment)
            self.assertFalse(any('marketplace' in event for event in self.events))

    async def test_missing_or_failed_plugin_install_stops_setup(self):
        async def broken(environment, command, env=None, **kwargs):
            self.events.append(command)
            if 'plugin install' in command: raise RuntimeError('installation failure')
            return SimpleNamespace(stdout='', return_code=0)
        self.agent.exec_as_agent = broken
        with self.assertRaisesRegex(RuntimeError, 'installation failure'): await self.agent.setup(self.environment)
        self.assertFalse((self.evidence / 'planar-install-provenance.json').exists())
        self.assertFalse(any('plugin list' in event for event in self.events))
        await self.asyncSetUp()
        self.outputs['plugin list'] = json.dumps([])
        with self.assertRaisesRegex(ValueError, 'absent from native list'): await self.agent.setup(self.environment)
        await self.asyncSetUp()
        self.outputs['planar-inventory.py'] = json.dumps({**self.manifest, 'sha256': '0' * 64})
        with self.assertRaisesRegex(ValueError, 'digest mismatch'): await self.agent.setup(self.environment)
        self.agent._install_installed_role_fixture.assert_not_awaited()

    async def test_candidate_drift_blocks_before_any_native_command(self):
        with patch('smoke_claude.inventory', return_value={}):
            with self.assertRaisesRegex(ValueError, 'frozen inventory'): await self.agent.setup(self.environment)
        self.assertFalse(any('marketplace' in event for event in self.events))
        self.environment.upload_dir.assert_not_awaited()


if __name__ == '__main__':
    unittest.main()
