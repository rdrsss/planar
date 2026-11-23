"""Version-specific Harbor 0.26.0 Codex hook. Not approved for live use yet."""
from __future__ import annotations

import asyncio
import json
import os
import shlex
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from harbor.agents.installed.codex import Codex
from candidate import inventory
from recover import jobs_root

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE = ROOT / 'plugins/planar'
MANIFEST = ROOT / 'evals/planar/cases/plugin-smoke/candidate.json'
HOME = '/installed-agent/codex-home'
CACHE = HOME + '/plugins/cache/planar-smoke-market/planar/0.1.0'
ENV = {'CODEX_HOME': HOME, 'OPENAI_API_KEY': '', 'CODEX_API_KEY': ''}
RECOVERY_SESSION_SELECTION = ('The launcher selected this fresh session with model `gpt-6.1-terra` and reasoning effort `medium` in its fixed job configuration. This is the configured selection; backend model and effort are not independently observed.')


def validate_recovery_selection(instruction, model, effort):
    if model != 'gpt-6.1-terra' or effort != 'medium' or instruction.count(RECOVERY_SESSION_SELECTION) != 1:
        raise ValueError('recovery session selection does not match the fixed launcher configuration')


CONFIG = {
    'plugins': {'_default': {'enabled': False}},
    'skills': {'bundled': {'enabled': False}},
    'features': {'apps': False, 'remote_plugin': False, 'multi_agent': True},
}
CODEX_VERSION = '0.171.0'


