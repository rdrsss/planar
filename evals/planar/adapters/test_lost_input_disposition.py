"""TEST-I34: lost frozen inputs, reviewed lost-input dispositions, byte-exact restore and durable freeze roots (TS-25.11).

Model-free and credential-free. Every account, evidence and review byte here is synthetic, built under a
temporary eval output root; the project's `reviews/` directory is the scratch `PLANAR_HOME` project the portable
suite sets up. Released starts of installed-role-smoke-v2 and cross-host-handoff derive for real from their
no-auth fixtures. The clean-work-review and clean-retained-a-continuation starts use the mocks of
`test_clean_work_release.py` and `test_clean_retained_release.py`, with one stand-in for their `verify` that
reads the recorded roots through `lost_input_disposition.read_root`, as the real `verify` does
(`test_clean_work_evidence.py` covers the real one).
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

EXPERIMENTS = str(Path(__file__).resolve().parents[1] / 'experiments')
if EXPERIMENTS not in sys.path:
    sys.path.insert(0, EXPERIMENTS)

import clean_retained_release as crr
import clean_work_release as cwr
import codex_run
import handoff_release as hr
import installed_role_release as irr
import launch
import lost_input_disposition as dod
import test_clean_retained_release as tcrr
import test_clean_work_release_schema as tcws
import test_handoff_release as thr
from candidate import inventory

FIXTURE = Path(__file__).parent / 'fixtures/retained-clean-disposition/native-v5-redacted.json'
KINDS = ('installed-role', 'handoff', 'clean-work', 'clean-retained')
IGNORE = shutil.ignore_patterns('__pycache__')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def env(stack, out):
    """Select `out` as the eval output root, as the existing release tests do."""
    out = Path(out).resolve()
    jobs = out / 'jobs'
    jobs.mkdir(exist_ok=True)
    with patch.dict(os.environ, {'PLANAR_EVALS_OUTPUT_ROOT': str(out)}):
        selected = launch.context()
    for name, value in (('context', selected), ('reviews_root', out), ('jobs_root', jobs)):
        stack.enter_context(patch.object(launch, name, return_value=value))
    return selected, jobs


def tmp(stack):
    return Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()


def tiny(root, label):
    """A small synthetic frozen tree (case, candidate or source packet)."""
    root.mkdir(parents=True)
    (root / 'a.txt').write_text(label + ' a\n')
    (root / 'sub').mkdir()
    (root / 'sub' / 'b.txt').write_text(label + ' b\n')
    return root


def empty(root):
    for child in Path(root).iterdir():
        shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()


def project_reviews():
    return Path(launch.context().project_reviews_dir)


class Scn(SimpleNamespace):
    """One released synthetic start and the roots its launcher recorded."""

    def pending(self):
        with codex_run.admission_scope() as records:
            return codex_run.shared_pending(records)

    def lose(self):
        for root in self.lost:
            empty(root)

    def refuses(self):
        """The case's own derivation, which must refuse once the case root is emptied."""
        return self.derive()

    def released(self):
        with codex_run.admission_scope():
            return dod.released(self.start, self.resolved)

    def put_back(self):
        for root in self.lost:
            shutil.copytree(self.saved[root], root, dirs_exist_ok=True)

    def watched(self):
        files = [self.start, self.resolved, self.launcher, self.gate]
        files += [p for p in sorted(self.evidence.rglob('*')) if p.is_file()]
        return {str(p): sha(p) for p in files}


def release_stub(case_kind, doc_key_case, doc_key_candidate, packet=False):
    """Stand-in for a `verify` that reads the recorded roots as the real one does (TS-25.11 (c))."""
    def verify(doc, evidence, start):
        pre = json.loads((Path(evidence) / 'launcher.json').read_bytes())['prerequisites']
        eid = doc['execution_id']
        case = dod.read_root(eid, 'case', pre['case_read_root'], doc[doc_key_case])
        candidate = dod.read_root(eid, 'candidate', pre['package_read_root'], doc[doc_key_candidate])
        if launch.case_inventory(case) != doc[doc_key_case] or inventory(candidate)['sha256'] != doc[doc_key_candidate]:
            raise ValueError('frozen inputs changed')
        if packet and not any(p.is_file() for p in Path(pre['source_packet_root']).rglob('*')):
            raise ValueError('source packet missing')
        return {'trial_name': 'case__x', 'trial': {}}
    return verify


def write_common(out, jobs, eid, case, candidate, case_name, extra_pre=None, extra_launcher=None):
    evidence = jobs / eid
    evidence.mkdir()
    gate = {'case': case_name, 'execution_id': eid, 'case_sha256': launch.case_inventory(case), 'candidate_sha256': inventory(candidate)['sha256']}
    gate.update(extra_launcher or {})
    gate_path = out / 'gate.json'
    gate_path.write_bytes(dod.canonical(gate))
    launcher = {'case': case_name, 'case_sha256': gate['case_sha256'], 'candidate_sha256': gate['candidate_sha256'],
                'prerequisites': {'case_read_root': str(case), 'package_read_root': str(candidate), **(extra_pre or {})}}
    (evidence / 'launcher.json').write_bytes(dod.canonical(launcher))
    (evidence / 'native-job.json').write_text('synthetic job evidence\n')
    return evidence, gate, gate_path


