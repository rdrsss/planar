"""Model-free tests of the handoff branches of GuardedDocker (plan step C3). All archives are synthetic.

Nothing here starts Docker: the archive transport and the container identity are replaced, and the
verifier is only constructed, never started.
"""
import asyncio
import json
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from harbor.models.task.config import EnvironmentConfig, NetworkMode
from harbor.models.trial.paths import TrialPaths
from harbor.environments.base import NetworkPolicy

import launch
from guarded_docker import GuardedDocker
from handoff_fakes import CASE, ROWS, CID, tar_of

HANDOFF = 'cross-host-handoff'
CLAUDE_LOGS = {'-workspace/session1.jsonl': b'{}\n'}
CODEX_LOGS = {'codex.txt': b'{}\n', 'sessions/2026/11/22/rollout-abc.jsonl': b'{}\n'}


class Base(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.evidence = self.root / ('planar-t044-noauth-' + 'a' * 32)
        self.evidence.mkdir()
        env = {'PLANAR_T044_EVIDENCE_DIR': str(self.evidence), 'PLANAR_T044_CASE': HANDOFF, 'PLANAR_T046_ROW': 'cx-checks',
               'PLANAR_T045_NOAUTH_CONTROL': '1'}
        patcher = patch.dict(os.environ, env, clear=True); patcher.start(); self.addCleanup(patcher.stop)

    def construct(self, session, directory=None, mode=NetworkMode.NO_NETWORK, row='cx-checks'):
        import shutil
        shutil.rmtree(self.evidence / 'projects', ignore_errors=True)  # one registry file per construction
        return GuardedDocker(environment_dir=directory or CASE / 'rows' / row / 'tests', environment_name='env', session_id=session,
                             trial_paths=TrialPaths(self.evidence / 'trial'), task_env_config=EnvironmentConfig(),
                             network_policy=NetworkPolicy(network_mode=mode), auto_mounting=False)

    def agent(self, claude_source=True):
        docker = self.construct('trial__env', mode=NetworkMode.PUBLIC)
        self.assertFalse(docker._static_verifier)
        self.handoff = self.evidence / 'handoff'
        self.handoff.mkdir()
        docker._archive = AsyncMock(side_effect=self.archive)
        self.archived = []
        return docker

    async def archive(self, path):
        self.archived.append(path)
        return tar_of(self.files)

    def active(self, step, host):
        (self.handoff / 'active.json').write_text(json.dumps({'step': step, 'host': host}))

    def target(self, name):
        return self.root / name


class VerifierDirectoryTests(Base):
    def test_the_per_row_tests_directory_is_accepted_for_both_steps(self):
        for row in ROWS:
            for step in ('source', 'target'):
                with self.subTest(row=row, step=step):
                    os.environ['PLANAR_T046_ROW'] = row
                    docker = self.construct('trial__verifier__' + step, row=row)
                    self.assertTrue(docker._static_verifier)
                    self.assertEqual(docker._verifier_step, step)

    def test_the_case_root_path_another_row_and_a_bad_step_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'unexpected verifier environment directory'):
            self.construct('trial__verifier__source', directory=CASE / 'tests')
        with self.assertRaisesRegex(ValueError, 'unexpected verifier environment directory'):
            self.construct('trial__verifier__source', directory=CASE / 'rows/xc-checks/tests')
        with self.assertRaisesRegex(ValueError, 'step identity'):
            self.construct('trial__verifier__worker')
        with self.assertRaisesRegex(ValueError, 'verifier requires a no-network policy'):
            self.construct('trial__verifier__target', mode=NetworkMode.PUBLIC)

    def test_a_row_that_differs_from_the_launcher_record_is_refused(self):
        digest = launch.case_inventory(CASE)
        os.environ.update(PLANAR_T044_CASE_SNAPSHOT=str(CASE), PLANAR_T044_CASE_SHA256=digest,
                          PLANAR_T044_CANDIDATE_SNAPSHOT=str(self.root / 'candidate'))
        record = {'execution_id': self.evidence.name, 'case': HANDOFF, 'case_sha256': digest, 'row': 'xc-checks',
                  'prerequisites': {'case_read_root': str(CASE)}}
        (self.evidence / 'launcher.json').write_text(json.dumps(record))
        with self.assertRaisesRegex(ValueError, 'launcher row differs'):
            self.construct('trial__verifier__source')
        (self.evidence / 'launcher.json').write_text(json.dumps({**record, 'row': 'cx-checks'}))
        self.assertTrue(self.construct('trial__verifier__source')._static_verifier)

    def test_row_environment_is_required_and_closed(self):
        for value in (None, '', '../x', 'CX'):
            with self.subTest(value=value):
                env = {k: v for k, v in os.environ.items() if k != 'PLANAR_T046_ROW'}
                if value is not None: env['PLANAR_T046_ROW'] = value
                with patch.dict(os.environ, env, clear=True), self.assertRaisesRegex(ValueError, 'handoff row is required'):
                    self.construct('trial__verifier__source')

    def test_host_and_case_must_agree_and_noauth_carries_no_credential(self):
        for host in ('codex', 'claude'):
            with self.subTest(host=host), patch.dict(os.environ, {'PLANAR_T044_HOST': host}):
                with self.assertRaisesRegex(ValueError, 'unsupported diagnostic host'):
                    self.construct('trial__env')
        with patch.dict(os.environ, {'PLANAR_T044_HOST': 'handoff', 'PLANAR_T044_CASE': 'plugin-smoke'}):
            with self.assertRaisesRegex(ValueError, 'unsupported diagnostic host'):
                self.construct('trial__env', directory=launch.CASES['plugin-smoke'] / 'tests')
        for key in ('CODEX_AUTH_JSON_PATH', 'PLANAR_T044_CLAUDE_TOKEN_PATH', 'OPENAI_API_KEY', 'CLAUDE_CODE_OAUTH_TOKEN'):
            with self.subTest(key=key), patch.dict(os.environ, {key: 'x'}):
                with self.assertRaisesRegex(ValueError, 'no-auth control cannot carry credentials'):
                    self.construct('trial__env')

    def test_the_handoff_case_is_in_the_supported_list_and_other_hosts_unchanged(self):
        self.assertTrue(self.construct('trial__env', mode=NetworkMode.PUBLIC))
        with patch.dict(os.environ, {'PLANAR_T044_CASE': 'plugin-smoke', 'PLANAR_T044_HOST': 'handoff'}):
            with self.assertRaisesRegex(ValueError, 'unsupported diagnostic host'):
                self.construct('trial__env')


