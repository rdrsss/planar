"""Model-free test of the spec check evidence commands (TEST-I35, TS-11.5).

It reads the evidence form, the run command, the comparison command and the
re-run command from the first fenced block after "## Spec check evidence" in
plugins/planar/references/conventions.md, builds a fixture project under a
temporary directory and runs the commands from it. It needs no credential and
makes no model call.

The review-rule assertions below carry out the rules of TS-11.5 inside this
file, so they test the commands and the fixture design. They cannot fail when
a skill lacks a rule; the inspection questions of TEST-I35 check the positions
of the re-run in the `check` and `review` skills.
"""
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

CONVENTIONS = Path(__file__).resolve().parents[3] / 'plugins/planar/references/conventions.md'
PARTS = ('evidence-form', 'run-command', 'comparison-command', 'rerun-command')

SCRIPT = '''import re

ids = {line.split(' | ')[0] for line in open('ids.md') if ' | ' in line}
found = sorted(set(re.findall(r'^- \\*\\*(PRD-R[0-9]+)', open('prd.md').read(), re.M)))
new = [i for i in found if i not in ids]
print('IDs defined', len(found))
print('ids.md entries', len(ids))
print('NEW ids', new)
'''

PRD = '- **PRD-R1 First.** One.\n- **PRD-R2 Second.** Two.\n'
IDS_BEFORE = '# IDs issued\nDate: 2026-11-14. Report: `reviews/spec-check-0.md`.\n\nPRD-R1 | prd.md | live\n'
IDS_AFTER = ('# IDs issued\nDate: 2026-11-15. Report: `reviews/spec-check-1.md`.\n\n'
             'PRD-R1 | prd.md | live\nPRD-R2 | prd.md | live\n')
YAML_BEFORE = 'spec_set:\n  status: drafting\n  checked: none\n'
YAML_AFTER = 'spec_set:\n  status: checked\n  checked: 2026-11-15, reviews/spec-check-1.md\n'
SCRIPT_PATH = 'reviews/spec-check-1-script.py'


def load_parts():
    lines = CONVENTIONS.read_text(encoding='utf-8').split('\n')
    start = lines.index('## Spec check evidence')
    block, inside = [], False
    for line in lines[start + 1:]:
        if line.startswith('```'):
            if inside:
                break
            inside = True
        elif inside:
            block.append(line)
    parts, name = {}, None
    for line in block:
        marker = re.fullmatch(r'# part: (\S+)', line)
        if marker:
            name = marker.group(1)
            parts[name] = []
        elif name:
            parts[name].append(line)
    return {key: '\n'.join(value) + '\n' for key, value in parts.items()}


def sh(command, cwd, **env):
    return subprocess.run(['sh', '-c', command], cwd=cwd, capture_output=True,
                          env={**os.environ, **env}).returncode


class Fixture:
    """A fixture project directory in the state the checker saw."""

    def __init__(self, root, parts):
        self.root, self.parts = Path(root), parts
        (self.root / 'reviews').mkdir()
        (self.root / 'prd.md').write_text(PRD)
        (self.root / 'ids.md').write_text(IDS_BEFORE)
        (self.root / 'project.yaml').write_text(YAML_BEFORE)
        (self.root / SCRIPT_PATH).write_text(SCRIPT)
        self.write_report()

    def write_report(self):
        """The report as spec-checker.md says: one shell command that cats the
        saved script and runs it from the project directory."""
        command = 's=%s\n' % SCRIPT_PATH + (
            "{ printf '%s\\n' '# Spec check: fixture, report 1' '' '## Mechanical evidence' ''"
            " 'Script: `'\"$s\"'`' ''\n"
            "  echo '~~~~~ script'; cat \"$s\"; echo '~~~~~'; echo\n"
            "  echo '~~~~~ output'\n"
            + self.parts['run-command'] +
            "  echo '~~~~~'; echo; echo 'status: pass'; } > reviews/spec-check-1.md\n")
        assert sh(command, self.root) == 0

    @property
    def report_path(self):
        return self.root / 'reviews/spec-check-1.md'

    def report(self):
        return self.report_path.read_text()

    def set_report(self, text):
        self.report_path.write_text(text)

    def embedded_script(self):
        return SCRIPT

    def compare(self):
        return sh(self.parts['comparison-command'], self.root, n='1')

    def rerun(self):
        return sh(self.parts['rerun-command'], self.root, n='1')

    def accept(self, report_line='reviews/spec-check-1.md', checked=True):
        """The check skill accepted report 1: the index gained the new IDs and
        names the report, and spec_set.checked names it."""
        ids = IDS_AFTER.replace('reviews/spec-check-1.md', report_line)
        (self.root / 'ids.md').write_text(ids)
        (self.root / 'project.yaml').write_text(YAML_AFTER if checked else YAML_BEFORE)

    def review_accepts(self):
        """The review skill's rule of TS-11.5: the comparison command always;
        the re-run only when the Report: line does not name report 1."""
        if self.compare() != 0:
            return False
        second = (self.root / 'ids.md').read_text().split('\n')[1]
        if '`reviews/spec-check-1.md`' in second:
            return 'reviews/spec-check-1.md' in (self.root / 'project.yaml').read_text()
        return self.rerun() == 0


