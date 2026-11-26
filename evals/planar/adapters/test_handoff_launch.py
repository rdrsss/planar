"""Model-free tests of the launcher, plan and watchdog wiring of the handoff case (plan step C3).

The real case keeps unbound image placeholders, so a synthetic bound copy of it (labelled synthetic,
made-up image identities) stands in wherever a plan must succeed. No test starts a model, a container
or reads a credential file.
"""
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import handoff_gate
import launch
import watchdog
from handoff_agent import load_handoff_module
from handoff_fakes import AGENT_IMAGE, VERIFIER_IMAGE, bound_case, unbound_case

HANDOFF = 'cross-host-handoff'


class Base(unittest.TestCase):
    def bound(self, **kw):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        case = bound_case(Path(tmp.name).resolve(), **kw)
        patcher = patch.dict(launch.CASES, {HANDOFF: case}); patcher.start(); self.addCleanup(patcher.stop)
        # the synthetic copy lies outside the repository, where the source digest cannot hash it
        digest = patch.object(launch, 'source_digest', return_value='f' * 64); digest.start(); self.addCleanup(digest.stop)
        return case

    def unbound(self):
        """The case as it stood before C4: both image fields hold the placeholders."""
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        case = unbound_case(Path(tmp.name).resolve())
        patcher = patch.dict(launch.CASES, {HANDOFF: case}); patcher.start(); self.addCleanup(patcher.stop)
        digest = patch.object(launch, 'source_digest', return_value='f' * 64); digest.start(); self.addCleanup(digest.stop)
        return case

    def plan(self, **kw):
        kw.setdefault('trial_deadline', 3600); kw.setdefault('row', 'cx-checks'); kw.setdefault('host', 'handoff')
        return launch.plan(HANDOFF, **kw)