class LogSelectorTests(Base):
    async def test_a_claude_step_sync_reads_sessions_projects_after_the_source_half(self):
        docker = self.agent()
        self.files = CLAUDE_LOGS
        self.active('source', 'claude')
        await docker.download_dir('/logs/agent', self.target('out'))
        self.assertEqual(self.archived, ['/logs/agent/sessions/projects/.'])
        self.assertTrue((self.target('out') / 'sessions/projects/-workspace/session1.jsonl').is_file())
        self.assertTrue((self.handoff / 'logs/source/sessions/projects/-workspace/session1.jsonl').is_file())

    async def test_a_claude_source_then_codex_target_selects_claude_then_codex_logs(self):
        for source, target, first, second in (('claude', 'codex', CLAUDE_LOGS, CODEX_LOGS), ('codex', 'claude', CODEX_LOGS, CLAUDE_LOGS)):
            with self.subTest(source=source):
                os.environ['PLANAR_T044_EVIDENCE_DIR'] = str(self.evidence)
                docker = self.agent()
                self.files = first
                self.active('source', source)
                await docker.download_dir('/logs/agent', self.target('s-' + source))
                self.files = second
                (self.handoff / 'step-target.json').write_text('{}')
                self.active('target', target)
                await docker.download_dir('/logs/agent', self.target('t-' + source))
                expected = ['/logs/agent/sessions/projects/.', '/logs/agent/.'] if source == 'claude' else ['/logs/agent/.', '/logs/agent/sessions/projects/.']
                self.assertEqual(self.archived, expected)
                self.assertTrue((self.handoff / 'logs/source').is_dir() and (self.handoff / 'logs/target').is_dir())
                # reset the evidence for the reverse row
                import shutil
                shutil.rmtree(self.handoff)

    async def test_a_step_whose_logs_already_exist_or_a_missing_active_raises(self):
        docker = self.agent()
        self.files = CLAUDE_LOGS
        with self.assertRaisesRegex(ValueError, 'active record missing'):
            await docker.download_dir('/logs/agent', self.target('a'))
        self.active('source', 'claude')
        await docker.download_dir('/logs/agent', self.target('b'))
        (self.handoff / 'active.json').write_text('{not json')
        with self.assertRaises(ValueError):
            await docker.download_dir('/logs/agent', self.target('c'))
        (self.handoff / 'active.json').write_text(json.dumps({'step': 'target', 'host': 'other'}))
        with self.assertRaisesRegex(ValueError, 'malformed handoff active record'):
            await docker.download_dir('/logs/agent', self.target('d'))
        # a target step whose logs directory already exists is never overwritten
        (self.handoff / 'step-target.json').write_text('{}')
        self.active('target', 'claude')
        (self.handoff / 'logs/target').mkdir()
        with self.assertRaisesRegex(ValueError, 'already collected'):
            await docker.download_dir('/logs/agent', self.target('e'))

    async def test_the_source_sync_refuses_a_target_active_record(self):
        docker = self.agent()
        self.files = CLAUDE_LOGS
        self.active('target', 'claude')
        with self.assertRaisesRegex(ValueError, 'disagrees with the source export'):
            await docker.download_dir('/logs/agent', self.target('a'))

    async def test_refused_target_at_t1_exports_no_agent_logs(self):
        docker = self.agent()
        self.files = CLAUDE_LOGS
        self.active('source', 'claude')
        await docker.download_dir('/logs/agent', self.target('s'))
        calls = len(self.archived)
        await docker.download_dir('/logs/agent', self.target('t'))
        self.assertEqual(len(self.archived), calls, 'nothing is read from the container')
        self.assertEqual(list(self.target('t').iterdir()), [], 'an empty tree: nothing is restored into the container')
        self.assertFalse((self.handoff / 'logs/target').exists())
        self.assertTrue((self.handoff / 'logs/target-not-exported.json').is_file())

    async def test_refused_target_at_t6_exports_no_agent_logs(self):
        docker = self.agent()
        self.files = CODEX_LOGS
        self.active('source', 'codex')
        await docker.download_dir('/logs/agent', self.target('s'))
        (self.handoff / 'target-start.json').write_text('{}')
        (self.handoff / 'target-refused.json').write_text(json.dumps({'step': 'T6'}))
        await docker.download_dir('/logs/agent', self.target('t'))
        self.assertFalse((self.handoff / 'logs/target').exists())
        self.assertEqual(list(self.target('t').iterdir()), [])

    async def test_refused_target_with_no_source_logs_is_not_labelled_as_the_source_step(self):
        docker = self.agent()
        self.files = CLAUDE_LOGS
        self.active('source', 'claude')
        (self.handoff / 'target-refused.json').write_text(json.dumps({'step': 'T1'}))
        await docker.download_dir('/logs/agent', self.target('t'))
        self.assertTrue((self.handoff / 'logs/target-not-exported.json').is_file())
        self.assertFalse((self.handoff / 'logs/source').exists())
        self.assertEqual(self.archived, [], 'nothing is read from the container')

    async def test_active_target_without_step_target_raises(self):
        docker = self.agent()
        self.files = CLAUDE_LOGS
        self.active('source', 'claude')
        await docker.download_dir('/logs/agent', self.target('s'))
        self.active('target', 'codex')
        with self.assertRaisesRegex(ValueError, 'disagrees with the target export'):
            await docker.download_dir('/logs/agent', self.target('t'))

    async def test_the_repository_artifact_exports_nothing_raw(self):
        docker = self.agent()
        self.active('source', 'claude')
        await docker.download_dir('/workspace/repository', self.target('repo'))
        self.assertEqual(list(self.target('repo').iterdir()), [])
        self.assertEqual(self.archived, [])


