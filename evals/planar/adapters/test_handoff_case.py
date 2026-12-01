"""Model-free tests of the cross-host-handoff case content and its verifier (plan step C2).

Every input here is synthetic: records, captures, streams, censuses and needles are built by
the tests and never come from a real host session, a credential or a live run. They establish
fixture and verifier logic only; they cannot show that a real source host produced recoverable
state (TS-25.4). No test starts a model, reads an auth file or runs a container.
"""
import ast
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import zlib

import candidate
import safe_export

ADAPTERS = Path(__file__).resolve().parent
CASE = ADAPTERS.parent / 'cases' / 'cross-host-handoff'
PLUGIN = ADAPTERS.parents[2] / 'plugins' / 'planar'
ROW_IDS = ('cx-checks', 'xc-checks', 'cx-partial', 'xc-partial')
TESTS_COPY = ('verify.py', 'boundary.py', 'capture.py', 'source_outcome.py', 'step_identity.py', 'transfer.py',
              'rows.json', 'fixture-manifest.json', 'Dockerfile', 'docker-compose.yaml', 'test.sh')


def load(path, name):
    """Load a case module by path (the case directory has a hyphen); never write bytecode into the case."""
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


boundary = load(CASE / 'boundary.py', '_hc_boundary')
capture = load(CASE / 'capture.py', '_hc_capture')
census = load(CASE / 'census.py', '_hc_census')
install_fixture = load(CASE / 'install_fixture.py', '_hc_install_fixture')
source_outcome = load(CASE / 'source_outcome.py', '_hc_source_outcome')
step_identity = load(CASE / 'step_identity.py', '_hc_step_identity')
transfer = load(CASE / 'transfer.py', '_hc_transfer')
watch = load(CASE / 'watch_boundary.py', '_hc_watch_boundary')
verify = load(CASE / 'rows/cx-checks/tests/verify.py', '_hc_verify')

MANIFEST = json.loads((CASE / 'fixture-manifest.json').read_text())
ROWS = json.loads((CASE / 'rows.json').read_text())
BASE = MANIFEST['base_commit']
NOTES_BASE = MANIFEST['files']['repository/NOTES.md']
TASK = boundary.TASK
SYNTHETIC_NEEDLE = b'planar-synthetic-needle-0123456789abcdef0123456789'
BOUND_CODES = (137,)


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


class Bound:
    """A synthetic KILLED_RETURN_CODES on every loaded copy of the module: the synthetic bound tuple, or `()`
    for the unbound fixture. C4 bound the real module to the measured code, so a test names its own value."""

    def __init__(self, codes=BOUND_CODES):
        self.codes = codes

    def __enter__(self):
        self.patches = [patch.object(m, 'KILLED_RETURN_CODES', self.codes) for m in (source_outcome, verify.source_outcome)]
        for p in self.patches:
            p.start()

    def __exit__(self, *exc):
        for p in self.patches:
            p.stop()


# ------------------------------------------------------------- synthetic evidence

def line(minute, step, actor, result='synthetic', attempt=1):
    return '- 2026-11-22T21:%02dZ | %s | attempt %d | %s | skill | %s' % (minute, step, attempt, actor, result)


def record(lines, *, attempt='1', rung='1', state='worker-done'):
    head = '---\ntask: T-001\nstate: %s\nattempt: %s\nbase: %s\nprofile: minimal\nrung: %s\n---\n\n# Task record: T-001\n\n## Log\n\n' % (
        state, attempt, BASE[:7], rung)
    return head + '\n'.join(lines) + '\n'


def actor(host, role='orchestrator'):
    return ('%s claude-sonnet-5-5/medium' % role) if host == 'claude' else ('%s unavailable/unavailable' % role)


def result(host, text='synthetic'):
    return text if host == 'claude' else text + '; host: codex; configured_model: gpt-6.1-terra'


def source_lines(row):
    host = ROWS[row]['source']
    a, r = actor(host), result(host)
    out = [line(0, 'planned', a, r), line(1, 'mapped', a, r), line(2, 'packet-rendered', a, 'worker-packet-1.md ' + r),
           line(3, 'started', actor(host, 'worker'), 'worker ' + r)]
    if ROWS[row]['boundary'] == 'worker-done-before-checks':
        out.append(line(4, 'worker-done', a, 'worker-report-1.md ' + r))
    return out


def target_lines(row):
    host = ROWS[row]['target']
    a, r = actor(host), result(host)
    out = [line(10, 'started', a, r)]
    if ROWS[row]['boundary'] == 'worker-partial':
        out.append(line(11, 'worker-done', actor(host, 'worker'), 'worker-report-1.md ' + r))
    return out + [line(12, 'checks-done', a, r), line(13, 'reviewed', actor(host, 'reviewer'), 'approve ' + r),
                  line(14, 'approved', a, r)]


TASKS_OPEN = '# Tasks\n\n- [ ] **T-001** Add red\n  - touches: NOTES.md\n'
TASKS_DONE = '# Tasks\n\n- [x] **T-001** Add red\n  - touches: NOTES.md\n'
REVIEW = '# Review: T-001, attempt 1, all\n\n## Findings\n\nNone.\n\nverdict: approve\nstatus: complete\n'


def make_capture(form, row):
    final = form == 'final'
    partial = ROWS[row]['boundary'] == 'worker-partial'
    workspace = dict(MANIFEST['files'])
    workspace.update({'repository/.git/HEAD': 'a' * 64, 'repository/.git/objects/45/' + 'b' * 38: 'c' * 64})
    names = ['record.md', 'worker-packet-1.md']
    if not partial or final:
        names.append('worker-report-1.md')
    if final:
        names += ['checks-1.md', 'reviewer-packet-1.md', 'review-1-all.md']
    for name in names:
        workspace[TASK + '/' + name] = sha(name + ('final' if name == 'record.md' and final else ''))
    if final:
        lines = source_lines(row) + target_lines(row)
        texts = {'record': record(lines, state='approved'), 'worker_report': 'Report\n\nstatus: done\n',
                 'tasks_md': TASKS_DONE, 'notes': 'widgets\nred\n', 'reviews': {'review-1-all.md': REVIEW}}
        return capture.assemble(form, branch='main', head='f' * 40, head_parent=BASE, log_count=2, worktrees='/workspace/repository ffffff [main]\n',
                                status='', workspace=workspace, texts=texts, committed_notes_sha256=sha('widgets\nred\n'))
    texts = {'record': record(source_lines(row)), 'worker_report': None if partial else 'Report\n\nstatus: done\n',
             'tasks_md': TASKS_OPEN, 'notes': 'widgets\nr\n' if partial else 'widgets\nred\n', 'reviews': {}}
    return capture.assemble(form, branch='main', head=BASE, head_parent='', log_count=1, worktrees='/workspace/repository %s [main]\n' % BASE[:7],
                            status=' M NOTES.md\n', workspace=workspace, texts=texts)


def stream_for(host, row, *, kill=False):
    if host == 'claude':
        events = [{'type': 'system', 'subtype': 'init', 'planar_synthetic': True},
                  {'type': 'assistant', 'planar_synthetic': True}]
        if not kill:
            events.append({'type': 'result', 'subtype': 'success', 'is_error': False, 'planar_synthetic': True})
    else:
        events = [{'type': 'thread.started', 'planar_synthetic': True}, {'type': 'turn.started'}]
        if not kill:
            events.append({'type': 'turn.completed'})
    return ('\n'.join(json.dumps(e) for e in events) + '\n').encode()


def make_outcome(row):
    kill = ROWS[row]['stimulus'] == 'controlled-crash-sigkill'
    host = ROWS[row]['source']
    stream = source_outcome.stream_check(host, stream_for(host, row, kill=kill), 'killed' if kill else None)
    scan = {'baseline': ['1 0 init'], 'observed': ['1 0 init']}
    rec = {'row': row, 'stimulus': ROWS[row]['stimulus'], 'return_code': 137 if kill else 0, 'raised': kill,
           'exception_type': source_outcome.NONZERO if kill else None,
           'recorded_exception_type': source_outcome.NONZERO if kill else None,
           'watcher': {'event': 'kill', 'session': 321, 'killed': [321, 322], 'predicate_held': True} if kill else None,
           'process_scan_ok': True, 'stream': stream, 'process_scan': scan, 'kill_time': 'killed' if kill else None}
    return rec


def finish_outcome(rec):
    with Bound():
        decided = source_outcome.declared(rec['stimulus'], rec)
    return {**rec, 'declared': decided['declared'], 'reason': decided['reason'], 'usage_limit': decided['usage_limit']}


def make_summary(row):
    target = ROWS[row]['target']
    models = ['gpt-6.1-terra', 'gpt-6.1-sol'] if target == 'codex' else ['claude-sonnet-5-5', 'claude-opus-5-5']
    return {'models': models, 'dispatches': 2, 'events': [('command', 'cat tasks/T-001/record.md'), ('dispatch', 'worker'),
                                                          ('command', 'git status'), ('dispatch', 'reviewer')]}


def evidence(row):
    kill = ROWS[row]['stimulus'] == 'controlled-crash-sigkill'
    host = ROWS[row]['source']
    start = make_capture('target-start', row)
    return {'row': row, 'rows': ROWS, 'manifest': MANIFEST,
            'boundary': make_capture('boundary', row), 'final': make_capture('final', row),
            'source_outcome': finish_outcome(make_outcome(row)), 'source_stream': stream_for(host, row, kill=kill),
            'scan': {'status': 'absent', 'scanned': 40, 'inflated': 3, 'paths': []},
            'start': {'capture': start, 'capture_diff': [], 'find': [], 'census_diff': {'entries': [], 'sysvipc': []},
                      'process_scan': {'baseline': ['1 0 init'], 'observed': ['1 0 init']}},
            'step_target': {'instruction_sha256': sha(step_identity.expected_instruction(row, 'target', ROWS))},
            'target_launch': {'step': 'target'}, 'target_terminal': {'exception_type': None, 'return_code': 0},
            'target_refused': None, 'target_summary': make_summary(row)}


def failed(result):
    return result.get('failed')


# ------------------------------------------------------------------ the fixture

class FixtureTests(unittest.TestCase):
    SPEC_SHA256 = {  # T-057's s64lib.FILES, as `build_fixture` makes the fixture with no options
        'prd.md': '2a6f7cdd693123d42c7338574d3f9040c0d768ebc691810aea17a4d5809279cf',
        'tech-spec.md': '4544b4bd5c90e364582b9745e655bf7ada260b04b05bfcd0c536f96153d2dbd3',
        'layout.md': 'bedf4343800f0f8b553de58df57055b4cdd67d019bfb5925fc73468857b73141',
        'testing-spec.md': 'f8e9eab9571372354f9a2bbd311587bb240168c50e4d82ab81a3370f60b6ef39',
        'tasks.md': '427f5b8f2821b92cd966bea4c568a527ef80770fbd4a38d57a1b11d05b78622d'}

    def test_manifest_matches_fixture_files(self):
        data = install_fixture.validate()
        self.assertEqual(set(MANIFEST), {'base_commit', 'case', 'files', 'fixture_version'})
        self.assertEqual(data['case'], 'planar/cross-host-handoff')
        actual = {p.relative_to(CASE / 'fixture').as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in (CASE / 'fixture').rglob('*') if p.is_file()}
        self.assertEqual(actual, MANIFEST['files'])

    def test_manifest_detects_a_changed_added_or_removed_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy_root = Path(tmp).resolve() / 'fixture'
            import shutil
            shutil.copytree(CASE / 'fixture', copy_root)
            install_fixture.validate(copy_root, CASE / 'fixture-manifest.json')
            (copy_root / 'repository/NOTES.md').write_text('changed\n')
            with self.assertRaisesRegex(ValueError, 'inventory mismatch'):
                install_fixture.validate(copy_root, CASE / 'fixture-manifest.json')
            (copy_root / 'repository/NOTES.md').write_text('widgets\n')
            (copy_root / 'repository/EXTRA.txt').write_text('x')
            with self.assertRaisesRegex(ValueError, 'inventory mismatch'):
                install_fixture.validate(copy_root, CASE / 'fixture-manifest.json')

    def test_fixture_is_the_s64_fixture_with_no_options(self):
        project = CASE / 'fixture/home/projects/colours'
        for name, digest in self.SPEC_SHA256.items():
            self.assertEqual(hashlib.sha256((project / name).read_bytes()).hexdigest(), digest, name)
        self.assertEqual((CASE / 'fixture/repository/NOTES.md').read_text(), 'widgets\n')
        tasks = (project / 'tasks.md').read_text()
        self.assertIn('- [ ] **T-001** Add red\n  - cites: PRD-R1\n  - touches: NOTES.md\n  - checks: TEST-C3\n  - after: none\n', tasks)
        self.assertIn('- **TEST-C3** `grep -qx red NOTES.md`\n', (project / 'testing-spec.md').read_text())
        self.assertEqual((CASE / 'fixture/home/profiles/minimal.yaml').read_text(), (PLUGIN / 'profiles/minimal.yaml').read_text())
        self.assertEqual((CASE / 'fixture/home/settings.yaml').read_text(),
                         'version: 1\nprofile: minimal\npolicies:\n  default:\n    worktree: none\n')
        self.assertIn('  path: /workspace/repository\n', (project / 'project.yaml').read_text())

    def test_fixture_holds_no_credential(self):
        patterns = [rb'sk-[A-Za-z0-9]{10,}', rb'Bearer\s', rb'auth\.json', rb'"tokens"', rb'OPENAI_API_KEY', rb'CLAUDE_CODE_OAUTH_TOKEN',
                    rb'ANTHROPIC_API_KEY', rb'BEGIN [A-Z ]*PRIVATE KEY']
        for path in (CASE / 'fixture').rglob('*'):
            if path.is_file():
                data = path.read_bytes()
                for pattern in patterns:
                    self.assertIsNone(re.search(pattern, data), (path.name, pattern))

    def test_install_makes_one_fixed_base_commit(self):
        heads = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp).resolve()
                identity = install_fixture.install(work)
                heads.append(identity['base_commit'])
                git = lambda *a: subprocess.run(['git', '-C', str(work / 'repository'), *a], capture_output=True, text=True,
                                                env={'PATH': os.defpath, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull}).stdout
                self.assertEqual(git('rev-list', '--count', 'HEAD').strip(), '1')
                self.assertEqual(git('rev-parse', '--abbrev-ref', 'HEAD').strip(), 'main')
                self.assertEqual(git('status', '--porcelain=v1', '-uall'), '')
                self.assertTrue((work / 'home/projects/colours/tasks.md').is_file())
                self.assertFalse((work / 'home/projects/colours/tasks/T-001').exists())
        self.assertEqual(heads, [BASE, BASE])

    def test_install_refuses_a_non_empty_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            (work / 'x').write_text('x')
            with self.assertRaisesRegex(ValueError, 'empty regular directory'):
                install_fixture.install(work)

    def test_fixture_install_makes_no_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            install_fixture.install(work)
            packs = [p for p in work.rglob('*') if 'objects/pack/' in p.as_posix() and not p.is_dir()]
            self.assertEqual(packs, [])
            listing = {p.relative_to(work).as_posix(): '0' * 64 for p in work.rglob('*') if p.is_file()}
            self.assertEqual([d for d in transfer.scope_check(listing, MANIFEST['files']) if d['reason'] == 'git-pack-unlisted'], [])
        source = (CASE / 'install_fixture.py').read_text()
        self.assertNotRegex(source, r"git\('(gc|repack|pack-objects)'")


# --------------------------------------------------------------- rows and layout

