"""Version-specific Harbor 0.26.0 Claude Code hook for the installed-role case.

Source-prepared only: it has no live acceptance. It imitates SmokeCodex and
never runs Harbor's network installer. The subscription route is a token file
from `claude setup-token`, passed as --auth-file and read only by the launcher.
"""
from __future__ import annotations

import asyncio
import json
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

from harbor.agents.installed.claude_code import ClaudeCode
from candidate import inventory
from recover import jobs_root

ROOT = Path(__file__).resolve().parents[3]
CANDIDATE = ROOT / 'plugins/planar'
CASE = 'installed-role-smoke-v2'
HANDOFF_CASE = 'cross-host-handoff'
CLAUDE_VERSION = '2.1.329'
CLI_BANNER = CLAUDE_VERSION + ' (Claude Code)'
MODEL = 'claude-sonnet-5-5'
EFFORT = 'medium'
AGENT_ALIAS = 'sonnet'
REVIEWER_BINDING = ('claude-opus-5-5', 'high')
CONFIG_DIR = '/logs/agent/sessions'
MARKET_NAME = 'planar-smoke-market'
PLUGIN_PATH = CONFIG_DIR + '/plugins/cache/' + MARKET_NAME + '/planar/0.1.0/'
MARKET = '/tmp/planar-smoke-market'
FIXTURE_STAGE = '/tmp/planar-installed-role'
CLEANUP_PATHS = [CONFIG_DIR + ' (all entries except projects)', MARKET, FIXTURE_STAGE]
AUTH_ROUTE = 'claude-oauth-token-file'
TOKEN_PATH_ENV = 'PLANAR_T044_CLAUDE_TOKEN_PATH'
CREDENTIAL_ENV = ('CLAUDE_CODE_OAUTH_TOKEN', 'CLAUDE_FORCE_OAUTH', 'ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN')
NOAUTH_REFUSED = CREDENTIAL_ENV + (TOKEN_PATH_ENV,)
ENV = {'CLAUDE_CONFIG_DIR': CONFIG_DIR, 'ANTHROPIC_API_KEY': '', 'ANTHROPIC_AUTH_TOKEN': '', 'CLAUDE_CODE_OAUTH_TOKEN': ''}
RUN_MARKER = 'claude --verbose --output-format=stream-json'
CLEANUP_COMMAND = ('find ' + CONFIG_DIR + ' -mindepth 1 -maxdepth 1 ! -name projects -exec rm -rf {} + && rm -rf ' + MARKET + ' ' + FIXTURE_STAGE
                   + ' && test ! -e ' + MARKET + ' && test ! -e ' + FIXTURE_STAGE
                   + ' && test -z "$(find ' + CONFIG_DIR + ' -mindepth 1 -maxdepth 1 ! -name projects)"')


def read_token(path):
    """Read one subscription OAuth token; never print, log, hash or copy it."""
    raw = Path(path)
    if not raw.is_absolute() or raw.is_symlink() or raw.resolve(strict=True) != raw or not raw.is_file():
        raise ValueError('subscription token path must be canonical and not a link')
    try: lines = raw.read_text().splitlines()
    except (OSError, UnicodeError): raise ValueError('subscription token file is unreadable') from None
    token = lines[0].strip() if len(lines) == 1 else ''
    if not token or any(character.isspace() for character in token) or token.startswith('sk-ant-api') or not token.startswith('sk-ant-oat'):
        raise ValueError('subscription token file has an unsupported shape')
    return token


