"""Harbor Docker environment with per-run project identity and export denial.

This is a fail-closed integration step. It deliberately denies all container
exports until a bounded archive transport is integrated and reviewed.
"""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from harbor.models.task.config import NetworkMode

from harbor.environments.docker.docker import DockerEnvironment, _sanitize_docker_compose_project_name

from installed_role_export import select_claude_logs
from safe_export import MAX_ARCHIVE, select_archive, select_flat_archive, select_native_logs, select_recovery_home, write_tree


def noauth_keys(host):
    if host == 'handoff':
        from smoke_claude import NOAUTH_REFUSED
        return NOAUTH_REFUSED + ('CODEX_AUTH_JSON_PATH', 'CODEX_FORCE_AUTH_JSON', 'OPENAI_API_KEY', 'CODEX_API_KEY')
    if host == 'claude':
        from smoke_claude import NOAUTH_REFUSED
        return NOAUTH_REFUSED
    return ('CODEX_AUTH_JSON_PATH', 'CODEX_FORCE_AUTH_JSON', 'OPENAI_API_KEY', 'CODEX_API_KEY')


class GuardedDocker(DockerEnvironment):
    def __init__(self, *args, **kwargs):
        evidence = Path(os.environ['PLANAR_T044_EVIDENCE_DIR']).resolve(strict=True)
        run_id = evidence.name
        if not re.fullmatch(r'planar-t044-(?:noauth-)?[0-9a-f]{32}', run_id):
            raise ValueError('invalid launcher execution identity')
        case_name = os.environ.get('PLANAR_T044_CASE', 'plugin-smoke')
        if case_name not in ('plugin-smoke', 'native-lineage-smoke', 'native-lineage-current', 'fresh-interrupted-review', 'clean-revision', 'clean-work-review', 'native-lineage-portable', 'retained-a-fresh-b', 'clean-retained-a-continuation', 'installed-role-smoke-v2', 'cross-host-handoff'):
            raise ValueError('unsupported diagnostic case')
        host = os.environ.get('PLANAR_T044_HOST', 'handoff' if case_name == 'cross-host-handoff' else 'codex')
        if host not in ('codex', 'claude', 'handoff') or (host == 'claude' and case_name != 'installed-role-smoke-v2') or (host == 'handoff') != (case_name == 'cross-host-handoff'):
            raise ValueError('unsupported diagnostic host')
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
                verify_runtime(evidence,os.environ['PLANAR_T044_CASE_SNAPSHOT'],os.environ['PLANAR_T045_SOURCE_PACKET'],os.environ['PLANAR_T044_CANDIDATE_SNAPSHOT'])
        if case_name == 'installed-role-smoke-v2':
            if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1':
                if any(os.environ.get(key) for key in noauth_keys(host)): raise ValueError('no-auth control cannot carry credentials')
            else:
                from installed_role_gate import verify_runtime
                if not os.environ.get('PLANAR_T044_CASE_SNAPSHOT') or not os.environ.get('PLANAR_T044_CANDIDATE_SNAPSHOT'): raise ValueError('installed-role frozen admission missing')
                verify_runtime(evidence, os.environ['PLANAR_T044_CASE_SNAPSHOT'], os.environ['PLANAR_T044_CANDIDATE_SNAPSHOT'])
        if case_name == 'cross-host-handoff':
            if os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1':
                if any(os.environ.get(key) for key in noauth_keys(host)): raise ValueError('no-auth control cannot carry credentials')
            else:
                from handoff_gate import verify_runtime
                if not os.environ.get('PLANAR_T044_CASE_SNAPSHOT') or not os.environ.get('PLANAR_T044_CANDIDATE_SNAPSHOT'): raise ValueError('handoff frozen admission missing')
                verify_runtime(evidence, os.environ['PLANAR_T044_CASE_SNAPSHOT'], os.environ['PLANAR_T044_CANDIDATE_SNAPSHOT'])
        self._case_name = case_name
        self._host = host
        self._evidence_root = evidence
        raw_session = kwargs.get('session_id')
        if not isinstance(raw_session, str):
            raise ValueError('environment session identity is required')
        self._static_verifier = '__verifier__' in raw_session
        self._verifier_step = None
        if self._static_verifier and case_name in ('clean-revision','clean-work-review'):
            match = re.search(r'__verifier__(worker|revision|review)$', raw_session)
            if match is None or match.group(1) not in (('worker','review') if case_name=='clean-work-review' else ('worker','revision')): raise ValueError('invalid clean verifier step identity')
            self._verifier_step = match.group(1)
        if self._static_verifier and case_name == 'cross-host-handoff':
            match = re.search(r'__verifier__(source|target)$', raw_session)
            if match is None: raise ValueError('invalid handoff verifier step identity')
            self._verifier_step = match.group(1)
        if self._static_verifier:
            snapshot = os.environ.get('PLANAR_T044_CASE_SNAPSHOT')
            if case_name == 'native-lineage-portable' and not snapshot:
                raise ValueError('portable verifier requires frozen case snapshot')
            if snapshot:
                from launch import case_inventory
                root = Path(snapshot)
                if not root.is_absolute() or root != root.resolve(strict=True):
                    raise ValueError('unsafe case snapshot path')
                record = json.loads((evidence / 'launcher.json').read_text())
                digest = os.environ.get('PLANAR_T044_CASE_SHA256')
                if (not os.environ.get('PLANAR_T044_CANDIDATE_SNAPSHOT') or
                    record.get('execution_id') != run_id or record.get('case') != case_name or
                    record.get('case_sha256') != digest or
                    record.get('prerequisites', {}).get('case_read_root') != str(root) or
                    case_inventory(root) != digest):
                    raise ValueError('case snapshot identity mismatch')
                expected = root / ('claude/tests' if host == 'claude' else 'tests')
                if case_name == 'cross-host-handoff': expected = root / 'rows' / self._handoff_row(record) / 'tests'
            else:
                expected = Path(__file__).resolve().parents[1] / 'cases' / case_name / ('claude/tests' if host == 'claude' else 'tests')
                if case_name == 'cross-host-handoff': expected = Path(__file__).resolve().parents[1] / 'cases' / case_name / 'rows' / self._handoff_row(None) / 'tests'
            directory = Path(kwargs['environment_dir'])
            if directory != expected or directory != directory.resolve(strict=True):
                raise ValueError('unexpected verifier environment directory')
            policy = kwargs.get('network_policy')
            if policy is None or policy.network_mode != NetworkMode.NO_NETWORK:
                raise ValueError('verifier requires a no-network policy')
            if case_name == 'native-lineage-portable':
                # Only the separate verifier may substitute the independently
                # reviewed data-baked image into a deep copy of Harbor's config.
                sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'experiments'))
                from schema2_projection import effective_verifier_environment, project, exact
                image_id = os.environ.get('PLANAR_T045_VERIFIER_IMAGE_ID')
                if (record.get('runnable_contract') != 'planar-schema2-runnable-context-v2'
                    or record.get('verifier_image_id') != image_id):
                    raise ValueError('portable verifier binding missing')
                effective = effective_verifier_environment(kwargs['task_env_config'], image_id)
                if not exact(project(effective), record.get('effective_verifier_environment')):
                    raise ValueError('portable verifier configuration mismatch')
                kwargs['task_env_config'] = effective
        kwargs['session_id'] = run_id + '-' + raw_session
        super().__init__(*args, **kwargs)
        if self._static_verifier:
            self._enable_egress_control = False
        if self.auto_mounting or self._host_mounts:
            raise ValueError('host mounts are forbidden for diagnostic')
        project = _sanitize_docker_compose_project_name(self.session_id)
        registry = evidence / 'projects'
        registry.mkdir(mode=0o700, exist_ok=True)
        path = registry / (hashlib.sha256(project.encode()).hexdigest() + '.json')
        data = {'execution_id': run_id, 'compose_project': project}
        # Register before Docker start, including for separate verifier projects.
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as file:
            json.dump(data, file)
            file.flush()
            os.fsync(file.fileno())

    @staticmethod
    def _handoff_row(record):
        """The row of the per-row verifier directory: the launcher record's row, which must equal PLANAR_T046_ROW."""
        row = os.environ.get('PLANAR_T046_ROW')
        if not isinstance(row, str) or not re.fullmatch(r'[a-z]{2}-[a-z]+', row): raise ValueError('handoff row is required')
        if record is not None and record.get('row') != row: raise ValueError('launcher row differs from the environment row')
        return row

    @property
    def capabilities(self):
        capabilities = super().capabilities
        if self._static_verifier:
            return capabilities.model_copy(update={'disable_internet': True, 'dynamic_network_policy': False})
        return capabilities

    async def start(self, force_build):
        if (self._static_verifier or self._case_name in ('installed-role-smoke-v2', 'cross-host-handoff')) and self._case_name in ('native-lineage-portable','retained-a-fresh-b','clean-retained-a-continuation','installed-role-smoke-v2','cross-host-handoff') and force_build:
            raise ValueError('portable verifier cannot rebuild')
        await super().start(force_build)
        if self._static_verifier:
            cid = await self._platform._resolve_service_container('main')
            result = subprocess.run(['docker', 'inspect', '--format', '{{.HostConfig.NetworkMode}}', cid], capture_output=True, text=True, check=True, timeout=15)
            if result.stdout.strip() != 'none':
                raise RuntimeError('verifier container is not network-disabled')
            if self._case_name in ('clean-revision', 'clean-work-review', 'native-lineage-portable', 'retained-a-fresh-b', 'clean-retained-a-continuation', 'installed-role-smoke-v2', 'cross-host-handoff'):
                expected = os.environ.get('PLANAR_T045_VERIFIER_IMAGE_ID')
                noauth = os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1'
                if noauth and any(os.environ.get(key) for key in (noauth_keys(self._host) if self._case_name in ('installed-role-smoke-v2', 'cross-host-handoff') else ('CODEX_AUTH_JSON_PATH','CODEX_FORCE_AUTH_JSON','OPENAI_API_KEY','CODEX_API_KEY'))):
                    raise ValueError('no-auth control cannot carry authentication')
                if not expected and not noauth: raise ValueError('reviewed verifier image identity missing')
                actual = subprocess.run(['docker','inspect','--format','{{.Image}}',cid], capture_output=True, text=True, check=True, timeout=15).stdout.strip()
                if expected and actual != expected: raise ValueError('actual verifier image differs from gate')
            evidence = Path(os.environ['PLANAR_T044_EVIDENCE_DIR']).resolve(strict=True)
            name = 'verifier-network-'+self._verifier_step+'.json' if self._verifier_step else 'verifier-network.json'
            record = {'execution_id': evidence.name, 'container_id': cid, 'network_mode': 'none'}
            if self._case_name in ('native-lineage-portable','retained-a-fresh-b','clean-retained-a-continuation','installed-role-smoke-v2','cross-host-handoff'):
                record['image_id'] = actual
            if self._verifier_step:
                record['step'] = self._verifier_step
                record['image_id'] = actual
            (evidence / name).write_text(json.dumps(record))

    async def _run_docker_compose_command(self, command, check=True, timeout_sec=None, stdin_data=None, on_output=None):
        if (self._static_verifier or self._case_name in ('installed-role-smoke-v2', 'cross-host-handoff')) and self._case_name in ('native-lineage-portable','retained-a-fresh-b','clean-work-review','clean-retained-a-continuation','installed-role-smoke-v2','cross-host-handoff'):
            if command and command[0] in ('build', 'pull'):
                raise ValueError('portable verifier cannot build or pull at runtime')
            if command and command[0] == 'up':
                if any(arg in ('--build', '--pull') or arg.startswith('--pull=') for arg in command[1:]):
                    raise ValueError('portable verifier has conflicting compose flags')
                command = [*command, '--no-build', '--pull', 'never']
                path = self._evidence_root / ('agent-compose-up.json' if not self._static_verifier else (('verifier-compose-up-'+self._verifier_step+'.json') if self._case_name in ('clean-work-review','cross-host-handoff') else 'verifier-compose-up.json'))
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, 'w') as output:
                    json.dump({'execution_id': self._evidence_root.name, 'command': command}, output)
                    output.flush(); os.fsync(output.fileno())
        return await super()._run_docker_compose_command(command, check=check,
            timeout_sec=timeout_sec, stdin_data=stdin_data, on_output=on_output)

    async def _apply_network_policy(self, network_policy):
        if self._static_verifier and network_policy.network_mode == NetworkMode.NO_NETWORK:
            return
        await super()._apply_network_policy(network_policy)

    async def _archive(self, source):
        cid = await self._platform._resolve_service_container('main')
        process = await asyncio.create_subprocess_exec('docker', 'cp', f'{cid}:{source}', '-', stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        async def collect():
            chunks = []
            total = 0
            while True:
                chunk = await process.stdout.read(min(65536, MAX_ARCHIVE + 1 - total))
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_ARCHIVE:
                    raise ValueError('container export exceeds archive limit')
                chunks.append(chunk)
            code = await process.wait()
            if code:
                raise RuntimeError('Docker archive export failed')
            return b''.join(chunks)
        try:
            return await asyncio.wait_for(collect(), timeout=30)
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()

    async def download_dir(self, source_dir, target_dir):
        if self._case_name == 'cross-host-handoff' and not self._static_verifier and source_dir in ('/logs/agent', '/workspace/home', '/workspace/repository'):
            return await self._handoff_download(source_dir, target_dir)
        if source_dir == '/logs/agent' and not self._static_verifier:
            if getattr(self, '_host', 'codex') == 'claude':
                logs = select_claude_logs(await self._archive(source_dir + '/sessions/projects/.'))
            else:
                archive = await self._archive(source_dir + '/.')
                logs = select_native_logs(archive)
            write_tree(Path(target_dir), logs)
            if self._case_name == 'installed-role-smoke-v2':
                destination = self._evidence_root / 'installed-role' / 'logs'
                if destination.exists() or destination.is_symlink(): raise ValueError('installed-role logs already collected')
                write_tree(destination, logs)
            if self._case_name == 'retained-a-fresh-b':
                destination=self._evidence_root/'retained-b/logs/revision'
                if destination.exists() or destination.is_symlink(): raise ValueError('target logs already collected')
                write_tree(destination,logs)
            if self._case_name == 'clean-retained-a-continuation':
                destination=self._evidence_root/'retained-clean/logs/revision'
                if destination.exists() or destination.is_symlink(): raise ValueError('target logs already collected')
                write_tree(destination,logs)
            if self._case_name in ('clean-revision','clean-work-review'):
                clean = self._evidence_root/'clean-revision'
                active = json.loads((clean/'active.json').read_text())
                step = active.get('step')
                if step not in ('worker', 'revision', 'review'): raise ValueError('invalid clean step')
                destination = clean/'logs'/step
                if destination.exists() or destination.is_symlink(): raise ValueError('clean step logs already collected')
                write_tree(destination, logs)
        elif source_dir == '/workspace/home' and not self._static_verifier and self._case_name == 'installed-role-smoke-v2':
            from installed_role_export import collect, fixture_snapshot
            case = Path(os.environ.get('PLANAR_T044_CASE_SNAPSHOT') or Path(__file__).resolve().parents[1] / 'cases/installed-role-smoke-v2')
            baseline = await fixture_snapshot(self, case / 'fixture-manifest.json')
            await collect(self, target_dir)
            host = Path(target_dir) / '_planar_host'
            write_tree(host / 'final-fixture', baseline)
            proof = self._evidence_root / 'installed-role'
            if proof.is_symlink() or not (proof / 'initial').is_dir(): raise ValueError('host initial fixture missing')
            for item in (proof / 'initial', *(proof / 'initial').rglob('*')):
                if item.is_symlink() or not (item.is_file() or item.is_dir()): raise ValueError('unsafe host baseline')
            shutil.copytree(proof / 'initial', host / 'initial-fixture', symlinks=False)
            logs = proof / 'logs'
            if logs.is_symlink() or not logs.is_dir(): raise ValueError('host native logs missing')
            for item in (logs, *logs.rglob('*')):
                if item.is_symlink() or not (item.is_file() or item.is_dir()): raise ValueError('unsafe host logs')
            shutil.copytree(logs, host / 'logs', symlinks=False)
            receipt = self._evidence_root / 'planar-fixture-provenance.json'
            if receipt.is_symlink() or not receipt.is_file(): raise ValueError('host fixture receipt missing')
            shutil.copyfile(receipt, host / 'initial-receipt.json')
            from candidate import inventory
            candidate = Path(os.environ.get('PLANAR_T044_CANDIDATE_SNAPSHOT') or Path(__file__).resolve().parents[3] / 'plugins/planar')
            if inventory(candidate) != json.loads(((case / 'claude' if getattr(self, '_host', 'codex') == 'claude' else case) / 'candidate.json').read_text()): raise ValueError('candidate identity changed')
            shutil.copytree(candidate, host / 'candidate', symlinks=False)
            cid = await self._platform._resolve_service_container('main')
            for name, args in (('git-head.txt', ['rev-parse', 'HEAD']), ('git-status.txt', ['status', '--porcelain=v1', '--untracked-files=all'])):
                result = subprocess.run(['docker', 'exec', '--env', 'GIT_CONFIG_NOSYSTEM=1', '--env', 'GIT_CONFIG_GLOBAL=/dev/null', cid, 'git', '-C', '/workspace/repository', *args], capture_output=True, check=True, timeout=15)
                if len(result.stdout) > 4096: raise ValueError('git observation exceeds bound')
                (host / name).write_bytes(result.stdout)
            for item in (host, *host.rglob('*')):
                if item.is_symlink(): raise ValueError('symlink in installed-role verifier input')
                if item.is_dir(): item.chmod(0o755)
                elif item.is_file(): item.chmod(0o644)
                else: raise ValueError('special installed-role verifier input')
        elif source_dir == '/workspace/home' and not self._static_verifier and self._case_name == 'clean-retained-a-continuation':
            from clean_retained_support import verifier_handoff
            case=Path(os.environ['PLANAR_T044_CASE_SNAPSHOT']); candidate=Path(os.environ['PLANAR_T044_CANDIDATE_SNAPSHOT'])
            packet=Path(os.environ['PLANAR_T045_SOURCE_PACKET'])
            await verifier_handoff(self,case,packet,candidate,self._evidence_root,os.environ['PLANAR_T045_SOURCE_SHA256'],Path(target_dir))
        elif source_dir == '/workspace/home' and not self._static_verifier and self._case_name == 'retained-a-fresh-b':
            from clean_revision_support import load_case_module
            from retained_b_support import source as validate_source
            from candidate import inventory
            case=Path(os.environ['PLANAR_T044_CASE_SNAPSHOT']); candidate=Path(os.environ['PLANAR_T044_CANDIDATE_SNAPSHOT'])
            packet=Path(os.environ['PLANAR_T045_SOURCE_PACKET'])
            binding=validate_source(case,packet,candidate)
            if binding['source_packet_sha256'] != os.environ.get('PLANAR_T045_SOURCE_SHA256'):
                raise ValueError('retained source identity changed before verifier handoff')
            expected=json.loads((case/'candidate.json').read_text())
            if inventory(candidate)!=expected: raise ValueError('candidate changed before verifier handoff')
            capture=load_case_module(case,'capture'); target=self._evidence_root/'retained-b'
            identity=json.loads((target/'container.json').read_text())
            cid=await self._platform._resolve_service_container('main')
            actual=subprocess.run(['docker','inspect','--format','{{.Id}}',cid],check=True,capture_output=True,text=True,timeout=15).stdout.strip()
            if actual!=identity.get('container_id'): raise ValueError('retained target container identity changed')
            if not (target/'logs/revision').is_dir(): raise ValueError('retained target logs missing')
            snapshot=await capture.collect(self,actual,identity.get('baseline'),failure_evidence=target)
            capture.save(target/'final',snapshot)
            home={name[5:]:value for name,value in snapshot.items() if name.startswith('home/')}
            write_tree(Path(target_dir),home)
            host=Path(target_dir)/'_planar_host'
            if host.exists() or host.is_symlink(): raise ValueError('host evidence destination exists')
            host.mkdir(mode=0o700)
            shutil.copytree(packet,host/'source-packet',symlinks=True)
            shutil.copytree(candidate,host/'candidate',symlinks=True)
            shutil.copytree(target,host/'target',symlinks=True,ignore=shutil.ignore_patterns('rejected-home.tar','rejected-home.json'))
            for item in (host,*host.rglob('*')):
                if item.is_symlink(): raise ValueError('symlink in retained verifier input')
                if item.is_dir(): item.chmod(0o755)
                elif item.is_file(): item.chmod(0o644)
                else: raise ValueError('special retained verifier input')
        elif source_dir == '/workspace/home' and not self._static_verifier and self._case_name in ('clean-revision','clean-work-review'):
            from clean_revision_support import load_case_module
            case = Path(os.environ.get('PLANAR_T044_CASE_SNAPSHOT') or Path(__file__).resolve().parents[1]/'cases/clean-revision')
            capture = load_case_module(case, 'capture')
            clean = self._evidence_root/'clean-revision'
            active = json.loads((clean/'active.json').read_text())
            step = active.get('step')
            if step not in ('worker', 'revision', 'review'): raise ValueError('invalid clean step')
            identity = json.loads((clean/'container.json').read_text())
            cid = await self._platform._resolve_service_container('main')
            actual = subprocess.run(['docker','inspect','--format','{{.Id}}',cid], check=True, capture_output=True, text=True, timeout=15).stdout.strip()
            if actual != identity.get('container_id'): raise ValueError('clean container identity changed')
            if not (clean/'logs'/step).is_dir(): raise ValueError('clean native logs missing')
            snapshot = await capture.collect(self, actual, identity.get('baseline'), failure_evidence=clean)
            capture.save(clean/('pre' if step == 'worker' else 'final'), snapshot)
            home = {name[5:]: value for name,value in snapshot.items() if name.startswith('home/')}
            write_tree(Path(target_dir), home)
            host = Path(target_dir)/'_planar_host'
            if host.exists() or host.is_symlink(): raise ValueError('host evidence destination exists')
            shutil.copytree(clean, host, symlinks=True, ignore=shutil.ignore_patterns('rejected-home.tar','rejected-home.json'))
            if self._case_name == 'clean-work-review':
                from candidate import inventory
                candidate=Path(os.environ['PLANAR_T044_CANDIDATE_SNAPSHOT'])
                if inventory(candidate)!=json.loads((case/'candidate.json').read_text()): raise ValueError('clean-work candidate changed before verifier handoff')
                shutil.copytree(candidate,host/'candidate',symlinks=True)
            # Only this exported verifier copy is made readable by the separate
            # container user; the host-owned originals stay private.
            for item in (host, *host.rglob('*')):
                if item.is_symlink(): raise ValueError('symlink in host evidence')
                if item.is_dir(): item.chmod(0o755)
                elif item.is_file(): item.chmod(0o644)
                else: raise ValueError('special host evidence entry')
        elif source_dir == '/workspace/home' and not self._static_verifier and self._case_name == 'fresh-interrupted-review':
            fixture = Path(__file__).resolve().parents[1] / 'cases/fresh-interrupted-review/fixture/inventory.json'
            manifest = json.loads(fixture.read_text())['files']
            retained = {name[len('home/'):] for name in manifest if name.startswith('home/')}
            archive = await self._archive(source_dir + '/.')
            write_tree(Path(target_dir), select_recovery_home(archive, retained))
        elif source_dir == '/logs/artifacts' and not self._static_verifier:
            archive = await self._archive(source_dir + '/.')
            write_tree(Path(target_dir), select_flat_archive(archive, set()))
        elif source_dir == '/logs/verifier' and self._static_verifier:
            archive = await self._archive(source_dir + '/.')
            write_tree(Path(target_dir), select_flat_archive(archive, {'reward.txt', 'status.json', 'test-stdout.txt'}))
        else:
            raise RuntimeError('container directory export denied')

    # ------------------------------------------------------------------ cross-host handoff exports

    HANDOFF_EVIDENCE = frozenset({'container.json', 'baseline.json', 'fixture-receipt.json', 'step-source.json', 'step-target.json', 'active.json',
                                  'watcher.jsonl', 'source-stream.txt', 'source-outcome.json', 'boundary', 'source-credential-scan.json',
                                  'target-refused.json', 'target-find.json', 'target-census-diff.json', 'target-start.json', 'final', 'logs',
                                  'export-source.json', 'export-target.json'})

    def _handoff_step(self, marker_path, active):
        """Which step an export serves, from the host's own marker, and whether it is the refused target branch."""
        handoff = self._evidence_root / 'handoff'
        step = 'source' if not marker_path.exists() else 'target'
        # A refused target wins over a missing source marker: its empty export must not be taken for the source step's evidence.
        if step == 'source' and active.get('step') == 'source' and (handoff / 'target-refused.json').is_file(): return 'target', True
        if step == 'source':
            if active.get('step') != 'source': raise ValueError('handoff active step disagrees with the source export')
            return step, False
        if active.get('step') == 'target' and (handoff / 'step-target.json').is_file(): return step, False
        if active.get('step') == 'source': return step, True
        raise ValueError('handoff active step disagrees with the target export')

    def _handoff_active(self):
        handoff = self._evidence_root / 'handoff'
        path = handoff / 'active.json'
        if path.is_symlink() or not path.is_file(): raise ValueError('handoff active record missing')
        active = json.loads(path.read_text())
        if (not isinstance(active, dict) or active.get('step') not in ('source', 'target') or active.get('host') not in ('claude', 'codex')): raise ValueError('malformed handoff active record')
        return active

    async def _handoff_download(self, source_dir, target_dir):
        handoff = self._evidence_root / 'handoff'
        if handoff.is_symlink() or not handoff.is_dir(): raise ValueError('handoff evidence missing')
        active = self._handoff_active()
        if source_dir == '/workspace/repository':
            # The repository's bytes are captured and hashed by the composite; nothing of it is exported raw.
            Path(target_dir).mkdir(parents=True, exist_ok=True)
            return
        if source_dir == '/logs/agent':
            step, refused = self._handoff_step(handoff / 'logs' / 'source', active)
            if refused:
                write_tree(Path(target_dir), {})
                marker = handoff / 'logs' / 'target-not-exported.json'
                marker.parent.mkdir(exist_ok=True)
                fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, 'w') as output: json.dump({'step': 'target', 'reason': 'refused-before-target-cli'}, output)
                return
            if active['host'] == 'claude':
                logs = select_claude_logs(await self._archive(source_dir + '/sessions/projects/.'))
            else:
                logs = select_native_logs(await self._archive(source_dir + '/.'))
            destination = handoff / 'logs' / step
            if destination.exists() or destination.is_symlink(): raise ValueError('handoff step logs already collected')
            write_tree(Path(target_dir), logs)
            write_tree(destination, logs)
            return
        step, refused = self._handoff_step(handoff / 'export-source.json', active)
        capture_dir = handoff / 'final'
        if not refused and step == 'target':
            from handoff_agent import load_handoff_module
            case = Path(os.environ.get('PLANAR_T044_CASE_SNAPSHOT') or Path(__file__).resolve().parents[1] / 'cases/cross-host-handoff')
            capture = load_handoff_module(case, 'capture')
            identity = json.loads((handoff / 'container.json').read_text())
            cid = await self._platform._resolve_service_container('main')
            actual = subprocess.run(['docker', 'inspect', '--format', '{{.Id}}', cid], check=True, capture_output=True, text=True, timeout=15).stdout.strip()
            if actual != identity.get('container_id'): raise ValueError('handoff container identity changed')
            if not (handoff / 'logs' / 'target').is_dir(): raise ValueError('handoff target logs missing')
            final = await asyncio.to_thread(capture.take, actual, 'final')
            capture_dir.mkdir(mode=0o700, exist_ok=False)
            fd = os.open(capture_dir / 'capture.json', os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'w') as output: output.write(capture.dumps(final))
        write_tree(Path(target_dir), {})
        host = Path(target_dir) / '_planar_host'
        if host.exists() or host.is_symlink(): raise ValueError('host evidence destination exists')
        host.mkdir(mode=0o700)
        for entry in sorted(handoff.iterdir()):
            if entry.name not in self.HANDOFF_EVIDENCE: raise ValueError('unlisted handoff evidence entry')
            if entry.name == 'active.json': continue
            if entry.is_symlink() or not (entry.is_file() or entry.is_dir()): raise ValueError('unsafe handoff evidence entry')
            (shutil.copytree(entry, host / entry.name, symlinks=False) if entry.is_dir() else shutil.copyfile(entry, host / entry.name))
        for entry in sorted(self._evidence_root.glob('*-planar-*.json')) + [self._evidence_root / 'launcher.json']:
            if entry.is_symlink() or not entry.is_file(): raise ValueError('unsafe handoff delegate record')
            shutil.copyfile(entry, host / entry.name)
        for item in (host, *host.rglob('*')):
            if item.is_symlink(): raise ValueError('symlink in handoff verifier input')
            if item.is_dir(): item.chmod(0o755)
            elif item.is_file(): item.chmod(0o644)
            else: raise ValueError('special handoff verifier input')
        marker = handoff / ('export-' + step + '.json')
        fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'w') as output: json.dump({'step': step, 'refused': refused}, output)

    async def download_file(self, source_path, target_path):
        if self._case_name == 'fresh-interrupted-review':
            allowed = {'/workspace/repository/README.md', '/workspace/repository/RESULT.txt', '/workspace/repository/STATE.txt'}
            if source_path not in allowed: raise RuntimeError('container file export denied')
            name = Path(source_path).name
            if Path(target_path).name != name: raise ValueError('unexpected output filename')
            selected = select_archive(await self._archive(source_path), {name})
            if set(selected) != {name}: raise ValueError('expected output is absent')
            write_tree(Path(target_path).parent, selected)
            return
        if source_path != '/workspace/RESULT.txt':
            raise RuntimeError('container file export denied')
        cid = await self._platform._resolve_service_container('main')
        check = await asyncio.create_subprocess_exec('docker', 'exec', '--user', 'root', cid, 'python3', '-c', 'import os,stat; p="/workspace"; e=os.listdir(p); assert e == ["RESULT.txt"] and stat.S_ISREG(os.lstat(p+"/RESULT.txt").st_mode)', stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        try:
            status = await asyncio.wait_for(check.wait(), timeout=15)
        finally:
            if check.returncode is None:
                check.kill()
                await check.wait()
        if status:
            raise ValueError('fixture contains unexpected entries or invalid result')
        archive = await self._archive(source_path)
        selected = select_archive(archive, {'RESULT.txt'})
        if set(selected) != {'RESULT.txt'}:
            raise ValueError('expected result is absent')
        target = Path(target_path)
        if target.name != 'RESULT.txt':
            raise ValueError('unexpected output filename')
        write_tree(target.parent, selected)

    async def service_download_dir(self, source_dir, target_dir, service=None):
        if service not in (None, 'main'):
            raise RuntimeError('sidecar export denied')
        return await self.download_dir(source_dir, target_dir)

    async def service_download_file(self, source_path, target_path, service=None):
        if service not in (None, 'main'):
            raise RuntimeError('sidecar export denied')
        return await self.download_file(source_path, target_path)

    async def service_download_dir_with_exclusions(self, *args, **kwargs):
        raise RuntimeError('filtered export unsupported')

    async def download_dir_filtered(self, *args, **kwargs):
        raise RuntimeError('filtered export unsupported')

    async def download_dir_with_exclusions(self, *args, **kwargs):
        raise RuntimeError('filtered export unsupported')