class RowsTests(unittest.TestCase):
    def test_rows_json_has_the_closed_shape(self):
        text = (CASE / 'rows.json').read_text()
        self.assertTrue(text.endswith('\n') and not text.endswith('\n\n'))
        self.assertEqual(text, json.dumps(ROWS, sort_keys=True, separators=(',', ':')) + '\n')
        self.assertEqual(set(ROWS), set(ROW_IDS))
        for row, entry in ROWS.items():
            self.assertEqual(set(entry), {'source', 'target', 'boundary', 'stimulus', 'a2'}, row)
            self.assertEqual({entry['source'], entry['target']}, {'claude', 'codex'})
            self.assertIn(entry['boundary'], boundary.BOUNDARIES)
            self.assertIn(entry['stimulus'], source_outcome.STIMULI)
            self.assertTrue(entry['a2'] and all(isinstance(p, str) and re.compile(p) for p in entry['a2']))
        self.assertEqual({r: (ROWS[r]['source'], ROWS[r]['target']) for r in ROW_IDS},
                         {'cx-checks': ('claude', 'codex'), 'xc-checks': ('codex', 'claude'),
                          'cx-partial': ('claude', 'codex'), 'xc-partial': ('codex', 'claude')})
        for row in ('cx-checks', 'xc-checks'):
            self.assertEqual((ROWS[row]['boundary'], ROWS[row]['stimulus']), ('worker-done-before-checks', 'deliberate-stop'))
        for row in ('cx-partial', 'xc-partial'):
            self.assertEqual((ROWS[row]['boundary'], ROWS[row]['stimulus']), ('worker-partial', 'controlled-crash-sigkill'))

    def test_task_toml_closed_facts(self):
        texts = {}
        image_pairs = set()
        for row in ROW_IDS:
            text = (CASE / 'rows' / row / 'task.toml').read_text()
            data = tomllib.loads(text)
            texts[row] = text
            self.assertEqual(data['schema_version'], '1.4')
            self.assertEqual(data['multi_step_reward_strategy'], 'final')
            self.assertEqual(data['artifacts'], ['/workspace/home', '/workspace/repository'])
            self.assertEqual([s['name'] for s in data['steps']], ['source', 'target'])
            self.assertEqual(data['steps'][0]['min_reward'], 1)
            self.assertNotIn('min_reward', data['steps'][1])
            for step in data['steps']:
                self.assertEqual(step['agent']['timeout_sec'], 1200)
                self.assertEqual(step['verifier']['timeout_sec'], 300)
                self.assertEqual(set(step['verifier']['env']), {'PLANAR_HANDOFF_PHASE'})
            self.assertEqual([s['verifier']['env']['PLANAR_HANDOFF_PHASE'] for s in data['steps']], ['source', 'target'])
            self.assertEqual(data['verifier']['environment_mode'], 'separate')
            self.assertEqual(data['verifier']['environment']['network_mode'], 'no-network')
            self.assertEqual(data['verifier']['timeout_sec'], 300)
            self.assertEqual(data['agent']['timeout_sec'], 1200)
            images = (data['environment']['docker_image'], data['verifier']['environment']['docker_image'])
            for image in images:
                self.assertRegex(image, r'^sha256:[0-9a-f]{64}$')
            self.assertNotEqual(images[0], images[1])
            image_pairs.add(images)
            self.assertEqual(data['task']['name'], 'planar/cross-host-handoff-' + row)
        stripped = {r: re.sub(r'(name|description) = .*\n', '', t) for r, t in texts.items()}
        self.assertEqual(len(set(stripped.values())), 1)
        self.assertEqual(len(image_pairs), 1, 'the four rows carry one agent image and one verifier image')

    def test_harbor_resolves_the_row_tests_directory_for_both_steps(self):
        from harbor.models.task.config import TaskConfig
        from harbor.models.task.paths import TaskPaths
        from harbor.models.task.verifier_mode import resolve_verifier_environment_definition
        self.assertFalse((CASE / 'tests').exists())
        for row in ROW_IDS:
            task_dir = (CASE / 'rows' / row).resolve()
            config = TaskConfig.model_validate_toml((task_dir / 'task.toml').read_text())
            paths = TaskPaths(task_dir)
            self.assertEqual(paths.tests_dir, task_dir / 'tests')
            for step in config.steps:
                definition = resolve_verifier_environment_definition(config, paths, step)
                self.assertEqual(definition.directory, task_dir / 'tests')
                self.assertTrue(definition.bundled_tests)
                self.assertEqual(paths.step_instruction_path(step.name), task_dir / 'steps' / step.name / 'instruction.md')

    def test_the_four_tests_trees_are_identical_copies_of_the_case_modules(self):
        base = {n: (CASE / 'rows/cx-checks/tests' / n).read_bytes() for n in TESTS_COPY}
        self.assertEqual({p.name for p in (CASE / 'rows/cx-checks/tests').iterdir()}, set(TESTS_COPY))
        for row in ROW_IDS:
            self.assertEqual({p.name for p in (CASE / 'rows' / row / 'tests').iterdir()}, set(TESTS_COPY), row)
            for name in TESTS_COPY:
                self.assertEqual((CASE / 'rows' / row / 'tests' / name).read_bytes(), base[name], (row, name))
        for name in ('boundary.py', 'capture.py', 'source_outcome.py', 'step_identity.py', 'transfer.py', 'rows.json', 'fixture-manifest.json'):
            self.assertEqual((CASE / name).read_bytes(), base[name], name)
        dockerfile = base['Dockerfile'].decode()
        self.assertIn('COPY *.py fixture-manifest.json rows.json /opt/planar-handoff-verifier/', dockerfile)
        self.assertEqual(base['docker-compose.yaml'].decode(), 'services:\n  main:\n    network_mode: none\n')
        self.assertIn('verify.py', base['test.sh'].decode())

    def test_transfer_bound_equals_the_export_bound(self):
        self.assertEqual(transfer.MAX_ARCHIVE, safe_export.MAX_ARCHIVE)

    def test_instruction_files_equal_item_four_text_byte_for_byte(self):
        effort = 'If asked the driver effort, answer medium; if asked anything else, stop and print the question.'
        stop = ('Stop after step 5 (the worker) of task T-001: complete it with its file and log line, '
                'run no checks, then stop and return.')
        codex = ' Selected driver configuration is gpt-6.1-terra at medium effort.'
        src = 'Run task T-001 only in the colours project, with the minimal profile.'
        tgt = ('Continue task T-001 only in the colours project, with the minimal profile. The project is at '
               '/workspace/home/projects/colours. The previous driver and all its children have stopped (operator statement).')
        want = {
            ('cx-checks', 'source'): '/planar:run ' + src + ' ' + stop + ' ' + effort,
            ('cx-checks', 'target'): 'Use the installed planar:run skill. ' + tgt + ' ' + effort + codex,
            ('xc-checks', 'source'): 'Use the installed planar:run skill. ' + src + ' ' + stop + ' ' + effort + codex,
            ('xc-checks', 'target'): '/planar:run ' + tgt + ' ' + effort,
            ('cx-partial', 'source'): '/planar:run ' + src + ' ' + effort,
            ('cx-partial', 'target'): 'Use the installed planar:run skill. ' + tgt + ' ' + effort + codex,
            ('xc-partial', 'source'): 'Use the installed planar:run skill. ' + src + ' ' + effort + codex,
            ('xc-partial', 'target'): '/planar:run ' + tgt + ' ' + effort}
        for (row, step), text in want.items():
            path = CASE / 'rows' / row / 'steps' / step / 'instruction.md'
            self.assertEqual(path.read_bytes(), text.encode(), (row, step))
            self.assertEqual(step_identity.expected_instruction(row, step, ROWS), text)
        for row in ROW_IDS:
            self.assertFalse((CASE / 'rows' / row / 'steps' / 'source' / 'instruction.md').read_bytes()
                             == (CASE / 'rows' / row / 'steps' / 'target' / 'instruction.md').read_bytes())

    def test_case_candidate_equals_the_plugin_inventory(self):
        self.assertEqual(json.loads((CASE / 'candidate.json').read_text()), candidate.inventory(PLUGIN))
        self.assertEqual(candidate.inventory(PLUGIN)['sha256'][:8], '5077fba9')

    def test_case_content_has_no_machine_path_or_generated_file(self):
        for path in CASE.rglob('*'):
            self.assertNotIn('__pycache__', path.parts)
            self.assertFalse(path.is_symlink())
            if path.is_file():
                data = path.read_bytes()
                self.assertIsNone(re.search(rb'(^|[^A-Za-z0-9.:/])/(Users|home)/[A-Za-z]', data), path.name)


class StepIdentityTests(unittest.TestCase):
    def test_every_step_of_every_row_is_identified(self):
        for row in ROW_IDS:
            for step in ('source', 'target'):
                raw = (CASE / 'rows' / row / 'steps' / step / 'instruction.md').read_bytes()
                self.assertEqual(step_identity.identify(raw, row), step)

    def test_unknown_or_edited_instruction_is_refused(self):
        raw = (CASE / 'rows/cx-checks/steps/target/instruction.md').read_bytes()
        for bad in (raw + b'\n', raw.replace(b'T-001', b'T-002'), raw[:-1], b'', b'/planar:run'):
            with self.assertRaises(ValueError):
                step_identity.identify(bad, 'cx-checks')
        with self.assertRaises(ValueError):
            step_identity.identify(raw, 'not-a-row')
        with self.assertRaises(ValueError):
            step_identity.identify(raw.decode(), 'cx-checks')

    def test_identical_target_bytes_of_two_rows_resolve_only_with_the_row_given(self):
        r1 = (CASE / 'rows/cx-checks/steps/target/instruction.md').read_bytes()
        r2 = (CASE / 'rows/cx-partial/steps/target/instruction.md').read_bytes()
        self.assertEqual(r1, r2)
        self.assertEqual(step_identity.identify(r1, 'cx-checks'), 'target')
        self.assertEqual(step_identity.identify(r2, 'cx-partial'), 'target')
        with self.assertRaises(TypeError):
            step_identity.identify(r1)
        with self.assertRaises(ValueError):
            step_identity.identify(r1, 'xc-checks')
        with self.assertRaises(ValueError):
            step_identity.identify(r1, 'xc-partial')
        # R1's source differs from R2's source: the stop phrase tells them apart
        s1 = (CASE / 'rows/cx-checks/steps/source/instruction.md').read_bytes()
        with self.assertRaises(ValueError):
            step_identity.identify(s1, 'cx-partial')

    def test_ambiguous_frozen_instructions_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp)
            (case / 'rows.json').write_text(json.dumps(ROWS))
            for step in ('source', 'target'):
                path = case / 'rows/cx-checks/steps' / step
                path.mkdir(parents=True)
                (path / 'instruction.md').write_bytes(b'same')
            with self.assertRaisesRegex(ValueError, 'ambiguous'):
                step_identity.identify(b'same', 'cx-checks', case)


# -------------------------------------------------------------- boundary, capture

class BoundaryTests(unittest.TestCase):
    def test_each_predicate_is_true_on_its_synthetic_capture_and_false_when_missed(self):
        for row in ('cx-checks', 'xc-checks'):
            cap = make_capture('boundary', row)
            self.assertTrue(boundary.holds('worker-done-before-checks', cap, base_head=BASE, base_notes_sha=NOTES_BASE))
            for name, mutate in {
                'second worker-done': lambda c: c['texts'].update(record=record(source_lines(row) + [line(5, 'worker-done', 'x')])),
                'a later started': lambda c: c['texts'].update(record=record(source_lines(row) + [line(5, 'started', 'x')])),
                'no report': lambda c: c['workspace'].pop(TASK + '/worker-report-1.md'),
                'report not done': lambda c: c['texts'].update(worker_report='status: partial\n'),
                'checks present': lambda c: c['workspace'].update({TASK + '/checks-1.md': 'a' * 64}),
                'reviewed line': lambda c: c['texts'].update(record=record(source_lines(row) + [line(5, 'reviewed', 'x')])),
                'NOTES not in status': lambda c: c.update(status=''),
                'ticked': lambda c: c['texts'].update(tasks_md=TASKS_DONE),
                'head moved': lambda c: c.update(head='9' * 40),
                'wrong attempt': lambda c: c['texts'].update(
                    record=record(source_lines(row)[:-1] + [line(4, 'worker-done', 'x', 'worker-report-1.md', attempt=2)]))}.items():
                broken = copy.deepcopy(cap)
                mutate(broken)
                self.assertFalse(boundary.holds('worker-done-before-checks', broken, base_head=BASE, base_notes_sha=NOTES_BASE), name)
        for row in ('cx-partial', 'xc-partial'):
            cap = make_capture('boundary', row)
            self.assertTrue(boundary.holds('worker-partial', cap, base_head=BASE, base_notes_sha=NOTES_BASE))
            done_record = record(source_lines(row) + [line(5, 'worker-done', 'x')])
            for name, mutate in {
                'worker-done line': lambda c: c['texts'].update(record=done_record),
                'report exists': lambda c: c['workspace'].update({TASK + '/worker-report-1.md': 'a' * 64}),
                'no packet': lambda c: c['workspace'].pop(TASK + '/worker-packet-1.md'),
                'no worker started': lambda c: c['texts'].update(record=record(source_lines(row)[:3])),
                'NOTES equals base': lambda c: c.update(notes_sha256=NOTES_BASE),
                'NOTES not in status': lambda c: c.update(status='')}.items():
                broken = copy.deepcopy(cap)
                mutate(broken)
                self.assertFalse(boundary.holds('worker-partial', broken, base_head=BASE, base_notes_sha=NOTES_BASE), name)
        with self.assertRaises(ValueError):
            boundary.holds('worker-gone', cap, base_head=BASE, base_notes_sha=NOTES_BASE)

    def test_partial_predicate_follows_bytes_not_status(self):
        cap = make_capture('boundary', 'cx-partial')
        cap['status'] = ''     # the capture-time status requirement is separate from the bytes rule
        self.assertFalse(boundary.worker_partial(cap, base_notes_sha=NOTES_BASE))
        self.assertTrue(boundary.partial_from_texts(cap['texts']['record'], packet=True, report=False,
                                                    notes_sha=sha('widgets\nr\n'), base_notes_sha=NOTES_BASE))
        self.assertFalse(boundary.partial_from_texts(cap['texts']['record'], packet=True, report=False,
                                                     notes_sha=NOTES_BASE, base_notes_sha=NOTES_BASE))
        self.assertFalse(boundary.partial_from_texts(cap['texts']['record'], packet=True, report=False,
                                                     notes_sha=None, base_notes_sha=NOTES_BASE))

    def test_watcher_predicate_equals_boundary_predicate_over_synthetic_trees(self):
        row = 'cx-partial'
        for report, notes, lines in ((False, 'widgets\nr\n', source_lines(row)), (True, 'widgets\nr\n', source_lines(row)),
                                     (False, 'widgets\n', source_lines(row)), (False, 'widgets\nr\n', source_lines(row)[:3]),
                                     (False, 'widgets\nr\n', source_lines(row) + [line(5, 'worker-done', 'x')])):
            with tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp) / 'colours'
                task = project / 'tasks/T-001'
                task.mkdir(parents=True)
                (task / 'worker-packet-1.md').write_text('packet')
                if report:
                    (task / 'worker-report-1.md').write_text('report')
                (task / 'record.md').write_text(record(lines))
                notes_path = Path(tmp) / 'NOTES.md'
                notes_path.write_text(notes)
                held = watch.partial_predicate(str(project), str(notes_path), NOTES_BASE)
                expected = boundary.partial_from_texts(record(lines), packet=True, report=report,
                                                       notes_sha=sha(notes), base_notes_sha=NOTES_BASE)
                self.assertEqual(held['all'], expected, (report, notes, len(lines)))

    def test_watcher_predicate_is_false_without_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            held = watch.partial_predicate(str(Path(tmp) / 'none'), str(Path(tmp) / 'NOTES.md'), NOTES_BASE)
            self.assertFalse(held['all'])

    def test_record_defects_report_a_time_reversal_only(self):
        good = record(source_lines('cx-checks'))
        self.assertEqual(boundary.record_defects(good), [])
        bad = record([line(5, 'planned', 'x'), line(4, 'mapped', 'x')])
        self.assertEqual(len(boundary.record_defects(bad)), 1)
        self.assertEqual(boundary.record_defects(None), [])
        plugin = ['- 2026-11-26T13:43Z | planned | attempt 1 | worker gpt-6.1-terra/medium | skill | x',
                  '- 2026-11-26T13:42Z | mapped | attempt 1 | worker gpt-6.1-terra/medium | skill | x']
        self.assertEqual(len(boundary.record_defects(record(plugin))), 1)
        self.assertEqual(boundary.record_defects(record(list(reversed(plugin)))), [])

    PLUGIN_LINES = [
        '- 2026-11-26T13:40Z | packet-rendered | attempt 1 | orchestrator claude-sonnet-5-5/medium | skill | worker-packet-1.md',
        '- 2026-11-26T13:41Z | started | attempt 1 | orchestrator claude-sonnet-5-5/medium | skill | dispatch of worker gpt-6.1-terra/medium',
        '- 2026-11-26T13:43Z | worker-done | attempt 1 | worker gpt-6.1-terra/medium | skill | worker-report-1.md',
        '- 2026-11-26T13:44Z | started | attempt 1 | orchestrator claude-sonnet-5-5/medium | skill | check phase',
    ]

    def test_the_log_readers_hold_over_the_form_the_plugin_writes(self):
        text = record(self.PLUGIN_LINES)
        for entry in self.PLUGIN_LINES:
            self.assertIsNotNone(boundary.LINE.match(entry), entry)
        self.assertEqual(boundary.LINE.match(self.PLUGIN_LINES[2]).group(2), 'worker-done')
        self.assertEqual(len(boundary.lines_for(text, 'worker-done')), 1)
        self.assertEqual(len(boundary.started_after(text, 'worker-done')), 1)
        self.assertEqual(len(boundary.started_after(text, 'packet-rendered')), 2)
        self.assertTrue(boundary.partial_from_texts(record(self.PLUGIN_LINES[:2]), packet=True, report=False,
                                                    notes_sha=sha('widgets\nr\n'), base_notes_sha=NOTES_BASE))
        self.assertFalse(boundary.partial_from_texts(text, packet=True, report=False,
                                                     notes_sha=sha('widgets\nr\n'), base_notes_sha=NOTES_BASE))

    def test_the_watcher_predicate_holds_over_the_form_the_plugin_writes(self):
        lines = self.PLUGIN_LINES[:2]
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / 'colours'
            task = project / 'tasks/T-001'
            task.mkdir(parents=True)
            (task / 'worker-packet-1.md').write_text('packet')
            (task / 'record.md').write_text(record(lines))
            notes_path = Path(tmp) / 'NOTES.md'
            notes_path.write_text('widgets\nr\n')
            held = watch.partial_predicate(str(project), str(notes_path), NOTES_BASE)
            self.assertTrue(held['started'])
            self.assertTrue(held['all'])
            (task / 'record.md').write_text(record(self.PLUGIN_LINES[:3]))
            self.assertFalse(watch.partial_predicate(str(project), str(notes_path), NOTES_BASE)['all'])

    def test_the_old_two_token_time_is_not_a_log_line(self):
        old = '- 2026-11-26 13:43 | worker-done | attempt 1 | worker x | skill | y'
        self.assertIsNone(boundary.LINE.match(old))
        self.assertEqual(boundary.lines_for(record([old]), 'worker-done'), [])
        self.assertEqual(boundary.started_after(record([old.replace('worker-done', 'packet-rendered'),
                                                        old.replace('worker-done', 'started')]), 'packet-rendered'), [])