class SmokeClaude(ClaudeCode):
    """Install the approved candidate natively before the real Claude Code run."""

    _handoff = False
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
        self._handoff = os.environ.get('PLANAR_T044_CASE') == HANDOFF_CASE
        self._step_prefix = None
        if self._handoff:
            if os.environ.get('PLANAR_T044_HOST') != 'handoff':
                raise ValueError('handoff case requires the handoff host')
        elif os.environ.get('PLANAR_T044_CASE', CASE) != CASE or os.environ.get('PLANAR_T044_HOST') != 'claude':
            raise ValueError('Claude hook supports only the installed-role case on the claude host')
        if self.config_source is not None or self.mcp_servers or self.skills_dir or self.options.memory_dir or self._resume or self._load:
            raise ValueError('only a fresh run without settings, MCP, skill or memory injection is supported')
        if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1':
            if any(os.environ.get(key) for key in NOAUTH_REFUSED): raise ValueError('no-auth control cannot carry credentials')
        else:
            if self._handoff:
                from handoff_gate import verify_runtime
            else:
                from installed_role_gate import verify_runtime
            if not os.environ.get('PLANAR_T044_CASE_SNAPSHOT') or not os.environ.get('PLANAR_T044_CANDIDATE_SNAPSHOT'): raise ValueError('installed-role frozen admission missing')
            verify_runtime(self._provenance_dir, os.environ['PLANAR_T044_CASE_SNAPSHOT'], os.environ['PLANAR_T044_CANDIDATE_SNAPSHOT'])
        case_snapshot = os.environ.get('PLANAR_T044_CASE_SNAPSHOT')
        candidate_snapshot = os.environ.get('PLANAR_T044_CANDIDATE_SNAPSHOT')
        if bool(case_snapshot) != bool(candidate_snapshot):
            raise ValueError('candidate and case snapshots must be paired')
        self._case_name = HANDOFF_CASE if self._handoff else CASE
        self._candidate = Path(candidate_snapshot).resolve(strict=True) if candidate_snapshot else CANDIDATE
        self._case = Path(case_snapshot).resolve(strict=True) if case_snapshot else ROOT / 'evals/planar/cases' / self._case_name
        self._manifest = self._case / ('candidate.json' if self._handoff else 'claude/candidate.json')
        if case_snapshot:
            from launch import case_inventory
            if case_inventory(self._case) != os.environ.get('PLANAR_T044_CASE_SHA256'):
                raise ValueError('case snapshot digest changed')

    def _record(self, name, value):
        # This directory is never mounted into the agent container.
        value = {'execution_id': self._execution_id, **value}
        if self._handoff:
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

    async def install(self, environment):
        # Harbor's network installer is never used; the pinned image already holds the CLI.
        version = await self.exec_as_agent(environment, command='claude --version', env=ENV)
        if version.stdout.strip() != CLI_BANNER:
            raise ValueError('container Claude Code version mismatch')
        self._record('planar-cli.json', {'version': version.stdout.strip()})

    async def setup(self, environment):
        await super().setup(environment)
        if environment.auto_mounting:
            raise ValueError('automatic host mounts are forbidden')
        cid = await environment._platform._resolve_service_container('main')
        inspect = subprocess.run(['docker', 'inspect', '--format', '{{json .}}', cid], capture_output=True, text=True, timeout=20, check=True)
        info = json.loads(inspect.stdout)
        image_id, full_id = info.get('Image'), info.get('Id')
        project = info.get('Config', {}).get('Labels', {}).get('com.docker.compose.project')
        if not isinstance(full_id, str) or len(full_id) != 64 or not isinstance(project, str) or not isinstance(image_id, str) or not image_id.startswith('sha256:'):
            raise ValueError('actual Docker container identity unavailable')
        expected_image = os.environ.get('PLANAR_T044_EXPECTED_IMAGE_ID')
        if expected_image and image_id != expected_image:
            raise ValueError('runtime image differs from reviewed image')
        self._record('planar-container.json', {'id': full_id, 'image_id': image_id, 'compose_project': project})
        self._record('planar-image.json', self._image_identity(environment))
        if not self._handoff:
            workspace = await self.exec_as_agent(environment, command="python3 -c 'import os,stat; p=\"/workspace\"; assert stat.S_ISDIR(os.lstat(p).st_mode) and not os.listdir(p)'", env=ENV)
            if workspace.return_code != 0:
                raise ValueError('workspace must be an empty directory before execution')
            self._record('planar-workspace-preflight.json', {'status': 'passed', 'fixture': '/workspace', 'check': 'empty-directory-before-model'})
        config = await self.exec_as_agent(environment, command='mkdir -p ' + CONFIG_DIR + ' && test -O ' + CONFIG_DIR + ' && test -z "$(ls -A ' + CONFIG_DIR + ')"', env=ENV)
        if config.return_code != 0:
            raise ValueError('Claude config directory must be empty and agent-owned')
        home = await self.exec_as_agent(environment, command='test ! -e "$HOME/.claude" && test ! -e "$HOME/.claude.json" && test ! -e /workspace/CLAUDE.md && test ! -e /workspace/.claude', env=ENV)
        if home.return_code != 0:
            raise ValueError('Claude home holds unexpected configuration')
        self._record('planar-preauth.json', {'status': 'passed', 'container_id': full_id, 'image_id': image_id, 'workspace': 'fixture-installed-by-composite' if self._handoff else 'empty-before-fixture'})
        expected = json.loads(self._manifest.read_text())
        if inventory(self._candidate) != expected:
            raise ValueError('candidate does not match frozen inventory')
        with tempfile.TemporaryDirectory(prefix='planar-market-') as temp:
            market = Path(temp)
            market.chmod(0o755)
            shutil.copytree(self._candidate, market / 'plugins/planar')
            metadata = market / '.claude-plugin/marketplace.json'
            metadata.parent.mkdir(parents=True)
            metadata.write_text(json.dumps({'name': MARKET_NAME, 'owner': {'name': 'planar-smoke'},
                                            'plugins': [{'name': 'planar', 'source': './plugins/planar', 'description': 'Candidate Planar plugin'}]}))
            await environment.upload_dir(market, MARKET)
        await self.exec_as_agent(environment, command='claude plugin marketplace add ' + MARKET, env=ENV)
        await self.exec_as_agent(environment, command='claude plugin install planar@' + MARKET_NAME, env=ENV)
        listing = await self.exec_as_agent(environment, command='claude plugin list --json', env=ENV)
        json.loads(listing.stdout)  # malformed list output is an infrastructure error
        if 'planar@' + MARKET_NAME not in listing.stdout:
            raise ValueError('installed plugin absent from native list')
        await environment.upload_file(Path(__file__).with_name('candidate.py'), '/tmp/planar-inventory.py')
        check = await self.exec_as_agent(environment, command='python3 /tmp/planar-inventory.py ' + PLUGIN_PATH.rstrip('/'), env=ENV)
        if json.loads(check.stdout) != expected:
            raise ValueError('installed candidate digest mismatch')
        self._record('planar-install-provenance.json', {'candidate_sha256': expected['sha256'], 'installed_path': PLUGIN_PATH, 'plugin_id': 'planar@' + MARKET_NAME, 'list_contains_plugin': True})
        if not self._handoff:
            await self._install_installed_role_fixture(environment)

    async def _install_installed_role_fixture(self, environment):
        case = self._case
        with tempfile.TemporaryDirectory(prefix='planar-installed-role-') as temp:
            root = Path(temp); root.chmod(0o755)
            target = root / 'case'; target.mkdir()
            for name in ('install_fixture.py', 'fixture_check.py', 'fixture-manifest.json'):
                shutil.copyfile(case / name, target / name)
            shutil.copytree(case / 'fixture', target / 'fixture')
            # copytree copies the frozen snapshot's removed write bits; the install runs
            # as the non-root agent and must be able to write what it copies from here.
            for directory, _, names in os.walk(target):
                os.chmod(directory, 0o755)
                for name in names:
                    path = Path(directory) / name
                    os.chmod(path, 0o755 if path.stat().st_mode & 0o111 else 0o644)
            await environment.upload_dir(root, FIXTURE_STAGE)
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

    def _resolve_auth_env(self):
        # The only token reader. Nothing here prints, logs, hashes or copies the token.
        raw = os.environ.get(TOKEN_PATH_ENV)
        if not raw:
            raise ValueError('file-backed subscription authentication is required')
        return {'CLAUDE_CODE_OAUTH_TOKEN': read_token(raw), 'ANTHROPIC_API_KEY': '', 'ANTHROPIC_AUTH_TOKEN': ''}

    async def exec_as_agent(self, environment, command, env=None, cwd=None, timeout_sec=None):
        env = {**(env or {}), 'PLANAR_HOME': '/workspace/home'}
        is_run = RUN_MARKER in command
        synthetic = None
        if is_run and self._handoff:
            import handoff_agent
            if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1':
                command, synthetic = handoff_agent.stand_in_command(self._case, self._step_prefix, RUN_MARKER, '/logs/agent/claude-code.txt')
            else:
                from handoff_gate import verify_runtime
                verify_runtime(self._provenance_dir, self._case, self._candidate)
            command = handoff_agent.wrap_run_command(command)
        elif is_run:
            if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1': raise ValueError('no-auth control cannot dispatch a model')
            from installed_role_gate import verify_runtime
            verify_runtime(self._provenance_dir, self._case, self._candidate)
        if is_run:
            self._record('planar-launch.json', {'command': command, 'claude_config_dir': CONFIG_DIR, 'model': self.model_name, 'cli_version': self.version(), 'status': 'started', **({'synthetic': True, **synthetic} if synthetic else {})})
        try:
            result = await super().exec_as_agent(environment, command, env=env, cwd=cwd, timeout_sec=timeout_sec)
        except BaseException as error:
            if is_run:
                if self._handoff:
                    import handoff_agent
                    self._record('planar-terminal.json', {'status': 'error_or_cancelled', 'exception_type': type(error).__name__,
                                                          'return_code': handoff_agent.harbor_exit_code(str(error))})
                else:
                    self._record('planar-terminal.json', {'status': 'error_or_cancelled'})
            raise
        if is_run:
            self._record('planar-terminal.json', {'status': 'shell_completed', 'return_code': result.return_code})
        return result

    async def run(self, instruction, environment, context):
        approved_effort = os.environ.get('PLANAR_T044_EFFORT', EFFORT)
        if approved_effort != EFFORT or self.version() != CLAUDE_VERSION or self.model_name != MODEL or self.options.reasoning_effort != approved_effort:
            raise ValueError('unexpected CLI version, model or effort')
        if self._resume or self._load or self.mcp_servers or self.skills_dir or self.config_source is not None:
            raise ValueError('only fresh, unextended print mode is supported')
        try:
            if self._handoff and os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1':
                # No credential exists: the stand-in route replaces the model run, as the marker command.
                return await self.exec_as_agent(environment, command=RUN_MARKER + ' -p ' + shlex.quote(instruction), env=ENV)
            return await super().run(instruction, environment, context)
        finally:
            async def cleanup():
                await self.exec_as_root(environment, command=CLEANUP_COMMAND, timeout_sec=30)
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
                self._record('planar-cleanup.json', {'status': 'failed', 'paths': CLEANUP_PATHS})
                raise
            else:
                self._record('planar-cleanup.json', {'status': 'passed', 'paths': CLEANUP_PATHS})
            if cancelled:
                raise asyncio.CancelledError