def build_installed(stack):
    root = tmp(stack)
    selected, jobs = env(stack, root)
    source = launch.CASES['installed-role-smoke-v2']
    case, candidate = root / 'frozen/case', root / 'frozen/candidate'
    shutil.copytree(source, case, ignore=IGNORE)
    shutil.copytree(launch.CANDIDATE, candidate, ignore=IGNORE)
    eid = 'planar-t044-' + 'a' * 32
    evidence = jobs / eid
    evidence.mkdir()
    job_dir = evidence / eid
    job_dir.mkdir()
    data = json.loads(FIXTURE.read_text())['data']
    job, trial, config = data['job'], data['trial'], data['config']
    config['job_name'] = eid
    config['jobs_dir'] = str(evidence)
    config['tasks'][0]['path'] = str(case)
    config['agents'][0]['import_path'] = 'smoke_codex:SmokeCodex'
    trial['task_name'] = 'planar/installed-role-smoke-v2'
    trial['task_id']['path'] = str(case)
    trial['config']['task'] = config['tasks'][0]
    trial['config']['agent'] = config['agents'][0]
    trial['config']['trials_dir'] = str(job_dir)
    name = trial['trial_name']
    trial_dir = job_dir / name
    (trial_dir / 'verifier').mkdir(parents=True)
    artifacts = trial_dir / 'artifacts/workspace/home'
    artifacts.mkdir(parents=True)
    (artifacts / 'observed.txt').write_text('synthetic')
    for path, value in ((evidence / 'job-config.json', config), (job_dir / 'config.json', config), (job_dir / 'result.json', job), (trial_dir / 'result.json', trial)):
        path.write_bytes(irr.canonical(value))
    (trial_dir / 'verifier/status.json').write_text('{"status":"incomplete"}\n')
    (trial_dir / 'verifier/reward.txt').write_bytes(b'0\n')
    (evidence / 'native-trial-start.json').write_bytes(irr.canonical({'job_id': job['id'], 'trial_id': trial['id'], 'trial_name': name, 'job_dir': str(job_dir)}))
    gate = {'case': 'installed-role-smoke-v2', 'execution_id': eid, 'case_sha256': launch.case_inventory(case), 'candidate_sha256': inventory(candidate)['sha256'],
            'implementation_sha256': launch.source_digest(source), 'configuration_sha256': 'a' * 64, 'image_id': 'sha256:' + 'b' * 64,
            'verifier_image_id': 'sha256:' + 'c' * 64, 'effective_configuration_sha256': irr.digest(irr.canonical(config))}
    gate_path = root / 'gate.json'
    gate_path.write_bytes(irr.canonical(gate))
    launcher = {k: gate[k] for k in ('case', 'case_sha256', 'candidate_sha256', 'implementation_sha256', 'configuration_sha256', 'image_id', 'verifier_image_id')}
    launcher['prerequisites'] = {'case_read_root': str(case), 'package_read_root': str(candidate)}
    (evidence / 'launcher.json').write_bytes(irr.canonical(launcher))
    cleanup = {'execution_id': eid, 'registered_projects': ['synthetic'], 'native_group': 'absent', 'matching_commands': 0, 'unresolved': 0}
    stack.enter_context(patch.object(irr, 'live_cleanup', return_value=cleanup))
    with codex_run.admission_scope() as records:
        start = records / (eid + '.start.json')
        start.write_bytes(irr.canonical({'case': gate['case'], 'execution_id': eid, 'gate_sha256': irr.digest(gate_path.read_bytes()), 'gate_path': str(gate_path),
                                         'gate_authority': gate, 'status': 'awaiting-independent-bound-raw-audit'}))
        derived = irr.derive(evidence, start)
    review = {'schema': 'installed-role-release-review-v1', 'decision': 'release-account', 'independent_review': True, 'reviewer': 'synthetic independent control',
              'reviewed_at': '2026-11-18T00:00:00+00:00', 'evidence_sha256': irr.digest(irr.canonical(derived)), 'execution_id': eid}
    review_path = root / 'release-review.json'
    review_path.write_bytes(irr.canonical(review))
    irr.publish(evidence, review_path)
    return Scn(kind='installed-role', out=root, jobs=jobs, eid=eid, evidence=evidence, records=start.parent, start=start,
               resolved=start.with_name(eid + '.resolved.json'), launcher=evidence / 'launcher.json', gate=gate_path,
               case=case, candidate=candidate, lost=[case], packet=None, job_file=trial_dir / 'verifier/reward.txt',
               derive=lambda: irr.derive(evidence, start, published=True))


def build_handoff(stack):
    fixture = thr.NotCredited('test_release_only_with_every_pin')
    fixture.setUp()
    stack.callback(fixture.doCleanups)
    root = fixture.root
    case, candidate = root / 'frozen/case', root / 'frozen/candidate'
    shutil.copytree(thr.CASE, case, ignore=IGNORE)
    shutil.copytree(launch.CANDIDATE, candidate, ignore=IGNORE)
    # Point the recorded read roots at the frozen copies, and re-pin the launcher the pinned release binds.
    launcher_path = fixture.evidence / 'launcher.json'
    launcher = json.loads(launcher_path.read_bytes())
    launcher['prerequisites'].update(case_read_root=str(case), package_read_root=str(candidate))
    launcher_path.write_bytes(hr.canonical(launcher))
    fixture.pins['launcher'] = hr.digest(launcher_path.read_bytes())
    fixture.published()
    eid = thr.EID
    return Scn(kind='handoff', out=root, jobs=fixture.jobs, eid=eid, evidence=fixture.evidence, records=fixture.records, start=fixture.start,
               resolved=fixture.records / (eid + '.resolved.json'), launcher=launcher_path, gate=fixture.gate_path,
               case=case, candidate=candidate, lost=[case], packet=None, job_file=fixture.files['job'],
               derive=lambda: hr.derive(fixture.evidence, fixture.start, published=True, variant=hr.NOT_CREDITED_VARIANT))