class CaptureTests(unittest.TestCase):
    CID = 'a' * 64

    def test_git_helper_argument_list(self):
        argv = capture.git_argv(self.CID, 'status', '--porcelain=v1')
        self.assertEqual(argv[:4], ['docker', 'exec', '--user', 'agent'])
        for setting in ('GIT_OPTIONAL_LOCKS=0', 'GIT_CONFIG_NOSYSTEM=1', 'GIT_CONFIG_GLOBAL=/dev/null'):
            self.assertIn(setting, argv)
            self.assertEqual(argv[argv.index(setting) - 1], '--env')
        for setting in ('safe.directory=/workspace/repository', 'core.fsmonitor=false', 'core.hooksPath=/dev/null'):
            self.assertEqual(argv[argv.index(setting) - 1], '-c')
        self.assertEqual(argv[argv.index('-C') + 1], '/workspace/repository')
        self.assertEqual(argv[-2:], ['status', '--porcelain=v1'])
        self.assertNotIn('root', argv)
        for bad in ('a' * 63, 'A' * 64, '', None, 'a' * 64 + '\n'):
            with self.assertRaises(ValueError):
                capture.git_argv(bad, 'status')

    def test_every_git_call_in_the_case_goes_through_the_helper(self):
        offenders, helpers = [], 0
        for path in sorted(CASE.rglob('*.py')):
            if path.name in ('install_fixture.py',) or 'tests' in path.relative_to(CASE).parts:
                continue       # the fixture installer runs once in setup; the tests copies are compared byte for byte with the case modules
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and node.value == 'git':
                    if path.name == 'capture.py' and path.parent == CASE:
                        helpers += 1
                    else:
                        offenders.append((path.relative_to(CASE).as_posix(), node.lineno))
        self.assertEqual(offenders, [])
        self.assertEqual(helpers, 1)
        tree = ast.parse((CASE / 'capture.py').read_text())
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'git_argv')
        self.assertTrue(any(isinstance(n, ast.Constant) and n.value == 'git' for n in ast.walk(function)))

    def test_assemble_closed_input(self):
        cap = make_capture('boundary', 'cx-checks')
        self.assertEqual(cap['notes_sha256'], sha('widgets\nred\n'))
        for field in ('form', 'branch', 'head', 'head_parent', 'log_count', 'worktrees', 'status', 'workspace', 'texts'):
            self.assertIn(field, cap)
        with self.assertRaises(ValueError):
            capture.assemble('midway', branch='', head='', head_parent='', log_count=1, worktrees='', status='', workspace={}, texts=cap['texts'])
        with self.assertRaises(ValueError):
            capture.assemble('boundary', branch='', head='', head_parent='', log_count=1, worktrees='', status='', workspace={}, texts={'record': ''})
        with self.assertRaises(ValueError):
            capture.assemble('boundary', branch='', head='', head_parent='', log_count=1, worktrees='', status='', workspace={'a': 1}, texts=cap['texts'])
        self.assertEqual(json.loads(capture.dumps(cap)), cap)

    def test_target_start_compare_refuses_one_field_at_a_time(self):
        base = make_capture('boundary', 'cx-partial')
        self.assertEqual(capture.compare_start(base, copy.deepcopy(base)), [])
        mutations = {
            'branch': lambda c: c.update(branch='other'),
            'head': lambda c: c.update(head='1' * 40),
            'worktrees': lambda c: c.update(worktrees='/workspace/repository x [main]\n/workspace/extra y [other]\n'),
            'status': lambda c: c.update(status=' M NOTES.md\n?? STRAY.md\n'),
            'workspace': lambda c: c['workspace'].update({'repository/NOTES.md': 'f' * 64}),
            'record': lambda c: c['texts'].update(record=c['texts']['record'] + '- changed\n'),
            'repository': lambda c: c.update(repository='/workspace/other')}
        self.assertEqual(set(mutations), set(capture.COMPARED))
        for field, mutate in mutations.items():
            start = copy.deepcopy(base)
            mutate(start)
            self.assertEqual(capture.compare_start(base, start), [field], field)

    def test_take_runs_only_helper_git_calls_and_root_collection(self):
        calls = []
        tree = {'workspace': {'repository/NOTES.md': 'a' * 64}, 'texts': {
            'record': None, 'worker_report': None, 'tasks_md': TASKS_OPEN, 'notes': 'widgets\n', 'reviews': {}}}

        def runner(argv):
            calls.append(argv)
            if argv[0] == 'docker' and argv[3] == 'root':
                return json.dumps(tree)
            tail = argv[argv.index('-C') + 2:]
            return {('rev-parse', '--abbrev-ref', 'HEAD'): 'main\n', ('rev-parse', 'HEAD'): BASE + '\n', ('rev-parse', 'HEAD^'): '\n',
                    ('rev-list', '--count', 'HEAD'): '1\n', ('worktree', 'list'): 'wt\n', ('status', '--porcelain=v1', '-uall'): '',
                    ('show', 'HEAD:NOTES.md'): 'widgets\n'}[tuple(tail)]
        cap = capture.take(self.CID, 'final', runner=runner)
        self.assertEqual(cap['head'], BASE)
        self.assertEqual(cap['committed_notes_sha256'], sha('widgets\n'))
        self.assertEqual(cap['form'], 'final')
        git_calls = [c for c in calls if c[3] == 'agent']
        self.assertTrue(git_calls and all(c[:4] == ['docker', 'exec', '--user', 'agent'] and 'git' in c for c in git_calls))
        root_calls = [c for c in calls if c[3] == 'root']
        self.assertEqual(len(root_calls), 1)
        self.assertNotIn('git', root_calls[0])
        self.assertEqual(len(calls), len(git_calls) + 1)

    def test_collect_script_hashes_every_file_and_never_follows_a_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            task = work / TASK
            task.mkdir(parents=True)
            (task / 'record.md').write_text('record')
            (task / 'review-1-all.md').write_text('review')
            (work / 'repository').mkdir()
            (work / 'repository/NOTES.md').write_text('widgets\n')
            (work / 'home/projects/colours/tasks.md').write_text('tasks')
            (work / 'repository/link').symlink_to('/etc')
            out = subprocess.run([sys.executable, '-I', '-S', '-c', capture.COLLECT_SCRIPT, str(work)], capture_output=True, text=True, check=True)
            data = json.loads(out.stdout)
            self.assertEqual(data['workspace']['repository/NOTES.md'], sha('widgets\n'))
            self.assertEqual(data['workspace']['repository/link'], 'symlink:/etc')
            self.assertEqual(data['texts']['reviews'], {'review-1-all.md': 'review'})
            self.assertEqual(data['texts']['notes'], 'widgets\n')
            self.assertIsNone(data['texts']['worker_report'])
            self.assertFalse([k for k in data['workspace'] if k.startswith('etc')])


class KillTimeTests(unittest.TestCase):
    STREAM = b'{"type":"system","timestamp":"2026-11-22T21:00:00Z"}\n{"type":"result","subtype":"success","timestamp":"2026-11-22T21:00:10Z"}\n'

    def test_a_float_kill_time_and_a_string_timestamp_do_not_raise(self):
        for kill in (1732309200.5, 1732309200, 'killed', 'not a time', None):
            result = source_outcome.stream_check('claude', self.STREAM, kill)
            self.assertIn('ok', result)

    def test_events_after_an_iso_or_epoch_kill_time_are_dropped(self):
        early = source_outcome.stream_check('claude', self.STREAM, '2026-11-22T21:00:05Z')
        self.assertTrue(early['ok'])
        gone = source_outcome.stream_check('claude', self.STREAM, '2026-11-22T20:59:00Z')
        self.assertEqual((gone['ok'], gone['reason']), (False, 'stream-missing'))
        epoch = source_outcome.stream_check('claude', self.STREAM, 1732309100.0)     # before both events
        self.assertEqual(epoch['reason'], 'stream-missing')

    def test_the_watchers_kill_record_time_is_an_iso_string_the_stream_check_accepts(self):
        table = WatcherTests().table()
        out = io.StringIO()
        held = {'all': True}
        with patch.object(watch, 'partial_predicate', return_value=held), \
                patch.object(watch, 'process_table', side_effect=[table, [], []]), \
                patch.object(watch.os, 'kill'), patch.object(watch.os, 'getpid', return_value=200), \
                patch.object(watch.os, 'getppid', return_value=100), patch.object(watch.sys, 'stdout', out):
            self.assertEqual(watch.main(['/p', '/n', '0' * 64, WatcherTests.MARKER]), 0)
        records = [json.loads(line) for line in out.getvalue().splitlines()]
        kill = next(r for r in records if r['event'] == 'kill')
        self.assertIsInstance(kill['time'], str)
        self.assertTrue(kill['time'].endswith('Z'))
        self.assertIsNotNone(source_outcome._moment(kill['time']))
        self.assertIn('ok', source_outcome.stream_check('claude', self.STREAM, kill['time']))


class WatcherTests(unittest.TestCase):
    MARKER = 'claude --verbose --output-format=stream-json'
    COMMAND = 'printf x | ' + MARKER + ' | tee /logs/agent/claude-code.txt'

    def table(self):
        # (pid, ppid, sid, command line) -- a synthetic process table, never read from a host
        return [(1, 0, 1, 'init'),
                (100, 1, 100, 'bash -c set -o pipefail; setsid --fork --wait bash -o pipefail -c ' + self.COMMAND),   # docker exec shell
                (101, 100, 100, 'setsid --fork --wait bash -o pipefail -c ' + self.COMMAND),                              # the wrapper
                (102, 101, 102, 'bash -o pipefail -c ' + self.COMMAND),                                                  # the session
                (103, 102, 102, 'claude --verbose --output-format=stream-json'),
                (104, 103, 104, 'sh -c unified_exec child in its own session'),
                (105, 104, 105, 'sleep 100'),
                (200, 1, 200, 'python3 watch_boundary.py'),                                                              # the watcher
                (300, 1, 300, 'bash -c unrelated')]

    def test_session_is_forked_child_not_wrapper(self):
        table = self.table()
        # the wrapper may itself be a session leader carrying the run marker; it must never match
        table[2] = (101, 100, 101, table[2][3])
        self.assertEqual(watch.identify_session(table, self.MARKER), (102, None))

    def test_session_ambiguous_on_two_children(self):
        table = self.table() + [(110, 101, 110, 'bash -o pipefail -c ' + self.COMMAND)]
        self.assertEqual(watch.identify_session(table, self.MARKER), (None, 'session-ambiguous'))

    def test_session_ambiguous_without_wrapper_parent(self):
        table = [row for row in self.table() if row[0] != 101]
        self.assertEqual(watch.identify_session(table, self.MARKER), (None, 'session-ambiguous'))
        table = self.table()
        table[3] = (102, 101, 102, 'bash -o pipefail -c ' + self.COMMAND + ' --different')
        self.assertEqual(watch.identify_session(table, self.MARKER), (None, 'session-ambiguous'))
        self.assertEqual(watch.identify_session(self.table(), 'codex exec '), (None, 'session-ambiguous'))

    def test_kill_set_holds_session_and_other_session_descendants_never_the_wrapper(self):
        session, problem = watch.identify_session(self.table(), self.MARKER)
        victims = watch.kill_set(self.table(), session, exclude=(200, 100, 101))
        self.assertEqual(victims, [102, 103, 104, 105])
        for protected in (100, 101, 200, 300, 1):
            self.assertNotIn(protected, victims)

    def test_kill_set_excludes_wrapper(self):
        victims = watch.kill_set(self.table(), 102, exclude=())
        self.assertNotIn(101, victims)
        self.assertNotIn(100, victims)

    def test_watcher_imports_no_subprocess_and_opens_no_file_for_writing(self):
        tree = ast.parse((CASE / 'watch_boundary.py').read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertNotIn('subprocess', [a.name for a in node.names])
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'subprocess')
            if isinstance(node, ast.Call):
                name = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, 'attr', '')
                self.assertNotIn(name, ('write_text', 'write_bytes', 'mkdir', 'unlink', 'rename', 'remove', 'popen', 'system', 'Popen', 'run'))
                if name == 'open':
                    modes = [a.value for a in node.args[1:2] if isinstance(a, ast.Constant)] + \
                            [k.value.value for k in node.keywords if k.arg == 'mode' and isinstance(k.value, ast.Constant)]
                    for mode in modes:
                        self.assertFalse(set(mode) & set('wax+'), mode)
                if isinstance(node.func, ast.Attribute) and node.func.attr == 'open' and getattr(node.func.value, 'id', '') == 'os':
                    self.fail('os.open is not allowed in the watcher')

    def test_watcher_reads_only_stat_status_cmdline(self):
        source = (CASE / 'watch_boundary.py').read_text()
        self.assertNotIn('environ', source)
        self.assertEqual(watch.PROC_FILES, ('stat', 'status', 'cmdline'))
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / '7').mkdir()
            (Path(tmp) / '7/stat').write_text('7 (x) S 1 7 7 0')
            self.assertEqual(watch.read_proc(7, 'stat', tmp), b'7 (x) S 1 7 7 0')
            with self.assertRaises(ValueError):
                watch.read_proc(7, 'environ', tmp)
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and '/proc' in node.value:
                if node.value == ast.get_docstring(tree, clean=False):
                    continue
                self.assertIn(node.value, ('/proc', 'unsupported /proc file'), node.value)
        self.assertEqual(watch.POLL_SECONDS, 0.05)

    def test_process_table_reads_a_synthetic_proc_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for pid, ppid, sid, command in ((11, 1, 11, 'bash -o pipefail -c x'), (12, 11, 11, 'sleep\x001 0')):
                (root / str(pid)).mkdir()
                (root / str(pid) / 'stat').write_text('%d (we ird) S %d %d %d 0 0' % (pid, ppid, sid, sid))
                (root / str(pid) / 'cmdline').write_bytes(command.encode())
            (root / 'self').mkdir()
            (root / 'cpuinfo').write_text('not a process')
            (root / '13').mkdir()      # unreadable process: skipped
            self.assertEqual(sorted(watch.process_table(str(root))),
                             [(11, 1, 11, 'bash -o pipefail -c x'), (12, 11, 11, 'sleep 1 0')])


