"""Opt-in, no-auth exercise of Harbor's guarded Docker collection method."""
import asyncio
import os
from pathlib import Path
import subprocess
import shutil
import tempfile
import unittest
from guarded_docker import GuardedDocker

IMAGE = 'sha256:06e95472c9fb2a7ab49c50b0f2c87f5f1006aa33397ef17715a75164458b7ed2'


@unittest.skipUnless(os.environ.get('PLANAR_INSTALLED_ROLE_DOCKER_CONTROL') == '1', 'explicit no-auth Docker control')
class DockerCollection(unittest.TestCase):
    def test_guarded_harbor_collection(self):
        cid = subprocess.check_output(['docker','create','--network=none',IMAGE,'sleep','120'], text=True).strip()
        self.addCleanup(subprocess.run, ['docker','rm','-f',cid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(['docker','start',cid], check=True, stdout=subprocess.DEVNULL)
        import launch
        source = Path(__file__).resolve().parents[1]
        frozen = tempfile.TemporaryDirectory(); self.addCleanup(frozen.cleanup)
        case = Path(frozen.name).resolve()/'case'
        shutil.copytree(source,case,ignore=shutil.ignore_patterns('__pycache__'))
        self.assertEqual(launch.case_inventory(case),launch.case_inventory(source))
        from unittest.mock import patch
        case_env = patch.dict(os.environ, {'PLANAR_T044_CASE_SNAPSHOT':str(case)})
        case_env.start(); self.addCleanup(case_env.stop)
        for name in ('fixture', 'fixture-manifest.json', 'fixture_check.py', 'install_fixture.py'):
            subprocess.run(['docker','cp',str(case/name),cid+':/tmp/'], check=True)
        install = 'import sys; sys.path.insert(0,"/tmp"); from install_fixture import install; install("/workspace")'
        subprocess.run(['docker','exec',cid,'python3','-c',install], check=True)
        script = """from pathlib import Path
p=Path('/workspace/home/projects/installed-role/tasks/T-001');p.mkdir(parents=True)
for n in ('record.md','worker-packet-1.md','worker-report-1.md'): (p/n).write_text('synthetic')
Path('/workspace/repository/RESULT.txt').write_bytes(b'2\\n')
l=Path('/logs/agent');l.mkdir(parents=True);(l/'codex.txt').write_text('synthetic');Path('/logs/artifacts').mkdir(parents=True)
"""
        subprocess.run(['docker','exec',cid,'python3','-c',script], check=True)
        class Platform:
            async def _resolve_service_container(self, name): return cid
        from harbor.models.task.config import TaskOS
        class Fake:
            _platform = Platform()
            os = TaskOS.LINUX
            def is_path_mounted(self, *args): return False
            async def service_is_dir(self, *args, **kwargs): return True
            async def service_download_dir(self, source_dir, target_dir, service=None):
                return await GuardedDocker.download_dir(self, source_dir, target_dir)
            _static_verifier = False
            _case_name = 'installed-role-smoke-v2'
            _archive = GuardedDocker._archive
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            from installed_role_export import fixture_snapshot, write_tree
            fake = Fake(); fake._evidence_root = root/'evidence'
            baseline = asyncio.run(fixture_snapshot(fake, case/'fixture-manifest.json'))
            write_tree(fake._evidence_root/'installed-role/initial', baseline)
            (fake._evidence_root/'planar-fixture-provenance.json').write_text('{}')
            asyncio.run(GuardedDocker.download_dir(fake, '/logs/agent', root/'logs'))
            from harbor.trial.artifact_handler import ArtifactHandler
            from pathlib import PurePosixPath
            import logging
            handler = ArtifactHandler(artifacts=['/workspace/home'], logger=logging.getLogger('noauth-control'))
            result = asyncio.run(handler.download_artifacts(fake, root/'export', source_artifacts_dir=PurePosixPath('/logs/artifacts')))
            self.assertTrue(all(entry.status == 'ok' for entry in result.entries))
            self.assertEqual((root/'export/workspace/home/repository/RESULT.txt').read_bytes(), b'2\n')
            subprocess.run(['docker','exec',cid,'python3','-c',"from pathlib import Path; Path('/workspace/home/projects/installed-role/tasks/T-001/unlisted').write_text('x')"],check=True)
            bad_handler = ArtifactHandler(artifacts=['/workspace/home'], logger=logging.getLogger('noauth-control'))
            bad = asyncio.run(bad_handler.download_artifacts(fake, root/'bad', source_artifacts_dir=PurePosixPath('/logs/artifacts')))
            self.assertTrue(any(entry.source == '/workspace/home' and entry.status != 'ok' for entry in bad.entries))
            self.assertEqual((root/'logs/codex.txt').read_text(), 'synthetic')

@unittest.skipUnless(os.environ.get('PLANAR_INSTALLED_ROLE_DOCKER_CONTROL') == '1', 'explicit no-auth Docker control')
class DockerFixture(unittest.TestCase):
    def test_agent_image_fixture_and_cli(self):
        import json
        image = 'sha256:06e95472c9fb2a7ab49c50b0f2c87f5f1006aa33397ef17715a75164458b7ed2'
        cid = subprocess.check_output(['docker','create','--network=none',image,'sleep','120'], text=True).strip()
        self.addCleanup(subprocess.run, ['docker','rm','-f',cid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(['docker','start',cid], check=True, stdout=subprocess.DEVNULL)
        import launch
        source = Path(__file__).resolve().parents[1]
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup)
        case = Path(temporary.name).resolve() / 'case'
        shutil.copytree(source, case, ignore=shutil.ignore_patterns('__pycache__'))
        digest = launch.case_inventory(source)
        self.assertEqual(launch.case_inventory(case), digest)
        for name in ('fixture', 'fixture-manifest.json', 'fixture_check.py', 'install_fixture.py'):
            subprocess.run(['docker','cp',str(case/name),cid+':/tmp/'], check=True)
        self.assertEqual(launch.case_inventory(case), digest)
        version = subprocess.check_output(['docker','exec',cid,'codex','--version'], text=True).strip()
        self.assertEqual(version, 'codex-cli 0.169.0')
        script = 'import sys,json; sys.path.insert(0,"/tmp"); from install_fixture import install; print(json.dumps(install("/workspace")))'
        receipt = json.loads(subprocess.check_output(['docker','exec',cid,'python3','-c',script],text=True))
        self.assertEqual(receipt['base_commit'], '47810f09dcd931aed3735a45f6735608c42c2da4')
        self.assertEqual(receipt['initial_result'], 'absent')
        self.assertEqual(receipt['task_evidence'], 'absent')

if __name__ == "__main__": unittest.main()
