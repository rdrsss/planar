import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from harbor.agents.installed.codex import Codex
from smoke_codex import CODEX_VERSION, HOME, SmokeCodex


class CleanupTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.agent = SmokeCodex.__new__(SmokeCodex)
        self.agent.logs_dir = Path(self.tmp.name)
        self.agent._provenance_dir = Path(self.tmp.name)
        self.agent._execution_id = 'test-execution'
        self.agent._version = CODEX_VERSION
        self.agent.model_name = 'gpt-6.1-terra'
        from types import SimpleNamespace
        self.agent.options = SimpleNamespace(reasoning_effort='medium')
        self.agent._resume = False
        self.agent._load = False
        self.agent.mcp_servers = []
        self.agent.skills_dir = None
        self.agent._resolve_auth_json_path = lambda: Path('/not-read/auth.json')
        self.agent.exec_as_root = AsyncMock()

    async def test_recovery_selection_is_checked_before_auth(self):
        self.agent._case_name = 'fresh-interrupted-review'
        self.agent._resolve_auth_json_path = lambda: self.fail('auth should not be checked')
        with self.assertRaisesRegex(ValueError, 'session selection'):
            await self.agent.run('wrong or missing selection', object(), object())

    async def test_run_refuses_the_previous_codex_pin(self):
        self.agent._version = '0.169.0'
        with patch.object(Codex, 'run', new=AsyncMock()) as run:
            with self.assertRaisesRegex(ValueError, 'unexpected CLI version'):
                await self.agent.run('test', object(), object())
            run.assert_not_awaited()

    async def test_setup_failure_cleans_fixed_paths(self):
        with patch.object(Codex, 'run', new=AsyncMock(side_effect=RuntimeError('hook failure'))):
            with self.assertRaisesRegex(RuntimeError, 'hook failure'):
                await self.agent.run('test', object(), object())
        self.assertIn('/tmp/codex-secrets', self.agent.exec_as_root.call_args.kwargs['command'])
        self.assertIn(HOME, self.agent.exec_as_root.call_args.kwargs['command'])
        self.assertIn('passed', (self.agent.logs_dir / 'planar-cleanup.json').read_text())

    async def test_cancellation_waits_for_cleanup(self):
        started = asyncio.Event()
        async def pending(*args, **kwargs):
            started.set()
            await asyncio.Event().wait()
        with patch.object(Codex, 'run', new=pending):
            task = asyncio.create_task(self.agent.run('test', object(), object()))
            await asyncio.wait_for(started.wait(), 3)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.agent.exec_as_root.assert_awaited_once()
        self.assertIn('passed', (self.agent.logs_dir / 'planar-cleanup.json').read_text())

    async def test_timeout_still_cleans(self):
        async def pending(*args, **kwargs):
            await asyncio.Event().wait()
        with patch.object(Codex, 'run', new=pending):
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(self.agent.run('test', object(), object()), 0.02)
        self.agent.exec_as_root.assert_awaited_once()
        self.assertIn('passed', (self.agent.logs_dir / 'planar-cleanup.json').read_text())

    async def test_cleanup_failure_is_not_suppressed(self):
        self.agent.exec_as_root.side_effect = RuntimeError('cleanup failed')
        with patch.object(Codex, 'run', new=AsyncMock()):
            with self.assertRaisesRegex(RuntimeError, 'cleanup failed'):
                await self.agent.run('test', object(), object())
        self.assertIn('failed', (self.agent.logs_dir / 'planar-cleanup.json').read_text())

class OrderingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import json
        from types import SimpleNamespace
        from smoke_codex import CACHE, CONFIG, MANIFEST
        self.json = json
        self.config = CONFIG
        self.cache = CACHE
        self.manifest = json.loads(MANIFEST.read_text())
        candidate_patch = patch('smoke_codex.inventory', return_value=self.manifest)
        candidate_patch.start()
        self.addCleanup(candidate_patch.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.agent = SmokeCodex.__new__(SmokeCodex)
        self.agent._manifest = MANIFEST
        self.agent.logs_dir = Path(self.tmp.name)
        self.agent._provenance_dir = Path(self.tmp.name)
        self.agent._execution_id = 'test-execution'
        self.agent.mcp_servers = []
        self.agent.skills_dir = None
        self.agent._resume = False
        self.agent._load = False
        self.events = []
        self.environment = SimpleNamespace(upload_dir=AsyncMock(), upload_file=AsyncMock())
        self.outputs = [
            '', 'codex-cli '+CODEX_VERSION, '', '',
            json.dumps({'pluginId': 'planar@planar-smoke-market', 'installedPath': CACHE}),
            json.dumps(['planar@planar-smoke-market']), json.dumps(self.manifest),
            json.dumps({**CONFIG, 'plugins': {**CONFIG['plugins'], 'planar@planar-smoke-market': {'enabled': True}}}),
        ]
        async def execute(environment, command, env=None):
            self.events.append(command)
            return SimpleNamespace(stdout=self.outputs.pop(0), return_code=0)
        self.agent.exec_as_agent = execute
        self.agent._image_identity = lambda environment: {'name': 'test-image', 'id': 'sha256:' + 'a' * 64}
        self.agent._ensure_agent_owned_dir = AsyncMock(return_value=(1000, 1000))
        self.agent.exec_as_root = AsyncMock()

    async def test_missing_configuration_and_continuation_stop_before_setup(self):
        with self.assertRaisesRegex(ValueError, 'effective config'):
            await self.agent._upload_effective_config(self.environment, {}, HOME + '/config.toml')
        self.agent._resume = True
        with self.assertRaisesRegex(ValueError, 'fresh run'):
            await self.agent._upload_effective_config(self.environment, self.config, HOME + '/config.toml')
        self.assertEqual(self.events, [])

    async def test_marketplace_without_installation_is_rejected(self):
        self.outputs[4] = self.json.dumps({})
        async def upload(*args):
            self.events.append('base upload')
        with patch.object(Codex, '_upload_effective_config', new=upload):
            with self.assertRaisesRegex(ValueError, 'installation result'):
                await self.agent._upload_effective_config(self.environment, self.config, HOME + '/config.toml')
        self.assertFalse((self.agent.logs_dir / 'planar-install-provenance.json').exists())

    async def test_base_install_enable_and_cache_check_order(self):
        async def upload(*args):
            self.events.append('base upload')
        with patch.object(Codex, '_upload_effective_config', new=upload):
            await self.agent._upload_effective_config(self.environment, self.config, HOME + '/config.toml')
        self.assertIn('os.listdir', self.events[0])
        self.assertEqual(self.events[1], 'base upload')
        self.assertIn('codex --version', self.events[2])
        self.assertIn('/home/agent', self.events[3])
        self.assertIn('marketplace add', self.events[4])
        self.assertIn('plugin add', self.events[5])
        self.assertIn('plugin list', self.events[6])
        self.assertIn('planar-inventory.py', self.events[7])
        self.assertIn('config.toml', self.events[8])
        self.assertTrue((self.agent.logs_dir / 'planar-install-provenance.json').is_file())

    async def test_container_check_refuses_the_previous_codex_pin(self):
        self.outputs[1] = 'codex-cli 0.169.0'
        with patch.object(Codex, '_upload_effective_config', new=AsyncMock()):
            with self.assertRaisesRegex(ValueError, 'container Codex version mismatch'):
                await self.agent._upload_effective_config(self.environment, self.config, HOME + '/config.toml')
        self.assertFalse((self.agent.logs_dir / 'planar-install-provenance.json').exists())

    async def test_recovery_fixture_is_installed_after_package(self):
        self.agent._case_name = 'fresh-interrupted-review'
        self.outputs.append(self.json.dumps({'base':'08bacc341a31f32c14a1695b5b2de5c44b3a3e56', 'files':32, 'fixture_version':'v2-clean-review-boundary'}))
        with patch.object(Codex, '_upload_effective_config', new=AsyncMock()):
            await self.agent._upload_effective_config(self.environment, self.config, HOME+'/config.toml')
        self.assertIn('install_fixture', self.events[-1])
        self.assertEqual(self.environment.upload_dir.await_count, 2)
        self.assertTrue((self.agent.logs_dir/'planar-fixture-provenance.json').is_file())

    async def test_preseeded_workspace_blocks_before_config_or_model(self):
        from types import SimpleNamespace
        async def preseeded(*args, **kwargs):
            self.events.append('workspace check')
            return SimpleNamespace(stdout='',return_code=1)
        self.agent.exec_as_agent=preseeded
        with patch.object(Codex, '_upload_effective_config', new=AsyncMock()) as upload:
            with self.assertRaisesRegex(ValueError, 'workspace must be an empty'): await self.agent._upload_effective_config(self.environment,self.config,HOME+'/config.toml')
            upload.assert_not_awaited()
        self.assertEqual(self.events,['workspace check'])
        self.assertFalse((self.agent.logs_dir/'planar-workspace-preflight.json').exists())

    async def test_install_failure_stops_hook(self):
        async def upload(*args):
            self.events.append('base upload')
        async def failure(*args, **kwargs):
            self.events.append('install failed')
            raise RuntimeError('installation failure')
        self.agent.exec_as_agent = failure
        with patch.object(Codex, '_upload_effective_config', new=upload):
            with self.assertRaisesRegex(RuntimeError, 'installation failure'):
                await self.agent._upload_effective_config(self.environment, self.config, HOME + '/config.toml')
        self.assertEqual(self.events, ['install failed'])
        self.assertFalse((self.agent.logs_dir / 'planar-install-provenance.json').exists())

class InstallGuardTests(unittest.IsolatedAsyncioTestCase):
    def fake(self, probe):
        from types import SimpleNamespace
        commands = []
        async def exec(command, **kwargs):
            commands.append(command)
            return SimpleNamespace(stdout=probe, return_code=0)
        agent = SmokeCodex.__new__(SmokeCodex)
        agent._version = CODEX_VERSION
        agent.exec_as_agent = AsyncMock()
        agent.exec_as_root = AsyncMock()
        agent.ensure_system_dependencies = AsyncMock()
        return agent, SimpleNamespace(exec=exec), commands

    async def test_image_with_another_codex_is_refused_and_nothing_is_installed(self):
        agent, environment, commands = self.fake('codex-cli 0.169.0')
        with self.assertRaisesRegex(ValueError, 'does not carry the pinned Codex version'):
            await agent.install(environment)
        self.assertEqual(len(commands), 1)
        self.assertIn('codex --version', commands[0])
        for hook in (agent.exec_as_agent, agent.exec_as_root, agent.ensure_system_dependencies):
            hook.assert_not_awaited()

    async def test_image_with_the_pinned_codex_runs_no_install_command(self):
        agent, environment, commands = self.fake('codex-cli ' + CODEX_VERSION)
        await agent.install(environment)
        self.assertEqual(len(commands), 1)
        for hook in (agent.exec_as_agent, agent.exec_as_root, agent.ensure_system_dependencies):
            hook.assert_not_awaited()

class InstalledRoleLifecycle(unittest.IsolatedAsyncioTestCase):
    async def test_setup_then_real_codex_run_hook_without_model(self):
        import json
        import os
        from types import SimpleNamespace
        from smoke_codex import CONFIG, CACHE
        class StopBeforeModel(Exception): pass
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve(); evidence=root/('planar-t044-noauth-'+'a'*32); evidence.mkdir()
            envvars={'PLANAR_T044_EVIDENCE_DIR':str(evidence),'PLANAR_T044_CASE':'installed-role-smoke-v2','PLANAR_T045_NOAUTH_CONTROL':'1'}
            with patch.dict(os.environ,envvars,clear=True),patch('smoke_codex.jobs_root',return_value=root):
                agent=SmokeCodex(logs_dir=evidence/'logs',version=CODEX_VERSION,model_name='gpt-6.1-terra',config=CONFIG,reasoning_effort='medium')
                agent._resolve_auth_json_path=lambda: Path('/not-read/synthetic-auth')
                agent._ensure_agent_owned_dir=AsyncMock(return_value=(1000,1000))
                agent.exec_as_root=AsyncMock()
                agent._image_identity=lambda env: {'name':'test','id':'sha256:'+'a'*64}
                manifest=json.loads(agent._manifest.read_text()); state={'installed':False,'empty_checks':0,'installs':0}
                async def execute(environment,command,env=None,**kwargs):
                    if 'codex exec ' in command: raise StopBeforeModel()
                    if 'os.listdir' in command:
                        state['empty_checks']+=1
                        return SimpleNamespace(stdout='',return_code=1 if state['installed'] else 0)
                    if 'codex --version' in command: output='codex-cli '+CODEX_VERSION
                    elif 'plugin add' in command: output=json.dumps({'pluginId':'planar@planar-smoke-market','installedPath':CACHE})
                    elif 'plugin list' in command: output=json.dumps(['planar@planar-smoke-market'])
                    elif 'planar-inventory.py' in command: output=json.dumps(manifest)
                    elif 'tomllib.load' in command: output=json.dumps({**CONFIG,'plugins':{**CONFIG['plugins'],'planar@planar-smoke-market':{'enabled':True}}})
                    else: output=''
                    return SimpleNamespace(stdout=output,return_code=0)
                async def install(environment): state.update(installed=True,installs=state['installs']+1)
                agent.exec_as_agent=execute; agent._install_installed_role_fixture=install
                environment=SimpleNamespace(auto_mounting=False,upload_dir=AsyncMock(),upload_file=AsyncMock(),_platform=SimpleNamespace(_resolve_service_container=AsyncMock(return_value='container')))
                inspect=SimpleNamespace(stdout=json.dumps({'Id':'a'*64,'Image':'sha256:'+'b'*64,'Config':{'Labels':{'com.docker.compose.project':'project'}}}),returncode=0)
                with patch.object(Codex,'setup',new=AsyncMock()),patch.object(Codex,'_upload_effective_config',new=AsyncMock()),patch('smoke_codex.inventory',return_value=manifest),patch('smoke_codex.subprocess.run',return_value=inspect):
                    await agent.setup(environment)
                    self.assertFalse(state['installed']); self.assertEqual(state['empty_checks'],1)
                    self.assertEqual(json.loads((evidence/'planar-preauth.json').read_text())['workspace'],'empty-before-fixture')
                    with self.assertRaises(StopBeforeModel): await agent.run('synthetic',environment,SimpleNamespace())
                self.assertEqual(state,{'installed':True,'empty_checks':2,'installs':1})