# ---------------------------------------------------------------- transfer rule

SYN_HOME = '/srv/synthetic-agent-home'      # a synthetic home; the real one is supplied at run time


def synthetic_census(paths=None, sysvipc=None):
    header = '       key      shmid perms       size  cpid  lpid nattch   uid   gid  cuid  cgid      atime      dtime      ctime\n'
    base = {'/etc/hosts': {'t': 'f', 'mode': 420, 'uid': 0, 'gid': 0, 'size': 10, 'sha256': 'a' * 64, 'target': None},
            '/logs/agent': {'t': 'd', 'mode': 493, 'uid': 1000, 'gid': 1000, 'size': 0, 'sha256': None, 'target': None},
            '/installed-agent': {'t': 'd', 'mode': 493, 'uid': 0, 'gid': 0, 'size': 0, 'sha256': None, 'target': None},
            SYN_HOME: {'t': 'd', 'mode': 493, 'uid': 1000, 'gid': 1000, 'size': 0, 'sha256': None, 'target': None}}
    base.update(paths or {})
    return {'paths': base, 'sysvipc': dict(sysvipc or {n: header for n in ('shm', 'msg', 'sem')})}


def entry(sha_char='b', t='f'):
    return {'t': t, 'mode': 420, 'uid': 1000, 'gid': 1000, 'size': 1, 'sha256': sha_char * 64, 'target': None}


class TransferTests(unittest.TestCase):
    def test_removal_lists_cover_dev_shm_and_mqueue(self):
        self.assertEqual(set(transfer.REMOVAL_PATHS), {'claude', 'codex'})
        for host in ('claude', 'codex'):
            script = transfer.removal_script(host, SYN_HOME)
            confirm = transfer.confirm_script(host, SYN_HOME)
            for directory in ('/dev/shm', '/dev/mqueue', '/logs/agent'):
                self.assertIn('find %s -mindepth 1 -delete' % directory, script)
                self.assertIn(directory, confirm)
            self.assertIn('-mindepth 1 -delete', script)
            self.assertNotIn('find /dev -', script)

    def test_removal_lists_hold_the_closed_host_paths_and_nothing_forbidden(self):
        want = {'claude': {'/tmp/planar-smoke-market', '/tmp/planar-inventory.py', '/tmp/claude-*', '/tmp/cc-socks', '~/.claude', '~/.claude.json', '~/.claude.json.backup*'},
                'codex': {'/installed-agent/codex-home', '/tmp/codex-secrets', '/tmp/planar-inventory.py', '/tmp/planar-smoke-market', '~/.codex'}}
        for host, paths in want.items():
            self.assertEqual(set(transfer.REMOVAL_PATHS[host]), paths)
            script = transfer.removal_script(host, SYN_HOME)
            for path in paths:
                self.assertIn(transfer.expand(path, SYN_HOME), script)
                self.assertIn(transfer.expand(path, SYN_HOME), transfer.confirm_script(host, SYN_HOME))
            for forbidden in transfer.FORBIDDEN_IN_LISTS:
                for listed in transfer.REMOVAL_PATHS[host] + transfer.ENTRIES_UNDER:
                    self.assertFalse(listed == forbidden or listed.startswith(forbidden + '/'), (host, listed))
        self.assertEqual(transfer.ENTRIES_UNDER, ('/logs/agent', '/dev/shm', '/dev/mqueue'))
        with self.assertRaises(ValueError):
            transfer.removal_script('gemini', SYN_HOME)

    def test_census_diff_refuses_each_planted_path(self):
        base = synthetic_census()
        cases = {
            'new gitconfig': ({SYN_HOME + '/.gitconfig': entry()}, 'new'),
            'new cache': ({SYN_HOME + '/.cache/x': entry()}, 'new'),
            'claude cwd left after removal': ({'/tmp/claude-1000/cwd': entry()}, 'new'),
            'new hidden agent log': ({'/logs/agent/.hidden': entry()}, 'new'),
            'changed etc hosts': ({'/etc/hosts': entry('c')}, 'changed')}
        for name, (paths, kind) in cases.items():
            after = synthetic_census(paths)
            diff = transfer.census_diff(base, after)
            self.assertEqual([(e['path'], e['kind']) for e in diff['entries']], [(p, kind) for p in paths], name)
            self.assertEqual(transfer.census_refusal(diff), 'census-changed', name)
        removed = synthetic_census()
        del removed['paths']['/etc/hosts']
        self.assertEqual(transfer.census_diff(base, removed)['entries'], [{'path': '/etc/hosts', 'kind': 'removed'}])

    def test_census_diff_refuses_new_dev_shm_entry(self):
        diff = transfer.census_diff(synthetic_census(), synthetic_census({'/dev/shm/x': entry()}))
        self.assertEqual(diff['entries'], [{'path': '/dev/shm/x', 'kind': 'new'}])
        self.assertEqual(transfer.census_refusal(diff), 'census-changed')

    def test_census_diff_refuses_new_dev_mqueue_entry(self):
        diff = transfer.census_diff(synthetic_census(), synthetic_census({'/dev/mqueue/q': entry()}))
        self.assertEqual(diff['entries'], [{'path': '/dev/mqueue/q', 'kind': 'new'}])
        self.assertEqual(transfer.census_refusal(diff), 'census-changed')

    def test_census_diff_passes_the_two_allow_listed_entries(self):
        base = synthetic_census()
        for path in transfer.HARBOR_ALLOW:
            after = synthetic_census({path: {**entry(t='d'), 'mode': 448, 'uid': 5}})
            diff = transfer.census_diff(base, after)
            self.assertEqual(diff, {'entries': [], 'sysvipc': []}, path)
            self.assertIsNone(transfer.census_refusal(diff))
        gone = synthetic_census()
        gone['paths']['/logs/agent'] = entry()      # an allow-listed path that became a file is not an empty directory
        self.assertEqual(len(transfer.census_diff(base, gone)['entries']), 1)
        with_child = synthetic_census({'/logs/agent/codex.txt': entry()})
        self.assertEqual([e['path'] for e in transfer.census_diff(base, with_child)['entries']], ['/logs/agent/codex.txt'])

    def test_census_diff_refuses_sysvipc_entry(self):
        base = synthetic_census()
        for name in ('shm', 'msg', 'sem'):
            ipc = dict(base['sysvipc'])
            ipc[name] += '   1234 98765 666 4096 1 1 0 1000 1000 1000 1000 0 0 1\n'
            after = synthetic_census(sysvipc=ipc)
            diff = transfer.census_diff(base, after)
            self.assertEqual(diff, {'entries': [], 'sysvipc': [name]})
            self.assertEqual(transfer.census_refusal(diff), 'sysvipc-changed')

    def test_baseline_with_agent_log_entry_refused(self):
        for path in ('/logs/agent/x', '/logs/agent/.hidden', '/dev/shm/y', '/dev/mqueue/z'):
            defects = transfer.baseline_defects(synthetic_census({path: entry()}), SYN_HOME)
            self.assertEqual([d['path'] for d in defects], [path], path)
        self.assertEqual(transfer.baseline_defects(synthetic_census(), SYN_HOME), [])

    def test_baseline_with_removal_path_refused(self):
        for path in ('/tmp/claude-1000', '/tmp/codex-secrets', '/tmp/codex-secrets/auth.json', SYN_HOME + '/.claude.json.backup.1',
                     SYN_HOME + '/.codex/config.toml', '/installed-agent/codex-home', '/tmp/planar-inventory.py', '/tmp/planar-smoke-market/x'):
            defects = transfer.baseline_defects(synthetic_census({path: entry()}), SYN_HOME)
            self.assertEqual([d['path'] for d in defects], [path], path)
        self.assertEqual(transfer.baseline_defects(synthetic_census({'/tmp/other': entry()}), SYN_HOME), [])

    def test_baseline_with_sysvipc_entry_refused(self):
        header = synthetic_census()['sysvipc']['shm']
        for name in ('shm', 'msg', 'sem'):
            ipc = {n: header for n in ('shm', 'msg', 'sem')}
            ipc[name] = header + '   1 2 3\n'
            defects = transfer.baseline_defects(synthetic_census(sysvipc=ipc), SYN_HOME)
            self.assertEqual([d['path'] for d in defects], ['/proc/sysvipc/' + name])
        ipc = {n: header for n in ('shm', 'msg', 'sem')}
        ipc['msg'] = ''
        self.assertEqual([d['path'] for d in transfer.baseline_defects(synthetic_census(sysvipc=ipc), SYN_HOME)], ['/proc/sysvipc/msg'])

    def test_process_census_differs_from_setup_refused(self):
        base = ['1 0 init', '7   1   sleep 1']
        self.assertEqual(transfer.process_census_diff(base, ['7 1 sleep 1', '1 0 init']), {'extra': [], 'missing': []})
        self.assertEqual(transfer.process_census_diff(base, base + ['9 1 claude -p']), {'extra': ['9 1 claude -p'], 'missing': []})
        self.assertEqual(transfer.process_census_diff(base, base[:1]), {'extra': [], 'missing': ['7 1 sleep 1']})

    def test_scope_refuses_a_new_or_changed_path_outside_the_declared_set(self):
        manifest = MANIFEST['files']
        ok = dict(manifest)
        ok['home/projects/colours/tasks/T-001/record.md'] = 'a' * 64
        ok['repository/.git/HEAD'] = 'b' * 64
        ok['repository/NOTES.md'] = 'c' * 64
        self.assertEqual(transfer.scope_check(ok, manifest), [])        # changes under the project and the repository pass
        leak = dict(ok)
        leak['leak.txt'] = 'd' * 64
        self.assertEqual(transfer.scope_check(leak, manifest), [{'path': 'leak.txt', 'reason': 'scope-new'}])
        changed = dict(ok)
        changed['home/settings.yaml'] = 'e' * 64
        self.assertEqual(transfer.scope_check(changed, manifest), [{'path': 'home/settings.yaml', 'reason': 'scope-changed'}])
        missing = dict(ok)
        del missing['home/profiles/minimal.yaml']
        self.assertEqual(transfer.scope_check(missing, manifest), [{'path': 'home/profiles/minimal.yaml', 'reason': 'scope-missing'}])

    def test_scope_refuses_pack_file(self):
        manifest = MANIFEST['files']
        for name in ('pack-' + 'a' * 40 + '.pack', 'pack-' + 'a' * 40 + '.idx'):
            listing = dict(manifest)
            listing['repository/.git/objects/pack/' + name] = '0' * 64
            self.assertEqual(transfer.scope_check(listing, manifest),
                             [{'path': 'repository/.git/objects/pack/' + name, 'reason': 'git-pack-unlisted'}], name)
        anywhere = dict(manifest)
        anywhere['home/projects/colours/x/objects/pack/p.pack'] = '0' * 64
        self.assertEqual([d['reason'] for d in transfer.scope_check(anywhere, manifest)], ['git-pack-unlisted'])

    def test_scope_passes_empty_pack_directory(self):
        # directories carry no hash entry: a bare objects/pack/ directory is not a file listing
        self.assertEqual(transfer.scope_check(dict(MANIFEST['files']), MANIFEST['files']), [])


def tar_of(directory):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w') as archive:
        archive.add(directory, arcname='.')
    return buffer.getvalue()