class PlanTests(Base):
    def test_dry_run_refuses_the_unbound_image(self):
        self.unbound()
        with self.assertRaisesRegex(ValueError, 'unbound'):
            self.plan()

    def test_dry_run_reports_3600_second_trial(self):
        self.bound()
        snapshot = self.plan()
        pre = snapshot['prerequisites']
        self.assertEqual(pre['budgets_seconds']['job'], 3600)
        self.assertEqual(pre['budgets_seconds']['step_agent'], [1200, 1200])
        self.assertEqual(pre['budgets_seconds']['step_verifier'], [300, 300])
        self.assertEqual(pre['budgets_seconds']['sessions'], 2)
        self.assertEqual(pre['sessions'], 2)
        self.assertEqual(pre['row'], 'cx-checks')
        self.assertEqual({k: (v['model'], v['effort']) for k, v in pre['pins'].items()},
                         {'claude': ('claude-sonnet-5-5', 'medium'), 'codex': ('gpt-6.1-terra', 'medium')})
        self.assertEqual(set(pre['credential_routes']), {'claude', 'codex'})
        self.assertEqual(pre['requested_versions']['claude'], '2.1.329')
        self.assertEqual(pre['requested_versions']['codex'], '0.172.0')
        self.assertEqual((snapshot['image_id'], snapshot['verifier_image_id']), (AGENT_IMAGE, VERIFIER_IMAGE))
        self.assertEqual(snapshot['steps'], ['source', 'target'])

    def test_handoff_refuses_other_trial_deadline(self):
        self.bound()
        for deadline in (1500, 3599, 3601, 1050):
            with self.subTest(deadline=deadline), self.assertRaisesRegex(ValueError, '3600-second'):
                self.plan(trial_deadline=deadline)

    def test_handoff_refuses_unknown_row_and_effort(self):
        self.bound()
        with self.assertRaisesRegex(ValueError, 'unknown handoff row'):
            self.plan(row='zz-none')
        with self.assertRaisesRegex(ValueError, 'medium effort'):
            self.plan(effort='high')

    def test_handoff_refuses_a_reservation_below_the_whole_job_budget(self):
        case = self.bound()
        soon = (datetime.now(timezone.utc) + timedelta(seconds=3000)).isoformat()
        with self.assertRaisesRegex(ValueError, 'whole-job budget'):
            self.plan(candidate_root=launch.CANDIDATE, case_root=case, execution_id='planar-t044-' + '1' * 32, absolute_deadline=soon)
        later = (datetime.now(timezone.utc) + timedelta(seconds=4000)).isoformat()
        snapshot = self.plan(candidate_root=launch.CANDIDATE, case_root=case, execution_id='planar-t044-' + '1' * 32, absolute_deadline=later)
        self.assertEqual(snapshot['prerequisites']['reserved_execution_id'], 'planar-t044-' + '1' * 32)

    def test_other_cases_still_refuse_above_1500(self):
        for name in launch.CASES:
            if name == HANDOFF: continue
            for deadline in (1501, 3600):
                with self.subTest(case=name, deadline=deadline):
                    with self.assertRaises(ValueError) as caught:
                        launch.plan(name, trial_deadline=deadline)
                    if name in ('plugin-smoke', 'native-lineage-smoke', 'native-lineage-current', 'fresh-interrupted-review'):
                        self.assertIn('between 1 and 1500', str(caught.exception))
        with self.assertRaisesRegex(ValueError, '1050'):
            launch.plan('clean-revision', trial_deadline=1500)

    def test_handoff_case_needs_the_handoff_host(self):
        self.bound()
        with self.assertRaisesRegex(ValueError, 'handoff host only'):
            self.plan(host='claude')

    def test_a_plan_with_changed_task_steps_is_refused(self):
        case = self.bound()
        path = case / 'rows/cx-checks/task.toml'
        path.write_text(path.read_text().replace('min_reward = 1\n', ''))
        # the bound copy no longer equals itself only if inventory is recomputed: patch the trusted inventory
        with patch.object(launch, 'case_inventory', side_effect=lambda c: 'same'), self.assertRaisesRegex(ValueError, 'source min_reward'):
            self.plan()

    def test_config_for_is_the_closed_configuration(self):
        case = self.bound()
        config = launch.config_for('job', Path('/tmp/j'), case, 'medium', 'handoff', 'xc-partial')
        agent = config['agents'][0]
        self.assertEqual(agent['import_path'], 'handoff_agent:HandoffAgent')
        self.assertEqual(agent['kwargs'], {'row': 'xc-partial'})
        self.assertIs(agent['resume_trajectory'], False)
        self.assertIs(config['verifier']['disable'], False)
        self.assertEqual(config['override_error_policy'], {})
        self.assertEqual(config['environment']['kwargs'], {'auto_mounting': False})
        self.assertEqual(config['tasks'][0]['path'], str(case / 'rows/xc-partial'))
        self.assertEqual(handoff_gate.configuration_defects(config, 'xc-partial'), [])

    def test_handoff_config_has_no_compose_overlay(self):
        case = self.bound()
        for row in ('cx-checks', 'xc-checks', 'cx-partial', 'xc-partial'):
            with self.subTest(row=row):
                config = launch.config_for('job', Path('/tmp/j'), case, 'medium', 'handoff', row)
                self.assertFalse(config['environment'].get('extra_docker_compose'))

    def test_task_dir_returns_the_row_directory(self):
        self.assertEqual(launch.task_dir(Path('/c'), 'handoff', 'cx-checks'), Path('/c/rows/cx-checks'))
        for bad in (None, '', '../x', 'CX-CHECKS', 'cx/checks'):
            with self.subTest(row=bad), self.assertRaises(ValueError):
                launch.task_dir(Path('/c'), 'handoff', bad)
        self.assertEqual(launch.task_dir(Path('/c'), 'claude'), Path('/c/claude'))

    def test_cases_gains_the_handoff_case(self):
        self.assertIn(HANDOFF, launch.CASES)
        self.assertEqual(launch.CASES[HANDOFF].name, HANDOFF)


class MainTests(Base):
    def run_main(self, *argv):
        out = io.StringIO()
        with patch.object(sys, 'argv', ['launch.py', *argv]), redirect_stdout(out):
            code = launch.main()
        return code, out.getvalue()

    def test_main_resolves_the_deadline_by_case_and_requires_a_row(self):
        self.bound()
        code, out = self.run_main('--case', HANDOFF, '--row', 'cx-checks')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['prerequisites']['budgets_seconds']['job'], 3600)
        with self.assertRaises(SystemExit), patch.object(sys, 'stderr', io.StringIO()):
            self.run_main('--case', HANDOFF)
        with self.assertRaises(SystemExit), patch.object(sys, 'stderr', io.StringIO()):
            self.run_main('--case', 'plugin-smoke', '--row', 'cx-checks')

    def test_main_keeps_1500_for_every_other_case(self):
        captured = {}
        def fake_plan(case, **kw):
            captured.update(kw)
            return {}
        with patch.object(launch, 'plan', fake_plan):
            self.run_main('--case', 'plugin-smoke')
        self.assertEqual(captured['trial_deadline'], 1500)

    def test_execute_needs_both_credential_files_for_the_handoff_case(self):
        self.bound()
        with self.assertRaises(SystemExit), patch.object(sys, 'stderr', io.StringIO()):
            self.run_main('--case', HANDOFF, '--row', 'cx-checks', '--execute', '--auth-file', '/x/a', '--review-file', '/x/r')