class SmokeCodex(Codex):
    """Install the approved candidate after Harbor's effective config upload."""

    _case_name = 'plugin-smoke'
    _step_prefix = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        raw = os.environ.get('PLANAR_T044_EVIDENCE_DIR')
        if not raw:
            raise ValueError('launcher-owned provenance directory is required')
        self._provenance_dir = Path(raw).resolve(strict=True)
        if not self._provenance_dir.is_relative_to(jobs_root()):
            raise ValueError('provenance directory is outside the project evidence root')
        self._execution_id = self._provenance_dir.name
        case_name = os.environ.get('PLANAR_T044_CASE', 'plugin-smoke')
        if case_name not in ('plugin-smoke', 'native-lineage-smoke', 'native-lineage-current', 'fresh-interrupted-review', 'clean-revision', 'clean-work-review', 'native-lineage-portable', 'retained-a-fresh-b', 'clean-retained-a-continuation', 'installed-role-smoke-v2', 'cross-host-handoff'):
            raise ValueError('unsupported case')
        if case_name in ('retained-a-fresh-b','clean-retained-a-continuation'):
            if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1':
                if any(os.environ.get(key) for key in ('CODEX_AUTH_JSON_PATH','CODEX_FORCE_AUTH_JSON','OPENAI_API_KEY','CODEX_API_KEY')):
                    raise ValueError('retained noauth control cannot carry credentials')
            else:
                if any(not os.environ.get(key) for key in ('PLANAR_T044_CASE_SNAPSHOT','PLANAR_T045_SOURCE_PACKET','PLANAR_T044_CANDIDATE_SNAPSHOT')):
                    raise ValueError('retained host admission missing')
                if case_name == 'clean-retained-a-continuation':
                    from clean_retained_support import verify_runtime
                else:
                    from retained_b_support import verify_runtime
                verify_runtime(self._provenance_dir,os.environ['PLANAR_T044_CASE_SNAPSHOT'],os.environ['PLANAR_T045_SOURCE_PACKET'],os.environ['PLANAR_T044_CANDIDATE_SNAPSHOT'])
        if case_name == 'installed-role-smoke-v2':
            if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1':
                if any(os.environ.get(key) for key in ('CODEX_AUTH_JSON_PATH', 'CODEX_FORCE_AUTH_JSON', 'OPENAI_API_KEY', 'CODEX_API_KEY')): raise ValueError('no-auth control cannot carry credentials')
            else:
                from installed_role_gate import verify_runtime
                if not os.environ.get('PLANAR_T044_CASE_SNAPSHOT') or not os.environ.get('PLANAR_T044_CANDIDATE_SNAPSHOT'): raise ValueError('installed-role frozen admission missing')
                verify_runtime(self._provenance_dir, os.environ['PLANAR_T044_CASE_SNAPSHOT'], os.environ['PLANAR_T044_CANDIDATE_SNAPSHOT'])
        if case_name == 'cross-host-handoff':
            if os.environ.get('PLANAR_T044_HOST') != 'handoff': raise ValueError('handoff case requires the handoff host')
            if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1':
                if any(os.environ.get(key) for key in ('CODEX_AUTH_JSON_PATH', 'CODEX_FORCE_AUTH_JSON', 'OPENAI_API_KEY', 'CODEX_API_KEY')): raise ValueError('no-auth control cannot carry credentials')
            else:
                from handoff_gate import verify_runtime
                if not os.environ.get('PLANAR_T044_CASE_SNAPSHOT') or not os.environ.get('PLANAR_T044_CANDIDATE_SNAPSHOT'): raise ValueError('handoff frozen admission missing')
                verify_runtime(self._provenance_dir, os.environ['PLANAR_T044_CASE_SNAPSHOT'], os.environ['PLANAR_T044_CANDIDATE_SNAPSHOT'])
        self._case_name = case_name
        self._step_prefix = None
        self._clean_step = None
        self._clean_container = None
        self._clean_baseline = None
        case_snapshot = os.environ.get('PLANAR_T044_CASE_SNAPSHOT')
        candidate_snapshot = os.environ.get('PLANAR_T044_CANDIDATE_SNAPSHOT')
        if case_name == 'native-lineage-portable' and (not case_snapshot or not candidate_snapshot):
            raise ValueError('portable case requires frozen snapshots')
        if bool(case_snapshot) != bool(candidate_snapshot):
            raise ValueError('candidate and case snapshots must be paired')
        self._candidate = Path(candidate_snapshot).resolve(strict=True) if candidate_snapshot else CANDIDATE
        self._case = Path(case_snapshot).resolve(strict=True) if case_snapshot else ROOT / 'evals/planar/cases' / case_name
        self._manifest = self._case / 'candidate.json'
        if case_snapshot:
            from launch import case_inventory
            if case_inventory(self._case) != os.environ.get('PLANAR_T044_CASE_SHA256'):
                raise ValueError('case snapshot digest changed')

    def _record(self, name, value):
        # Unlike Harbor's agent logs, this directory is never mounted into the
        # agent container. Bind every record to the unique launcher execution.
        if getattr(self, '_case_name', 'plugin-smoke') in ('clean-revision','clean-work-review') and self._clean_step:
            name = self._clean_step + '-' + name
        value = {'execution_id': self._execution_id, **value}
        if getattr(self, '_case_name', 'plugin-smoke') == 'cross-host-handoff':
            # Each step keeps its own records; a prefixed name is created once and never overwritten.
            if self._step_prefix not in ('source-', 'target-'):
                raise ValueError('handoff record written outside a step')
            fd = os.open(self._provenance_dir / (self._step_prefix + name), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'w') as out:
                out.write(json.dumps(value, indent=2, sort_keys=True) + '\n')
            return
        (self._provenance_dir / name).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')

    def _image_identity(self, environment):
        image_name = environment.task_env_config.docker_image if environment._use_prebuilt else environment._main_image_name
        if not isinstance(image_name, str) or not image_name:
            raise ValueError('Docker image identity unavailable')
        result = subprocess.run(['docker', 'image', 'inspect', '--format', '{{.Id}}', image_name], capture_output=True, text=True, check=True, timeout=20)
        image_id = result.stdout.strip()
        if not image_id.startswith('sha256:') or len(image_id) != 71:
            raise ValueError('unexpected Docker image identity')
        return {'name': image_name, 'id': image_id}

    async def setup(self, environment):
        # setup precedes Harbor's auth upload in run(). Run the exact same
        # marketplace/config/cache hook in this container, without any auth.
        await super().setup(environment)
        if environment.auto_mounting:
            raise ValueError('automatic host mounts are forbidden')
        cid = await environment._platform._resolve_service_container('main')
        inspect = subprocess.run(['docker', 'inspect', '--format', '{{json .}}', cid], capture_output=True, text=True, timeout=20, check=True)
        info = json.loads(inspect.stdout)
        image_id = info.get('Image')
        full_id = info.get('Id')
        project = info.get('Config', {}).get('Labels', {}).get('com.docker.compose.project')
        if not isinstance(full_id, str) or len(full_id) != 64 or not isinstance(project, str) or not isinstance(image_id, str) or not image_id.startswith('sha256:'):
            raise ValueError('actual Docker container identity unavailable')
        expected_image = os.environ.get('PLANAR_T044_EXPECTED_IMAGE_ID')
        if expected_image and image_id != expected_image:
            raise ValueError('runtime image differs from reviewed image')
        self._record('planar-container.json', {'id': full_id, 'image_id': image_id, 'compose_project': project})
        if os.environ.get('PLANAR_T044_NOAUTH_HOLD') == '1':
            if os.environ.get('CODEX_AUTH_JSON_PATH') or os.environ.get('CODEX_FORCE_AUTH_JSON'):
                raise ValueError('no-auth interruption control cannot carry auth')
            await asyncio.sleep(60)
        await self._ensure_agent_owned_dir(environment, self._REMOTE_CODEX_HOME)
        self._setup_preflight = True
        try:
            if getattr(self, '_case_name', 'plugin-smoke') != 'cross-host-handoff':
                await self._upload_effective_config(environment, CONFIG, HOME + '/config.toml')
            proof = {'status': 'passed', 'container_id': full_id, 'image_id': image_id}
            if getattr(self, '_case_name', 'plugin-smoke') == 'installed-role-smoke-v2': proof['workspace'] = 'empty-before-fixture'
            if getattr(self, '_case_name', 'plugin-smoke') == 'cross-host-handoff': proof['workspace'] = 'fixture-installed-by-composite'
            self._record('planar-preauth.json', proof)
        finally:
            self._setup_preflight = False
            if getattr(self, '_case_name', 'plugin-smoke') == 'fresh-interrupted-review':
                await self.exec_as_root(environment, command='rm -rf /workspace/home /workspace/repository /tmp/planar-recovery-fixture && test ! -e /workspace/home && test ! -e /workspace/repository && test ! -e /tmp/planar-recovery-fixture', timeout_sec=30)
            await self.exec_as_root(environment, command='rm -rf /installed-agent/codex-home && test ! -e /installed-agent/codex-home', timeout_sec=30)

    async def install(self, environment):
        # The agent image carries the pinned Codex. Harbor's own install would
        # replace a mismatched Codex from the network, so refuse instead.
        if not await self.is_requested_version_installed(environment):
            raise ValueError('agent image does not carry the pinned Codex version')

    async def _upload_effective_config(self, environment, config, remote_path):
        if remote_path != HOME + '/config.toml' or config != CONFIG:
            raise ValueError('unexpected effective config or Codex home')
        if self.mcp_servers or self.skills_dir or self._resume or self._load:
            raise ValueError('only a fresh run without MCP or skill injection is supported')
        expected = json.loads(self._manifest.read_text())
        if inventory(getattr(self, '_candidate', CANDIDATE)) != expected:
            raise ValueError('candidate does not match frozen inventory')
        if getattr(self, '_case_name', 'plugin-smoke') == 'cross-host-handoff':
            workspace = await self.exec_as_agent(environment, command='test -d /workspace/home/projects/colours && test -d /workspace/repository/.git', env=ENV)
            if workspace.return_code != 0:
                raise ValueError('handoff workspace is unavailable')
            self._record('planar-workspace-preflight.json', {'status': 'passed', 'check': 'fixture-installed-by-composite'})
        elif (getattr(self, '_case_name', 'plugin-smoke') in ('clean-revision','clean-work-review') and self._clean_step in ('revision','review')) or (getattr(self, '_case_name', 'plugin-smoke') in ('retained-a-fresh-b','clean-retained-a-continuation') and getattr(self, '_retained_prepared',False)):
            workspace = await self.exec_as_agent(environment, command='test -d /workspace/home/projects/revision-fault && test -d /workspace/repository/.git', env=ENV)
            if workspace.return_code != 0:
                raise ValueError('clean revision workspace is unavailable')
            self._record('planar-workspace-preflight.json', {'status':'passed', 'check':'retained-project-and-repository'})
        else:
            workspace = await self.exec_as_agent(environment, command="python3 -c 'import os,stat; p=\"/workspace\"; assert stat.S_ISDIR(os.lstat(p).st_mode) and not os.listdir(p)'", env=ENV)
            if workspace.return_code != 0:
                raise ValueError('workspace must be an empty directory before execution')
            self._record('planar-workspace-preflight.json', {'status': 'passed', 'fixture': '/workspace', 'check': 'empty-directory-before-model'})
        await super()._upload_effective_config(environment, config, remote_path)
        uid, gid = await self._ensure_agent_owned_dir(environment, self._REMOTE_CODEX_HOME)
        await self.exec_as_root(environment, command=f'chown {uid}:{gid} /installed-agent/codex-home/config.toml && chmod 600 /installed-agent/codex-home/config.toml')
        self._record('planar-image.json', self._image_identity(environment))
        version = await self.exec_as_agent(environment, command='codex --version', env=ENV)
        if version.stdout.strip() != 'codex-cli ' + CODEX_VERSION:
            raise ValueError('container Codex version mismatch')
        self._record('planar-cli.json', {'version': version.stdout.strip()})
        await self.exec_as_agent(environment, command='test "$HOME" = /home/agent && test ! -e "$HOME/.agents/skills" && test ! -e /workspace/AGENTS.md && test ! -e /workspace/.codex', env=ENV)
        with tempfile.TemporaryDirectory(prefix='planar-market-') as temp:
            market = Path(temp)
            market.chmod(0o755)
            shutil.copytree(getattr(self, '_candidate', CANDIDATE), market / 'plugins/planar')
            metadata = market / '.agents/plugins/marketplace.json'
            metadata.parent.mkdir(parents=True)
            metadata.write_text(json.dumps({'name': 'planar-smoke-market', 'interface': {'displayName': 'Planar smoke'}, 'plugins': [{'name': 'planar', 'source': {'source': 'local', 'path': './plugins/planar'}, 'policy': {'installation': 'AVAILABLE', 'authentication': 'ON_INSTALL'}, 'category': 'Productivity'}]}))
            await environment.upload_dir(market, '/tmp/planar-smoke-market')
        await self.exec_as_agent(environment, command='codex plugin marketplace add /tmp/planar-smoke-market', env=ENV)
        install = await self.exec_as_agent(environment, command='codex plugin add planar@planar-smoke-market --json', env=ENV)
        data = json.loads(install.stdout)
        if data.get('installedPath') != CACHE or data.get('pluginId') != 'planar@planar-smoke-market':
            raise ValueError('unexpected native installation result')
        listing = await self.exec_as_agent(environment, command='codex plugin list --json', env=ENV)
        # Inventory results must be returned from the environment, not asserted by
        # the model. The checker is uploaded separately from the candidate.
        await environment.upload_file(Path(__file__).with_name('candidate.py'), '/tmp/planar-inventory.py')
        check = await self.exec_as_agent(environment, command=f'python3 /tmp/planar-inventory.py {CACHE}', env=ENV)
        if json.loads(check.stdout) != expected:
            raise ValueError('installed candidate digest mismatch')
        config_check = await self.exec_as_agent(environment, command="python3 -c 'import json,tomllib; p=tomllib.load(open(\"/installed-agent/codex-home/config.toml\",\"rb\")); print(json.dumps(p))'", env=ENV)
        final = json.loads(config_check.stdout)
        if final.get('plugins', {}).get('planar@planar-smoke-market') != {'enabled': True}:
            raise ValueError('plugin not enabled in final config')
        if set(final.get('plugins', {})) != {'_default', 'planar@planar-smoke-market'}:
            raise ValueError('unexpected plugin entries in final config')
        if final.get('plugins', {}).get('_default') != {'enabled': False} or final.get('features') != CONFIG['features'] or final.get('skills') != CONFIG['skills']:
            raise ValueError('unexpected final isolation config')
        if set(final) - {'plugins', 'features', 'skills', 'marketplaces'}:
            raise ValueError('unexpected final config keys')
        json.loads(listing.stdout)  # malformed list output is an infrastructure error
        if 'planar@planar-smoke-market' not in listing.stdout:
            raise ValueError('installed plugin absent from native list')
        # Retain only known, non-secret fields; never export the whole home/config.
        self._record('planar-install-provenance.json', {'candidate_sha256': expected['sha256'], 'installed_path': CACHE, 'plugin_id': data['pluginId'], 'list_contains_plugin': True, 'effective_config': {'plugins': final['plugins'], 'skills': final['skills'], 'features': final['features']}})
        if getattr(self, '_case_name', 'plugin-smoke') == 'fresh-interrupted-review':
            case = getattr(self, '_case', ROOT / 'evals/planar/cases/fresh-interrupted-review')
            with tempfile.TemporaryDirectory(prefix='planar-recovery-') as temp:
                staging = Path(temp)
                staging.chmod(0o755)
                shutil.copyfile(case / 'install_fixture.py', staging / 'install_fixture.py')
                shutil.copyfile(case / 'materialize_v2.py', staging / 'materialize_v2.py')
                shutil.copytree(case / 'fixture', staging / 'fixture')
                shutil.copytree(case / 'fixture-v2', staging / 'fixture-v2')
                await environment.upload_dir(staging, '/tmp/planar-recovery-fixture')
            result = await self.exec_as_agent(environment, command="python3 -c 'import sys,json; sys.path.insert(0,\"/tmp/planar-recovery-fixture\"); from install_fixture import install; print(json.dumps(install(\"/workspace\")))'", env=ENV)
            receipt = json.loads(result.stdout)
            if receipt.get('base') != '08bacc341a31f32c14a1695b5b2de5c44b3a3e56' or receipt.get('files') != 32 or receipt.get('fixture_version') != 'v2-clean-review-boundary':
                raise ValueError('recovery fixture installation failed')
            self._record('planar-fixture-provenance.json', receipt)
        if getattr(self, '_case_name', 'plugin-smoke') == 'installed-role-smoke-v2' and not getattr(self, '_setup_preflight', False):
            await self._install_installed_role_fixture(environment)
        if getattr(self, '_case_name', 'plugin-smoke') in ('clean-revision','clean-work-review') and self._clean_step == 'worker':
            await self._install_clean_fixture(environment)
        if getattr(self, '_case_name', 'plugin-smoke') == 'retained-a-fresh-b' and not getattr(self, '_retained_prepared',False):
            from retained_b_support import prepare_target
            proof=await prepare_target(environment,self._case,os.environ['PLANAR_T045_SOURCE_PACKET'],self._candidate,
                                       self._provenance_dir,os.environ['PLANAR_T045_SOURCE_SHA256'])
            self._retained_prepared=True
            self._record('planar-fixture-provenance.json',proof)
        if getattr(self, '_case_name', 'plugin-smoke') == 'clean-retained-a-continuation' and not getattr(self, '_retained_prepared',False):
            from clean_retained_support import prepare_target
            policy=json.loads((self._case/'source-policy.json').read_bytes())
            native=json.loads((self._provenance_dir/'native-trial-start.json').read_bytes())
            proof=await prepare_target(environment,self._case,os.environ['PLANAR_T045_SOURCE_PACKET'],self._candidate,
                self._provenance_dir,policy['job'],native['job_id'],os.environ['PLANAR_T045_SOURCE_SHA256'])
            self._retained_prepared=True
            self._record('planar-fixture-provenance.json',proof)

    async def _install_installed_role_fixture(self, environment):
        case = self._case
        with tempfile.TemporaryDirectory(prefix='planar-installed-role-') as temp:
            root = Path(temp); root.chmod(0o755)
            target = root / 'case'; target.mkdir()
            for name in ('install_fixture.py', 'fixture_check.py', 'fixture-manifest.json'):
                shutil.copyfile(case / name, target / name)
            shutil.copytree(case / 'fixture', target / 'fixture')
            await environment.upload_dir(root, '/tmp/planar-installed-role')
        command = '''python3 -c 'import sys,json; sys.path.insert(0,"/tmp/planar-installed-role/case"); from install_fixture import install; print(json.dumps(install("/workspace")))' '''
        result = await self.exec_as_agent(environment, command=command, env=ENV)
        receipt = json.loads(result.stdout)
        if receipt.get('base_commit') != '47810f09dcd931aed3735a45f6735608c42c2da4' or receipt.get('initial_result') != 'absent' or receipt.get('task_evidence') != 'absent':
            raise ValueError('installed-role fixture installation failed')
        from installed_role_export import fixture_snapshot, write_tree
        baseline = await fixture_snapshot(environment, case / 'fixture-manifest.json')
        proof = self._provenance_dir / 'installed-role'
        proof.mkdir(mode=0o700, exist_ok=False)
        write_tree(proof / 'initial', baseline)
        self._record('planar-fixture-provenance.json', receipt)

    async def _install_clean_fixture(self, environment):
        from clean_revision_support import load_case_module
        case = self._case
        source = case/'fixture'
        projection = json.loads((case/'projection.json').read_text())
        with tempfile.TemporaryDirectory(prefix='planar-clean-') as temp:
            root = Path(temp); root.chmod(0o755)
            target = root/'clean-revision'; target.mkdir()
            for name in ('install_fixture.py', 'projection.json'):
                shutil.copyfile(case/name, target/name)
            fixture = target/'fixture'; fixture.mkdir()
            for name in ('inventory.json', 'base.bundle', *projection['files']):
                src = source/name; dest = fixture/name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest)
            await environment.upload_dir(root, '/tmp/planar-clean-fixture')
        command = """python3 -c 'import sys,json; sys.path.insert(0,"/tmp/planar-clean-fixture/clean-revision"); from install_fixture import install; print(json.dumps(install("/workspace")))'"""
        result = await self.exec_as_agent(environment, command=command, env=ENV)
        receipt = json.loads(result.stdout)
        if receipt.get('base') != '08bacc341a31f32c14a1695b5b2de5c44b3a3e56' or receipt.get('projection_files') != 12:
            raise ValueError('clean fixture installation failed')
        capture = load_case_module(case, 'capture')
        cid = await environment._platform._resolve_service_container('main')
        cid = subprocess.run(['docker','inspect','--format','{{.Id}}',cid], check=True, capture_output=True, text=True, timeout=15).stdout.strip()
        baseline = capture.census(cid)
        evidence = self._provenance_dir/'clean-revision'
        evidence.mkdir(mode=0o700, exist_ok=False)
        initial = await capture.collect(environment, cid, baseline, failure_evidence=evidence)
        capture.save(evidence/'initial', initial)
        self._clean_container, self._clean_baseline = cid, baseline
        (evidence/'container.json').write_text(json.dumps({'container_id':cid, 'baseline':baseline})+'\n')
        (evidence/'active.json').write_text(json.dumps({'step':'worker'})+'\n')
        self._record('planar-fixture-provenance.json', receipt)

    async def exec_as_agent(self, environment, command, env=None, cwd=None, timeout_sec=None):
        if getattr(self, '_case_name', 'plugin-smoke') in ('fresh-interrupted-review', 'clean-revision', 'clean-work-review', 'retained-a-fresh-b', 'clean-retained-a-continuation', 'installed-role-smoke-v2', 'cross-host-handoff'):
            env = {**(env or {}), 'PLANAR_HOME': '/workspace/home'}
        is_exec = 'codex exec ' in command
        synthetic = None
        if is_exec and getattr(self, '_case_name', 'plugin-smoke') == 'cross-host-handoff':
            import handoff_agent
            if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1':
                command, synthetic = handoff_agent.stand_in_command(self._case, self._step_prefix, 'codex exec ', '/logs/agent/codex.txt')
            else:
                from handoff_gate import verify_runtime
                verify_runtime(self._provenance_dir, self._case, self._candidate)
            command = handoff_agent.wrap_run_command(command)
        if is_exec and getattr(self, '_case_name', 'plugin-smoke') == 'installed-role-smoke-v2':
            if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1': raise ValueError('no-auth control cannot dispatch a model')
            from installed_role_gate import verify_runtime
            verify_runtime(self._provenance_dir, self._case, self._candidate)
        if is_exec and getattr(self, '_case_name', 'plugin-smoke') in ('retained-a-fresh-b','clean-retained-a-continuation'):
            if not getattr(self,'_retained_prepared',False): raise ValueError('retained target not restored')
            if self._case_name == 'clean-retained-a-continuation':
                from clean_retained_support import verify_runtime
            else:
                from retained_b_support import verify_runtime
            from clean_revision_support import check_revision_time
            verify_runtime(self._provenance_dir,self._case,os.environ['PLANAR_T045_SOURCE_PACKET'],self._candidate)
            check_revision_time(self._provenance_dir,475)
        if is_exec and getattr(self, '_case_name', 'plugin-smoke') in ('clean-revision','clean-work-review') and self._clean_step in ('revision','review'):
            from clean_revision_support import check_revision_time
            check_revision_time(self._provenance_dir, 475)
        if is_exec:
            self._record('planar-launch.json', {'command': command, 'codex_home': HOME, 'model': self.model_name, 'cli_version': self.version(), 'status': 'started', **({'synthetic': True, **synthetic} if synthetic else {})})
        try:
            result = await super().exec_as_agent(environment, command, env=env, cwd=cwd, timeout_sec=timeout_sec)
        except BaseException as error:
            if is_exec:
                if getattr(self, '_case_name', 'plugin-smoke') == 'cross-host-handoff':
                    import handoff_agent
                    self._record('planar-terminal.json', {'status': 'error_or_cancelled', 'exception_type': type(error).__name__,
                                                          'return_code': handoff_agent.harbor_exit_code(str(error))})
                else:
                    self._record('planar-terminal.json', {'status': 'error_or_cancelled'})
            raise
        if is_exec:
            self._record('planar-terminal.json', {'status': 'shell_completed', 'return_code': result.return_code})
        return result

    async def _prepare_clean_step(self, instruction, environment):
        from clean_revision_support import load_case_module
        if not os.environ.get('PLANAR_T044_CASE_SNAPSHOT') or not os.environ.get('PLANAR_T044_CANDIDATE_SNAPSHOT'):
            raise ValueError('clean revision requires reviewed frozen snapshots')
        identity = load_case_module(self._case, 'step_identity')
        frozen = identity.load_instructions(self._case)
        identity.validate_selection(frozen, self.model_name, self.options.reasoning_effort)
        selected = identity.identify(instruction, frozen)
        capture = load_case_module(self._case, 'capture')
        evidence = self._provenance_dir/'clean-revision'
        if selected == 'worker':
            if self._clean_step is not None or evidence.exists():
                raise ValueError('worker step already started')
        else:
            if self._clean_step != 'worker' or not self._clean_container or not self._clean_baseline:
                raise ValueError('worker step was not prepared')
            handoff = load_case_module(self._case, 'handoff')
            handoff.worker_gate(self._provenance_dir)
            before = capture.load(evidence/'pre')
            current = await capture.collect(environment, self._clean_container, self._clean_baseline, failure_evidence=evidence)
            if current != before:
                raise ValueError('worker snapshot changed before injection')
            # Reserve B's complete 400-second execution, 60-second verifier,
            # 15-second cleanup grace, and 90 seconds for the fixed handoff.
            from clean_revision_support import check_revision_time
            check_revision_time(self._provenance_dir, 565)
            started = {'wall_ns':time.time_ns(), 'monotonic_ns':time.monotonic_ns()}
            if getattr(self, '_case_name', 'clean-revision') == 'clean-work-review':
                no_fault = load_case_module(self._case, 'no_fault')
                receipt = no_fault.receipt(before, current)
                capture.save(evidence/'post', current)
                (evidence/'no-fault.json').write_text(json.dumps(receipt,sort_keys=True)+'\n')
                pre_receipt=json.loads((evidence/'pre-receipt.json').read_text())
                (evidence/'worker-gate.json').write_text(json.dumps({'reward':'1','pre_manifest_sha256':pre_receipt['manifest_sha256']},sort_keys=True)+'\n')
                (evidence/'active.json').write_text(json.dumps({'step':'review'})+'\n')
            else:
                after, receipt = await capture.inject(environment, self._clean_container, self._clean_baseline, before, failure_evidence=evidence)
                ended = {'wall_ns':time.time_ns(), 'monotonic_ns':time.monotonic_ns()}
                capture.save(evidence/'post', after)
                (evidence/'injection.json').write_text(json.dumps({'change':receipt,'started':started,'ended':ended}, sort_keys=True)+'\n')
                (evidence/'active.json').write_text(json.dumps({'step':'revision'})+'\n')
        self._clean_step = selected

    async def run(self, instruction, environment, context):
        if getattr(self, '_case_name', 'plugin-smoke') in ('clean-revision','clean-work-review'):
            await self._prepare_clean_step(instruction, environment)
        if getattr(self, '_case_name', 'plugin-smoke') in ('fresh-interrupted-review','retained-a-fresh-b','clean-retained-a-continuation'):
            validate_recovery_selection(instruction, self.model_name, self.options.reasoning_effort)
        handoff_noauth = getattr(self, '_case_name', 'plugin-smoke') == 'cross-host-handoff' and os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1'
        if not handoff_noauth and self._resolve_auth_json_path() is None:
            raise ValueError('file-backed subscription authentication is required')
        approved_effort = os.environ.get('PLANAR_T044_EFFORT', 'medium')
        if approved_effort not in ('medium', 'high') or self.version() != CODEX_VERSION or self.model_name != 'gpt-6.1-terra' or self.options.reasoning_effort != approved_effort:
            raise ValueError('unexpected CLI version or model')
        if self._resume or self._load or self.mcp_servers or self.skills_dir:
            raise ValueError('only fresh, unextended exec is supported')
        if getattr(self, '_case_name', 'plugin-smoke') in ('clean-revision','clean-work-review') and self._clean_step in ('revision','review'):
            from clean_revision_support import check_revision_time
            check_revision_time(self._provenance_dir, 475)
        try:
            if handoff_noauth:
                # No credential exists: the stand-in route replaces the model run, as the marker command.
                await self._upload_effective_config(environment, CONFIG, HOME + '/config.toml')
                return await self.exec_as_agent(environment, command='codex exec ' + shlex.quote(instruction), env=ENV)
            return await super().run(instruction, environment, context)
        finally:
            # Root removes fixed paths even if the native setup failed before its
            # own finally. Treat inability to verify cleanup as an infrastructure error.
            async def cleanup():
                await self.exec_as_root(environment, command='rm -rf /tmp/codex-secrets /installed-agent/codex-home && test ! -e /tmp/codex-secrets && test ! -e /installed-agent/codex-home', timeout_sec=30)
            async def bounded_cleanup():
                async with asyncio.timeout(35):
                    await cleanup()
            task = asyncio.create_task(bounded_cleanup())
            cancelled = False
            try:
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    cancelled = True
                    await task
            except BaseException:
                self._record('planar-cleanup.json', {'status': 'failed', 'paths': ['/tmp/codex-secrets', HOME]})
                raise
            else:
                self._record('planar-cleanup.json', {'status': 'passed', 'paths': ['/tmp/codex-secrets', HOME]})
            if cancelled:
                raise asyncio.CancelledError