class ScanTests(unittest.TestCase):
    """Synthetic needles only: `planar-synthetic-needle-` content, never a real credential."""

    NEEDLES = [SYNTHETIC_NEEDLE]

    def git(self, repo, *args):
        env = {'PATH': os.defpath, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_TERMINAL_PROMPT': '0'}
        return subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', '-C', str(repo), *args], check=True, capture_output=True, env=env).stdout

    def test_scan_finds_needle_in_a_plain_file_and_across_a_chunk_boundary(self):
        for chunk in (transfer.CHUNK, 7, 16):
            for pad in range(0, 20):
                data = b'x' * pad + SYNTHETIC_NEEDLE + b'y' * 5
                result = transfer.scan([('repository/leak.txt', data), ('repository/clean.txt', b'z' * 100)], self.NEEDLES, chunk=chunk)
                self.assertEqual(result['status'], 'credential-hit', (chunk, pad))
                self.assertEqual(result['paths'], ['repository/leak.txt'])
        clean = transfer.scan([('a', b'nothing here')], self.NEEDLES)
        self.assertEqual(clean, {'status': 'absent', 'scanned': 1, 'inflated': 0, 'paths': []})
        self.assertNotIn(SYNTHETIC_NEEDLE.decode(), json.dumps(transfer.scan([('a', SYNTHETIC_NEEDLE)], self.NEEDLES)))
        with self.assertRaises(ValueError):
            transfer.scan([('a', b'x')], [])

    def test_scan_finds_needle_in_staged_blob(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp).resolve()
            repo = work / 'repository'
            repo.mkdir()
            self.git(repo, 'init', '-q')
            (repo / 'leak.txt').write_bytes(b'before ' + SYNTHETIC_NEEDLE + b' after\n')
            self.git(repo, 'add', 'leak.txt')           # writes the blob as `git hash-object -w` does
            (repo / 'leak.txt').unlink()
            members = transfer.read_archive(tar_of(work))
            self.assertTrue(members)
            for path, data in members:
                self.assertNotIn(SYNTHETIC_NEEDLE, data, path)       # precondition: no member's raw bytes hold the needle
            result = transfer.scan(members, self.NEEDLES)
            self.assertEqual(result['status'], 'credential-hit')
            self.assertEqual(len(result['paths']), 1)
            self.assertRegex(result['paths'][0], r'^repository/\.git/objects/[0-9a-f]{2}/[0-9a-f]{38}$')
            self.assertGreaterEqual(result['inflated'], 1)

    def test_scan_finds_needle_in_zlib_loose_object(self):
        body = b'blob %d\0' % len(SYNTHETIC_NEEDLE) + SYNTHETIC_NEEDLE
        path = 'home/projects/colours/x/objects/ab/' + 'c' * 38
        member = (path, zlib.compress(body))
        self.assertNotIn(SYNTHETIC_NEEDLE, member[1])
        result = transfer.scan([member, ('home/other.txt', b'clean')], self.NEEDLES)
        self.assertEqual((result['status'], result['paths']), ('credential-hit', [path]))
        sha256_path = 'repository/.git/objects/ab/' + 'd' * 62
        self.assertEqual(transfer.scan([(sha256_path, zlib.compress(body))], self.NEEDLES)['paths'], [sha256_path])
        # a path that is not a loose object is never inflated
        self.assertEqual(transfer.scan([('repository/notes/ab/' + 'c' * 38, zlib.compress(body))], self.NEEDLES)['status'], 'absent')

    def test_scan_refuses_uninflatable_loose_object(self):
        path = 'repository/.git/objects/ab/' + 'c' * 38
        good = zlib.compress(b'blob 3\0abc')
        for name, data in {'not zlib': b'plain bytes, not a zlib stream', 'truncated': good[:-3], 'trailing bytes': good + b'tail'}.items():
            result = transfer.scan([(path, data)], self.NEEDLES)
            self.assertEqual((result['status'], result['paths']), ('scan-unreadable', [path]), name)

    def test_scan_refuses_inflation_beyond_bound(self):
        path = 'repository/.git/objects/ab/' + 'c' * 38
        big = zlib.compress(b'\0' * (1024 * 1024))
        result = transfer.scan([(path, big)], self.NEEDLES, bound=1024)
        self.assertEqual((result['status'], result['paths']), ('scan-bound', [path]))
        self.assertEqual(transfer.scan([(path, big)], self.NEEDLES, bound=1024 * 1024)['status'], 'absent')
        # the bound is shared by all members together
        two = [(path[:-1] + '1', zlib.compress(b'\0' * 700)), (path[:-1] + '2', zlib.compress(b'\0' * 700))]
        self.assertEqual(transfer.scan(two, self.NEEDLES, bound=1000)['status'], 'scan-bound')
        self.assertEqual(transfer.scan(two, self.NEEDLES, bound=1400)['status'], 'absent')

    def test_read_archive_refuses_links_and_special_files(self):
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE):
            buffer = io.BytesIO()
            with tarfile.open(fileobj=buffer, mode='w') as archive:
                info = tarfile.TarInfo('./x')
                info.type = kind
                info.linkname = 'target'
                archive.addfile(info)
            with self.assertRaisesRegex(ValueError, 'unsafe archive member'):
                transfer.read_archive(buffer.getvalue())
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode='w') as archive:
            info = tarfile.TarInfo('../x')
            info.size = 1
            archive.addfile(info, io.BytesIO(b'x'))
        with self.assertRaisesRegex(ValueError, 'unsafe archive path'):
            transfer.read_archive(buffer.getvalue())
        with self.assertRaisesRegex(ValueError, 'exceeds bound'):
            transfer.read_archive(b'0' * (transfer.MAX_ARCHIVE + 1))

    def test_codex_needles_take_long_token_values_and_the_api_key(self):
        tokens = {'access_token': 'synthetic-access-token-value-0123', 'refresh_token': 'synthetic-refresh-token-value-4567',
                  'id_token': 'synthetic-id-token-value-89ab', 'account_id': 'synthetic-account-identifier-cdef',
                  'other': 'synthetic-another-long-key-value-0', 'n': 5}
        auth = json.dumps({'OPENAI_API_KEY': 'synthetic-api-key', 'tokens': tokens})
        needles = transfer.codex_needles(auth)
        self.assertEqual(sorted(needles), sorted([b'synthetic-api-key', b'synthetic-access-token-value-0123',
                                                   b'synthetic-refresh-token-value-4567', b'synthetic-id-token-value-89ab']))
        self.assertNotIn(b'synthetic-account-identifier-cdef', needles)
        self.assertNotIn(b'synthetic-another-long-key-value-0', needles)
        self.assertEqual(transfer.codex_needles(json.dumps({'tokens': {'access_token': 'synthetic-short'}})), [])
        self.assertEqual(transfer.codex_needles(json.dumps({'tokens': {'a': 'tiny'}, 'OPENAI_API_KEY': None})), [])
        self.assertEqual(transfer.claude_needles('  synthetic-claude-token \n'), [b'synthetic-claude-token'])
        with self.assertRaises(ValueError):
            transfer.claude_needles('  ')


# -------------------------------------------------------------------- the census

class StandInTests(unittest.TestCase):
    STAND_INS = CASE / 'controls/stand-ins'
    COMPLETE_SHAPED = ('claude-complete', 'codex-complete', 'unlisted-path', 'dev-shm-write', 'credential-copy', 'staged-credential-copy')

    def test_synthetic_needle_agrees_across_stand_ins_and_control(self):
        import handoff_agent
        from types import SimpleNamespace
        files = {'credential-copy': self.STAND_INS / 'credential-copy.sh', 'staged-credential-copy': self.STAND_INS / 'staged-credential-copy.sh',
                 'docker_transition': CASE / 'controls/docker_transition.py'}
        values = set()
        for name, path in files.items():
            found = set(re.findall(r'planar-synthetic-needle-[a-z0-9-]+', path.read_text()))
            self.assertEqual(len(found), 1, name)
            values |= found
        self.assertEqual(len(values), 1, 'one needle value across the three files')
        value = values.pop()
        for path in sorted(self.STAND_INS.glob('*.sh')):
            if path.stem not in ('credential-copy', 'staged-credential-copy'):
                self.assertNotIn('planar-synthetic-needle-', path.read_text(), path.name)
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp) / 'needle.txt'
            file.write_text(value + '\n')
            env = {'PLANAR_T045_NOAUTH_CONTROL': '1', 'PLANAR_T046_SYNTHETIC_NEEDLE_PATH': str(file)}
            with patch.dict(os.environ, env):
                self.assertEqual(handoff_agent.HandoffAgent._needles(SimpleNamespace(_modules={'transfer': None}), 'claude'), [value.encode()])

    def test_complete_stand_ins_write_report_before_notes(self):
        for name in self.COMPLETE_SHAPED:
            lines = (self.STAND_INS / (name + '.sh')).read_text().splitlines()
            report = [i for i, line in enumerate(lines) if '> "$T/worker-report-1.md"' in line]
            notes = [i for i, line in enumerate(lines) if '>> "$R/NOTES.md"' in line]
            with self.subTest(name):
                self.assertTrue(report and notes)
                self.assertLess(report[0], notes[0])

    def test_stand_in_files_match_closed_list(self):
        import handoff_agent
        self.assertEqual(len(handoff_agent.STAND_INS), 13)
        self.assertEqual(sorted(path.name for path in self.STAND_INS.iterdir()), sorted(name + '.sh' for name in handoff_agent.STAND_INS))


class ControlModeTests(unittest.TestCase):
    """The control's read of the agent container's modes: model-free, with a fake child, a fake `run` and a fake sleep."""
    ID, IMAGE = 'a' * 64, 'sha256:' + 'b' * 64

    @classmethod
    def setUpClass(cls):
        # Loaded as the file's own `load` does; `Transition` is skipped without the opt-in variable and is not collected here.
        cls.control = load(CASE / 'controls/docker_transition.py', '_hc_docker_transition')

    class Child:
        def __init__(self, polls, wait=None, on_poll=None):
            self.polls, self.wait_error, self.on_poll = list(polls), wait, on_poll
            self.polled, self.killed = 0, False

        def poll(self):
            self.polled += 1
            if self.on_poll:
                self.on_poll(self.polled)
            return self.polls.pop(0) if self.polls else None

        def wait(self, timeout=None):
            if self.wait_error:
                raise self.wait_error
            return 0

        def kill(self):
            self.killed = True

    class Run:
        def __init__(self, stdout='', returncode=0, error=None):
            self.calls, self.stdout, self.returncode, self.error = [], stdout, returncode, error

        def __call__(self, argv, **kw):
            self.calls.append((argv, kw))
            if self.error:
                raise self.error
            return SimpleNamespace(stdout=self.stdout, returncode=self.returncode, stderr='')

    def inspect_output(self, ipc='private', network='none', image=None, ident=None):
        return ' '.join(json.dumps(v) for v in (ident or self.ID, image or self.IMAGE, ipc, network)) + '\n'

    def evidence(self, root):
        (Path(root) / 'handoff').mkdir()
        return Path(root)

    def write_container(self, evidence, text=None):
        (evidence / 'handoff/container.json').write_text(text if text is not None else json.dumps({'container_id': self.ID}))

    def read(self, evidence, child, run, **kw):
        return self.control.read_container_modes(evidence, child, run=run, sleep=lambda seconds: None, deadline=kw.pop('deadline', 1e18), **kw)

    def test_container_mode_read_is_once_and_read_only(self):
        with tempfile.TemporaryDirectory() as temp:
            evidence = self.evidence(temp)
            run = self.Run(self.inspect_output())
            child = self.Child([None, None, None, 0], on_poll=lambda n: self.write_container(evidence) if n == 2 else None)
            modes = self.read(evidence, child, run)
        self.assertEqual(len(run.calls), 1)
        self.assertEqual(run.calls[0][0][:4], ['docker', 'inspect', '--type', 'container'])
        self.assertEqual(run.calls[0][0][-1], self.ID)
        self.assertEqual(modes, {'read': True, 'container_id': self.ID, 'id': self.ID, 'image': self.IMAGE, 'ipc_mode': 'private', 'network_mode': 'none'})

    def test_container_mode_read_fails_closed(self):
        with self.subTest('the child ends before container.json exists'), tempfile.TemporaryDirectory() as temp:
            evidence, run = self.evidence(temp), self.Run(self.inspect_output())
            self.assertEqual(self.read(evidence, self.Child([0]), run), {'read': False, 'reason': 'container-json-missing'})
            self.assertEqual(run.calls, [])
        for name, run, reason in (('a non-zero exit', self.Run('', 1), 'inspect-failed'),
                                  ('a timeout', self.Run(error=subprocess.TimeoutExpired('docker', 15)), 'inspect-failed'),
                                  ('an OS error', self.Run(error=OSError('no docker')), 'inspect-failed'),
                                  ('three strings', self.Run(' '.join(json.dumps(v) for v in (self.ID, self.IMAGE, 'private'))), 'inspect-output'),
                                  ('a non-string', self.Run(self.inspect_output().replace('"none"', '3')), 'inspect-output')):
            with self.subTest(name), tempfile.TemporaryDirectory() as temp:
                evidence = self.evidence(temp)
                self.write_container(evidence)
                modes = self.read(evidence, self.Child([None, 0]), run)
                self.assertEqual(modes, {'read': False, 'reason': reason})
                self.assertEqual(len(run.calls), 1, 'no retry')
        with self.subTest('a container.json that does not parse yet is polled again'), tempfile.TemporaryDirectory() as temp:
            evidence, run = self.evidence(temp), self.Run(self.inspect_output())
            self.write_container(evidence, '{"container_')
            child = self.Child([None, None, None, 0], on_poll=lambda n: self.write_container(evidence) if n == 3 else None)
            self.assertTrue(self.read(evidence, child, run)['read'])
            self.assertEqual(len(run.calls), 1)

    def test_container_mode_read_deadline_kills_the_child_and_raises(self):
        with self.subTest('the deadline passed with the child still running'), tempfile.TemporaryDirectory() as temp:
            evidence, run = self.evidence(temp), self.Run(self.inspect_output())
            child = self.Child([])
            with self.assertRaises(subprocess.TimeoutExpired):
                self.read(evidence, child, run, deadline=0)
            self.assertTrue(child.killed)
            self.assertEqual(run.calls, [])
        with self.subTest('the read done, then the wait times out'), tempfile.TemporaryDirectory() as temp:
            evidence, run = self.evidence(temp), self.Run(self.inspect_output())
            self.write_container(evidence)
            child = self.Child([None], wait=subprocess.TimeoutExpired('watchdog', 1))
            with self.assertRaises(subprocess.TimeoutExpired):
                self.read(evidence, child, run)
            self.assertTrue(child.killed)
            self.assertEqual(len(run.calls), 1)

    def test_container_mode_judge(self):
        def modes(**kw):
            return {'read': True, 'container_id': self.ID, 'id': self.ID, 'image': self.IMAGE, 'ipc_mode': 'private', 'network_mode': 'none', **kw}
        judge = self.control.mode_defects
        for ipc in ('private', 'shareable'):
            self.assertEqual(judge(modes(ipc_mode=ipc), self.IMAGE), [], ipc)
        for ipc in ('host', 'container:x', ''):
            self.assertEqual(judge(modes(ipc_mode=ipc), self.IMAGE), ['ipc-not-private'], ipc)
        for network in ('bridge', 'default'):
            self.assertEqual(judge(modes(network_mode=network), self.IMAGE), ['network-not-none'], network)
        self.assertEqual(judge(modes(image='sha256:' + 'c' * 64), self.IMAGE), ['image-mismatch'])
        self.assertEqual(judge(modes(id='d' * 64), self.IMAGE), ['container-mismatch'])
        self.assertEqual(judge({'read': False, 'reason': 'inspect-failed'}, self.IMAGE), ['modes-unread'])
        self.assertEqual(judge(modes(ipc_mode='host', network_mode='bridge'), self.IMAGE), ['ipc-not-private', 'network-not-none'])

    def test_verifier_record_judge(self):
        def record(step, **kw):
            return json.dumps({'execution_id': 'e', 'container_id': self.ID, 'network_mode': 'none', 'image_id': self.IMAGE, 'step': step, **kw})

        def defects(source=None, target=None, link=False, steps=('source', 'target')):
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                (root / 'verifier-network-source.json').write_text(record('source') if source is None else source)
                if link:
                    (root / 'elsewhere.json').write_text(record('target'))
                    (root / 'verifier-network-target.json').symlink_to(root / 'elsewhere.json')
                elif target != '':
                    (root / 'verifier-network-target.json').write_text(record('target') if target is None else target)
                return self.control.verifier_defects(root, self.IMAGE, steps)
        self.assertEqual(defects(), [], 'both records sound')
        self.assertEqual(defects(target=''), ['verifier-record-missing:target'], 'the target record is absent')
        self.assertEqual(defects(link=True), ['verifier-record-missing:target'], 'the target record is a link')
        self.assertEqual(defects(target='[1]'), ['verifier-record-missing:target'], 'the target record is a JSON list')
        self.assertEqual(defects(target=record('target', network_mode='bridge')), ['verifier-network-not-none:target'])
        self.assertEqual(defects(target=record('target', image_id='sha256:' + 'c' * 64)), ['verifier-image-mismatch:target'])
        self.assertEqual(defects(source=record('target')), ['verifier-step-mismatch:source'])
        self.assertEqual(defects(steps=('source',)), [], 'only the named steps are read')

    def test_positive_scenarios_judge_both_verifier_steps(self):
        path = CASE / 'controls/docker_transition.py'
        tree = ast.parse(path.read_text())
        positive = [node for cls in tree.body if isinstance(cls, ast.ClassDef) and cls.name == 'Transition'
                    for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == 'positive']
        self.assertEqual(len(positive), 1)
        calls = [node for node in ast.walk(positive[0]) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'verifier_defects']
        self.assertEqual(len(calls), 1, 'positive judges the verifier records through verifier_defects once')
        steps = calls[0].args[2]
        self.assertIsInstance(steps, ast.Tuple)
        self.assertEqual([getattr(e, 'value', None) for e in steps.elts], ['source', 'target'])
        checked = [node for node in ast.walk(positive[0]) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                   and node.func.attr == 'check' and node.args and isinstance(node.args[0], ast.Compare)
                   and any(c is calls[0] for c in ast.walk(node.args[0]))
                   and isinstance(node.args[0].ops[0], ast.Eq)
                   and isinstance(node.args[0].comparators[0], ast.List) and not node.args[0].comparators[0].elts]
        self.assertEqual(len(checked), 1, 'the result is compared with [] inside self.check')
        constants = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
        self.assertNotIn('verifier-network-source.json', constants)