class CredentialOrderTests(Base):
    def test_neither_credential_is_read_before_the_gate_is_consumed(self):
        case = self.bound()
        later = (datetime.now(timezone.utc) + timedelta(seconds=4000)).isoformat()
        eid = 'planar-t044-' + '2' * 32
        snapshot = self.plan(candidate_root=launch.CANDIDATE, case_root=case, execution_id=eid, absolute_deadline=later)
        class Refused(Exception): pass
        read = MagicMock()
        def refuse(*args, **kwargs):
            raise Refused('gate not consumed')
        # The frozen case lies under the selected storage (TS-25.11 (a)), so the durable-root guard passes and `admit` refuses as before.
        with patch.object(launch, 'plan', return_value=snapshot), patch.object(handoff_gate, 'expected', return_value={}), \
                patch.object(launch, 'reviews_root', return_value=Path(case).parent), \
                patch.object(handoff_gate, 'admit', side_effect=refuse), patch.object(launch, 'check_subscription_file', read), \
                patch.object(launch, 'credential_scan', read), patch('smoke_claude.read_token', read):
            with self.assertRaises(Refused):
                launch.execute(Path('/no/codex-auth'), Path('/no/review'), HANDOFF, candidate_root=launch.CANDIDATE, case_root=case,
                               trial_deadline=3600, execution_id=eid, absolute_deadline=later, host='handoff', row='cx-checks',
                               claude_auth_file=Path('/no/claude-token'))
        read.assert_not_called()

    def test_expiry_is_checked_before_anything_else(self):
        case = self.bound()
        soon = (datetime.now(timezone.utc) + timedelta(seconds=3000)).isoformat()
        plan = MagicMock()
        with patch.object(launch, 'plan', plan):
            with self.assertRaisesRegex(ValueError, 'whole-job budget'):
                launch.execute(Path('/no/a'), Path('/no/r'), HANDOFF, candidate_root=launch.CANDIDATE, case_root=case, trial_deadline=3600,
                               execution_id='planar-t044-' + '3' * 32, absolute_deadline=soon, host='handoff', row='cx-checks', claude_auth_file=Path('/no/c'))
        plan.assert_not_called()

    def test_credential_scan_covers_both_credentials(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            token = root / 'token'; token.write_text('sk-ant-oat01-' + 'q' * 40 + '\n')
            codex = root / 'auth.json'; codex.write_text(json.dumps({'tokens': {'access_token': 'z' * 32}}))
            evidence = root / 'evidence'; evidence.mkdir()
            (evidence / 'a.txt').write_text('clean')
            record = launch.credential_scan(evidence, token, 'planar-t044-' + '4' * 32, codex_auth_path=codex)
            self.assertEqual((record['status'], record['credentials']), ('absent', {'claude': 'absent', 'codex': 'absent'}))
            (evidence / 'b.txt').write_text('x' + 'z' * 32)
            record = launch.credential_scan(evidence, token, 'planar-t044-' + '4' * 32, codex_auth_path=codex)
            self.assertEqual((record['status'], record['credentials']), ('present', {'claude': 'absent', 'codex': 'present'}))
            (evidence / 'b.txt').write_text('clean again'); (evidence / 'c.txt').write_text('sk-ant-oat01-' + 'q' * 40)
            record = launch.credential_scan(evidence, token, 'planar-t044-' + '4' * 32, codex_auth_path=codex)
            self.assertEqual(record['credentials'], {'claude': 'present', 'codex': 'absent'})
            self.assertNotIn('sk-ant', json.dumps(record))
            # the Claude-only form is unchanged
            plain = launch.credential_scan(evidence, token, 'planar-t044-' + '4' * 32)
            self.assertNotIn('credentials', plain)

    def _codex_scan_fixture(self, root):
        names = {'access_token': 'synthetic-access-token-value-0123', 'refresh_token': 'synthetic-refresh-token-value-4567',
                 'id_token': 'synthetic-id-token-value-89ab', 'account_id': 'synthetic-account-identifier-cdef'}
        token = root / 'token'; token.write_text('sk-ant-oat01-' + 'q' * 40 + '\n')
        codex = root / 'auth.json'; codex.write_text(json.dumps({'auth_mode': 'chatgpt', 'tokens': names}))
        evidence = root / 'evidence'; (evidence / 'sessions').mkdir(parents=True)
        (evidence / 'sessions' / 'rollout-synthetic.jsonl').write_text(json.dumps({'account_id': names['account_id'], 'event': 'session'}) + '\n')
        return names, token, codex, evidence

    def test_credential_scan_ignores_the_codex_account_id(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            names, token, codex, evidence = self._codex_scan_fixture(root)
            (evidence / 'clean.txt').write_text('clean')
            eid = 'planar-t044-' + '5' * 32
            record = launch.credential_scan(evidence, token, eid, codex_auth_path=codex)
            self.assertEqual((record['status'], record['credentials'], record['files_scanned']),
                             ('absent', {'claude': 'absent', 'codex': 'absent'}, 2))
            self.assertNotIn(names['account_id'], json.dumps(record))
            self.assertNotIn(names['account_id'].encode(), (evidence / 'credential-scan.json').read_bytes())
            transfer = load_handoff_module(launch.CASES[HANDOFF], 'transfer')
            members = [(p.name, p.read_bytes()) for p in sorted(evidence.rglob('*')) if p.is_file() and p.name != 'credential-scan.json']
            result = transfer.scan(members, transfer.codex_needles(codex.read_text()))
            self.assertEqual(result['status'], 'absent')

    def test_credential_scan_finds_a_codex_access_token(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            names, token, codex, evidence = self._codex_scan_fixture(root)
            transfer = load_handoff_module(launch.CASES[HANDOFF], 'transfer')
            eid = 'planar-t044-' + '5' * 32
            for field in ('access_token', 'refresh_token', 'id_token'):
                with self.subTest(field=field):
                    leak = evidence / 'leak.txt'
                    leak.write_text('before ' + names[field] + ' after')
                    record = launch.credential_scan(evidence, token, eid, codex_auth_path=codex)
                    self.assertEqual((record['status'], record['credentials']), ('present', {'claude': 'absent', 'codex': 'present'}))
                    self.assertNotIn(names[field], json.dumps(record))
                    members = [('sessions/rollout-synthetic.jsonl', (evidence / 'sessions' / 'rollout-synthetic.jsonl').read_bytes()),
                               ('leak.txt', leak.read_bytes())]
                    result = transfer.scan(members, transfer.codex_needles(codex.read_text()))
                    self.assertEqual(result['status'], 'credential-hit')
                    self.assertEqual(result['paths'], ['leak.txt'])
                    leak.unlink()


class EnvironmentBlockTests(Base):
    def test_env_block_launcher_record_and_credential_reads_after_the_gate(self):
        import hashlib
        sys.path.insert(0, str(launch.EVALS / 'planar/experiments'))
        self.addCleanup(sys.path.remove, str(launch.EVALS / 'planar/experiments'))
        import codex_run
        from retained_b_early_evidence import read_safe  # noqa: F401
        case = self.bound(codes=True)
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        reviews, jobs = root / 'reviews', root / 'jobs'
        reviews.mkdir(); jobs.mkdir(); (reviews / 'harbor-t044-consumed').mkdir()
        for name, value in (('reviews_root', reviews), ('jobs_root', jobs)):
            p = patch.object(launch, name, return_value=value); p.start(); self.addCleanup(p.stop)
        eid = 'planar-t044-' + '6' * 32
        later = (datetime.now(timezone.utc) + timedelta(seconds=4000)).isoformat()
        snapshot = self.plan(candidate_root=launch.CANDIDATE, case_root=case, execution_id=eid, absolute_deadline=later)
        effective = launch.config_for(eid, jobs / eid, case, 'medium', 'handoff', 'cx-checks')
        binding = handoff_gate.expected(snapshot, eid, later, effective)
        review = reviews / 'gate.json'
        review.write_bytes(handoff_gate.canonical(binding))
        records = reviews / 'planar-account-admission-v1' / 'records'
        records.mkdir(parents=True)
        (records / (eid + '.start.json')).write_bytes(handoff_gate.canonical({
            'case': HANDOFF, 'execution_id': eid, 'row': 'cx-checks', 'gate_sha256': hashlib.sha256(review.read_bytes()).hexdigest(),
            'gate_path': str(review), 'gate_authority': binding, 'status': 'awaiting-independent-bound-raw-audit'}))
        token_path = codex_run._ACTIVE_ADMISSION.set(records.resolve()); self.addCleanup(codex_run._ACTIVE_ADMISSION.reset, token_path)
        codex, claude = root / 'auth.json', root / 'token'
        codex.write_text('{}'); claude.write_text('x')
        checked = []
        launched = {}
        class Child:
            def wait(self): return 0
            def send_signal(self, signum): pass
        import subprocess as sp
        original_popen = sp.Popen
        def popen(command, *a, **kw):
            if not (isinstance(command, list) and command[-1].endswith('watchdog.py')):
                return original_popen(command, *a, **kw)
            launched.update(command=command, env=kw['env'])
            return Child()
        import subprocess
        original_run = subprocess.run
        def run(argv, **kw):
            if argv[:2] == ['docker', 'image']:
                return SimpleNamespace(returncode=0, stdout=argv[-1] + '\n')
            return original_run(argv, **kw)
        with patch.object(launch, 'check_subscription_file', side_effect=lambda path, host: checked.append((Path(path).name, host))), \
                patch.object(handoff_gate, 'verify_runtime'), patch.object(sp, 'Popen', popen), patch.object(sp, 'run', run), \
                patch.object(launch, 'credential_scan', return_value={'status': 'absent'}):
            result = launch._execute_handoff_inner(codex, review, claude, case=case, candidate_root=launch.CANDIDATE, snapshot=snapshot, binding=binding,
                                                   execution_id=eid, effort='medium', absolute_deadline=later, emit=False, row='cx-checks')
        env = launched['env']
        self.assertEqual((env['PLANAR_T044_HOST'], env['PLANAR_T044_CASE'], env['PLANAR_T046_ROW']), ('handoff', HANDOFF, 'cx-checks'))
        self.assertEqual(env['PLANAR_T044_DEADLINE_SECONDS'], '3600')
        self.assertEqual(env['CODEX_AUTH_JSON_PATH'], str(codex))
        self.assertEqual(env['PLANAR_T044_CLAUDE_TOKEN_PATH'], str(claude))
        for key in ('OPENAI_API_KEY', 'CODEX_API_KEY', 'ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'CLAUDE_CODE_OAUTH_TOKEN'):
            self.assertEqual(env[key], '', key)
        self.assertNotIn('PLANAR_T045_NOAUTH_CONTROL', env)
        self.assertEqual(env['PLANAR_T045_VERIFIER_IMAGE_ID'], VERIFIER_IMAGE)
        self.assertEqual(env['PLANAR_T044_EXPECTED_IMAGE_ID'], AGENT_IMAGE)
        self.assertEqual(sorted(checked), [('auth.json', 'codex'), ('token', 'claude')])
        record = json.loads((jobs / eid / 'launcher.json').read_text())
        self.assertEqual((record['row'], record['image_id'], record['verifier_image_id']), ('cx-checks', AGENT_IMAGE, VERIFIER_IMAGE))
        self.assertEqual(result['execution_id'], eid)


class WatchdogTests(unittest.TestCase):
    def test_watchdog_admits_3600_only_for_handoff(self):
        self.assertEqual(watchdog.admitted_deadline(HANDOFF, '3600'), 3600)
        for raw in ('1500', '3599', '3601', None, 'x'):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, 'invalid reviewed deadline'):
                watchdog.admitted_deadline(HANDOFF, raw)
        for case in ('plugin-smoke', 'clean-revision', 'installed-role-smoke-v2', None):
            with self.subTest(case=case):
                with self.assertRaisesRegex(ValueError, 'invalid reviewed deadline'):
                    watchdog.admitted_deadline(case, '3600')
                with self.assertRaisesRegex(ValueError, 'invalid reviewed deadline'):
                    watchdog.admitted_deadline(case, '1501')
                with self.assertRaisesRegex(ValueError, 'invalid reviewed deadline'):
                    watchdog.admitted_deadline(case, '0')
                self.assertEqual(watchdog.admitted_deadline(case, '1500'), 1500)
                self.assertEqual(watchdog.admitted_deadline(case, '1'), 1)
                self.assertEqual(watchdog.admitted_deadline(case, None), 1500)

    def test_watchdog_records_handoff_start(self):
        evidence = Path('/tmp/planar-t044-' + '5' * 32)
        with patch.dict(os.environ, {'PLANAR_T044_CASE': HANDOFF, 'PLANAR_T044_ABSOLUTE_DEADLINE': '2100-01-01T00:00:00+00:00'}):
            record = watchdog.process_record(evidence, 123, 3600)
        self.assertGreater(record['started_monotonic_ns'], 0)
        self.assertEqual(record['deadline_seconds'], 3600)
        self.assertEqual(record['absolute_deadline'], '2100-01-01T00:00:00+00:00')
        with patch.dict(os.environ, {'PLANAR_T044_CASE': 'plugin-smoke'}):
            self.assertNotIn('started_monotonic_ns', watchdog.process_record(evidence, 123, 1500))


if __name__ == '__main__':
    unittest.main()
