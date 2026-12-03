"""Model-free check of the hand-off confirmation rule in references/hosts.md (TS-24.5, TS-7.3).

impulsor's T-071 run on Claude Code (campaign t071-claude-20261202-8, chat D) took a bare "Continue." as the
operator's statement that the previous driver had stopped, while that driver was still running, and wrote
records beside it. These assertions keep the rule's three parts in the reference: what counts as the
statement, nothing written before it, and stopping when the records change under the session.
"""
import re
import unittest
from pathlib import Path

HOSTS = Path(__file__).resolve().parents[3] / 'plugins/planar/references/hosts.md'


def section():
    text = HOSTS.read_text()
    start = text.index('## Interrupted run and host handoff\n')
    end = text.index('\n## ', start + 1)
    return re.sub(r'\s+', ' ', text[start:end])


class HandoffConfirmationTests(unittest.TestCase):
    def test_only_a_statement_that_they_stopped_confirms(self):
        rule = section()
        self.assertIn('An explicit operator statement that they stopped is enough', rule)
        self.assertIn('is not that statement', rule)
        for phrase in ('continue', 'go on', 'yes'):
            self.assertIn('"%s"' % phrase, rule)

    def test_nothing_is_written_before_the_confirmation(self):
        rule = section()
        self.assertRegex(rule, r'Without (it|the statement), dispatch nothing and write nothing')

    def test_records_changing_under_the_session_stop_it(self):
        rule = section()
        self.assertIn('the previous driver is still running', rule)
        self.assertIn('not a second request for confirmation', rule)


if __name__ == '__main__':
    unittest.main()