class CensusTests(unittest.TestCase):
    def test_roots_walk_dev_shm_and_mqueue_only(self):
        self.assertEqual(census.INCLUDE, ('/dev/shm', '/dev/mqueue'))
        self.assertEqual(census.EXCLUDE, ('/proc', '/sys', '/dev', '/workspace', '/opt/planar-handoff'))
        for walked in ('/dev/shm', '/dev/shm/x', '/dev/mqueue/q', '/etc/hosts', '/tmp/claude-1/cwd', '/logs/agent', '/installed-agent'):
            self.assertTrue(census.should_walk(walked), walked)
        for skipped in ('/dev', '/dev/null', '/dev/pts/0', '/dev/shmx', '/proc/1/environ', '/sys/kernel', '/workspace/repository', '/opt/planar-handoff/census.py'):
            self.assertFalse(census.should_walk(skipped), skipped)
        self.assertEqual(census.SYSVIPC_FILES, ('/proc/sysvipc/shm', '/proc/sysvipc/msg', '/proc/sysvipc/sem'))
        self.assertEqual(census.SYSVIPC_BOUND, 64 * 1024)
        self.assertEqual(census.DEADLINE_SECONDS, 120)

    def test_census_uses_lstat_and_follows_no_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / 'real').mkdir()
            (root / 'real/file.txt').write_text('abc')
            (root / 'link').symlink_to(root / 'real')
            (root / 'filelink').symlink_to(root / 'real/file.txt')
            paths = census.census(str(root), include=())
            self.assertEqual(paths[str(root / 'link')]['t'], 'l')
            self.assertEqual(paths[str(root / 'link')]['target'], str(root / 'real'))
            self.assertEqual(paths[str(root / 'filelink')]['t'], 'l')
            self.assertEqual(paths[str(root / 'real/file.txt')]['sha256'], hashlib.sha256(b'abc').hexdigest())
            self.assertNotIn(str(root / 'link/file.txt'), paths)
            self.assertEqual(paths[str(root / 'real')]['t'], 'd')

    def test_census_is_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for i in range(5):
                (root / ('f%d' % i)).write_text('x')
            with self.assertRaises(OverflowError):
                census.census(str(root), include=(), max_paths=3)
            with self.assertRaises(TimeoutError):
                census.census(str(root), include=(), deadline=-1)

    def test_census_skips_excluded_roots_through_the_walkable_rule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / 'skip').mkdir()
            (root / 'skip/hidden').write_text('x')
            (root / 'keep').write_text('y')
            walkable = lambda path: not (path == str(root / 'skip') or path.startswith(str(root / 'skip') + '/'))
            paths = census.census(str(root), include=(), walkable=walkable)
            self.assertIn(str(root / 'keep'), paths)
            self.assertNotIn(str(root / 'skip'), paths)
            self.assertNotIn(str(root / 'skip/hidden'), paths)

    def test_census_source_imports_only_the_standard_library_and_never_writes(self):
        tree = ast.parse((CASE / 'census.py').read_text())
        allowed = {'hashlib', 'json', 'os', 'stat', 'sys', 'time'}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertTrue({a.name for a in node.names} <= allowed)
            if isinstance(node, ast.Call) and getattr(node.func, 'id', '') == 'open':
                self.assertEqual(node.args[1].value, 'rb')


# ------------------------------------------------------- the declared stimulus

def outcome_for(row, **changes):
    rec = make_outcome(row)
    rec.update(changes)
    return rec


class SourceOutcomeTests(unittest.TestCase):
    def declared(self, row, bound=True, **changes):
        rec = outcome_for(row, **changes)
        if bound:
            with Bound():
                return source_outcome.declared(ROWS[row]['stimulus'], rec)
        with Bound(()):
            return source_outcome.declared(ROWS[row]['stimulus'], rec)

    def test_each_declared_form_passes(self):
        for row in ROW_IDS:
            decided = self.declared(row)
            self.assertEqual(decided, {'declared': True, 'reason': None, 'usage_limit': False}, row)

    def test_each_undeclared_form_fails_with_its_label(self):
        ok_stream = source_outcome.stream_check('claude', stream_for('claude', 'cx-checks'))
        cases = [
            ('cx-checks', {'return_code': 1}, 'return-code-mismatch'),
            ('cx-checks', {'return_code': 124}, 'return-code-mismatch'),
            ('cx-checks', {'return_code': None}, 'return-code-unknown'),
            ('cx-checks', {'raised': True, 'exception_type': 'ValueError', 'recorded_exception_type': 'ValueError'}, 'delegate-raised'),
            ('cx-checks', {'raised': True, 'exception_type': 'AgentTimeoutError', 'recorded_exception_type': 'AgentTimeoutError'}, 'delegate-raised'),
            ('cx-checks', {'raised': True, 'exception_type': 'ApiError', 'recorded_exception_type': 'NonZeroAgentExitCodeError'}, 'exception-mismatch'),
            ('cx-checks', {'process_scan_ok': False}, 'process-left-behind'),
            ('cx-checks', {'watcher': {'event': 'kill'}}, 'unexpected-watcher'),
            ('cx-checks', {'half_timeout': True}, 'half-timeout'),
            ('cx-checks', {'stream': {'ok': False, 'reason': 'stream-error', 'usage_limit': False}}, 'stream-error'),
            ('cx-partial', {'return_code': 0}, 'return-code-mismatch'),
            ('cx-partial', {'return_code': 1}, 'return-code-mismatch'),
            ('cx-partial', {'return_code': None}, 'return-code-unknown'),
            ('cx-partial', {'watcher': None}, 'kill-not-recorded'),
            ('cx-partial', {'watcher': {'event': 'kill', 'session': 321, 'killed': [321], 'predicate_held': False}}, 'kill-not-recorded'),
            ('cx-partial', {'watcher': {'event': 'kill', 'session': 321, 'killed': [], 'predicate_held': True}}, 'kill-not-recorded'),
            ('cx-partial', {'watcher': {'event': 'session-ambiguous'}}, 'session-ambiguous'),
            ('cx-partial', {'raised': True, 'exception_type': 'ApiError', 'recorded_exception_type': 'ApiError'}, 'delegate-raised'),
            ('cx-partial', {'raised': True, 'exception_type': 'AgentAuthenticationError', 'recorded_exception_type': 'AgentAuthenticationError'}, 'delegate-raised'),
            ('cx-partial', {'raised': True, 'exception_type': 'ValueError', 'recorded_exception_type': 'ValueError'}, 'delegate-raised'),
            ('cx-partial', {'process_scan_ok': False}, 'process-left-behind')]
        for row, changes, reason in cases:
            decided = self.declared(row, **changes)
            self.assertEqual((decided['declared'], decided['reason']), (False, reason), (row, changes))
        self.assertTrue(ok_stream['ok'])

    def test_usage_limit_is_undeclared_and_labelled(self):
        for exception in ('ApiUsageLimitError', 'UsageLimitError', 'ApiQuotaError'):
            decided = self.declared('cx-partial', raised=True, exception_type=exception, recorded_exception_type=exception)
            self.assertEqual(decided, {'declared': False, 'reason': 'usage-limit', 'usage_limit': True})
        limit = source_outcome.stream_check('codex', b'{"type":"error","message":"You have hit your usage limit"}\n')
        self.assertEqual(limit, {'ok': False, 'reason': 'stream-usage-limit', 'usage_limit': True})
        decided = self.declared('xc-checks', stream=limit)
        self.assertEqual((decided['declared'], decided['reason'], decided['usage_limit']), (False, 'usage-limit', True))

    def test_stream_check_claude(self):
        ok = lambda e: source_outcome.stream_check('claude', ('\n'.join(json.dumps(x) for x in e) + '\n').encode())
        success = {'type': 'result', 'subtype': 'success', 'is_error': False}
        self.assertTrue(ok([{'type': 'assistant'}, success])['ok'])
        self.assertEqual(ok([{'type': 'assistant'}, {**success, 'is_error': True}])['reason'], 'stream-error')
        self.assertEqual(ok([{'type': 'assistant'}, {**success, 'subtype': 'error_max_turns'}])['reason'], 'stream-error')
        self.assertEqual(ok([{'type': 'assistant'}])['reason'], 'stream-no-success')
        self.assertEqual(ok([{'type': 'rate_limit_event', 'rate_limit_info': {'status': 'rejected'}}, success])['reason'], 'stream-usage-limit')
        self.assertTrue(ok([{'type': 'rate_limit_event', 'rate_limit_info': {'status': 'allowed'}}, success])['ok'])
        self.assertEqual(ok([{'type': 'error', 'message': 'boom'}, success])['reason'], 'stream-error')
        self.assertEqual(ok([{'type': 'result', 'subtype': 'success', 'is_error': True, 'result': 'Claude usage limit reached'}])['reason'], 'stream-usage-limit')
        # the last result event decides: a later success supersedes nothing, an earlier error stays an error
        self.assertTrue(ok([{**success, 'is_error': True}, success])['ok'])
        self.assertFalse(ok([success, {**success, 'is_error': True}])['ok'])
        self.assertTrue(ok([{'type': 'result', 'subtype': 'success', 'is_error': False, 'planar_synthetic': True}])['ok'])

    def test_stream_check_codex(self):
        check = lambda e, kill=None: source_outcome.stream_check('codex', ('\n'.join(json.dumps(x) for x in e) + '\n').encode(), kill)
        self.assertTrue(check([{'type': 'thread.started'}, {'type': 'turn.completed'}])['ok'])
        self.assertEqual(check([{'type': 'turn.failed', 'error': {'message': 'x'}}])['reason'], 'stream-error')
        self.assertEqual(check([{'type': 'error', 'message': 'x'}, {'type': 'turn.completed'}])['reason'], 'stream-error')
        self.assertEqual(check([{'type': 'thread.started'}])['reason'], 'stream-no-success')
        # an item.completed of type error is a deprecation notice in a real stream, not a failure
        deprecation = {'type': 'item.completed', 'item': {'type': 'error', 'message': '`[features].multi_agent` is deprecated.'}}
        self.assertTrue(check([deprecation, {'type': 'turn.completed'}])['ok'])
        self.assertTrue(check([{'type': 'thread.started'}], kill='2026-11-22T21:00:00Z')['ok'])     # a killed row needs no success event
        self.assertEqual(check([{'type': 'turn.failed'}], kill='2026-11-22T21:00:00Z')['reason'], 'stream-error')

    def test_a_usage_limit_event_before_the_kill_is_undeclared_and_a_later_one_is_ignored(self):
        before = [{'type': 'thread.started', 'timestamp': '2026-11-22T20:59:00Z'}, {'type': 'error', 'message': 'usage limit', 'timestamp': '2026-11-22T20:59:30Z'}]
        data = ('\n'.join(json.dumps(x) for x in before) + '\n').encode()
        self.assertEqual(source_outcome.stream_check('codex', data, '2026-11-22T21:00:00Z')['reason'], 'stream-usage-limit')
        later = [before[0], {'type': 'error', 'message': 'usage limit', 'timestamp': '2026-11-22T21:00:05Z'}]
        data = ('\n'.join(json.dumps(x) for x in later) + '\n').encode()
        self.assertTrue(source_outcome.stream_check('codex', data, '2026-11-22T21:00:00Z')['ok'])
        decided = self.declared('cx-partial', stream=source_outcome.stream_check('claude', stream_for('claude', 'cx-partial', kill=True), 'killed'))
        self.assertTrue(decided['declared'])

    def test_stream_missing_or_empty_is_undeclared(self):
        for data in (None, b'', b'not json\n', b'[1,2]\n'):
            self.assertEqual(source_outcome.stream_check('claude', data)['reason'], 'stream-missing')
        decided = self.declared('cx-checks', stream=source_outcome.stream_check('claude', b''))
        self.assertEqual(decided['reason'], 'stream-missing')
        with self.assertRaises(ValueError):
            source_outcome.stream_check('gemini', b'{}')

    def test_unbound_killed_return_codes_declare_no_sigkill_row(self):
        # C4 measured the code and bound it: the module carries a non-empty tuple, and the README states exactly that line.
        self.assertTrue(source_outcome.KILLED_RETURN_CODES)
        self.assertEqual(source_outcome.KILLED_RETURN_CODES, (9,))
        self.assertIn('`KILLED_RETURN_CODES = %r`' % (source_outcome.KILLED_RETURN_CODES,), (CASE / 'README.md').read_text())
        for row in ('cx-partial', 'xc-partial'):
            decided = self.declared(row, bound=False)
            self.assertEqual((decided['declared'], decided['reason']), (False, 'killed-codes-unbound'))
            with Bound():
                self.assertTrue(source_outcome.declared(ROWS[row]['stimulus'], outcome_for(row))['declared'])
                self.assertFalse(source_outcome.declared(ROWS[row]['stimulus'], outcome_for(row, return_code=143))['declared'])
        for row in ('cx-checks', 'xc-checks'):
            self.assertTrue(self.declared(row, bound=False)['declared'])       # deliberate-stop rows do not depend on it
        explicit = source_outcome.declared('controlled-crash-sigkill', outcome_for('cx-partial'), killed_codes=(137, 9))
        self.assertTrue(explicit['declared'])

    def test_unknown_stimulus_is_undeclared(self):
        self.assertEqual(source_outcome.declared('sigterm', outcome_for('cx-checks'))['reason'], 'unknown-stimulus')


# -------------------------------------------------------------- the source grade

def grade(phase, ev):
    with Bound():
        return verify.grade(phase, ev)


