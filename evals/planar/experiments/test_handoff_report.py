"""The cross-host handoff report summarizes retained structured evidence only (TS-25.5).

Synthetic records only: invented ids, times and rewards. No real hash, account identifier or path.
"""
import json
from pathlib import Path
import tempfile
import unittest

import handoff_report as hr

IDS = {
    'cx-checks': ('planar-t044-' + 'a' * 32, 'planar-t044-' + 'b' * 32),
    'xc-checks': ('planar-t044-' + 'c' * 32,),
    'cx-partial': ('planar-t044-' + 'd' * 32,),
    'xc-partial': ('planar-t044-' + 'e' * 32,),
}
SENTINEL = 'SENTINEL-must-never-appear'


class HandoffReport(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.jobs = self.root / 'jobs'
        self.records = self.root / hr.RECORDS / 'records'
        self.records.mkdir(parents=True)
        saved = dict(hr.EXECUTIONS)
        hr.EXECUTIONS.update({row: tuple((eid, cred) for eid, (_, cred) in zip(ids, hr.EXECUTIONS[row])) for row, ids in IDS.items()})
        self.addCleanup(hr.EXECUTIONS.update, saved)

    def put(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def make(self, row, eid, *, reward=1.0, valid=True, usage=False, status='completed', scan='absent', errored=0, exception=None, pending=0, trial=True):
        base = self.jobs / eid
        self.put(base / 'launcher.json', {'row': row, 'started_at': '2026-01-01T00:00:00+00:00', 'prerequisites': {'note': SENTINEL}, 'review_sha256': SENTINEL})
        self.put(base / 'launcher-terminal.json', {'status': status, 'return_code': 0, 'finished_at': '2026-01-01T00:10:00+00:00'})
        self.put(base / 'credential-scan.json', {'status': scan, 'files_scanned': 12})
        self.put(base / 'handoff' / 'source-outcome.json', {'declared': True, 'usage_limit': usage, 'return_code': 0, 'stimulus': 'deliberate-stop'})
        self.put(self.records / f'{eid}.resolved.json', {'schema': 'handoff-release-marker-v1'})
        self.put(self.records / f'{eid}.reviewed.json', {'note': SENTINEL})
        self.put(self.records / f'{eid}.start.json', {'note': SENTINEL})
        stats = {'n_completed_trials': 1, 'n_errored_trials': errored, 'n_pending_trials': pending, 'n_cancelled_trials': 0, 'n_retries': 0,
                 'evals': {'e': {'reward_stats': {'reward': {str(reward): ['t']}}}}}
        self.put(base / eid / 'result.json', {'stats': stats})
        if trial:
            self.put(base / eid / 't' / 'result.json', {'reward_valid': valid, 'exception_info': exception,
                                                        'started_at': '2026-01-01T00:01:00+00:00', 'finished_at': '2026-01-01T00:06:00+00:00'})

    def all_pass(self):
        for row, ids in IDS.items():
            for eid in ids: self.make(row, eid)

    def row(self, report, name): return next(r for r in report['rows'] if r['row'] == name)

    def test_four_rows_pass_and_the_first_cx_checks_is_not_credited(self):
        self.all_pass()
        report = hr.build(self.jobs, self.records)
        for name in hr.ROWS:
            r = self.row(report, name)
            self.assertEqual((r['planned'], r['pass'], r['coverage'], r['pass_rate']), (1, 1, 1.0, 1.0), name)
        cx = self.row(report, 'cx-checks')
        self.assertEqual((cx['started'], cx['not_credited'], cx['pass'], cx['behavioral_failure'], cx['incomplete'], cx['error']), (2, 1, 1, 0, 0, 0))
        self.assertEqual([e['credited'] for e in cx['executions']], [False, True])
        first = next(i for i in report['executions'] if not i['credited'])
        self.assertEqual(first['outcome'], 'not_credited'); self.assertNotIn('reward', first)
        self.assertEqual(report['totals']['not_credited'], 1)
        self.assertIn('not credited', hr.markdown(report))

    def test_behavioral_failure_and_zero_denominator(self):
        self.all_pass(); self.make('xc-checks', IDS['xc-checks'][0], reward=0.0)
        report = hr.build(self.jobs, self.records)
        r = self.row(report, 'xc-checks')
        self.assertEqual((r['behavioral_failure'], r['pass'], r['pass_rate'], r['coverage']), (1, 0, 0.0, 1.0))
        self.make('xc-partial', IDS['xc-partial'][0], usage=True)
        r = self.row(hr.build(self.jobs, self.records), 'xc-partial')
        self.assertEqual((r['incomplete'], r['pass_rate'], r['coverage']), (1, None, 0.0))

    def test_incomplete_error_and_not_started(self):
        self.all_pass()
        self.make('cx-partial', IDS['cx-partial'][0], status='interrupted')
        self.make('xc-partial', IDS['xc-partial'][0], trial=False)
        (self.jobs / IDS['xc-partial'][0] / IDS['xc-partial'][0] / 't' / 'result.json').unlink()
        report = hr.build(self.jobs, self.records)
        self.assertEqual(self.row(report, 'cx-partial')['incomplete'], 1)
        self.assertEqual(self.row(report, 'xc-partial')['error'], 1)
        import shutil; shutil.rmtree(self.jobs / IDS['xc-checks'][0])
        r = self.row(hr.build(self.jobs, self.records), 'xc-checks')
        self.assertEqual((r['not_started'], r['started'], r['coverage']), (1, 0, 0.0))
        self.assertTrue(r['reasons'])

    def test_scan_not_absent_is_an_error(self):
        self.all_pass(); self.make('xc-checks', IDS['xc-checks'][0], scan='present')
        self.assertEqual(self.row(hr.build(self.jobs, self.records), 'xc-checks')['error'], 1)

    def test_malformed_job_result_is_a_recorded_row_error(self):
        self.all_pass()
        eid = IDS['xc-checks'][0]
        (self.jobs / eid / eid / 'result.json').write_text('{not json')
        report = hr.build(self.jobs, self.records)
        r = self.row(report, 'xc-checks')
        self.assertEqual((r['error'], r['pass'], r['started']), (1, 0, 1))
        self.assertTrue(any('job result.json missing or malformed' in x for x in r['reasons']))
        self.assertEqual(self.row(report, 'cx-partial')['pass'], 1)
        self.assertEqual(self.row(report, 'xc-partial')['pass'], 1)
        self.put(self.jobs / eid / eid / 'result.json', ['not', 'an', 'object'])
        self.assertEqual(self.row(hr.build(self.jobs, self.records), 'xc-checks')['error'], 1)

    def test_malformed_trial_result_is_a_recorded_row_error(self):
        self.all_pass()
        eid = IDS['cx-partial'][0]
        (self.jobs / eid / eid / 't' / 'result.json').write_text('[1, 2')
        report = hr.build(self.jobs, self.records)
        r = self.row(report, 'cx-partial')
        self.assertEqual((r['error'], r['pass']), (1, 0))
        self.assertTrue(any('trial result.json missing, malformed or ambiguous' in x for x in r['reasons']))
        self.assertEqual(self.row(report, 'xc-checks')['pass'], 1)

    def test_malformed_reward_content_is_not_an_exception(self):
        self.all_pass()
        eid = IDS['xc-partial'][0]
        job = json.loads((self.jobs / eid / eid / 'result.json').read_text())
        job['stats']['evals'] = {'e': 'not-a-dict'}
        self.put(self.jobs / eid / eid / 'result.json', job)
        self.assertEqual(self.row(hr.build(self.jobs, self.records), 'xc-partial')['error'], 1)
        job['stats']['evals'] = {'e': {'reward_stats': 'x'}}
        self.put(self.jobs / eid / eid / 'result.json', job)
        self.assertEqual(self.row(hr.build(self.jobs, self.records), 'xc-partial')['error'], 1)

    def test_elapsed_is_launcher_start_to_terminal_finish_for_every_execution(self):
        self.all_pass()
        report = hr.build(self.jobs, self.records)
        self.assertEqual([i['elapsed_seconds'] for i in report['executions']], [600.0] * 5)
        self.assertEqual(self.row(report, 'cx-checks')['elapsed_seconds'], 1200.0)

    def test_outputs_are_relative_and_read_no_forbidden_record(self):
        self.all_pass()
        report = hr.build(self.jobs, self.records)
        text = json.dumps(report) + hr.markdown(report)
        self.assertNotIn(SENTINEL, text)
        self.assertNotIn(str(self.root), text); self.assertNotIn('~', text); self.assertNotIn('"/', text)
        for item in report['executions']:
            self.assertFalse(item['evidence']['jobs'].startswith('/')); self.assertIn(item['execution_id'], item['evidence']['jobs'])

    def test_write_is_under_the_root_and_refuses_overwrite(self):
        self.all_pass()
        report = hr.build(self.jobs, self.records)
        outdir = hr.write(report, self.root)
        self.assertEqual(outdir, self.root / 'cross-host-handoff')
        self.assertEqual(json.loads((outdir / 'report-v1.json').read_text())['schema'], 'handoff-report-v1')
        self.assertTrue((outdir / 'report-v1.md').read_text().startswith('# Cross-host handoff report'))
        with self.assertRaises(FileExistsError) as raised: hr.write(report, self.root)
        self.assertIn('move it aside', str(raised.exception))


if __name__ == '__main__':
    unittest.main()
