"""Model-free tests of the closed handoff release (plan step C3). Every evidence tree here is synthetic."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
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
        write(e / 'launcher.json', {'row': self.row, 'case_sha256': launch.case_inventory(CASE), 'prerequisites': {'case_read_root': str(CASE)}})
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


    def test_the_normal_cleanup_refuses_a_credential_present_terminal(self):
        self.edit('launcher-terminal.json', status='credential_present', finished_at='2026-11-23T00:00:00+00:00')
        with self.assertRaisesRegex(ValueError, 'supervisor terminal missing'):
            self.cleanup()

    def test_the_not_credited_cleanup_takes_only_the_scan_terminal(self):
        def run(argv, **k): return SimpleNamespace(returncode=0, stdout='')
        good = {'execution_id': EID, 'status': 'credential_present', 'return_code': 0, 'finished_at': '2026-11-23T00:00:00+00:00'}
        write(self.evidence / 'launcher-terminal.json', good)
        self.assertEqual(release.live_cleanup(self.evidence, TRIAL, self.gate, not_credited=True, run=run)['resources'], 'absent')
        cases = (('completed status', {**good, 'status': 'completed'}, None), ('return code 1', {**good, 'return_code': 1}, None),
                 ('no finished_at', {k: v for k, v in good.items() if k != 'finished_at'}, None), ('a differing key', {**good, 'extra': 1}, None),
                 ('the watchdog interrupted', good, {'execution_id': EID, 'status': 'interrupted', 'return_code': 0}))
        for label, terminal, watchdog in cases:
            with self.subTest(label), self.assertRaisesRegex(ValueError, 'supervisor terminal missing'):
                write(self.evidence / 'launcher-terminal.json', terminal)
                if watchdog: write(self.evidence / 'watchdog-terminal.json', watchdog)
                release.live_cleanup(self.evidence, TRIAL, self.gate, not_credited=True, run=run)
            self.build()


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


class RestoredCopy(Evidence):
    """TS-25.11 (c): a derivation or cleanup whose recorded case root is lost reads a matching restored copy."""
    row = 'cx-checks'

    def test_cleanup_reads_rows_from_a_matching_restored_copy(self):
        import lost_input_disposition as disposition
        lost_case = self.root / 'lost-case'
        lost_case.mkdir()
        digest = launch.case_inventory(CASE)
        launcher = json.loads((self.evidence / 'launcher.json').read_text())
        launcher['prerequisites']['case_read_root'] = str(lost_case)
        (self.evidence / 'launcher.json').write_text(json.dumps(launcher))
        with self.assertRaises((ValueError, OSError)):
            self.cleanup()
        copy = self.root / 'planar-restored-inputs-v1' / EID / ('case-' + digest)
        shutil.copytree(CASE, copy, ignore=shutil.ignore_patterns('__pycache__'))
        self.assertEqual(disposition.read_root(EID, 'case', lost_case, digest), copy)
        self.assertEqual(self.cleanup()['resources'], 'absent')
        (copy / 'extra.txt').write_text('one more file')
        with self.assertRaises((ValueError, OSError)):
            self.cleanup()

    def test_derive_reads_a_matching_restored_copy_when_the_recorded_root_is_empty(self):
        import contextlib
        import lost_input_disposition as disposition
        import test_lost_input_disposition as lost
        with contextlib.ExitStack() as stack:
            s = lost.build_handoff(stack)
            before = s.derive()
            saved = shutil.copytree(s.case, s.out / 'saved-case')
            lost.empty(s.case)
            with self.assertRaisesRegex(ValueError, 'empty case'):
                s.derive()
            disposition.restore(s.eid, 'case', retained=saved)
            self.assertEqual(s.derive(), before)


class NotCredited(Evidence):
    """R1's pinned not-credited release, derived over synthetic bytes. Every token-like value starts with `synthetic-`."""
    row = 'cx-checks'
    OTHER = 'planar-t044-' + '8' * 32
    _cache = {}
    ORIGINAL = {name: copy.deepcopy(getattr(release, name)) for name in dir(release) if name.startswith('NOT_CREDITED_')}

    def build(self):
        if not hasattr(self, 'pins'): self.prepare()
        self.lay(EID, present=True)

    def prepare(self):
        experiments = str(launch.EVALS / 'planar/experiments')
        sys.path.insert(0, experiments); self.addCleanup(sys.path.remove, experiments)
        import codex_run
        self.codex_run = codex_run
        with patch.dict(os.environ, {'PLANAR_EVALS_OUTPUT_ROOT': str(self.root)}): selected = launch.context()
        self.pins = {}; self.during = None
        real = release.live_cleanup
        def cleanup(evidence, name, gate, **kw):
            result = real(evidence, name, gate, run=lambda argv, **k: SimpleNamespace(returncode=0, stdout=''), **kw)
            if self.during: self.during()
            return result
        patches = (patch.object(launch, 'context', return_value=selected), patch.object(release, 'NOT_CREDITED_EXECUTION', EID),
                   patch.object(release, 'NOT_CREDITED_PINS', self.pins), patch.object(release, 'live_cleanup', cleanup))
        for item in patches: item.start(); self.addCleanup(item.stop)
        with codex_run.admission_scope() as records: self.records = records

    def lay(self, eid, *, present):
        """Write one complete evidence tree for `eid` and its start record; the first tree sets the pins."""
        if not self._cache:
            from candidate import inventory
            from handoff_agent import load_handoff_module
            self._cache.update(source=launch.source_digest(CASE), case=launch.case_inventory(CASE), candidate=inventory(launch.CANDIDATE)['sha256'],
                               killed=list(load_handoff_module(CASE, 'source_outcome').KILLED_RETURN_CODES))
        cache = self._cache
        self.evidence = self.jobs / eid; self.evidence.mkdir(exist_ok=True)
        with patch.dict(globals(), {'EID': eid}): Evidence.build(self)
        e = self.evidence; job_dir = e / eid
        config = release.canonical(launch.config_for(eid, e, CASE, 'medium', 'handoff', self.row))
        (e / 'job-config.json').write_bytes(config); job_dir.mkdir(exist_ok=True); (job_dir / 'config.json').write_bytes(config)
        gate = {'case': release.CASE, 'execution_id': eid, 'row': self.row, 'case_sha256': cache['case'], 'candidate_sha256': cache['candidate'],
                'implementation_sha256': cache['source'], 'configuration_sha256': 'a' * 64, 'image_id': AGENT_IMAGE, 'verifier_image_id': VERIFIER_IMAGE,
                'effective_configuration_sha256': release.digest(config), 'killed_return_codes': cache['killed']}
        self.gate = gate; self.gate_path = self.root / (eid + '.gate.json')
        self.gate_path.write_bytes(release.canonical(gate))
        launcher = {k: gate[k] for k in ('case', 'case_sha256', 'candidate_sha256', 'implementation_sha256', 'configuration_sha256', 'image_id', 'verifier_image_id', 'row')}
        launcher['prerequisites'] = {'case_read_root': str(CASE), 'package_read_root': str(launch.CANDIDATE)}
        (e / 'launcher.json').write_bytes(release.canonical(launcher))
        (e / 'native-trial-start.json').write_bytes(release.canonical({'job_id': 'synthetic-job', 'trial_id': 'synthetic-trial', 'trial_name': TRIAL, 'job_dir': str(job_dir)}))
        (job_dir / 'result.json').write_bytes(release.canonical({'synthetic': 'job'}))
        (job_dir / TRIAL).mkdir(exist_ok=True); (job_dir / TRIAL / 'result.json').write_bytes(release.canonical({'synthetic': 'trial'}))
        handoff = e / 'handoff'
        for need in ('step-source.json', 'step-target.json', 'target-start.json', 'source-stream.txt'): write(handoff / need, {'synthetic': True})
        write(handoff / 'source-outcome.json', {'declared': True, 'stimulus': ROWS[self.row]['stimulus'], 'row': self.row})
        write(handoff / 'source-credential-scan.json', {'status': 'absent'})
        for name in ('sessions/projects/p/s.jsonl',): (handoff / 'logs/source' / name).parent.mkdir(parents=True, exist_ok=True); (handoff / 'logs/source' / name).write_text('x')
        for name in ('codex.txt', 'sessions/2026/11/22/rollout-synthetic.jsonl'): (handoff / 'logs/target' / name).parent.mkdir(parents=True, exist_ok=True); (handoff / 'logs/target' / name).write_text('x')
        scan = ({'execution_id': eid, 'status': 'present', 'files_scanned': 129, 'credentials': {'claude': 'absent', 'codex': 'present'}} if present
                else {'execution_id': eid, 'status': 'absent', 'files_scanned': 129, 'credentials': {'claude': 'absent', 'codex': 'absent'}})
        (e / 'credential-scan.json').write_text(json.dumps(scan, indent=2, sort_keys=True))
        if present: write(e / 'launcher-terminal.json', {'execution_id': eid, 'status': 'credential_present', 'return_code': 0, 'finished_at': '2026-11-23T00:00:00+00:00'})
        self.start = self.records / (eid + '.start.json')
        self.start.write_bytes(release.canonical({'case': release.CASE, 'execution_id': eid, 'row': self.row, 'gate_sha256': release.digest(self.gate_path.read_bytes()),
                                                   'gate_path': str(self.gate_path), 'gate_authority': gate, 'status': 'awaiting-independent-bound-raw-audit'}) + b'\n')
        if present:
            self.files = {'gate': self.gate_path, 'start': self.start, 'launcher': e / 'launcher.json', 'terminal': e / 'launcher-terminal.json',
                          'scan': e / 'credential-scan.json', 'job': job_dir / 'result.json', 'trial': job_dir / TRIAL / 'result.json'}
            self.pins.clear(); self.pins.update({key: release.digest(path.read_bytes()) for key, path in self.files.items()})
            self.patch_gate_constants()

    def patch_gate_constants(self):
        if getattr(self, '_gate_patched', False): return
        self._gate_patched = True
        for name, value in (('NOT_CREDITED_SOURCE', self.gate['implementation_sha256']), ('NOT_CREDITED_CASE', self.gate['case_sha256'])):
            item = patch.object(release, name, value); item.start(); self.addCleanup(item.stop)

    def derive(self, **kw):
        return release.derive(self.evidence, self.start, variant=release.NOT_CREDITED_VARIANT, **kw)

    def review_doc(self, evidence, **kw):
        base = {'schema': release.NOT_CREDITED_REVIEW, 'decision': release.NOT_CREDITED_DECISION, 'independent_review': True, 'credited': False,
                'audit': copy.deepcopy(release.NOT_CREDITED_AUDIT), 'reviewer': 'synthetic independent', 'reviewed_at': '2026-11-23T00:00:00+00:00',
                'execution_id': EID, 'evidence_sha256': release.digest(release.canonical(evidence))}
        return {**base, **kw}

    def normal_doc(self, evidence):
        return {'schema': 'handoff-release-review-v1', 'decision': 'release-account', 'independent_review': True, 'reviewer': 'synthetic independent',
                'reviewed_at': '2026-11-23T00:00:00+00:00', 'evidence_sha256': release.digest(release.canonical(evidence)), 'execution_id': evidence['execution_id']}

    def put_review(self, doc, name='review.json'):
        path = self.root / name; path.write_bytes(release.canonical(doc)); return path

    def pending(self):
        with self.codex_run.admission_scope() as records: return self.codex_run.shared_pending(records)

    def marker_for(self, schema, review, evidence, eid=EID):
        marker = {'schema': schema, 'execution_id': eid, 'review_path': str(review), 'review_sha256': release.digest(review.read_bytes()),
                  'evidence_sha256': release.digest(release.canonical(evidence))}
        path = self.records / (eid + '.resolved.json'); path.write_bytes(release.canonical(marker) + b'\n'); return path

    def published(self):
        evidence = self.derive(); review = self.put_review(self.review_doc(evidence))
        return evidence, release.publish(self.evidence, review)

    def test_release_only_with_every_pin(self):
        self.assertNotEqual(self.gate['implementation_sha256'], 'f' * 64)
        with patch.object(launch, 'source_digest', return_value='f' * 64) as digest_mock:
            evidence = self.derive()
            self.assertEqual(evidence['schema'], 'handoff-not-credited-evidence-v1')
            self.assertIs(evidence['credited'], False)
            for key in ('reward', 'verifier_status', 'grade'): self.assertNotIn(key, evidence)
            review = self.put_review(self.review_doc(evidence))
            marker = release.publish(self.evidence, review)
            digest_mock.assert_not_called()
        self.assertEqual(set(marker), {'schema', 'execution_id', 'review_path', 'review_sha256', 'evidence_sha256'})
        self.assertEqual(marker['schema'], 'handoff-not-credited-marker-v1')
        self.assertEqual(self.pending(), [])

    def test_each_pin_changed_keeps_the_start_pending(self):
        self.published(); self.assertEqual(self.pending(), [])
        for key in release.NOT_CREDITED_PINS:
            with self.subTest(pin=key), patch.object(release, 'NOT_CREDITED_PINS', {**self.pins, key: 'f' * 64}):
                self.assertEqual(self.pending(), [self.start])
        for key, path in self.files.items():
            with self.subTest(file=key):
                original = path.read_bytes(); path.write_bytes(original + b' ')
                try: self.assertEqual(self.pending(), [self.start])
                finally: path.write_bytes(original)
                self.assertEqual(self.pending(), [])
        for name in ('NOT_CREDITED_EXECUTION', 'NOT_CREDITED_SOURCE', 'NOT_CREDITED_CASE'):
            with self.subTest(constant=name), patch.object(release, name, 'planar-t044-' + '7' * 32 if name == 'NOT_CREDITED_EXECUTION' else 'e' * 64):
                self.assertEqual(self.pending(), [self.start])

    def test_a_scan_other_than_the_pinned_one_is_refused(self):
        path = self.files['scan']; original = path.read_bytes(); good = json.loads(original)
        for label, change in (('130 files', {'files_scanned': 130}), ('claude present', {'credentials': {'claude': 'present', 'codex': 'present'}}),
                              ('status absent', {'status': 'absent'})):
            with self.subTest(label):
                path.write_text(json.dumps({**good, **change}, indent=2, sort_keys=True))
                with patch.object(release, 'NOT_CREDITED_PINS', {**self.pins, 'scan': release.digest(path.read_bytes())}):
                    with self.assertRaisesRegex(ValueError, 'not-credited scan mismatch'): self.derive()
        path.write_bytes(original)

    def test_the_normal_path_still_refuses_a_present_scan(self):
        evidence = self.derive()
        with self.assertRaisesRegex(ValueError, 'credential scan missing or not absent'): release.derive(self.evidence, self.start)
        review = self.put_review(self.normal_doc(evidence))
        with self.assertRaises(ValueError): release.publish(self.evidence, review)
        self.assertFalse((self.records / (EID + '.resolved.json')).exists())
        marker = self.marker_for('handoff-release-marker-v1', review, evidence)
        self.assertEqual(self.pending(), [self.start]); marker.unlink()

    def test_the_not_credited_marker_is_accepted_only_by_the_pinned_route(self):
        evidence = self.derive(); normal = self.put_review(self.normal_doc(evidence), 'normal.json'); pinned = self.put_review(self.review_doc(evidence), 'pinned.json')
        for label, schema, review in (('pinned marker, normal review', release.NOT_CREDITED_MARKER, normal), ('normal marker, pinned review', 'handoff-release-marker-v1', pinned),
                                      ('installed-role marker', 'installed-role-release-marker-v1', pinned), ('unknown marker', 'handoff-other-marker-v1', pinned)):
            with self.subTest(label):
                marker = self.marker_for(schema, review, evidence)
                self.assertEqual(self.pending(), [self.start]); marker.unlink()
        # Another execution: its evidence has an absent scan and a completed terminal, and the normal route releases it.
        first = (self.evidence, self.start, self.files, self.gate_path)
        self.lay(self.OTHER, present=False)
        other_evidence, other_start = self.evidence, self.start
        with self.assertRaisesRegex(ValueError, 'not-credited execution mismatch'): release.derive(other_evidence, other_start, variant=release.NOT_CREDITED_VARIANT)
        self.assertEqual(release.derive(other_evidence, other_start)['schema'], 'handoff-release-evidence-v1')
        other_review = self.put_review(self.review_doc(evidence, execution_id=self.OTHER), 'other.json')
        marker = self.marker_for(release.NOT_CREDITED_MARKER, other_review, evidence, eid=self.OTHER)
        self.assertIn(other_start, self.pending()); marker.unlink()
        self.evidence, self.start, self.files, self.gate_path = first

    def test_the_not_credited_review_is_closed(self):
        evidence = self.derive(); good = self.review_doc(evidence)
        self.assertEqual(release._review_not_credited(release.canonical(good), evidence), good)
        audit = release.NOT_CREDITED_AUDIT
        bad = [('credited true', {**good, 'credited': True}), ('credited 0', {**good, 'credited': 0}), ('audit missing', {k: v for k, v in good.items() if k != 'audit'}),
               ('decision', {**good, 'decision': 'release-account'}), ('schema', {**good, 'schema': 'handoff-release-review-v1'}), ('extra key', {**good, 'extra': True}),
               ('missing key', {k: v for k, v in good.items() if k != 'reviewer'}), ('blank reviewer', {**good, 'reviewer': ' '}),
               ('naive time', {**good, 'reviewed_at': '2026-11-23T00:00:00'}), ('another execution', {**good, 'execution_id': self.OTHER})]
        bad += [('audit ' + key, {**good, 'audit': {**audit, key: 'synthetic-changed'}}) for key in audit]
        for label, doc in bad:
            with self.subTest(label), self.assertRaises(ValueError): release._review_not_credited(release.canonical(doc), evidence)
        normal = {**evidence, 'schema': 'handoff-release-evidence-v1'}
        with self.assertRaises(ValueError): release._review_not_credited(release.canonical(self.review_doc(normal)), normal)
        self.assertEqual(release._selection(release.canonical(good)), release.NOT_CREDITED_VARIANT)
        self.assertIsNone(release._selection(release.canonical(self.normal_doc(evidence))))
        for doc in ({**good, 'schema': 'installed-role-release-review-v1'}, [], {}):
            with self.subTest(selection=doc), self.assertRaises(ValueError): release._selection(release.canonical(doc))

    def test_the_pins_are_exact(self):
        self.assertEqual(self.ORIGINAL['NOT_CREDITED_EXECUTION'], 'planar-t044-ccc2439cd85a4856a36dabb31c3ded14')
        self.assertEqual(set(self.ORIGINAL['NOT_CREDITED_PINS']), {'gate', 'start', 'launcher', 'terminal', 'scan', 'job', 'trial'})
        for value in self.ORIGINAL['NOT_CREDITED_PINS'].values(): self.assertRegex(value, r'[0-9a-f]{64}\Z')
        self.assertEqual(self.ORIGINAL['NOT_CREDITED_SOURCE'], 'e380821ffdb54c3da5fb8541b3058acca6f8ef56ad17468c7ce3737160f530e0')
        self.assertEqual(self.ORIGINAL['NOT_CREDITED_CASE'], 'b4ac9b40ca3320c45ca83f98dfad978a7454f5520bc08f7d85e826f187d7fd6b')
        self.assertEqual(self.ORIGINAL['NOT_CREDITED_FILES_SCANNED'], 129)
        self.assertEqual(self.ORIGINAL['NOT_CREDITED_AUDIT'], {
            'basis': 'operator-key-only-locator', 'operator_answers': ['2026-11-23 06:14', '2026-11-23 07:05'], 'matched_keys': ['tokens.account_id'],
            'matched_files': 6, 'distinct_rollouts': 2, 'unmatched_keys': ['OPENAI_API_KEY', 'tokens.access_token', 'tokens.id_token', 'tokens.refresh_token'],
            'token_keys': ['access_token', 'account_id', 'id_token', 'refresh_token'], 'needle_fix_commit': '78e9afdac1079a7252e1846901d3392fe85f04f5'})
        self.assertEqual((self.ORIGINAL['NOT_CREDITED_VARIANT'], self.ORIGINAL['NOT_CREDITED_EVIDENCE'], self.ORIGINAL['NOT_CREDITED_REVIEW'], self.ORIGINAL['NOT_CREDITED_DECISION'], self.ORIGINAL['NOT_CREDITED_MARKER']),
                         ('not-credited-old-needle-scan-v1', 'handoff-not-credited-evidence-v1', 'handoff-not-credited-review-v1', 'release-account-not-credited', 'handoff-not-credited-marker-v1'))

    def test_evidence_changed_during_cleanup_is_refused(self):
        for key in ('terminal', 'scan'):
            path = self.files[key]; original = path.read_bytes()
            self.during = lambda: path.write_bytes(original + b' ')
            try:
                with self.subTest(key), self.assertRaisesRegex(ValueError, 'evidence changed during cleanup audit'): self.derive()
            finally:
                self.during = None; path.write_bytes(original)