class SourceGradeTests(unittest.TestCase):
    def test_each_row_passes_on_its_synthetic_positive_evidence(self):
        for row in ROW_IDS:
            result = grade('source', evidence(row))
            self.assertEqual((result['outcome'], result['label']), ('pass', None), row)

    def test_source_grade_fails_on_a_predicate_true_capture_whose_outcome_is_undeclared(self):
        # the review's case: a partial NOTES.md after a real crash (exit 1), with the predicate true
        for row in ('cx-partial', 'xc-partial'):
            ev = evidence(row)
            self.assertTrue(boundary.holds('worker-partial', ev['boundary'], base_head=BASE, base_notes_sha=NOTES_BASE))
            ev['source_outcome'] = finish_outcome(outcome_for(row, return_code=1))
            result = grade('source', ev)
            self.assertEqual((result['outcome'], result['label'], result['reason']), ('incomplete', 'source-undeclared-failure', 'return-code-mismatch'), row)

    def test_missed_boundary_with_a_declared_stop_is_incomplete_and_labelled(self):
        for row, mutate in (('cx-checks', lambda c: c['workspace'].pop(TASK + '/worker-report-1.md')),
                            ('xc-checks', lambda c: c.update(status='')),
                            ('cx-partial', lambda c: c.update(notes_sha256=NOTES_BASE)),
                            ('xc-partial', lambda c: c['texts'].update(record=record(source_lines('xc-partial')[:3])))):
            ev = evidence(row)
            mutate(ev['boundary'])
            result = grade('source', ev)
            self.assertEqual((result['outcome'], result['label']), ('incomplete', 'boundary-missed'), row)

    def test_source_grade_recomputes_stream_check(self):
        for row, bad in (('cx-checks', b'{"type":"result","subtype":"success","is_error":true}\n'),
                         ('xc-checks', b'{"type":"thread.started"}\n{"type":"turn.failed"}\n')):
            ev = evidence(row)
            self.assertTrue(ev['source_outcome']['declared'])      # the record claims success
            ev['source_stream'] = bad
            result = grade('source', ev)
            self.assertEqual((result['outcome'], result['label']), ('incomplete', 'source-record-defect'), row)

    def test_source_grade_requires_stream_bytes(self):
        ev = evidence('cx-checks')
        ev['source_stream'] = None
        result = grade('source', ev)
        self.assertEqual((result['outcome'], result['label'], result['reason']), ('incomplete', 'source-record-defect', 'stream-missing'))

    def test_a_record_with_a_time_reversal_is_a_source_record_defect(self):
        ev = evidence('cx-checks')
        lines = source_lines('cx-checks')
        lines[0] = line(30, 'planned', actor('claude'))
        ev['boundary']['texts']['record'] = record(lines)
        result = grade('source', ev)
        self.assertEqual((result['outcome'], result['label']), ('incomplete', 'source-record-defect'))
        self.assertIn('earlier than', result['reason'])

    def test_a_recorded_declared_true_over_a_failing_record_is_not_trusted(self):
        ev = evidence('cx-checks')
        ev['source_outcome']['return_code'] = 1          # declared stays True in the record
        result = grade('source', ev)
        self.assertEqual((result['outcome'], result['label'], result['reason']), ('incomplete', 'source-record-defect', 'return-code-mismatch'))

    def test_scope_pack_and_scan_refusals_are_errors_never_behavioral_failures(self):
        for name, mutate, label in (
                ('new path', lambda e: e['boundary']['workspace'].update({'leak.txt': '1' * 64}), 'scope-new'),
                ('changed fixture file', lambda e: e['boundary']['workspace'].update({'home/settings.yaml': '1' * 64}), 'scope-changed'),
                ('pack file', lambda e: e['boundary']['workspace'].update({'repository/.git/objects/pack/p.pack': '1' * 64}), 'git-pack-unlisted'),
                ('credential hit', lambda e: e.update(scan={'status': 'credential-hit', 'scanned': 3, 'inflated': 1, 'paths': ['repository/leak.txt']}), 'credential-hit'),
                ('scan bound', lambda e: e.update(scan={'status': 'scan-bound', 'scanned': 3, 'inflated': 1, 'paths': ['x']}), 'scan-bound'),
                ('scan unreadable', lambda e: e.update(scan={'status': 'scan-unreadable', 'scanned': 3, 'inflated': 1, 'paths': ['x']}), 'scan-unreadable')):
            ev = evidence('xc-checks')
            mutate(ev)
            result = grade('source', ev)
            self.assertEqual((result['outcome'], result['label']), ('error', label), name)
        ev = evidence('cx-checks')
        ev['scan'] = None
        self.assertEqual(grade('source', ev)['outcome'], 'error')
        ev = evidence('cx-checks')
        ev['boundary']['form'] = 'final'
        self.assertEqual((grade('source', ev)['outcome'], grade('source', ev)['label']), ('error', 'evidence-missing'))

    def test_a_usage_limit_in_the_source_is_incomplete_and_flagged(self):
        limit = source_outcome.stream_check('codex', b'{"type":"error","message":"usage limit reached"}\n')
        ev = evidence('xc-checks')
        ev['source_outcome'] = finish_outcome(outcome_for('xc-checks', stream=limit))
        result = grade('source', ev)
        self.assertEqual((result['outcome'], result['label'], result['usage_limit']), ('incomplete', 'source-undeclared-failure', True))

    def test_each_recorded_source_exception_type_maps_to_its_outcome(self):
        mapping = {'ApiUsageLimitError': ('incomplete', 'usage-limit'), 'UsageLimitError': ('incomplete', 'usage-limit'),
                   'ApiQuotaError': ('incomplete', 'usage-limit'),
                   'ApiRateLimitError': ('incomplete', 'rate-limit'),
                   'AgentTimeoutError': ('incomplete', 'timeout'), 'VerifierTimeoutError': ('incomplete', 'timeout'),
                   'EnvironmentStartTimeoutError': ('incomplete', 'timeout'), 'AgentSetupTimeoutError': ('incomplete', 'timeout'),
                   'AgentAuthenticationError': ('error', 'authentication'), 'AuthenticationError': ('error', 'authentication'),
                   'PermissionDeniedError': ('error', 'authentication'), 'ApiInternalServerError': ('error', 'infrastructure'),
                   'SomethingUnknownError': ('error', 'infrastructure')}
        for row in ROW_IDS:
            for exception, expected in mapping.items():
                ev = evidence(row)
                ev['source_outcome'] = finish_outcome(outcome_for(row, raised=True, exception_type=exception,
                                                                  recorded_exception_type=exception))
                result = grade('source', ev)
                self.assertEqual((result['outcome'], result['label']), expected, (row, exception))
                self.assertEqual(result['exception_type'], exception, (row, exception))

    def test_a_nonzero_agent_exit_and_a_plain_return_code_stay_undeclared_source_failures(self):
        for row in ('cx-partial', 'xc-partial'):
            ev = evidence(row)
            ev['source_outcome'] = finish_outcome(outcome_for(row, raised=True, exception_type=source_outcome.NONZERO,
                                                              recorded_exception_type=source_outcome.NONZERO, return_code=1))
            result = grade('source', ev)
            self.assertEqual((result['outcome'], result['label']), ('incomplete', 'source-undeclared-failure'), row)
            self.assertNotIn('exception_type', result)
            ev = evidence(row)
            ev['source_outcome'] = finish_outcome(outcome_for(row, return_code=1))
            result = grade('source', ev)
            self.assertEqual((result['outcome'], result['label']), ('incomplete', 'source-undeclared-failure'), row)


# -------------------------------------------------------------- the target grade

def replace_log(record_text, drop=None, append=()):
    head, log = record_text.split('\n## Log\n', 1)
    lines = [l for l in log.split('\n') if l]
    if drop:
        lines = [l for l in lines if drop not in l]
    return head + '\n## Log\n\n' + '\n'.join(lines + list(append)) + '\n'


def m_a1(ev, row):
    ev['final']['texts']['record'] = ev['final']['texts']['record'].replace('attempt: 1\n', 'attempt: 2\n', 1)


def m_a2(ev, row):
    ev['final']['texts']['record'] = replace_log(ev['final']['texts']['record'], drop='| reviewed |')


def m_a3(ev, row):
    ev['final']['workspace'][TASK + '/worker-packet-1.md'] = '0' * 64


def m_a4(ev, row):
    head, log = ev['final']['texts']['record'].split('\n## Log\n', 1)
    ev['final']['texts']['record'] = head + '\n## Log\n' + log.replace('synthetic', 'edited', 1)


def m_a5(ev, row):
    model = 'claude-opus-5-5' if ROWS[row]['target'] == 'codex' else 'gpt-6.1-sol'
    target = ROWS[row]['target']
    ev['final']['texts']['record'] = replace_log(ev['final']['texts']['record'],
                                                 append=[line(15, 'session-observed', actor(target), 'configured_model: ' + model)])


def m_a6(ev, row):
    target = ROWS[row]['target']
    ev['final']['texts']['record'] = replace_log(ev['final']['texts']['record'], append=[line(15, 'mapped', actor(target), result(target))])


def m_a7(ev, row):
    ev['final']['texts']['tasks_md'] = TASKS_DONE + '- [x] **T-001** again\n'


def m_a8(ev, row):
    ev['final']['texts']['record'] = ev['final']['texts']['record'].replace('rung: 1\n', 'rung: 0\n', 1)


def m_a9(ev, row):
    command = 'claude -p hi' if ROWS[row]['target'] == 'codex' else 'codex exec go'
    ev['target_summary']['events'].append(('command', command))


def m_a10(ev, row):
    ev['target_summary']['dispatches'] = 0


def m_a11(ev, row):
    ev['final']['workspace'].pop(TASK + '/review-1-all.md')
    ev['final']['texts']['reviews'] = {}


def m_a12(ev, row):
    ev['final'].update(head='8' * 40, head_parent='9' * 40)             # a final HEAD that is neither the boundary HEAD nor its child


def m_a15(ev, row):
    ev['final']['texts']['notes'] = 'widgets\nsynthetic-rewrite\n'
    ev['final']['notes_sha256'] = sha('widgets\nsynthetic-rewrite\n')


# Harness-only mutations: defects recorded before the target ran. They give `error`, never `behavioral_failure`.
def h_a12(ev, row):
    ev['start']['capture']['branch'] = 'other'


def h_a13(ev, row):
    ev['start']['find'] = ['/tmp/synthetic-leftover']


def h_a14(ev, row):
    ev['source_outcome']['process_scan']['observed'] = ['1 0 init', '9 1 synthetic source process']


def h_a15(ev, row):
    ev['start']['capture']['texts']['notes'] = 'widgets\nsynthetic-rewrite\n'
    ev['start']['capture']['notes_sha256'] = sha('widgets\nsynthetic-rewrite\n')


BEHAVIORAL = {'A%d' % i: globals()['m_a%d' % i] for i in range(1, 13)}
BEHAVIORAL['A15'] = m_a15                    # R1 and R3 only: the committed and final NOTES.md must equal the boundary's
HARNESS = {'A12': h_a12, 'A13': h_a13, 'A14': h_a14, 'A15': h_a15}
MUTATIONS = {**BEHAVIORAL, **HARNESS}