def build_clean_work(stack):
    root = tmp(stack)
    selected, jobs = env(stack, root)
    case, candidate = tiny(root / 'frozen/case', 'case'), tiny(root / 'frozen/candidate', 'candidate')
    doc = tcws.CleanWorkReleaseSchema().document()
    eid = doc['execution_id']
    doc.update(case_sha256=launch.case_inventory(case), candidate_sha256=inventory(candidate)['sha256'])
    evidence, gate, gate_path = write_common(root, jobs, eid, case, candidate, 'clean-work-review')
    census = {'execution_id': eid, 'native_group': 'absent', 'matching_commands': 0, 'unresolved': 0}
    identity = {'commit': doc['resolver_commit'], 'implementation_sha256': doc['resolver_implementation_sha256']}
    verify = release_stub('clean-work-review', 'case_sha256', 'candidate_sha256')
    for item in (patch.object(cwr.evidence_checks, 'verify', side_effect=verify), patch.object(cwr.clean_work_live, 'check', return_value=census),
                 patch.object(cwr, 'resolver_identity', return_value=identity)):
        stack.enter_context(item)
    with codex_run.admission_scope() as records:
        start = records / (eid + '.start.json')
        start.write_bytes(dod.canonical({'case': 'clean-work-review', 'execution_id': eid, 'gate_path': str(gate_path), 'gate_sha256': sha(gate_path),
                                         'gate_authority': gate, 'status': 'awaiting-independent-bound-raw-audit'}))
    review = root / 'review.json'
    review.write_text(json.dumps(doc))
    cwr.publish(evidence, review)
    return Scn(kind='clean-work', out=root, jobs=jobs, eid=eid, evidence=evidence, records=start.parent, start=start,
               resolved=start.with_name(eid + '.resolved.json'), launcher=evidence / 'launcher.json', gate=gate_path,
               case=case, candidate=candidate, lost=[case], packet=None, job_file=evidence / 'native-job.json',
               derive=lambda: verify(doc, evidence, start))


def build_clean_retained(stack):
    root = tmp(stack)
    selected, jobs = env(stack, root)
    case, candidate, packet = (tiny(root / 'frozen/case', 'case'), tiny(root / 'frozen/candidate', 'candidate'), tiny(root / 'frozen/packet', 'packet'))
    doc = tcrr.document(root)
    eid = doc['execution_id']
    packet_sha = hashlib.sha256((packet / 'a.txt').read_bytes()).hexdigest()
    doc.update(case_sha256=launch.case_inventory(case), candidate_sha256=inventory(candidate)['sha256'], source_packet_sha256=packet_sha)
    evidence, gate, gate_path = write_common(root, jobs, eid, case, candidate, 'clean-retained-a-continuation',
                                             extra_pre={'source_packet_root': str(packet), 'source_packet_sha256': packet_sha},
                                             extra_launcher={'source_packet_sha256': packet_sha})
    (evidence / 'retained-admission.json').write_bytes(dod.canonical({'execution_id': eid, 'gate_path': str(gate_path), 'gate_raw_sha256': sha(gate_path)}))
    census = {'execution_id': eid, 'native_group': 'absent', 'matching_commands': 0, 'unresolved': 0}
    identity = {'commit': doc['resolver_commit'], 'implementation_sha256': doc['resolver_implementation_sha256']}
    verify = release_stub('clean-retained-a-continuation', 'case_sha256', 'candidate_sha256', packet=True)
    for item in (patch.object(crr, 'verify', side_effect=verify), patch.object(crr, 'live_check', return_value=census),
                 patch.object(crr, 'resolver_identity', return_value=identity)):
        stack.enter_context(item)
    with codex_run.admission_scope() as records:
        start = records / (eid + '.start.json')
        start.write_bytes(dod.canonical({'execution_id': eid, 'case': 'clean-retained-a-continuation', 'gate_sha256': sha(gate_path), 'gate_authority': gate,
                                         'status': 'awaiting-independent-bound-raw-audit'}))
    review = root / 'review.json'
    review.write_text(json.dumps(doc))
    crr.publish(evidence, review)
    return Scn(kind='clean-retained', out=root, jobs=jobs, eid=eid, evidence=evidence, records=start.parent, start=start,
               resolved=start.with_name(eid + '.resolved.json'), launcher=evidence / 'launcher.json', gate=gate_path,
               case=case, candidate=candidate, lost=[case, packet], packet=packet, job_file=evidence / 'native-job.json',
               derive=lambda: verify(doc, evidence, start))


BUILD = {'installed-role': build_installed, 'handoff': build_handoff, 'clean-work': build_clean_work, 'clean-retained': build_clean_retained}


@contextlib.contextmanager
def scenario(kind):
    with contextlib.ExitStack() as stack:
        s = BUILD[kind](stack)
        # The exact bytes of every frozen root, kept to restore or put back.
        s.saved = {root: shutil.copytree(root, s.out / 'saved' / root.name) for root in s.lost}
        yield s


class Base(unittest.TestCase):
    def each(self):
        for kind in KINDS:
            with self.subTest(kind=kind), scenario(kind) as s:
                yield s

    def evidence_file(self):
        path = project_reviews() / ('restore-fixture-%s.md' % uuid.uuid4().hex)
        path.write_text('Synthetic evidence report: no byte-exact copy of the lost case was found.\n')
        self.addCleanup(path.unlink, missing_ok=True)
        return path

    def report(self, record_sha, *, verdict='approve', named=True, other=None):
        text = '# Gate review: synthetic fixture\n\nNot a real review.\n\n'
        if named:
            text += 'disposition-record-sha256: %s\n\n' % (other or record_sha)
        text += 'verdict: %s\nstatus: complete\n' % verdict
        path = project_reviews() / ('gate-fixture-%s-1.md' % uuid.uuid4().hex)
        path.write_text(text)
        self.addCleanup(path.unlink, missing_ok=True)
        return path

    def record(self, s):
        return dod.write_record(s.eid, [self.evidence_file()])

    def disposed(self, s):
        """Lose the case root, then write the record, an approving report and the binding."""
        s.lose()
        record = self.record(s)
        report = self.report(record['record_sha256'])
        return record, report, dod.publish(s.eid, report)

    def bind_by_hand(self, s, record_path, report):
        """A binding the publish step would refuse, written directly, to show the consumer refuses it too."""
        report_raw = report.read_bytes()
        copy = Path(dod.lost_root()) / (s.start.name.removesuffix('.start.json') + '.review-' + dod.digest(report_raw) + '.md')
        copy.write_bytes(report_raw)
        binding = {'schema': dod.BINDING_SCHEMA, 'execution_id': s.eid, 'record_path': str(record_path), 'record_sha256': sha(record_path),
                   'review_path': str(copy), 'review_sha256': dod.digest(report_raw), 'report_path': str(report)}
        path = s.start.with_name(s.start.name.replace('.start.json', '.lost-input.json'))
        path.write_bytes(dod.canonical(binding))
        return path, copy


