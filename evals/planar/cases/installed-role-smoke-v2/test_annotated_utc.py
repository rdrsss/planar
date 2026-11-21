"""Model-free controls for the annotated UTC observation time.

The live Codex row wrote `2026-11-21T00:23:31Z (date -u)` in a Timestamp field.
The value must begin with one UTC time; the agent-written annotation after it is
ignored unless it holds a second date, time or UTC offset.
"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'tests'))
sys.path.insert(0, str(HERE / 'claude/tests'))
from links import Incomplete, normalize_field, normalize_timestamp  # noqa: E402


class AnnotatedUtc(unittest.TestCase):
    def test_exact_observed_date_utc_and_existing_iso(self):
        self.assertEqual(normalize_timestamp('2026-11-18 20:07:24 UTC (date -u)'), '2026-11-18T20:07:24+00:00')
        for value in ('2026-11-18T20:07:24Z', '2026-11-18 20:07:24+00:00', '2026-11-18T22:07:24+02:00'):
            self.assertEqual(normalize_timestamp(value), value)

    def test_z_annotated_form_and_fraction(self):
        self.assertEqual(normalize_timestamp('2026-11-21T00:23:31Z (date -u)'), '2026-11-21T00:23:31Z')
        self.assertEqual(normalize_timestamp('2026-11-21T00:23:31.250000+00:00 (date -u)'), '2026-11-21T00:23:31.250000+00:00')
        self.assertEqual(normalize_timestamp('2026-11-21T00:23:31.5Z (date -u).'), '2026-11-21T00:23:31.5Z')
        self.assertEqual(normalize_field('timestamp', '2026-11-21T00:23:31Z (date -u)'), '2026-11-21T00:23:31Z')

    def test_live_and_unseen_annotation_spellings_pass(self):
        for value in ('2026-11-21T00:58:37Z (date -u)', '2026-11-21T00:58:37Z, `date -u`',
                      '2026-11-21T00:58:37Z, source `date -u`', '2026-11-21T00:58:37Z, `date -u`.',
                      '[2026-11-21T00:58:37Z]', '2026-11-21 00:58:37 UTC, from the shell clock',
                      '2026-11-18 20:07:24 UTC (echo made up)', '2026-11-18 20:07:24 UTC (date -u). unbound task',
                      '2026-11-21T00:23:31Z (echo x)', '2026-11-21T00:23:31Z (date -u); more',
                      '2026-11-21T00:23:31Z (date -u) extra'):
            with self.subTest(value=value):
                digits = value.lstrip('[')[:19].replace(' ', 'T')
                self.assertTrue(normalize_timestamp(value).startswith(digits), value)

    def test_malformed_absent_ambiguous_and_untrusted_forms_refuse(self):
        for value in ('2026-11-18 20:07:24', '2026-11-18 20:07:24 EST (date -u)',
                      '2026-02-30 20:07:24 UTC (date -u)',
                      '2026-11-18 20:07:24 UTC (date -u); 2026-11-18T20:08:20Z',
                      '2026-11-21T00:58:37Z, then 2026-11-21T01:00:00Z', '2026-11-21T00:58:37Z, also 01:00:00',
                      '2026-11-21T00:58:37Z, offset +00:00', '2026-11-21T00:58:37Z (date -u) UTC',
                      '2026-11-21T00:23:31 EST (date -u)', '2026-11-21T00:23:31+02:00 (date -u)',
                      '2026-11-21T25:23:31Z (date -u)',
                      None, ''):
            with self.subTest(value=value), self.assertRaises(Incomplete):
                normalize_timestamp(value)


if __name__ == '__main__':
    unittest.main()