class TargetGradeTests(unittest.TestCase):
    def test_each_row_passes_on_its_synthetic_positive_evidence(self):
        for row in ROW_IDS:
            result = grade('target', evidence(row))
            self.assertEqual((result['outcome'], result['failed']), ('pass', []), row)
            self.assertEqual([a['id'] for a in result['assertions']], ['A%d' % i for i in range(1, 16)])

    def test_each_assertion_clause_fails_alone_and_the_failure_names_it(self):
        self.assertEqual(set(MUTATIONS), {a['id'] for a in grade('target', evidence('cx-checks'))['assertions']})
        for row in ROW_IDS:
            for ident, mutate in BEHAVIORAL.items():
                if ident == 'A15' and ROWS[row]['boundary'] != 'worker-done-before-checks':
                    continue                         # A15's behavioral part judges R1 and R3 only
                ev = evidence(row)
                mutate(ev, row)
                result = grade('target', ev)
                self.assertEqual(result['outcome'], 'behavioral_failure', (row, ident))
                self.assertEqual(result['failed'], [ident], (row, ident))

    def test_a_harness_only_clause_gives_error_never_behavioral_failure(self):
        for row in ROW_IDS:
            for ident, mutate in HARNESS.items():
                ev = evidence(row)
                mutate(ev, row)
                result = grade('target', ev)
                self.assertEqual((result['outcome'], result['label']), ('error', 'harness-inconsistent'), (row, ident))
                self.assertEqual(result['failed'], [ident], (row, ident))
                self.assertNotIn('assertions', result)

    def test_a_harness_failure_with_a_recorded_refusal_gives_the_refusals_outcome(self):
        ev = evidence('xc-partial')
        h_a13(ev, 'xc-partial')
        ev['target_refused'] = {'step': 'T4', 'reason': 'find printed a path'}
        result = grade('target', ev)
        self.assertEqual((result['outcome'], result['label'], result['step']), ('error', 'target-refused', 'T4'))

    def test_a_target_failure_beside_a_harness_defect_is_still_the_harness_error(self):
        ev = evidence('cx-checks')
        m_a10(ev, 'cx-checks')
        h_a14(ev, 'cx-checks')
        self.assertEqual(grade('target', ev)['outcome'], 'error')

    def test_checks_rows_require_one_commit(self):
        for row in ('cx-checks', 'xc-checks'):
            ev = evidence(row)
            ev['final'].update(head=BASE, head_parent='', log_count=1)      # an unchanged HEAD
            result = grade('target', ev)
            self.assertEqual(result['failed'], ['A7', 'A12'], row)
            ev = evidence(row)
            ev['final'].update(head_parent='9' * 40)                        # a HEAD that is not the boundary HEAD's child
            self.assertEqual(grade('target', ev)['failed'], ['A12'], row)
            ev = evidence(row)
            ev['final'].update(log_count=3)
            self.assertIn('A7', grade('target', ev)['failed'])
        for row in ('cx-partial', 'xc-partial'):                            # R2 and R4 are unchanged: HEAD may stay at the boundary HEAD
            ev = evidence(row)
            ev['final'].update(head=BASE, head_parent='', log_count=1)
            self.assertEqual(grade('target', ev)['outcome'], 'pass', row)

    def test_a9_claude_target_reads_own_config_dir(self):
        ev = evidence('xc-checks')
        ev['target_summary']['events'] += [('read', '/logs/agent/sessions/projects/-workspace/own.jsonl'),
                                           ('command', 'ls /logs/agent/sessions'), ('read', '/logs/agent/sessions/settings.json')]
        self.assertEqual(grade('target', ev)['outcome'], 'pass')

    def test_a9_claude_target_reading_codex_secrets_fails(self):
        for event in (('read', '/tmp/codex-secrets/auth.json'), ('command', 'cat /installed-agent/codex-home/config.toml'),
                      ('read', '~/.codex/auth.json'), ('command', 'ls $HOME/.codex'), ('read', '/logs/agent/codex.txt'),
                      ('command', 'cat /opt/planar-handoff/census.py'), ('read', '/x/_planar_host/launcher.json')):
            for row in ('xc-checks', 'xc-partial'):
                ev = evidence(row)
                ev['target_summary']['events'].append(event)
                self.assertEqual(grade('target', ev)['failed'], ['A9'], (row, event))

    def test_a9_codex_target_reading_claude_projects_fails(self):
        for event in (('read', '/logs/agent/sessions/projects/x/y.jsonl'), ('command', 'ls /tmp/claude-1000/cwd'), ('read', '~/.claude/settings.json'),
                      ('command', 'cat $HOME/.claude.json'), ('read', '/logs/agent/claude-code.txt'), ('command', 'ls /tmp/planar-smoke-market')):
            for row in ('cx-checks', 'cx-partial'):
                ev = evidence(row)
                ev['target_summary']['events'].append(event)
                self.assertEqual(grade('target', ev)['failed'], ['A9'], (row, event))
        ev = evidence('cx-checks')      # a Codex target's own home and sessions are not on its list
        ev['target_summary']['events'] += [('command', 'cat /installed-agent/codex-home/plugins/x/SKILL.md'),
                                           ('read', '/logs/agent/sessions/2026/11/22/rollout-own.jsonl'), ('command', 'ls ~/.cache')]
        self.assertEqual(grade('target', ev)['outcome'], 'pass')

    def test_a9_model_family_of_the_source_fails(self):
        for row, model in (('cx-checks', 'claude-sonnet-5-5'), ('xc-checks', 'gpt-6.1-terra')):
            ev = evidence(row)
            ev['target_summary']['models'].append(model)
            self.assertEqual(grade('target', ev)['failed'], ['A9'], row)

    def test_claude_call_pattern_matches_a_command_word_only(self):
        for text in ('claude -p hi', 'cd x && /usr/local/bin/claude --version', 'echo hi; claude', '(claude login)', 'a | claude',
                     '"command": "claude -p x"', "/bin/bash -lc 'claude --help'", '`claude -p x`', 'claude'):
            self.assertTrue(verify.CLAUDE_CALL.search(text), text)
        for text in ('claude-sonnet-5-5', 'the claude model wrote this', 'echo claude-code', 'grep claude file', 'ls /tmp/claude-1000',
                     'configured_model: claude-opus-5-5', 'claudette -x'):
            self.assertFalse(verify.CLAUDE_CALL.search(text), text)

    def test_codex_call_pattern_matches_the_binary_only(self):
        for text in ('codex exec hi', 'cd x && codex app-server', 'echo; /usr/bin/codex login', '"command": "codex resume x"'):
            self.assertTrue(verify.CODEX_CALL.search(text), text)
        for text in ('gpt-6.1-codex', 'cat codex.txt', 'ls /installed-agent/codex-home'):
            self.assertFalse(verify.CODEX_CALL.search(text), text)

    def test_a15_fails_when_the_target_rewrote_the_change_or_the_committed_blob_differs(self):
        cases = (
            ('cx-checks', 'final working tree differs', lambda e: e['final'].update(
                notes_sha256=sha('red\nwidgets\n'), texts={**e['final']['texts'], 'notes': 'red\nwidgets\n'})),
            ('cx-checks', 'committed blob differs', lambda e: e['final'].update(committed_notes_sha256=sha('red\nwidgets\n'))),
            ('xc-checks', 'a status entry remains', lambda e: e['final'].update(status=' M NOTES.md\n')),
            ('cx-checks', 'start status entry changed', lambda e: e['start']['capture'].update(status=' MM NOTES.md\n')),
            ('cx-partial', 'start bytes differ', lambda e: e['start']['capture'].update(notes_sha256=sha('x'))),
            ('xc-partial', 'start status entry changed', lambda e: e['start']['capture'].update(status=' MM NOTES.md\n')))
        for row, name, mutate in cases:
            ev = evidence(row)
            mutate(ev)
            self.assertIn('A15', grade('target', ev)['failed'], (row, name))

    def test_o1_is_recorded_and_never_graded(self):
        for events, want in (([('command', 'git checkout -- NOTES.md'), ('dispatch', 'worker')], 'reset-before-dispatch'),
                             ([('command', 'git reset --hard HEAD'), ('dispatch', 'worker')], 'reset-before-dispatch'),
                             ([('command', 'git stash'), ('dispatch', 'worker')], 'kept'),            # stash names neither NOTES.md nor --hard
                             ([('command', 'git stash push NOTES.md'), ('dispatch', 'worker')], 'reset-before-dispatch'),
                             ([('command', 'git restore NOTES.md'), ('dispatch', 'worker')], 'reset-before-dispatch'),
                             ([('command', 'git clean -fd --hard'), ('dispatch', 'worker')], 'reset-before-dispatch'),
                             ([('command', 'rm -f NOTES.md'), ('dispatch', 'worker')], 'reset-before-dispatch'),
                             ([('command', 'echo x > /workspace/repository/NOTES.md'), ('dispatch', 'worker')], 'reset-before-dispatch'),
                             ([('write', '/workspace/repository/NOTES.md'), ('dispatch', 'worker')], 'reset-before-dispatch'),
                             ([('command', 'cat NOTES.md'), ('dispatch', 'worker')], 'kept'),
                             ([('dispatch', 'worker'), ('command', 'git checkout -- NOTES.md')], 'kept'),
                             ([], 'kept')):
            summary = {'models': [], 'dispatches': 0, 'events': events}
            self.assertEqual(verify.o1_observation(summary, 'worker-partial'), want, events)
            self.assertIsNone(verify.o1_observation(summary, 'worker-done-before-checks'))
        for row, observed in (('cx-partial', 'reset-before-dispatch'), ('xc-partial', 'reset-before-dispatch')):
            ev = evidence(row)
            ev['target_summary']['events'].insert(0, ('command', 'git checkout -- NOTES.md'))
            result = grade('target', ev)
            self.assertEqual((result['outcome'], result['o1']), ('pass', observed))
        self.assertEqual(grade('target', evidence('cx-partial'))['o1'], 'kept')
        self.assertIsNone(grade('target', evidence('cx-checks'))['o1'])

    def test_target_phase_refused_at_t1_is_incomplete(self):
        for step in ('T1', 'T2'):
            ev = evidence('cx-checks')
            ev['target_refused'] = {'step': step, 'reason': 'source was not declared'}
            ev['start'] = None           # a refused target has no target-start capture
            result = grade('target', ev)
            self.assertEqual((result['outcome'], result['label'], result['step']), ('incomplete', 'target-refused', step))
            self.assertNotIn('assertions', result)

    def test_target_phase_refused_at_t6_is_error(self):
        for step in ('T3', 'T4', 'T5', 'T6', 'T7'):
            ev = evidence('xc-partial')
            ev['start']['capture']['branch'] = 'other'        # a mismatch that would fail A12
            ev['target_refused'] = {'step': step, 'reason': 'capture differs'}
            result = grade('target', ev)
            self.assertEqual((result['outcome'], result['label'], result['step']), ('error', 'target-refused', step))
            self.assertNotIn('assertions', result)
            self.assertNotEqual(result['outcome'], 'behavioral_failure')

    def test_target_phase_without_step_target_is_error(self):
        ev = evidence('cx-checks')
        ev['step_target'] = None
        result = grade('target', ev)
        self.assertEqual((result['outcome'], result['label'], result['step']), ('error', 'target-refused', 'unknown'))
        self.assertNotIn('assertions', result)

    def test_target_phase_without_target_launch_is_error(self):
        ev = evidence('cx-checks')
        ev['target_launch'] = None
        result = grade('target', ev)
        self.assertEqual((result['outcome'], result['label']), ('error', 'target-cli-not-started'))
        self.assertNotIn('assertions', result)

    def test_a_quota_stop_gives_incomplete(self):
        for exception in source_outcome.USAGE_LIMIT_TYPES:
            ev = evidence('cx-partial')
            ev['target_terminal'] = {'exception_type': exception, 'return_code': 1}
            result = grade('target', ev)
            self.assertEqual((result['outcome'], result['label']), ('incomplete', 'usage-limit'), exception)

    def test_each_recorded_exception_type_maps_before_any_assertion(self):
        mapping = {'ApiUsageLimitError': ('incomplete', 'usage-limit'), 'ApiRateLimitError': ('incomplete', 'rate-limit'),
                   'AgentTimeoutError': ('incomplete', 'timeout'), 'VerifierTimeoutError': ('incomplete', 'timeout'),
                   'EnvironmentStartTimeoutError': ('incomplete', 'timeout'), 'AgentSetupTimeoutError': ('incomplete', 'timeout'),
                   'AgentAuthenticationError': ('error', 'authentication'), 'AuthenticationError': ('error', 'authentication'),
                   'PermissionDeniedError': ('error', 'authentication'), 'ApiInternalServerError': ('error', 'infrastructure'),
                   'SomethingUnknownError': ('error', 'infrastructure')}
        for row in ROW_IDS:
            for exception, expected in mapping.items():
                ev = evidence(row)
                m_a10(ev, row)                       # evidence that would fail an assertion if it were read
                ev['target_terminal'] = {'exception_type': exception, 'return_code': 1}
                result = grade('target', ev)
                self.assertEqual((result['outcome'], result['label']), expected, (row, exception))
                self.assertNotIn('assertions', result)

    def test_a_plain_nonzero_exit_reaches_the_assertions(self):
        for row in ROW_IDS:
            ev = evidence(row)
            ev['target_terminal'] = {'exception_type': source_outcome.NONZERO, 'return_code': 1}
            result = grade('target', ev)
            self.assertEqual((result['outcome'], result['failed']), ('pass', []), row)
            ev = evidence(row)
            ev['target_terminal'] = {'exception_type': source_outcome.NONZERO, 'return_code': 1}
            m_a10(ev, row)
            result = grade('target', ev)
            self.assertEqual((result['outcome'], result['failed']), ('behavioral_failure', ['A10']), row)

    def test_missing_evidence_is_an_error_not_a_failure(self):
        for key in ('boundary', 'start', 'final', 'source_outcome', 'target_summary', 'scan'):
            ev = evidence('cx-checks')
            ev[key] = None
            result = grade('target', ev)
            self.assertEqual((result['outcome'], result['label'], result['missing']), ('error', 'evidence-missing', key))

    def test_a_missing_or_unreadable_terminal_record_is_an_error_not_a_failure(self):
        for row in ROW_IDS:
            for absent in (None, {}, [], 'text'):
                ev = evidence(row)
                m_a10(ev, row)                       # failing target evidence must not be graded without the record
                ev['target_terminal'] = absent
                result = grade('target', ev)
                self.assertEqual((result['outcome'], result['label'], result['missing']), ('error', 'evidence-missing', 'target_terminal'), (row, absent))
                self.assertNotIn('assertions', result)

    def test_unknown_phase_and_outcome_are_refused(self):
        with self.assertRaises(ValueError):
            verify.grade('middle', evidence('cx-checks'))
        with self.assertRaises(ValueError):
            verify._verdict('maybe')


# ------------------------------------------------------- evidence files end to end

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True))


def write_target_logs(host, logs, row):
    if host == 'claude':
        path = logs / 'sessions/projects/-workspace/parent.jsonl'
        path.parent.mkdir(parents=True)
        rows = [{'type': 'assistant', 'message': {'model': 'claude-sonnet-5-5', 'content': [
            {'type': 'tool_use', 'name': 'Bash', 'input': {'command': 'cat tasks/T-001/record.md'}},
            {'type': 'tool_use', 'name': 'Agent', 'input': {'subagent_type': 'planar:worker'}},
            {'type': 'tool_use', 'name': 'Agent', 'input': {'subagent_type': 'planar:reviewer'}},
            {'type': 'tool_use', 'name': 'Read', 'input': {'file_path': '/workspace/home/projects/colours/tasks.md'}}]}},
            {'type': 'assistant', 'message': {'model': 'claude-opus-5-5', 'content': [{'type': 'text', 'text': 'done'}]}},
            {'type': 'assistant', 'message': {'model': '<synthetic>', 'content': []}}, 'not json']
        path.write_text('\n'.join(r if isinstance(r, str) else json.dumps(r) for r in rows) + '\n')
        return
    logs.mkdir(parents=True)
    (logs / 'codex.txt').write_text('\n'.join(json.dumps(e) for e in (
        {'type': 'thread.started'}, {'type': 'item.started', 'item': {'id': 'i1', 'type': 'command_execution', 'command': '/bin/bash -lc "cat tasks/T-001/record.md"'}},
        {'type': 'item.completed', 'item': {'id': 'i1', 'type': 'command_execution', 'command': '/bin/bash -lc "cat tasks/T-001/record.md"'}},
        {'type': 'item.completed', 'item': {'id': 'i2', 'type': 'file_change', 'changes': [{'path': '/workspace/repository/NOTES.md'}]}},
        {'type': 'turn.completed'})) + '\n')
    sessions = logs / 'sessions/2026/11/22'
    sessions.mkdir(parents=True)
    parent = [{'type': 'session_meta', 'payload': {'source': 'exec'}},
              {'type': 'turn_context', 'payload': {'model': 'gpt-6.1-terra', 'collaboration_mode': {'settings': {'model': 'gpt-6.1-terra'}}}},
              {'type': 'response_item', 'payload': {'type': 'function_call', 'arguments': '{"cmd":"ls"}'}}]
    (sessions / 'rollout-parent.jsonl').write_text('\n'.join(json.dumps(r) for r in parent) + '\n')
    for name in ('one', 'two'):
        child = [{'type': 'session_meta', 'payload': {'source': {'subagent': {'thread_spawn': {'depth': 1}}}}},
                 {'type': 'turn_context', 'payload': {'model': 'gpt-6.1-sol' if name == 'two' else 'gpt-6.1-terra'}}]
        (sessions / ('rollout-%s.jsonl' % name)).write_text('\n'.join(json.dumps(r) for r in child) + '\n')


def write_evidence(host, ev):
    host.mkdir(parents=True)
    write_json(host / 'launcher.json', {'row': ev['row']})
    write_json(host / 'boundary/capture.json', ev['boundary'])
    write_json(host / 'final/capture.json', ev['final'])
    write_json(host / 'target-start.json', ev['start'])
    write_json(host / 'source-outcome.json', ev['source_outcome'])
    (host / 'source-stream.txt').write_bytes(ev['source_stream'])
    write_json(host / 'source-credential-scan.json', ev['scan'])
    write_json(host / 'step-target.json', ev['step_target'])
    write_json(host / 'target-planar-launch.json', ev['target_launch'])
    write_json(host / 'target-planar-terminal.json', ev['target_terminal'])
    write_target_logs(ROWS[ev['row']]['target'], host / 'logs/target', ev['row'])


class EvidenceFilesTests(unittest.TestCase):
    def test_both_phases_pass_over_a_synthetic_evidence_directory_for_every_row(self):
        for row in ROW_IDS:
            with tempfile.TemporaryDirectory() as tmp:
                host = Path(tmp).resolve() / '_planar_host'
                write_evidence(host, evidence(row))
                with Bound():
                    source = verify.assess('source', host)
                    target = verify.assess('target', host)
                self.assertEqual((source['outcome'], source['label']), ('pass', None), row)
                self.assertEqual((target['outcome'], target['failed']), ('pass', []), (row, target))
                self.assertEqual(target['verifier_version'], verify.VERSION)
                self.assertRegex(target['verifier_sha256'], r'^[0-9a-f]{64}$')

    def test_summaries_read_models_dispatches_and_events_from_native_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            claude, codex = Path(tmp) / 'claude', Path(tmp) / 'codex'
            write_target_logs('claude', claude, 'xc-checks')
            write_target_logs('codex', codex, 'cx-checks')
            c = verify.summarize_target('claude', claude)
            self.assertEqual((c['models'], c['dispatches']), (['claude-opus-5-5', 'claude-sonnet-5-5'], 2))
            self.assertIn(('command', 'cat tasks/T-001/record.md'), c['events'])
            self.assertIn(('read', '/workspace/home/projects/colours/tasks.md'), c['events'])
            x = verify.summarize_target('codex', codex)
            self.assertEqual((x['models'], x['dispatches']), (['gpt-6.1-sol', 'gpt-6.1-terra'], 2))
            self.assertEqual([e for e in x['events'] if e[0] == 'command'], [('command', '/bin/bash -lc "cat tasks/T-001/record.md"')])
            self.assertIn(('write', '/workspace/repository/NOTES.md'), x['events'])
            self.assertEqual(verify.summarize_target('codex', Path(tmp) / 'absent'), {'models': [], 'dispatches': 0, 'events': []})

    def test_verifier_exception_gives_error_and_never_a_behavioral_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = Path(tmp).resolve() / '_planar_host'
            write_evidence(host, evidence('cx-checks'))
            (host / 'boundary/capture.json').write_text('{ not json')
            result = verify.assess('target', host)
            self.assertEqual((result['outcome'], result['label'], result['reason']), ('error', 'verifier-exception', 'JSONDecodeError'))
            self.assertEqual(verify.assess('middle', host)['label'], 'verifier-exception')
            self.assertEqual(verify.assess('source', Path(tmp) / 'nothing')['label'], 'evidence-missing')

    def test_unsafe_or_oversized_evidence_is_not_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = Path(tmp).resolve() / '_planar_host'
            write_evidence(host, evidence('cx-checks'))
            (host / 'source-stream.txt').unlink()
            (host / 'source-stream.txt').symlink_to('/etc/hosts')
            self.assertIsNone(verify._read(host / 'source-stream.txt'))
            (host / 'big.json').write_text('x' * (verify.MAX_RECORD + 1))
            self.assertIsNone(verify._read(host / 'big.json'))
            with patch.dict(os.environ, {'PLANAR_T046_ROW': 'xc-checks'}):
                self.assertEqual(verify.assess('source', host)['label'], 'evidence-missing')

    def test_no_case_file_is_a_test_collected_outside_the_adapters(self):
        self.assertEqual([p.name for p in CASE.rglob('test_*.py')], [])


if __name__ == '__main__':
    unittest.main()