class LostInputs(Base):
    def test_a_released_start_is_released_until_its_frozen_case_is_lost(self):
        for s in self.each():
            self.assertEqual(s.pending(), [])
            s.derive()
            s.lose()
            with self.assertRaises(ValueError):
                s.refuses()
            self.assertEqual(s.pending(), [s.start])

    def test_a_reviewed_disposition_releases_and_edits_nothing(self):
        for s in self.each():
            before = s.watched()
            s.lose()
            self.assertEqual(s.pending(), [s.start])
            record, report, binding = self.disposed_after_loss(s)
            self.assertEqual(s.pending(), [])
            self.assertEqual(s.watched(), before)
            self.assertEqual(binding['record_sha256'], sha(record['record_path']))
            self.assertEqual(binding['review_sha256'], sha(report))
            self.assertEqual(sha(binding['review_path']), sha(report))
            self.assertEqual(Path(binding['review_path']).parent, dod.lost_root())
            self.assertFalse(Path(binding['review_path']).is_relative_to(s.jobs))
            self.assertEqual(json.loads(Path(record['record_path']).read_text())['lost_roots'][0]['field'], 'case_read_root')
            if s.packet:
                fields = [r['field'] for r in json.loads(Path(record['record_path']).read_text())['lost_roots']]
                self.assertEqual(fields, ['case_read_root', 'source_packet_root'])
                self.assertEqual(json.loads(Path(record['record_path']).read_text())['lost_roots'][1]['digest_field'], 'source_packet_sha256')

    def disposed_after_loss(self, s):
        record = self.record(s)
        report = self.report(record['record_sha256'])
        return record, report, dod.publish(s.eid, report)

    def test_a_record_needs_a_lost_root_and_a_resolved_start(self):
        for s in self.each():
            with self.assertRaisesRegex(ValueError, 'not pending'):
                self.record(s)
            s.lose()
            s.resolved.unlink()
            with self.assertRaisesRegex(ValueError, 'resolved start'):
                self.record(s)

    def test_a_record_is_refused_while_every_frozen_root_still_re_derives(self):
        # Pending for another reason (a tampered job file), but nothing is lost: a disposition is not the remedy.
        for kind in ('installed-role', 'handoff'):
            with self.subTest(kind=kind), scenario(kind) as s:
                with s.job_file.open('ab') as changed:
                    changed.write(b' ')
                self.assertEqual(s.pending(), [s.start])
                self.assertEqual(dod.lost_roots(s.start), [])
                with self.assertRaisesRegex(ValueError, 'no frozen read root is lost'):
                    self.record(s)

    def test_no_binding_keeps_the_start_pending(self):
        for s in self.each():
            s.lose()
            record = self.record(s)
            self.report(record['record_sha256'])
            self.assertEqual(s.pending(), [s.start])

    def test_a_binding_without_its_review_copy_keeps_it_pending(self):
        for s in self.each():
            s.lose()
            record = self.record(s)
            binding = dod.publish(s.eid, self.report(record['record_sha256']))
            Path(binding['review_path']).unlink()
            self.assertEqual(s.pending(), [s.start])

    def test_a_review_that_does_not_approve_or_names_another_digest_keeps_it_pending(self):
        for s in self.each():
            s.lose()
            record = self.record(s)
            path = Path(record['record_path'])
            for label, report in (('request-changes', self.report(record['record_sha256'], verdict='request-changes')),
                                  ('another digest', self.report(record['record_sha256'], other='0' * 64)),
                                  ('no digest line', self.report(record['record_sha256'], named=False))):
                with self.subTest(label), self.assertRaisesRegex(ValueError, 'does not name this record and approve'):
                    dod.publish(s.eid, report)
                binding, copy = self.bind_by_hand(s, path, report)
                self.assertEqual(s.pending(), [s.start])
                binding.unlink()
                copy.unlink()
            self.assertFalse(s.start.with_name(s.start.name.replace('.start.json', '.lost-input.json')).exists())

    def test_a_review_copy_changed_by_one_byte_keeps_it_pending(self):
        for s in self.each():
            s.lose()
            record = self.record(s)
            binding = dod.publish(s.eid, self.report(record['record_sha256']))
            self.assertEqual(s.pending(), [])
            with Path(binding['review_path']).open('ab') as copy:
                copy.write(b' ')
            self.assertEqual(s.pending(), [s.start])

    def test_a_review_copy_with_other_bytes_makes_publish_refuse_and_write_no_binding(self):
        for s in self.each():
            s.lose()
            record = self.record(s)
            report = self.report(record['record_sha256'])
            stem = s.start.name.removesuffix('.start.json')
            dod.lost_root().mkdir(exist_ok=True)
            (dod.lost_root() / f'{stem}.review-{sha(report)}.md').write_bytes(report.read_bytes() + b' ')
            with self.assertRaisesRegex(ValueError, 'other bytes'):
                dod.publish(s.eid, report)
            self.assertFalse(s.start.with_name(s.start.name.replace('.start.json', '.lost-input.json')).exists())
            self.assertEqual(s.pending(), [s.start])

    def test_a_record_changed_by_one_byte_after_review_keeps_it_pending(self):
        for s in self.each():
            s.lose()
            record = self.record(s)
            dod.publish(s.eid, self.report(record['record_sha256']))
            self.assertEqual(s.pending(), [])
            with Path(record['record_path']).open('ab') as changed:
                changed.write(b' ')
            self.assertEqual(s.pending(), [s.start])

    def test_a_record_whose_digests_do_not_match_keeps_it_pending(self):
        for s in self.each():
            s.lose()
            record = self.record(s)
            path = Path(record['record_path'])
            good = path.read_bytes()
            self.assertTrue(dod.check_record(s.start, s.resolved, good))
            for key in ('start', 'resolved', 'launcher', 'gate'):
                with self.subTest(key=key):
                    value = json.loads(good)
                    value[key]['sha256'] = '0' * 64
                    path.write_bytes(dod.canonical(value))
                    self.assertFalse(dod.check_record(s.start, s.resolved, path.read_bytes()))
                    report = self.report(sha(path))
                    with self.assertRaisesRegex(ValueError, 'does not hold'):
                        dod.publish(s.eid, report)
                    binding, copy = self.bind_by_hand(s, path, report)
                    self.assertEqual(s.pending(), [s.start])
                    binding.unlink()
                    copy.unlink()
            path.write_bytes(good)

    def test_a_record_for_a_start_with_no_resolved_marker_releases_nothing(self):
        for s in self.each():
            s.lose()
            record = self.record(s)
            dod.publish(s.eid, self.report(record['record_sha256']))
            self.assertEqual(s.pending(), [])
            self.assertTrue(s.released())
            s.resolved.unlink()
            self.assertEqual(s.pending(), [s.start])
            self.assertFalse(s.released())  # the disposition reader itself needs the resolved marker
            with self.assertRaisesRegex(ValueError, 'resolved start'):
                self.record(s)

    def test_a_closed_start_is_never_released_by_a_binding(self):
        for s in self.each():
            s.lose()
            record = self.record(s)
            dod.publish(s.eid, self.report(record['record_sha256']))
            self.assertTrue(s.released())
            s.start.with_name(s.start.name.replace('.start.json', '.closed.json')).write_text('{}')
            self.assertFalse(s.released())

    def test_a_clean_retained_record_must_carry_the_lost_source_packet(self):
        with scenario('clean-retained') as s:
            s.lose()
            record = self.record(s)
            path = Path(record['record_path'])
            good = json.loads(path.read_bytes())
            self.assertEqual([r['digest_field'] for r in good['lost_roots']], ['case_sha256', 'source_packet_sha256'])
            self.assertEqual(good['lost_roots'][1]['recorded_sha256'], json.loads(s.launcher.read_bytes())['prerequisites']['source_packet_sha256'])
            omitted = dict(good, lost_roots=[r for r in good['lost_roots'] if r['digest_field'] != 'source_packet_sha256'])
            path.write_bytes(dod.canonical(omitted))
            self.assertFalse(dod.check_record(s.start, s.resolved, path.read_bytes()))
            report = self.report(sha(path))
            with self.assertRaisesRegex(ValueError, 'does not hold'):
                dod.publish(s.eid, report)
            self.bind_by_hand(s, path, report)
            self.assertEqual(s.pending(), [s.start])

    def test_a_binding_never_stands_in_for_a_release_that_re_derives(self):
        for s in self.each():
            self.disposed_after_loss_of(s)
            self.assertEqual(s.pending(), [])
            self.assertTrue(s.released())
            s.put_back()
            self.assertFalse(s.released())
            self.assertEqual(s.pending(), [])  # released by its own derivation
            if s.kind in ('installed-role', 'handoff'):
                with s.job_file.open('ab') as changed:
                    changed.write(b' ')
                # The binding is still valid byte for byte, but the roots re-derive, so only the release itself can release.
                self.assertEqual(s.pending(), [s.start])
                self.assertFalse(s.released())

    def disposed_after_loss_of(self, s):
        s.lose()
        return self.disposed_after_loss(s)

    def test_the_census_lists_roots_outside_the_selected_storage_and_changes_nothing(self):
        for s in self.each():
            s.lose()
            before = s.watched()
            with patch.object(launch, '_selected_storage', return_value=[s.out / 'elsewhere']):
                rows = dod.census()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['start'], s.start.name)
            self.assertTrue(rows[0]['resolved'])
            self.assertFalse(rows[0]['binding'])
            self.assertEqual([r['field'] for r in rows[0]['roots']][:2], ['case_read_root', 'package_read_root'])
            case = rows[0]['roots'][0]
            self.assertEqual((case['matches_recorded_digest'], case['restored_copy_matches']), (False, False))
            self.assertTrue(rows[0]['roots'][1]['matches_recorded_digest'])
            self.assertEqual(s.watched(), before)


