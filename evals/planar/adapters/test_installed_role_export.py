import asyncio
import io
import json
import os
import tarfile
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch, AsyncMock, Mock
from installed_role_export import collect, select_task
from guarded_docker import GuardedDocker
from candidate import inventory


def archive(entries):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode='w') as tar:
        for name, data, kind in entries:
            item = tarfile.TarInfo(name)
            item.type = kind
            item.size = len(data) if kind == tarfile.REGTYPE else 0
            tar.addfile(item, io.BytesIO(data) if item.size else None)
    return stream.getvalue()


def good():
    return [(name, b'x', tarfile.REGTYPE) for name in ('record.md', 'worker-packet-1.md', 'worker-report-1.md', 'preflight-worker-1.md', 'session-invocation-1.md')]


class ExportTests(unittest.TestCase):
    def test_collection(self):
        class Fake:
            async def _archive(self, path):
                if path.endswith('/.'): return archive(good())
                return archive([('RESULT.txt', b'2\n', tarfile.REGTYPE)])
        with tempfile.TemporaryDirectory() as directory:
            fake = Fake()
            fake._static_verifier = False
            fake._case_name = 'installed-role-smoke-v2'
            fake._platform = Mock()
            fake._platform._resolve_service_container = AsyncMock(return_value='synthetic')
            fake._evidence_root = Path(directory) / 'evidence'
            proof = fake._evidence_root / 'installed-role'
            (proof / 'initial').mkdir(parents=True)
            (proof / 'logs').mkdir()
            (fake._evidence_root / 'planar-fixture-provenance.json').write_text(json.dumps({'initial_result':'absent'}))
            candidate = Path(directory) / 'fixture-candidate'
            (candidate / '.claude-plugin').mkdir(parents=True)
            (candidate / '.claude-plugin/plugin.json').write_bytes(b'{}\n')
            (candidate / 'skills/run').mkdir(parents=True)
            (candidate / 'skills/run/SKILL.md').write_bytes(b'run\n')
            case = Path(directory) / 'fixture-case'
            case.mkdir()
            (case / 'candidate.json').write_text(json.dumps(inventory(candidate)))
            environment = {'PLANAR_T044_CANDIDATE_SNAPSHOT': str(candidate), 'PLANAR_T044_CASE_SNAPSHOT': str(case)}
            def export(target):
                with patch('installed_role_export.fixture_snapshot', new=AsyncMock(return_value={'repository/README.md': b'x'})), patch('guarded_docker.subprocess.run', return_value=Mock(stdout=b'')), patch.dict(os.environ, environment):
                    asyncio.run(GuardedDocker.download_dir(fake, '/workspace/home', target))
            export(Path(directory) / 'export')
            root = Path(directory) / 'export'
            self.assertEqual((root/'repository/RESULT.txt').read_bytes(), b'2\n')
            self.assertTrue((root/'task/record.md').is_file())
            self.assertEqual((root/'task/preflight-worker-1.md').read_bytes(), b'x')
            self.assertEqual(inventory(root / '_planar_host' / 'candidate'), inventory(candidate))
            (candidate / 'skills/run/SKILL.md').write_bytes(b'rux\n')
            with self.assertRaisesRegex(ValueError, 'candidate identity changed'):
                export(Path(directory) / 'export-changed')

    def test_invalid_entries(self):
        for entry in [('../record.md', b'x', tarfile.REGTYPE), ('auth.json', b'x', tarfile.REGTYPE),
                      ('record.md', b'x', tarfile.REGTYPE), ('preflight-worker-2.md', b'x', tarfile.REGTYPE),
                      ('preflight-review-1.md', b'x', tarfile.REGTYPE), ('../preflight-worker-1.md', b'x', tarfile.REGTYPE),
                      ('session-x-2.md', b'', tarfile.SYMTYPE)]:
            with self.subTest(entry=entry):
                with self.assertRaises(ValueError): select_task(archive(good() + [entry]))
        without_preflight = [entry for entry in good() if entry[0] != 'preflight-worker-1.md']
        with self.assertRaises(ValueError):
            select_task(archive(without_preflight + [('preflight-worker-1.md', b'', tarfile.SYMTYPE)]))
        with self.assertRaises(ValueError): select_task(archive(good()[:2]))

    def test_both_native_environments_forbid_build_and_pull(self):
        from unittest.mock import patch
        from harbor.environments.docker.docker import DockerEnvironment
        async def fake(instance, command, **kwargs): return command
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp).resolve(); evidence=root/('planar-t044-noauth-'+'a'*32); evidence.mkdir()
            for static in (False, True):
                class Stub: pass
                env=Stub(); env._static_verifier=static; env._case_name='installed-role-smoke-v2'; env._evidence_root=evidence; env._verifier_step=None
                async def run():
                    with patch.object(DockerEnvironment,'_run_docker_compose_command',fake):
                        for command in (['build'],['pull'],['up','--build'],['up','--pull=always']):
                            with self.assertRaises(ValueError): await GuardedDocker._run_docker_compose_command(env,command)
                asyncio.run(run())
