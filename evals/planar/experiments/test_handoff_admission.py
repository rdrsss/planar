"""The shared account admission fails closed for a cross-host-handoff start record (plan step C3).

Synthetic records only. A handoff start is released only by a published, re-derived release; every
other state keeps the account blocked.
"""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import codex_run

EID = 'planar-t044-' + 'a' * 32


class HandoffAdmission(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.records = Path(tmp.name).resolve() / 'records'
        self.records.mkdir()
        self.start = self.records / (EID + '.start.json')
        self.start.write_text(json.dumps({'case': 'cross-host-handoff', 'execution_id': EID, 'row': 'cx-checks'}))
        token = codex_run._ACTIVE_ADMISSION.set(self.records.resolve())
        self.addCleanup(codex_run._ACTIVE_ADMISSION.reset, token)

    def marker(self, **kw):
        path = self.records / (EID + '.resolved.json')
        path.write_text(json.dumps({'schema': 'handoff-release-marker-v1', 'execution_id': EID, **kw}))
        return path

    def pending(self):
        return codex_run.shared_pending(self.records)

    def test_a_handoff_start_without_a_release_keeps_the_account_blocked(self):
        self.assertEqual(self.pending(), [self.start])

    def test_an_unpublished_or_malformed_marker_keeps_it_blocked(self):
        self.marker()
        self.assertEqual(self.pending(), [self.start], 'the marker alone releases nothing: the derivation must pass')
        (self.records / (EID + '.resolved.json')).write_text('not json')
        self.assertEqual(self.pending(), [self.start])

    def test_a_marker_the_release_validator_refuses_keeps_it_blocked(self):
        path = self.marker()
        with patch('handoff_release.validate_published', return_value=False) as validator:
            self.assertEqual(self.pending(), [self.start])
        validator.assert_called_once()
        self.assertEqual(validator.call_args.args[0], self.start)
        self.assertEqual(validator.call_args.args[1], path)

    def test_only_a_published_release_releases_the_account(self):
        self.marker()
        with patch('handoff_release.validate_published', return_value=True):
            self.assertEqual(self.pending(), [])

    def test_a_closed_record_or_a_link_or_the_wrong_scope_never_releases(self):
        self.marker()
        with patch('handoff_release.validate_published', return_value=True):
            (self.records / (EID + '.closed.json')).write_text('{}')
            self.assertEqual(self.pending(), [self.start], 'a closed handoff record is not a release')
            (self.records / (EID + '.closed.json')).unlink()
            token = codex_run._ACTIVE_ADMISSION.set(self.records.parent.resolve())
            try:
                self.assertEqual(self.pending(), [self.start], 'another admission scope is not this one')
            finally:
                codex_run._ACTIVE_ADMISSION.reset(token)
            resolved = self.records / (EID + '.resolved.json')
            resolved.unlink(); resolved.symlink_to(self.records / 'elsewhere')
            self.assertEqual(self.pending(), [self.start])

    def test_a_validator_error_fails_closed(self):
        self.marker()
        with patch('handoff_release.validate_published', side_effect=ValueError('bad')):
            self.assertEqual(self.pending(), [self.start])

    def test_other_cases_are_unaffected(self):
        other = self.records / ('planar-t044-' + 'b' * 32 + '.start.json')
        other.write_text(json.dumps({'case': 'installed-role-smoke-v2', 'execution_id': 'planar-t044-' + 'b' * 32}))
        self.assertEqual(self.pending(), [self.start, other])


if __name__ == '__main__':
    unittest.main()