class Restore(Base):
    def lose_case(self, s):
        empty(s.case)
        with self.assertRaises(ValueError):
            s.derive()
        self.assertEqual(s.pending(), [s.start])

    def restored_files(self):
        root = dod.restored_root()
        return [p for p in root.rglob('*')] if root.exists() else []

    def test_a_byte_exact_copy_restored_into_project_storage_makes_the_release_re_derive(self):
        for s in self.each():
            before = (sha(s.resolved), sha(s.launcher), s.watched())
            self.lose_case(s)
            record = dod.restore(s.eid, 'case', retained=s.saved[s.case])
            digest = json.loads(s.launcher.read_bytes())['case_sha256']
            final = dod.restored_root() / s.eid / f'case-{digest}'
            self.assertEqual((record['kind'], record['sha256'], record['source']), ('case', digest, {'retained': str(s.saved[s.case])}))
            self.assertEqual(dod.read_root(s.eid, 'case', s.case, digest), final)
            self.assertEqual(launch.case_inventory(final), digest)
            source = json.loads((final.parent / f'case-{digest}.source.json').read_text())
            self.assertEqual((source['schema'], source['execution_id'], source['source']), (dod.RESTORED_SCHEMA, s.eid, {'retained': str(s.saved[s.case])}))
            self.assertEqual(s.pending(), [])
            s.derive()
            self.assertEqual((sha(s.resolved), sha(s.launcher)), before[:2])
            self.assertEqual(list(s.case.iterdir()), [])  # the recorded read root is not rewritten
            with self.assertRaisesRegex(ValueError, 'already present'):
                dod.restore(s.eid, 'case', retained=s.saved[s.case])

    def test_a_restore_source_that_differs_by_one_file_is_refused_and_writes_nothing(self):
        for s in self.each():
            self.lose_case(s)
            wrong = shutil.copytree(s.saved[s.case], s.out / 'wrong-copy')
            (wrong / 'extra.txt').write_text('one more file')
            with self.assertRaisesRegex(ValueError, 'differs from the recorded digest'):
                dod.restore(s.eid, 'case', retained=wrong)
            self.assertEqual(self.restored_files(), [])
            self.assertEqual(s.pending(), [s.start])
            (wrong / 'extra.txt').unlink()
            next(p for p in sorted(wrong.rglob('*')) if p.is_file()).unlink()  # one file fewer
            with self.assertRaisesRegex(ValueError, 'differs from the recorded digest'):
                dod.restore(s.eid, 'case', retained=wrong)
            self.assertEqual(self.restored_files(), [])
            self.assertEqual(s.pending(), [s.start])

    def test_a_tree_planted_by_hand_is_ignored_unless_it_matches_the_digest(self):
        for s in self.each():
            self.lose_case(s)
            digest = json.loads(s.launcher.read_bytes())['case_sha256']
            planted = dod.restored_root() / s.eid / f'case-{digest}'
            shutil.copytree(s.saved[s.case], planted)
            (planted / 'extra.txt').write_text('planted')
            self.assertEqual(dod.read_root(s.eid, 'case', s.case, digest), s.case)
            self.assertEqual(s.pending(), [s.start])
            shutil.rmtree(planted)
            # A link at the fixed location is never followed, even to exact bytes.
            planted.symlink_to(s.saved[s.case], target_is_directory=True)
            self.assertEqual(dod.read_root(s.eid, 'case', s.case, digest), s.case)
            self.assertEqual(s.pending(), [s.start])
            planted.unlink()
            # Nor is a copy reached through a linked ancestor directory.
            real = s.out / 'real-restored'
            shutil.copytree(s.saved[s.case], real / f'case-{digest}')
            (dod.restored_root() / s.eid).rmdir()
            (dod.restored_root() / s.eid).symlink_to(real, target_is_directory=True)
            self.assertEqual(dod.read_root(s.eid, 'case', s.case, digest), s.case)
            self.assertEqual(s.pending(), [s.start])
            (dod.restored_root() / s.eid).unlink()
            # Another execution's copy, or another digest's, is not found.
            other = dod.restored_root() / ('planar-t044-' + 'b' * 32) / f'case-{digest}'
            shutil.copytree(s.saved[s.case], other)
            self.assertEqual(dod.read_root(s.eid, 'case', s.case, digest), s.case)

    def test_a_restore_takes_its_digest_from_the_start_and_refuses_a_bad_request(self):
        with scenario('installed-role') as s:
            empty(s.case)
            for kwargs, message in (({}, 'exactly one source'), ({'retained': s.out, 'commit': 'a' * 40, 'path': 'x'}, 'exactly one source'),
                                    ({'commit': 'a' * 40}, 'exactly one source'), ({'commit': 'HEAD', 'path': 'plugins/planar'}, 'full hash'),
                                    ({'commit': 'a' * 40, 'path': '../x'}, 'repository-relative')):
                with self.subTest(kwargs=kwargs), self.assertRaisesRegex(ValueError, message):
                    dod.restore(s.eid, 'case', **kwargs)
            with self.assertRaises(ValueError):
                dod.restore(s.eid, 'package', retained=s.saved[s.case])
            with self.assertRaises(ValueError):
                dod.restore('planar-t044-' + 'c' * 32, 'case', retained=s.saved[s.case])
            self.assertEqual(self.restored_files(), [])

    def test_a_candidate_restores_from_a_commit(self):
        with scenario('clean-work') as s, tempfile.TemporaryDirectory() as temp:
            repo = Path(temp).resolve()
            tiny(repo / 'plugins/candidate', 'candidate')
            git = lambda *args: subprocess.run(['git', '-c', 'user.name=synthetic', '-c', 'user.email=synthetic@example.invalid', *args], cwd=repo, check=True,
                                               capture_output=True, text=True).stdout.strip()
            git('init', '-q')
            git('add', '.')
            git('commit', '-q', '-m', 'synthetic candidate')
            commit = git('rev-parse', 'HEAD')
            empty(s.candidate)
            self.assertEqual(s.pending(), [s.start])
            with patch.object(launch, 'ROOT', repo):
                with self.assertRaisesRegex(ValueError, 'refused the restore source'):
                    dod.restore(s.eid, 'candidate', commit=commit, path='plugins/absent')
                record = dod.restore(s.eid, 'candidate', commit=commit, path='plugins/candidate')
            self.assertEqual(record['source'], {'commit': commit, 'path': 'plugins/candidate'})
            digest = json.loads(s.launcher.read_bytes())['candidate_sha256']
            self.assertEqual(dod.read_root(s.eid, 'candidate', s.candidate, digest), dod.restored_root() / s.eid / f'candidate-{digest}')
            self.assertEqual(s.pending(), [])


