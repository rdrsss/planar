"""Model-free tests of the closed handoff release (plan step C3). Every evidence tree here is synthetic."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import handoff_release as release
import launch
import smoke_claude
from handoff_fakes import CASE, ROWS, AGENT_IMAGE, VERIFIER_IMAGE

EID = 'planar-t044-' + '9' * 32
TRIAL = 'trial_abc'


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


class Evidence(unittest.TestCase):
    row = 'cx-partial'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.jobs = self.root / 'jobs'
        self.jobs.mkdir()
        for name, value in (('reviews_root', self.root), ('jobs_root', self.jobs)):
            p = patch.object(launch, name, return_value=value); p.start(); self.addCleanup(p.stop)
        self.evidence = self.jobs / EID
        self.evidence.mkdir()
        self.gate = {'image_id': AGENT_IMAGE, 'verifier_image_id': VERIFIER_IMAGE}
        self.build()

    def paths(self, host):
        return smoke_claude.CLEANUP_PATHS if host == 'claude' else release.CLEANUP_PATHS_CODEX

    def build(self):
        e = self.evidence
        for name in ('launcher-terminal.json', 'watchdog-terminal.json'):
            write(e / name, {'execution_id': EID, 'status': 'completed', 'return_code': 0})
        write(e / 'harbor-process.json', {'execution_id': EID, 'pid': 4194303})
        write(e / 'launcher.json', {'row': self.row, 'prerequisites': {'case_read_root': str(CASE)}})
        entry = ROWS[self.row]
        base = (EID + '-' + TRIAL).lower()
        for step in release.STEPS:
            write(e / (step + '-planar-cleanup.json'), {'execution_id': EID, 'paths': self.paths(entry[step]), 'status': 'passed'})
            write(e / (step + '-planar-launch.json'), {'execution_id': EID, 'status': 'started'})
            write(e / (step + '-planar-terminal.json'), {'execution_id': EID, 'status': 'shell_completed', 'return_code': 0})
            write(e / (step + '-planar-container.json'), {'execution_id': EID, 'id': 'd' * 64, 'image_id': AGENT_IMAGE, 'compose_project': base + '__env'})
            write(e / ('verifier-network-' + step + '.json'), {'execution_id': EID, 'container_id': 'e' * 64, 'network_mode': 'none', 'image_id': VERIFIER_IMAGE, 'step': step})
            write(e / ('verifier-compose-up-' + step + '.json'), {'execution_id': EID, 'command': ['up', '--detach', '--wait', '--no-build', '--pull', 'never']})
        write(e / 'agent-compose-up.json', {'execution_id': EID, 'command': ['up', '--detach', '--wait', '--no-build', '--pull', 'never']})
        for name in (base + '__env', base + '__verifier__source', base + '__verifier__target'):
            write(e / 'projects' / (hashlib.sha256(name.encode()).hexdigest() + '.json'), {'execution_id': EID, 'compose_project': name})

    def cleanup(self, **kw):
        run = kw.pop('run', lambda argv, **k: SimpleNamespace(returncode=0, stdout=''))
        return release.live_cleanup(self.evidence, TRIAL, self.gate, run=run)

    def edit(self, name, **changes):
        path = self.evidence / name
        value = json.loads(path.read_text())
        value.update(changes)
        path.write_text(json.dumps(value))


class CleanupTests(Evidence):
    def test_a_complete_two_step_evidence_passes(self):
        result = self.cleanup()
        self.assertEqual(result['resources'], 'absent')
        self.assertEqual(len(result['registered_projects']), 3)

    def test_release_refuses_either_step_without_cleanup(self):
        for step in release.STEPS:
            with self.subTest(step=step):
                (self.evidence / (step + '-planar-cleanup.json')).unlink()
                with self.assertRaises((ValueError, OSError)):
                    self.cleanup()
                self.build()

    def test_release_refuses_a_failed_cleanup_of_either_step(self):
        for step in release.STEPS:
            with self.subTest(step=step):
                self.edit(step + '-planar-cleanup.json', status='failed')
                with self.assertRaisesRegex(ValueError, 'guest cleanup unproven for the ' + step):
                    self.cleanup()
                self.build()

    def test_release_refuses_the_wrong_hosts_cleanup_paths(self):
        other = [p for p in (release.CLEANUP_PATHS_CODEX if ROWS[self.row]['source'] == 'claude' else smoke_claude.CLEANUP_PATHS)]
        self.edit('source-planar-cleanup.json', paths=other)
        with self.assertRaisesRegex(ValueError, 'guest cleanup unproven for the source'):
            self.cleanup()

    def test_release_refuses_synthetic_launch_record(self):
        for step in release.STEPS:
            with self.subTest(step=step):
                self.edit(step + '-planar-launch.json', synthetic=True)
                with self.assertRaisesRegex(ValueError, 'synthetic'):
                    self.cleanup()
                self.build()

    def test_release_refuses_steps_that_did_not_share_one_container(self):
        self.edit('target-planar-container.json', id='f' * 64)
        with self.assertRaisesRegex(ValueError, 'did not share one container'):
            self.cleanup()

    def test_release_refuses_a_verifier_that_was_not_isolated(self):
        self.edit('verifier-network-target.json', network_mode='bridge')
        with self.assertRaisesRegex(ValueError, 'verifier isolation unproven for the target'):
            self.cleanup()
        self.build()
        self.edit('verifier-network-source.json', image_id='sha256:' + 'c3' * 32)
        with self.assertRaisesRegex(ValueError, 'verifier isolation unproven for the source'):
            self.cleanup()

    def test_release_refuses_missing_startup_or_registry(self):
        (self.evidence / 'verifier-compose-up-target.json').unlink()
        with self.assertRaises((ValueError, OSError)):
            self.cleanup()
        self.build()
        for path in list((self.evidence / 'projects').iterdir())[:1]:
            path.unlink()
        with self.assertRaisesRegex(ValueError, 'registry incomplete'):
            self.cleanup()

    def test_release_refuses_remaining_resources_and_pending_recovery(self):
        with self.assertRaisesRegex(ValueError, 'owned resources remain'):
            self.cleanup(run=lambda argv, **k: SimpleNamespace(returncode=0, stdout='abc\n'))
        (self.evidence / 'recovery-required').write_text('x')
        with self.assertRaisesRegex(ValueError, 'recovery pending'):
            self.cleanup()

    def test_release_refuses_an_unfinished_supervisor_or_active_process_group(self):
        self.edit('watchdog-terminal.json', status='interrupted')
        with self.assertRaisesRegex(ValueError, 'supervisor terminal missing'):
            self.cleanup()
        self.build()
        with patch.object(os, 'killpg', return_value=None):
            with self.assertRaisesRegex(ValueError, 'process group active'):
                self.cleanup()


class StepLogTests(unittest.TestCase):
    def make(self, files):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve() / 'logs'
        root.mkdir()
        for name in files:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text('x')
        return root

    CLAUDE = ('sessions/projects/p/s.jsonl',)
    CODEX = ('codex.txt', 'sessions/2026/11/22/rollout-abc.jsonl')

    def test_a_step_with_its_hosts_logs_passes(self):
        release.check_step_logs(self.make(self.CLAUDE), 'claude')
        release.check_step_logs(self.make(self.CODEX), 'codex')

    def test_release_refuses_missing_step_logs(self):
        with self.assertRaisesRegex(ValueError, 'step logs missing'):
            release.check_step_logs(Path('/no/such/logs'), 'claude')

    def test_release_refuses_empty_step_logs(self):
        for host in ('claude', 'codex'):
            with self.subTest(host=host), self.assertRaises(ValueError):
                release.check_step_logs(self.make(()), host)
        with self.assertRaisesRegex(ValueError, 'no session'):
            release.check_step_logs(self.make(('sessions/projects/p/notes.txt',)), 'claude')
        with self.assertRaisesRegex(ValueError, 'no stream or rollout'):
            release.check_step_logs(self.make(('codex.txt',)), 'codex')

    def test_release_refuses_logs_of_wrong_host(self):
        with self.assertRaisesRegex(ValueError, 'other host'):
            release.check_step_logs(self.make(self.CODEX), 'claude')
        with self.assertRaisesRegex(ValueError, 'other host'):
            release.check_step_logs(self.make(self.CLAUDE + ('codex.txt',)), 'claude')
        with self.assertRaisesRegex(ValueError, 'other host'):
            release.check_step_logs(self.make(self.CODEX + self.CLAUDE), 'codex')
        with self.assertRaisesRegex(ValueError, 'other host'):
            release.check_step_logs(self.make(self.CLAUDE + ('sessions/2026/11/22/rollout-a.jsonl',)), 'claude')

    def test_release_refuses_a_link_in_step_logs(self):
        root = self.make(self.CLAUDE)
        (root / 'link').symlink_to(root / 'sessions')
        with self.assertRaisesRegex(ValueError, 'unsafe step log entry'):
            release.check_step_logs(root, 'claude')


class ReviewAndMarkerTests(unittest.TestCase):
    def doc(self, evidence, **kw):
        base = {'schema': 'handoff-release-review-v1', 'decision': 'release-account', 'independent_review': True, 'reviewer': 'independent',
                'reviewed_at': '2026-11-18T00:00:00+00:00', 'evidence_sha256': release.digest(release.canonical(evidence)), 'execution_id': evidence['execution_id']}
        return {**base, **kw}

    def test_review_is_closed_and_binds_evidence(self):
        evidence = {'execution_id': EID, 'row': 'cx-checks'}
        good = self.doc(evidence)
        self.assertEqual(release._review(release.canonical(good), evidence), good)
        for key, value in (('independent_review', 1), ('evidence_sha256', 'wrong'), ('reviewer', ''), ('schema', 'installed-role-release-review-v1'),
                           ('decision', 'keep-account'), ('reviewed_at', '2026-11-18T00:00:00')):
            with self.subTest(key=key), self.assertRaises(ValueError):
                release._review(release.canonical({**good, key: value}), evidence)
        with self.assertRaises(ValueError):
            release._review(release.canonical({**good, 'extra': True}), evidence)

    def test_consumer_rechecks_exact_review_and_derived_evidence(self):
        sys.path.insert(0, str(launch.EVALS / 'planar/experiments'))
        self.addCleanup(sys.path.remove, str(launch.EVALS / 'planar/experiments'))
        import codex_run
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); records = root / 'records'; records.mkdir(); jobs = root / 'jobs'; jobs.mkdir()
            start = records / (EID + '.start.json'); start.write_text('{}')
            evidence = {'execution_id': EID, 'row': 'cx-checks'}
            review = root / 'review.json'
            doc = self.doc(evidence)
            review.write_bytes(release.canonical(doc))
            marker = {'schema': 'handoff-release-marker-v1', 'execution_id': EID, 'review_path': str(review),
                      'review_sha256': release.digest(review.read_bytes()), 'evidence_sha256': doc['evidence_sha256']}
            path = records / (EID + '.resolved.json')
            path.write_bytes(release.canonical(marker) + b'\n')
            token = codex_run._ACTIVE_ADMISSION.set(records.resolve()); self.addCleanup(codex_run._ACTIVE_ADMISSION.reset, token)
            with patch.object(launch, 'reviews_root', return_value=root), patch.object(launch, 'jobs_root', return_value=jobs), patch.object(release, 'derive', return_value=evidence):
                self.assertTrue(release.validate_published(start, path, marker))
                bad = copy.deepcopy(marker); bad['schema'] = 'installed-role-release-marker-v1'
                self.assertFalse(release.validate_published(start, path, bad))
                review.write_text('{}')
                self.assertFalse(release.validate_published(start, path, marker))
                review.write_bytes(release.canonical(doc)); (records / (EID + '.closed.json')).write_text('{}')
                self.assertFalse(release.validate_published(start, path, marker))

    def test_published_release_fails_closed_when_derivation_fails(self):
        sys.path.insert(0, str(launch.EVALS / 'planar/experiments'))
        self.addCleanup(sys.path.remove, str(launch.EVALS / 'planar/experiments'))
        import codex_run
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve(); records = root / 'records'; records.mkdir(); (root / 'jobs').mkdir()
            start = records / (EID + '.start.json'); start.write_text('{}')
            evidence = {'execution_id': EID}
            review = root / 'review.json'; doc = self.doc(evidence); review.write_bytes(release.canonical(doc))
            marker = {'schema': 'handoff-release-marker-v1', 'execution_id': EID, 'review_path': str(review),
                      'review_sha256': release.digest(review.read_bytes()), 'evidence_sha256': doc['evidence_sha256']}
            path = records / (EID + '.resolved.json'); path.write_bytes(release.canonical(marker) + b'\n')
            token = codex_run._ACTIVE_ADMISSION.set(records.resolve()); self.addCleanup(codex_run._ACTIVE_ADMISSION.reset, token)
            with patch.object(launch, 'reviews_root', return_value=root), patch.object(launch, 'jobs_root', return_value=root / 'jobs'):
                self.assertFalse(release.validate_published(start, path, marker), 'no evidence tree: derive fails, so the account stays blocked')


if __name__ == '__main__':
    unittest.main()