class EvidenceCommands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = load_parts()

    def fixture(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        return Fixture(tmp.name, self.parts)

    def test_every_part_is_in_the_conventions_block(self):
        self.assertEqual(set(self.parts), set(PARTS))
        for name in PARTS:
            self.assertTrue(self.parts[name].strip(), name)

    def test_pass_case_passes_both_commands(self):
        fx = self.fixture()
        self.assertEqual(fx.compare(), 0)
        self.assertEqual(fx.rerun(), 0)

    def test_commands_leave_no_file_in_the_project(self):
        fx = self.fixture()
        before = sorted(p.name for p in fx.root.rglob('*'))
        fx.compare()
        fx.rerun()
        self.assertEqual(before, sorted(p.name for p in fx.root.rglob('*')))

    def test_commands_remove_nothing_and_write_no_temporary_file(self):
        # Claude Code asks a person before any `sh -c` script that runs rm,
        # even under bypassPermissions, so a command with rm stops an
        # unattended check. The commands compare through pipes instead.
        for name in ('comparison-command', 'rerun-command'):
            for word in ('rm', 'mktemp', 'trap'):
                self.assertIsNone(re.search(r'(^|[\s;&|(])%s\b' % word, self.parts[name]),
                                  '%s uses %s' % (name, word))
        fx = self.fixture()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(sh(self.parts['comparison-command'], fx.root, n='1', TMPDIR=tmp), 0)
            self.assertEqual(sh(self.parts['rerun-command'], fx.root, n='1', TMPDIR=tmp), 0)
            self.assertEqual(os.listdir(tmp), [])

    def test_changed_embedded_script_fails_the_comparison(self):
        lines = SCRIPT.split('\n')
        cases = {
            'one line removed': '\n'.join(lines[:3] + lines[4:]),
            'last lines replaced by a note': '\n'.join(lines[:-3]) + '\n# the rest is as in the saved file\n',
            'one byte changed': SCRIPT.replace('print(', 'prInt(', 1),
        }
        for name, embedded in cases.items():
            with self.subTest(name):
                fx = self.fixture()
                fx.set_report(fx.report().replace(SCRIPT, embedded, 1))
                self.assertNotEqual(fx.compare(), 0)

    def test_missing_file_no_name_and_two_names_fail_the_comparison(self):
        line = 'Script: `%s`\n' % SCRIPT_PATH
        fx = self.fixture()
        (fx.root / SCRIPT_PATH).unlink()
        self.assertNotEqual(fx.compare(), 0)
        fx = self.fixture()
        fx.set_report(fx.report().replace(line, '', 1))
        self.assertNotEqual(fx.compare(), 0)
        fx = self.fixture()
        fx.set_report(fx.report().replace(line, line + line, 1))
        self.assertNotEqual(fx.compare(), 0)

    def test_a_name_for_another_report_number_fails_the_comparison(self):
        fx = self.fixture()
        fx.set_report(fx.report().replace('spec-check-1-script', 'spec-check-2-script', 1))
        self.assertNotEqual(fx.compare(), 0)

    def test_one_byte_of_output_passes_the_comparison_and_fails_the_rerun(self):
        fx = self.fixture()
        fx.set_report(fx.report().replace('IDs defined 2', 'IDs defined 3', 1))
        self.assertEqual(fx.compare(), 0)
        # The re-run is made before any ids.md update, as the check skill says.
        self.assertNotEqual(fx.rerun(), 0)


class ReviewRule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts = load_parts()

    def accepted_fixture(self, **kwargs):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fx = Fixture(tmp.name, self.parts)
        self.assertEqual(fx.rerun(), 0)  # the check skill's re-run, before the index update
        fx.accept(**kwargs)
        return fx

    def test_the_rerun_differs_after_the_index_update(self):
        fx = self.accepted_fixture()
        self.assertEqual(fx.compare(), 0)
        self.assertNotEqual(fx.rerun(), 0)

    def test_report_named_by_the_index_is_accepted_on_the_comparison_alone(self):
        self.assertTrue(self.accepted_fixture().review_accepts())

    def test_an_earlier_report_in_the_index_makes_review_rerun_and_refuse(self):
        self.assertFalse(self.accepted_fixture(report_line='reviews/spec-check-0.md').review_accepts())

    def test_a_missing_checked_record_is_an_evidence_gap(self):
        self.assertFalse(self.accepted_fixture(checked=False).review_accepts())


if __name__ == '__main__':
    unittest.main()