class Wiring(unittest.TestCase):
    """Each `shared_pending` call site consults the disposition when its `validate_published` is False, and only then."""

    def shape(self, stack, key):
        root = tmp(stack)
        records = root / 'records'
        records.mkdir()
        eid = '1' * 32
        name = {'installed': 'planar-t044-' + eid, 'handoff': 'planar-t044-' + eid, 'clean-work': 'planar-t044-' + eid, 'clean-retained': 'planar-t044-' + eid,
                'terminal-failure': 'planar-t044-' + eid, 'schema2': eid}[key]
        start, resolved = records / (name + '.start.json'), records / (name + '.resolved.json')
        shared = {'installed': {'case': 'installed-role-smoke-v2'}, 'handoff': {'case': 'cross-host-handoff'}, 'clean-work': {'case': 'clean-work-review'},
                  'clean-retained': {'case': 'clean-retained-a-continuation'}, 'terminal-failure': {'case': 'retained-a-fresh-b'},
                  'schema2': {'experiment': str(root / 'experiment'), 'execution_id': eid, 'runnable_contract': 'planar-schema2-runnable-v1',
                              'reservation_sha256': 'a' * 64, 'gate_marker_sha256': 'b' * 64, 'gate_raw_sha256': 'c' * 64}}[key]
        start.write_text(json.dumps(shared))
        resolved.write_text(json.dumps({'type': 'terminal-failure-v1'} if key == 'terminal-failure' else {}))
        if key == 'schema2':
            terminal = root / 'experiment/executions' / eid / 'terminal.json'
            terminal.parent.mkdir(parents=True)
            terminal.write_text(json.dumps({'status': 'incomplete', 'reason': 'portable native provenance or cleanup unconfirmed'}))
        token = codex_run._ACTIVE_ADMISSION.set(records.resolve())
        stack.callback(codex_run._ACTIVE_ADMISSION.reset, token)
        stack.enter_context(patch.object(launch, 'jobs_root', return_value=root / 'jobs'))
        stack.enter_context(patch.object(launch, 'context', return_value=SimpleNamespace(layout_kind='override-jobs')))
        return records, start

    def test_every_call_site_consults_the_disposition_only_after_its_own_release_fails(self):
        import schema2_pretrial_release
        import terminal_failure
        targets = {'installed': (irr, 'validate_published'), 'handoff': (hr, 'validate_published'), 'clean-work': (cwr, 'validate_published'),
                   'clean-retained': (crr, 'validate_published'), 'terminal-failure': (terminal_failure, 'validate_published'),
                   'schema2': (schema2_pretrial_release, 'validate_published')}
        for key, (module, attribute) in targets.items():
            for own, disposed, expected in ((False, False, True), (False, True, False), (True, False, False)):
                with self.subTest(site=key, own=own, disposed=disposed), contextlib.ExitStack() as stack:
                    records, start = self.shape(stack, key)
                    stack.enter_context(patch.object(module, attribute, return_value=own))
                    released = stack.enter_context(patch.object(dod, 'released', return_value=disposed))
                    self.assertEqual(codex_run.shared_pending(records) == [start], expected)
                    self.assertEqual(released.called, not own)