class HomeExportTests(Base):
    def seed(self, *, target=False, refused=False):
        docker = self.agent()
        for name, value in (('container.json', {'container_id': CID}), ('step-source.json', {}), ('source-outcome.json', {'declared': True}),
                            ('source-credential-scan.json', {'status': 'absent'}), ('boundary/capture.json', {'form': 'boundary'})):
            path = self.handoff / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(value))
        (self.handoff / 'source-stream.txt').write_text('{}')
        (self.handoff / 'logs/source').mkdir(parents=True)
        (self.evidence / 'launcher.json').write_text(json.dumps({'row': 'cx-checks'}))
        (self.evidence / 'source-planar-launch.json').write_text('{}')
        self.active('source', 'claude')
        if target:
            (self.handoff / 'export-source.json').write_text('{}')
            (self.handoff / 'target-start.json').write_text('{}')
            if refused:
                (self.handoff / 'target-refused.json').write_text(json.dumps({'step': 'T6'}))
            else:
                (self.handoff / 'step-target.json').write_text('{}')
                (self.handoff / 'logs/target').mkdir()
                (self.evidence / 'target-planar-launch.json').write_text('{}')
                self.active('target', 'codex')
        return docker

    async def test_the_source_export_copies_evidence_and_marks_itself(self):
        docker = self.seed()
        await docker.download_dir('/workspace/home', self.target('home'))
        host = self.target('home') / '_planar_host'
        for name in ('source-outcome.json', 'source-credential-scan.json', 'boundary/capture.json', 'source-stream.txt', 'launcher.json', 'source-planar-launch.json'):
            self.assertTrue((host / name).is_file(), name)
        self.assertFalse((host / 'active.json').exists())
        self.assertFalse((host / 'final').exists(), 'no final capture in the source step')
        self.assertTrue((self.handoff / 'export-source.json').is_file())

    async def test_the_target_export_takes_the_final_capture_through_the_helper(self):
        docker = self.seed(target=True)
        taken = []
        fake = SimpleNamespace(take=lambda cid, form: taken.append((cid, form)) or {'form': form}, dumps=lambda c: json.dumps(c))
        run = SimpleNamespace(stdout=CID + '\n')
        docker._platform = SimpleNamespace(_resolve_service_container=AsyncMock(return_value='svc'))
        with patch('handoff_agent.load_handoff_module', return_value=fake), patch('guarded_docker.subprocess.run', return_value=run):
            await docker.download_dir('/workspace/home', self.target('home'))
        self.assertEqual(taken, [(CID, 'final')])
        host = self.target('home') / '_planar_host'
        self.assertEqual(json.loads((host / 'final/capture.json').read_text()), {'form': 'final'})
        self.assertTrue((host / 'target-planar-launch.json').is_file())
        self.assertTrue((self.handoff / 'export-target.json').is_file())

    async def test_refused_target_home_export_copies_evidence_only(self):
        docker = self.seed(target=True, refused=True)
        fake = SimpleNamespace(take=lambda *a: (_ for _ in ()).throw(AssertionError('no final capture, no Git')), dumps=json.dumps)
        with patch('handoff_agent.load_handoff_module', return_value=fake):
            await docker.download_dir('/workspace/home', self.target('home'))
        host = self.target('home') / '_planar_host'
        self.assertTrue((host / 'target-refused.json').is_file())
        self.assertFalse((host / 'final').exists())
        self.assertEqual(json.loads((self.handoff / 'export-target.json').read_text())['refused'], True)

    async def test_the_export_rejects_unlisted_entries_links_and_a_repeat(self):
        docker = self.seed()
        (self.handoff / 'stray.txt').write_text('x')
        with self.assertRaisesRegex(ValueError, 'unlisted handoff evidence entry'):
            await docker.download_dir('/workspace/home', self.target('a'))
        (self.handoff / 'stray.txt').unlink()
        (self.handoff / 'watcher.jsonl').symlink_to(self.handoff / 'source-stream.txt')
        with self.assertRaisesRegex(ValueError, 'unsafe handoff evidence entry'):
            await docker.download_dir('/workspace/home', self.target('b'))
        (self.handoff / 'watcher.jsonl').unlink()
        (self.handoff / 'logs/source/escape').symlink_to('/etc')
        with self.assertRaises(Exception):
            await docker.download_dir('/workspace/home', self.target('c'))

    async def test_a_changed_container_identity_refuses_the_final_capture(self):
        docker = self.seed(target=True)
        run = SimpleNamespace(stdout='f' * 64 + '\n')
        fake = SimpleNamespace(take=lambda *a: {}, dumps=json.dumps)
        docker._platform = SimpleNamespace(_resolve_service_container=AsyncMock(return_value='svc'))
        with patch('handoff_agent.load_handoff_module', return_value=fake), patch('guarded_docker.subprocess.run', return_value=run):
            with self.assertRaisesRegex(ValueError, 'container identity changed'):
                await docker.download_dir('/workspace/home', self.target('home'))


if __name__ == '__main__':
    unittest.main()