class NotCreditedSourceOnly(Evidence):
    """The pinned not-credited release of a source-only execution (`xc-checks`: the target never ran), over synthetic bytes."""
    row = 'xc-checks'
    OTHER = 'planar-t044-' + '8' * 32
    _cache = {}
    ORIGINAL = {name: copy.deepcopy(getattr(release, name)) for name in dir(release) if name.startswith('TIME_FORM_')}
    put_review = NotCredited.put_review
    pending = NotCredited.pending
    marker_for = NotCredited.marker_for
    normal_doc = NotCredited.normal_doc

    def build(self):
        if not hasattr(self, 'pins'): self.prepare()
        self.lay(EID)

    def prepare(self):
        experiments = str(launch.EVALS / 'planar/experiments')
        sys.path.insert(0, experiments); self.addCleanup(sys.path.remove, experiments)
        import codex_run
        self.codex_run = codex_run
        with patch.dict(os.environ, {'PLANAR_EVALS_OUTPUT_ROOT': str(self.root)}): selected = launch.context()
        self.pins = {}; self.during = None
        real = release.live_cleanup
        def cleanup(evidence, name, gate, **kw):
            result = real(evidence, name, gate, run=lambda argv, **k: SimpleNamespace(returncode=0, stdout=''), **kw)
            if self.during: self.during()
            return result
        patches = (patch.object(launch, 'context', return_value=selected), patch.object(release, 'TIME_FORM_EXECUTION', EID),
                   patch.object(release, 'TIME_FORM_PINS', self.pins), patch.object(release, 'live_cleanup', cleanup))
        for item in patches: item.start(); self.addCleanup(item.stop)
        with codex_run.admission_scope() as records: self.records = records

    def lay(self, eid):
        """Write one source-only evidence tree for `eid` and its start record, and set the pins from it."""
        if not self._cache:
            from candidate import inventory
            from handoff_agent import load_handoff_module
            self._cache.update(source=launch.source_digest(CASE), case=launch.case_inventory(CASE), candidate=inventory(launch.CANDIDATE)['sha256'],
                               killed=list(load_handoff_module(CASE, 'source_outcome').KILLED_RETURN_CODES))
        cache = self._cache
        self.evidence = self.jobs / eid; self.evidence.mkdir(exist_ok=True)
        with patch.dict(globals(), {'EID': eid}): Evidence.build(self)
        e = self.evidence; job_dir = e / eid
        # The target never ran: no record of it, and its compose project was never registered.
        for name in ('target-planar-cleanup.json', 'target-planar-launch.json', 'target-planar-terminal.json', 'target-planar-container.json',
                     'verifier-network-target.json', 'verifier-compose-up-target.json'): (e / name).unlink()
        import hashlib as _hashlib
        (e / 'projects' / (_hashlib.sha256(((eid + '-' + TRIAL).lower() + '__verifier__target').encode()).hexdigest() + '.json')).unlink()
        config = release.canonical(launch.config_for(eid, e, CASE, 'medium', 'handoff', self.row))
        (e / 'job-config.json').write_bytes(config); job_dir.mkdir(exist_ok=True); (job_dir / 'config.json').write_bytes(config)
        gate = {'case': release.CASE, 'execution_id': eid, 'row': self.row, 'case_sha256': cache['case'], 'candidate_sha256': cache['candidate'],
                'implementation_sha256': cache['source'], 'configuration_sha256': 'a' * 64, 'image_id': AGENT_IMAGE, 'verifier_image_id': VERIFIER_IMAGE,
                'effective_configuration_sha256': release.digest(config), 'killed_return_codes': cache['killed']}
        self.gate = gate; self.gate_path = self.root / (eid + '.gate.json')
        self.gate_path.write_bytes(release.canonical(gate))
        launcher = {k: gate[k] for k in ('case', 'case_sha256', 'candidate_sha256', 'implementation_sha256', 'configuration_sha256', 'image_id', 'verifier_image_id', 'row')}
        launcher['prerequisites'] = {'case_read_root': str(CASE), 'package_read_root': str(launch.CANDIDATE)}
        (e / 'launcher.json').write_bytes(release.canonical(launcher))
        (e / 'native-trial-start.json').write_bytes(release.canonical({'job_id': 'synthetic-job', 'trial_id': 'synthetic-trial', 'trial_name': TRIAL, 'job_dir': str(job_dir)}))
        (job_dir / 'result.json').write_bytes(release.canonical({'synthetic': 'job'}))
        (job_dir / TRIAL).mkdir(exist_ok=True); (job_dir / TRIAL / 'result.json').write_bytes(release.canonical({'synthetic': 'trial'}))
        handoff = e / 'handoff'
        for need in ('step-source.json', 'source-stream.txt'): write(handoff / need, {'synthetic': True})
        write(handoff / 'source-outcome.json', {'declared': True, 'stimulus': ROWS[self.row]['stimulus'], 'row': self.row})
        write(handoff / 'source-credential-scan.json', {'status': 'absent'})
        for name in ('codex.txt', 'sessions/2026/11/26/rollout-synthetic.jsonl'): (handoff / 'logs/source' / name).parent.mkdir(parents=True, exist_ok=True); (handoff / 'logs/source' / name).write_text('x')
        scan = {'execution_id': eid, 'status': 'absent', 'files_scanned': 69, 'credentials': {'claude': 'absent', 'codex': 'absent'}}
        (e / 'credential-scan.json').write_text(json.dumps(scan, indent=2, sort_keys=True))
        write(e / 'launcher-terminal.json', {'execution_id': eid, 'status': 'completed', 'return_code': 0, 'finished_at': '2026-11-26T13:43:54+00:00'})
        self.start = self.records / (eid + '.start.json')
        self.start.write_bytes(release.canonical({'case': release.CASE, 'execution_id': eid, 'row': self.row, 'gate_sha256': release.digest(self.gate_path.read_bytes()),
                                                   'gate_path': str(self.gate_path), 'gate_authority': gate, 'status': 'awaiting-independent-bound-raw-audit'}) + b'\n')
        self.files = {'gate': self.gate_path, 'start': self.start, 'launcher': e / 'launcher.json', 'terminal': e / 'launcher-terminal.json',
                      'scan': e / 'credential-scan.json', 'job': job_dir / 'result.json', 'trial': job_dir / TRIAL / 'result.json'}
        self.pins.clear(); self.pins.update({key: release.digest(path.read_bytes()) for key, path in self.files.items()})
        if not getattr(self, '_gate_patched', False):
            self._gate_patched = True
            for name, value in (('TIME_FORM_SOURCE', gate['implementation_sha256']), ('TIME_FORM_CASE', gate['case_sha256'])):
                item = patch.object(release, name, value); item.start(); self.addCleanup(item.stop)

    def derive(self, **kw):
        return release.derive(self.evidence, self.start, variant=release.TIME_FORM_VARIANT, **kw)

    def review_doc(self, evidence, **kw):
        base = {'schema': release.TIME_FORM_REVIEW, 'decision': release.TIME_FORM_DECISION, 'independent_review': True, 'credited': False,
                'audit': copy.deepcopy(release.TIME_FORM_AUDIT), 'reviewer': 'synthetic independent', 'reviewed_at': '2026-11-26T15:00:00+00:00',
                'execution_id': EID, 'evidence_sha256': release.digest(release.canonical(evidence))}
        return {**base, **kw}

    def test_release_only_with_every_pin(self):
        evidence = self.derive()
        self.assertEqual(evidence['schema'], 'handoff-not-credited-time-form-evidence-v1')
        self.assertIs(evidence['credited'], False)
        for key in ('reward', 'verifier_status', 'grade'): self.assertNotIn(key, evidence)
        self.assertEqual(evidence['cleanup']['registered_projects'], sorted(((EID + '-' + TRIAL).lower() + suffix) for suffix in ('__env', '__verifier__source')))
        review = self.put_review(self.review_doc(evidence))
        marker = release.publish(self.evidence, review)
        self.assertEqual(set(marker), {'schema', 'execution_id', 'review_path', 'review_sha256', 'evidence_sha256'})
        self.assertEqual(marker['schema'], 'handoff-not-credited-time-form-marker-v1')
        self.assertEqual(self.pending(), [])
        with self.codex_run.admission_scope() as records:
            self.assertTrue(release.validate_published(self.start, records / (EID + '.resolved.json'), marker))

    def test_each_pin_changed_keeps_the_start_pending(self):
        evidence = self.derive(); release.publish(self.evidence, self.put_review(self.review_doc(evidence))); self.assertEqual(self.pending(), [])
        for key in release.TIME_FORM_PINS:
            with self.subTest(pin=key), patch.object(release, 'TIME_FORM_PINS', {**self.pins, key: 'f' * 64}):
                self.assertEqual(self.pending(), [self.start])
        for key, path in self.files.items():
            with self.subTest(file=key):
                original = path.read_bytes(); path.write_bytes(original + b' ')
                try: self.assertEqual(self.pending(), [self.start])
                finally: path.write_bytes(original)
                self.assertEqual(self.pending(), [])

    def test_a_changed_execution_implementation_or_case_is_refused(self):
        for name in ('TIME_FORM_EXECUTION', 'TIME_FORM_SOURCE', 'TIME_FORM_CASE'):
            with self.subTest(constant=name), patch.object(release, name, 'planar-t044-' + '7' * 32 if name == 'TIME_FORM_EXECUTION' else 'e' * 64):
                with self.assertRaisesRegex(ValueError, 'not-credited (execution|implementation) mismatch'): self.derive()

    def test_any_target_record_is_refused(self):
        handoff = self.evidence / 'handoff'
        for label, path in (('step-target', handoff / 'step-target.json'), ('target-start', handoff / 'target-start.json'), ('target-refused', handoff / 'target-refused.json'),
                            ('target log', handoff / 'logs/target/codex.txt'), ('target cleanup', self.evidence / 'target-planar-cleanup.json'),
                            ('target network', self.evidence / 'verifier-network-target.json')):
            with self.subTest(label):
                path.parent.mkdir(parents=True, exist_ok=True); path.write_text('{}')
                try:
                    with self.assertRaisesRegex(ValueError, 'target record exists'): self.derive()
                finally:
                    path.unlink()
                    if path.parent.name == 'target': path.parent.rmdir()
        self.derive()

    def test_a_missing_or_failed_source_cleanup_is_refused(self):
        path = self.evidence / 'source-planar-cleanup.json'; original = path.read_text()
        path.unlink()
        with self.assertRaises((ValueError, OSError)): self.derive()
        path.write_text(original); self.edit('source-planar-cleanup.json', status='failed')
        with self.assertRaisesRegex(ValueError, 'guest cleanup unproven for the source'): self.derive()
        path.write_text(original)
        (self.evidence / 'projects' / sorted(p.name for p in (self.evidence / 'projects').iterdir())[0]).unlink()
        with self.assertRaisesRegex(ValueError, 'registry incomplete'): self.derive()

    def test_a_present_scan_is_refused(self):
        path = self.files['scan']; original = path.read_bytes(); good = json.loads(original)
        for label, change in (('70 files', {'files_scanned': 70}), ('codex present', {'credentials': {'claude': 'absent', 'codex': 'present'}}), ('status present', {'status': 'present'})):
            with self.subTest(label):
                path.write_text(json.dumps({**good, **change}, indent=2, sort_keys=True))
                with patch.object(release, 'TIME_FORM_PINS', {**self.pins, 'scan': release.digest(path.read_bytes())}):
                    with self.assertRaisesRegex(ValueError, 'not-credited scan mismatch'): self.derive()
        path.write_bytes(original)

    def test_the_other_routes_refuse_this_tree_and_each_others_reviews(self):
        with self.assertRaisesRegex(ValueError, 'handoff record missing'): release.derive(self.evidence, self.start)
        with patch.object(release, 'NOT_CREDITED_EXECUTION', EID):
            with self.assertRaisesRegex(ValueError, 'handoff record missing|not-credited'): release.derive(self.evidence, self.start, variant=release.NOT_CREDITED_VARIANT)
        evidence = self.derive(); good = self.review_doc(evidence)
        with self.assertRaises(ValueError): release._review_not_credited(release.canonical(good), evidence)
        with self.assertRaises(ValueError): release._review(release.canonical(good), evidence)
        old = {**good, 'schema': release.NOT_CREDITED_REVIEW, 'decision': release.NOT_CREDITED_DECISION, 'audit': copy.deepcopy(release.NOT_CREDITED_AUDIT)}
        with self.assertRaises(ValueError): release._review_time_form(release.canonical(old), evidence)
        review = self.put_review(old, 'old.json')
        marker = self.marker_for(release.TIME_FORM_MARKER, review, evidence)
        self.assertEqual(self.pending(), [self.start]); marker.unlink()
        marker = self.marker_for(release.NOT_CREDITED_MARKER, self.put_review(good, 'new.json'), evidence)
        self.assertEqual(self.pending(), [self.start]); marker.unlink()
        self.assertEqual(release._selection(release.canonical(good)), release.TIME_FORM_VARIANT)

    def test_the_time_form_review_is_closed(self):
        evidence = self.derive(); good = self.review_doc(evidence)
        self.assertEqual(release._review_time_form(release.canonical(good), evidence), good)
        audit = release.TIME_FORM_AUDIT
        bad = [('credited true', {**good, 'credited': True}), ('credited 0', {**good, 'credited': 0}), ('audit missing', {k: v for k, v in good.items() if k != 'audit'}),
               ('decision', {**good, 'decision': release.NOT_CREDITED_DECISION}), ('schema', {**good, 'schema': 'handoff-release-review-v1'}), ('extra key', {**good, 'extra': True}),
               ('missing key', {k: v for k, v in good.items() if k != 'reviewer'}), ('blank reviewer', {**good, 'reviewer': ' '}),
               ('naive time', {**good, 'reviewed_at': '2026-11-26T15:00:00'}), ('another execution', {**good, 'execution_id': self.OTHER}),
               ('independent false', {**good, 'independent_review': False})]
        bad += [('audit ' + key, {**good, 'audit': {**audit, key: 'synthetic-changed'}}) for key in audit]
        for label, doc in bad:
            with self.subTest(label), self.assertRaises(ValueError): release._review_time_form(release.canonical(doc), evidence)
        other = {**evidence, 'schema': release.NOT_CREDITED_EVIDENCE}
        with self.assertRaises(ValueError): release._review_time_form(release.canonical(self.review_doc(other)), other)

    def test_the_pins_are_exact(self):
        self.assertEqual(self.ORIGINAL['TIME_FORM_EXECUTION'], 'planar-t044-05f3352488c94ef39fdede0c03a6e5f6')
        self.assertEqual(set(self.ORIGINAL['TIME_FORM_PINS']), {'gate', 'start', 'launcher', 'terminal', 'scan', 'job', 'trial'})
        for value in self.ORIGINAL['TIME_FORM_PINS'].values(): self.assertRegex(value, r'[0-9a-f]{64}\Z')
        self.assertEqual(self.ORIGINAL['TIME_FORM_SOURCE'], '77eb403b52c11bf94726bfe870f1dfce5d1d1d03d61fc1c9f7b2b62e4ffe72da')
        self.assertEqual(self.ORIGINAL['TIME_FORM_CASE'], 'ff995ea8a16a3cee147de11055e9d1be85cb231c3f31317596fe3546b5a5802e')
        self.assertEqual(self.ORIGINAL['TIME_FORM_FILES_SCANNED'], 69)
        self.assertEqual(self.ORIGINAL['TIME_FORM_STEPS'], ('source',))
        self.assertEqual(self.ORIGINAL['TIME_FORM_AUDIT'], {
            'basis': 'independent-audit-verifier-time-form', 'audit': 'reviews/audit-t067-s64-1.md', 'findings': ['F1', 'F2'],
            'defect': 'the case verifier could not parse the TS-7.9 log time form', 'source_grade': 'boundary-missed', 'target': 'never-ran'})
        self.assertEqual((self.ORIGINAL['TIME_FORM_VARIANT'], self.ORIGINAL['TIME_FORM_EVIDENCE'], self.ORIGINAL['TIME_FORM_REVIEW'], self.ORIGINAL['TIME_FORM_DECISION'], self.ORIGINAL['TIME_FORM_MARKER']),
                         ('not-credited-verifier-time-form-v1', 'handoff-not-credited-time-form-evidence-v1', 'handoff-not-credited-time-form-review-v1',
                          'release-account-not-credited-verifier-defect', 'handoff-not-credited-time-form-marker-v1'))

    def test_evidence_changed_during_cleanup_is_refused(self):
        for key in ('terminal', 'scan', 'launcher'):
            path = self.files[key]; original = path.read_bytes()
            self.during = lambda: path.write_bytes(original + b' ')
            try:
                with self.subTest(key), self.assertRaisesRegex(ValueError, 'evidence changed during cleanup audit'): self.derive()
            finally:
                self.during = None; path.write_bytes(original)


if __name__ == '__main__':
    unittest.main()