class NoPythonPath(unittest.TestCase):
    """The documented command line runs with no `PYTHONPATH`: the lazy `schema2_admission` import of `shared_pending` must resolve."""

    def test_codex_run_keeps_the_experiments_directory_importable(self):
        adapters = str(Path(__file__).resolve().parent)
        code = ('import sys\n'
                f'sys.path.insert(0, {adapters!r})\n'
                'import lost_input_disposition as dod\n'
                'dod._codex_run()\n'
                'import schema2_admission\n'
                'print("ok")\n')
        env_without = {key: value for key, value in os.environ.items() if key != 'PYTHONPATH'}
        result = subprocess.run([sys.executable, '-c', code], env=env_without, capture_output=True, text=True, cwd=tempfile.gettempdir())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('ok', result.stdout)


class DurableRoots(unittest.TestCase):
    """TS-25.11 (a): `launch.execute` refuses a frozen read root outside the selected storage, before consumption and credentials."""

    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.out = tmp(stack)
        env(stack, self.out)
        self.outside = tmp(stack)
        self.eid = 'planar-t044-' + 'a' * 32
        self.later = (datetime.now(timezone.utc) + timedelta(seconds=4000)).isoformat()
        source = launch.CASES['plugin-smoke']
        self.case_in, self.case_out = self.out / 'frozen/case', self.outside / 'frozen/case'
        self.cand_in, self.cand_out = self.out / 'frozen/candidate', self.outside / 'frozen/candidate'
        for target in (self.case_in, self.case_out):
            shutil.copytree(source, target, ignore=IGNORE)
        for target in (self.cand_in, self.cand_out):
            shutil.copytree(launch.CANDIDATE, target, ignore=IGNORE)
        self.read = MagicMock()
        self.refused = type('Refused', (Exception,), {})

    def run_installed(self, candidate, case):
        import installed_role_gate
        refuse = MagicMock(side_effect=self.refused('gate not consumed'))
        plan = MagicMock(return_value={'snapshot': True})
        expected = MagicMock(return_value={'binding': True})
        with patch.object(launch, 'plan', plan), patch.object(launch, 'config_for', return_value={}), patch.object(installed_role_gate, 'expected', expected), \
                patch.object(installed_role_gate, 'admit', refuse), patch.object(launch, 'check_subscription_file', self.read), \
                patch.object(launch, 'credential_scan', self.read), patch('smoke_claude.read_token', self.read):
            try:
                launch.execute(Path('no-auth'), Path('no-review'), 'installed-role-smoke-v2', candidate_root=candidate, case_root=case,
                               execution_id=self.eid, absolute_deadline=self.later)
            finally:
                self.calls = (plan.called, expected.called, refuse.called)

    def run_handoff(self, candidate, case):
        import handoff_gate
        refuse = MagicMock(side_effect=self.refused('gate not consumed'))
        plan = MagicMock(return_value={'snapshot': True})
        expected = MagicMock(return_value={})
        with patch.object(launch, 'plan', plan), patch.object(launch, 'config_for', return_value={}), patch.object(handoff_gate, 'expected', expected), \
                patch.object(handoff_gate, 'admit', refuse), patch.object(launch, 'check_subscription_file', self.read), \
                patch.object(launch, 'credential_scan', self.read), patch('smoke_claude.read_token', self.read):
            try:
                launch.execute(Path('no-codex-auth'), Path('no-review'), 'cross-host-handoff', candidate_root=candidate, case_root=case, trial_deadline=3600,
                               execution_id=self.eid, absolute_deadline=self.later, host='handoff', row='cx-checks', claude_auth_file=Path('no-claude-token'))
            finally:
                self.calls = (plan.called, expected.called, refuse.called)

    def test_a_root_outside_the_selected_storage_is_refused_by_name_before_the_gate_is_consumed(self):
        for name, run, source in (('installed-role', self.run_installed, 'installed-role-smoke-v2'), ('handoff', self.run_handoff, 'cross-host-handoff')):
            for label, candidate, case, named in (('candidate', self.cand_out, self.case_in, self.cand_out), ('case', self.cand_in, self.case_out, self.case_out)):
                with self.subTest(route=name, root=label):
                    self.read.reset_mock()
                    with self.assertRaises(ValueError) as caught:
                        run(candidate, case)
                    self.assertIn(f'frozen read root outside selected storage: {label} {named}', str(caught.exception))
                    # The route's own plan and gate-binding checks ran first; the gate was never admitted or consumed.
                    self.assertEqual(self.calls, (True, True, False))
                    self.read.assert_not_called()
                    self.assertFalse((self.out / 'harbor-t044-consumed').exists())

    def test_the_same_roots_under_the_selected_storage_and_the_checkouts_own_paths_reach_the_next_guard(self):
        for name, run, source in (('installed-role', self.run_installed, 'installed-role-smoke-v2'), ('handoff', self.run_handoff, 'cross-host-handoff')):
            for label, candidate, case in (('selected storage', self.cand_in, self.case_in), ('checkout', launch.CANDIDATE, launch.CASES[source])):
                with self.subTest(route=name, roots=label), self.assertRaises(self.refused):
                    run(candidate, case)
                self.assertEqual(self.calls, (True, True, True))
                self.read.assert_not_called()

    def test_every_other_route_is_guarded_before_its_inner_call(self):
        inner = MagicMock(side_effect=self.refused('inner'))
        with patch.object(launch, '_execute_inner', inner):
            with self.assertRaisesRegex(ValueError, 'frozen read root outside selected storage: case'):
                launch.execute(Path('no-auth'), Path('no-review'), 'plugin-smoke', candidate_root=self.cand_in, case_root=self.case_out)
            inner.assert_not_called()
            with self.assertRaises(self.refused):
                launch.execute(Path('no-auth'), Path('no-review'), 'plugin-smoke', candidate_root=self.cand_in, case_root=self.case_in)
            with self.assertRaises(self.refused):
                launch.execute(Path('no-auth'), Path('no-review'), 'plugin-smoke')

    def test_the_plan_names_a_root_outside_the_selected_storage_as_a_finding(self):
        outside = {'finding': 'frozen read root outside selected storage'}
        with patch.object(launch, 'inventory', side_effect=lambda root: json.loads((self.case_out / 'candidate.json').read_text())):
            plan = launch.plan('plugin-smoke', candidate_root=self.cand_out, case_root=self.case_out)
            roots = {(f['root'], f['path']) for f in plan['findings'] if f['finding'] == outside['finding']}
            self.assertEqual(roots, {('candidate', str(self.cand_out)), ('case', str(self.case_out))})
            plan = launch.plan('plugin-smoke', candidate_root=self.cand_in, case_root=self.case_in)
            self.assertEqual([f for f in plan['findings'] if f['finding'] == outside['finding']], [])
            plan = launch.plan('plugin-smoke')
            self.assertEqual([f for f in plan['findings'] if f['finding'] == outside['finding']], [])

    def test_a_storage_under_a_host_temporary_directory_is_a_finding_and_not_a_refusal(self):
        findings = launch.frozen_root_findings('plugin-smoke', None, None, None)
        self.assertIn({'finding': 'selected storage under a host temporary directory', 'path': str(self.out)}, findings)
        launch.require_durable_roots('plugin-smoke', None, None, None)
        launch.require_durable_roots('plugin-smoke', self.cand_in, self.case_in, None)
        with self.assertRaisesRegex(ValueError, 'source_packet'):
            launch.require_durable_roots('clean-retained-a-continuation', self.cand_in, self.case_in, self.outside)
        # The guard also follows a selected storage that is not under a temporary directory.
        with patch.object(launch, '_host_temp_roots', return_value=set()):
            self.assertEqual([f for f in launch.frozen_root_findings('plugin-smoke', None, None, None)
                              if f['finding'] == 'selected storage under a host temporary directory'], [])


if __name__ == '__main__':
    unittest.main()
