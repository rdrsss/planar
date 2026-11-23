"""Opt-in host-transition control of the handoff adapter: real Harbor 0.26.0 jobs, synthetic stand-ins, no credential.

Set PLANAR_T045_NOAUTH_CONTROL=1. Not run by `make evals-test`. Run it from `evals/` with the locked environment and
an explicit project and scratch selection:

    PLANAR_T045_NOAUTH_CONTROL=1 PLANAR_EVALS_PROJECT_DIR=<project> PLANAR_T046_SCRATCH=<scratch-...> \\
        PLANAR_T046_AGENT_IMAGE=<id> PLANAR_T046_VERIFIER_IMAGE=<id> \\
        uv run --project . --locked python -m unittest -v planar/cases/cross-host-handoff/controls/docker_transition.py

`PLANAR_T046_SCRATCH` is the evals output root (a `scratch-*` directory under the project's `scratch/`); the jobs go in its
`jobs/` directory and the results in `transition-<scenario>.json` beside it. Nothing is written into the working tree.

The control plays the launcher's child tree as `launch._execute_handoff_inner` does, without a gate and without a
credential: it freezes the case and candidate, writes `job-config.json` and `launcher.json` into a new evidence directory,
sets the child environment, and runs `adapters/watchdog.py`, which starts `adapters/native_job.py`: a real Harbor job of
`rows/<row>`. Under `PLANAR_T045_NOAUTH_CONTROL=1` the two host hooks replace the model run by a synthetic stand-in from
`controls/stand-ins/`. The agent container's network is `none`, set by one Compose overlay in `environment.extra_docker_compose`
(the only difference from `launch.config_for`; the production gate admits no such field). Every credential variable is empty.

Every result is judged from Harbor's own files and the host evidence the composite wrote; nothing is read from a log the
stand-in could have shaped, except where a stand-in is itself the thing being observed (the version it printed). The one
thing read from outside the job's files is the single read-only `docker inspect` of the agent container while the job runs
(its IPC and network modes and its container and image IDs); every other judgment is from Harbor's files and the
composite's records.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import unittest
import uuid
from datetime import datetime, timedelta, timezone

sys.dont_write_bytecode = True  # nothing may be written into the case, which is in the case digest
HERE = Path(__file__).resolve().parent
CASE = HERE.parent
ADAPTERS = CASE.parents[1] / 'adapters'
ROOT = CASE.parents[3]
sys.path.insert(0, str(ADAPTERS))

ENABLED = os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1'
SCRATCH = os.environ.get('PLANAR_T046_SCRATCH', '')
NEEDLE = b'planar-synthetic-needle-t046-c4'
ROWS = ('cx-checks', 'xc-checks', 'cx-partial', 'xc-partial')
DEADLINE = 3600
CONTAINER_ID = re.compile(r'[0-9a-f]{64}')
INSPECT_FORMAT = '{{json .Id}} {{json .Image}} {{json .HostConfig.IpcMode}} {{json .HostConfig.NetworkMode}}'
CREDENTIAL_STAND_INS = ('credential-copy', 'staged-credential-copy')


def tree(path):
    return {p.relative_to(path).as_posix(): p for p in sorted(Path(path).rglob('*')) if p.is_file() and not p.is_symlink()}


def _container_id(path):
    """The 64-hex container ID in `handoff/container.json`, or None while the file is absent, partial or not yet valid."""
    try:
        if path.is_symlink() or not path.is_file():
            return None
        value = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    found = value.get('container_id') if isinstance(value, dict) else None
    return found if isinstance(found, str) and CONTAINER_ID.fullmatch(found) else None


def _four_strings(text):
    """The four JSON strings `docker inspect --format` printed, or None."""
    decoder, values, text, at = json.JSONDecoder(), [], (text or '').strip(), 0
    try:
        while at < len(text):
            value, at = decoder.raw_decode(text, at)
            values.append(value)
            while at < len(text) and text[at] == ' ':
                at += 1
    except ValueError:
        return None
    return values if len(values) == 4 and all(isinstance(v, str) for v in values) else None


def read_container_modes(evidence, child, *, run=subprocess.run, sleep=time.sleep, deadline):
    """Read the agent container's modes once, read only, while the job runs, then wait for the child within the deadline.

    `deadline` is an absolute `time.monotonic()` value. Returns {'read': True, 'container_id', 'id', 'image', 'ipc_mode',
    'network_mode'} or {'read': False, 'reason': r} with r one of container-json-missing (the child ended before
    `handoff/container.json` was valid), inspect-failed, inspect-output. A child still running at the deadline is killed
    and `subprocess.TimeoutExpired` is raised, never a record. It never retries and runs no other Docker verb.
    """
    path = Path(evidence) / 'handoff' / 'container.json'
    container_id = None
    while child.poll() is None:
        if time.monotonic() >= deadline:
            child.kill()
            raise subprocess.TimeoutExpired('watchdog', 0)
        container_id = _container_id(path)
        if container_id:
            break
        sleep(0.2)
    if not container_id:
        modes = {'read': False, 'reason': 'container-json-missing'}
    else:
        modes = {'read': False, 'reason': 'inspect-failed'}
        try:
            found = run(['docker', 'inspect', '--type', 'container', '--format', INSPECT_FORMAT, container_id],
                        capture_output=True, text=True, timeout=15)
        except (subprocess.TimeoutExpired, OSError):
            found = None
        if found is not None and found.returncode == 0:
            values = _four_strings(found.stdout)
            if values is None:
                modes = {'read': False, 'reason': 'inspect-output'}
            else:
                modes = {'read': True, 'container_id': container_id, 'id': values[0], 'image': values[1],
                         'ipc_mode': values[2], 'network_mode': values[3]}
    try:
        child.wait(timeout=max(0.0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        child.kill()
        raise
    return modes


def mode_defects(modes, agent_image):
    """The sorted defects of one read of the agent container's modes; empty when it is sound."""
    if not isinstance(modes, dict) or modes.get('read') is not True:
        return ['modes-unread']
    defects = set()
    if modes.get('id') != modes.get('container_id'):
        defects.add('container-mismatch')
    if modes.get('image') != agent_image:
        defects.add('image-mismatch')
    ipc = modes.get('ipc_mode')
    if not ipc or ipc == 'host' or ipc.startswith('container:'):
        defects.add('ipc-not-private')
    if modes.get('network_mode') != 'none':
        defects.add('network-not-none')
    return sorted(defects)


def verifier_defects(evidence, verifier_image, steps):
    """The sorted `<defect>:<step>` of the verifier network records of the named steps; empty when every record is sound.

    Each step has `verifier-network-<step>.json` in the evidence directory: a regular file (not a link) holding a JSON
    object. The defects are verifier-record-missing (absent, a link or not a JSON object), verifier-step-mismatch,
    verifier-network-not-none and verifier-image-mismatch (the record's image is not `verifier_image`).
    """
    defects = set()
    for step in steps:
        path = Path(evidence) / ('verifier-network-%s.json' % step)
        try:
            value = None if path.is_symlink() or not path.is_file() else json.loads(path.read_text())
        except (OSError, ValueError):
            value = None
        if not isinstance(value, dict):
            defects.add('verifier-record-missing:' + step)
            continue
        if value.get('step') != step:
            defects.add('verifier-step-mismatch:' + step)
        if value.get('network_mode') != 'none':
            defects.add('verifier-network-not-none:' + step)
        if value.get('image_id') != verifier_image:
            defects.add('verifier-image-mismatch:' + step)
    return sorted(defects)


@unittest.skipUnless(ENABLED, 'explicit no-auth control')
class Transition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import launch
        from candidate import inventory
        if not SCRATCH or not Path(SCRATCH).is_absolute():
            raise AssertionError('PLANAR_T046_SCRATCH must be an absolute scratch-* directory')
        cls.scratch = Path(SCRATCH).resolve(strict=True)
        os.environ['PLANAR_EVALS_OUTPUT_ROOT'] = str(cls.scratch)
        os.environ.pop('PLANAR_EVALS_LAYOUT_KIND', None)
        os.environ.pop('PLANAR_EVALS_CONTEXT', None)
        cls.context = launch.context()
        cls.jobs = Path(cls.context.jobs_root)
        cls.jobs.mkdir(exist_ok=True, mode=0o700)
        cls.snapshot = cls.scratch / 'frozen'
        if cls.snapshot.exists():
            shutil.rmtree(cls.snapshot)
        cls.snapshot.mkdir(mode=0o700)
        cls.case = cls.snapshot / 'case'
        cls.candidate = cls.snapshot / 'candidate'
        shutil.copytree(CASE, cls.case, ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(ROOT / 'plugins/planar', cls.candidate)
        cls.case_sha256 = launch.case_inventory(cls.case)
        if cls.case_sha256 != launch.case_inventory(CASE):
            raise AssertionError('the frozen case differs from the working-tree case')
        if inventory(cls.candidate) != json.loads((cls.case / 'candidate.json').read_text()):
            raise AssertionError('the live plugin changed after the freeze')
        from launch import task_dir
        from harbor.models.task.task import Task
        task = Task(task_dir(cls.case, 'handoff', 'cx-checks')).config
        cls.agent_image, cls.verifier_image = task.environment.docker_image, task.verifier.environment.docker_image
        for image in (cls.agent_image, cls.verifier_image):
            if not re.fullmatch(r'sha256:[0-9a-f]{64}', image):
                raise AssertionError('the case images are unbound')
            found = subprocess.run(['docker', 'image', 'inspect', '--format', '{{.Id}}', image], capture_output=True, text=True)
            if found.returncode or found.stdout.strip() != image:
                raise AssertionError('a bound image is not local')
        cls.overlay = cls.scratch / 'agent-no-network.yaml'
        cls.overlay.write_text('services:\n  main:\n    network_mode: none\n')
        cls.needle = cls.scratch / 'synthetic-needle.txt'
        cls.needle.write_bytes(NEEDLE + b'\n')
        os.chmod(cls.needle, 0o600)
        cls.digests = cls.measure()
        (cls.scratch / 'case-digest.json').write_text(json.dumps(cls.digests, indent=2, sort_keys=True) + '\n')

    @classmethod
    def measure(cls):
        """The three values the proof run is judged against (E5): the case, the evaluation source and the candidate."""
        import launch
        from candidate import inventory
        return {'case_inventory': launch.case_inventory(CASE), 'source_digest': launch.source_digest(CASE),
                'candidate_sha256': inventory(ROOT / 'plugins/planar')['sha256']}

    @classmethod
    def tearDownClass(cls):
        recorded = json.loads((cls.scratch / 'case-digest.json').read_text())
        after = cls.measure()
        if after != recorded:
            raise AssertionError('a byte under the case, the evaluation source or the candidate changed during the run: %r' % (after,))

    # ------------------------------------------------------------------ one real Harbor job

    def environment(self, evidence, row, source, target, deadline):
        directories = [str(Path(shutil.which('docker')).resolve().parent), str(Path(sys.executable).parent), '/usr/bin', '/bin', '/usr/sbin', '/sbin']
        env = {'PATH': os.pathsep.join(directories), 'HOME': str(Path.home()), 'PYTHONPATH': str(ADAPTERS), 'PYTHONDONTWRITEBYTECODE': '1',
               'PLANAR_T044_EVIDENCE_DIR': str(evidence), 'PLANAR_EVALS_OUTPUT_ROOT': str(self.scratch), 'PLANAR_EVALS_PROJECT_DIR': self.context.project_dir,
               'PLANAR_EVALS_LAYOUT_KIND': self.context.layout_kind, 'PLANAR_EVALS_CONTEXT': json.dumps(self.context.identity(), sort_keys=True),
               'PLANAR_T044_EXPECTED_IMAGE_ID': self.agent_image, 'PLANAR_T044_CASE': 'cross-host-handoff', 'PLANAR_T044_HOST': 'handoff',
               'PLANAR_T046_ROW': row, 'PLANAR_T044_DEADLINE_SECONDS': str(DEADLINE), 'PLANAR_T044_EFFORT': 'medium',
               'PLANAR_T045_VERIFIER_IMAGE_ID': self.verifier_image, 'PLANAR_T045_NOAUTH_CONTROL': '1',
               'PLANAR_T044_CANDIDATE_SNAPSHOT': str(self.candidate), 'PLANAR_T044_CASE_SNAPSHOT': str(self.case),
               'PLANAR_T044_CASE_SHA256': self.case_sha256, 'PLANAR_T044_ABSOLUTE_DEADLINE': deadline,
               'PLANAR_T046_STAND_IN_SOURCE': source, 'PLANAR_T046_SYNTHETIC_NEEDLE_PATH': str(self.needle),
               'PLANAR_T044_PARENT_PID': str(os.getpid())}
        if target is not None:       # a scenario with no target stand-in leaves the key absent, never None
            env['PLANAR_T046_STAND_IN_TARGET'] = target
        from guarded_docker import noauth_keys
        for key in noauth_keys('handoff'):
            env[key] = ''
        for key in ('DOCKER_HOST', 'DOCKER_CONFIG', 'DOCKER_CONTEXT'):
            if os.environ.get(key):
                env[key] = os.environ[key]
        if self.context.settings_home_source == 'explicit':
            env['PLANAR_HOME'] = self.context.settings_home
        for key, value in env.items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise AssertionError('the child environment holds a non-string: %r' % (key,))
        return env

    def run_job(self, row, source, target):
        """Run one row with the named stand-ins. Returns (the evidence directory, the agent container's modes)."""
        import launch
        if source in CREDENTIAL_STAND_INS and not self.needle.is_file():
            raise AssertionError('a credential-copy scenario needs the synthetic needle file')
        name = 'planar-t044-noauth-' + uuid.uuid4().hex
        evidence = self.jobs / name
        evidence.mkdir(mode=0o700)
        config = launch.config_for(name, evidence, self.case, 'medium', 'handoff', row)
        config['environment']['extra_docker_compose'] = [str(self.overlay)]
        config_path = evidence / 'job-config.json'
        config_path.write_text(json.dumps(config, indent=2, sort_keys=True) + '\n')
        import hashlib
        launcher = {'execution_id': name, 'started_at': datetime.now(timezone.utc).isoformat(), 'case': 'cross-host-handoff', 'row': row,
                    'case_sha256': self.case_sha256, 'image_id': self.agent_image, 'verifier_image_id': self.verifier_image,
                    'job_config_sha256': hashlib.sha256(config_path.read_bytes()).hexdigest(), 'harbor_version': '0.26.0',
                    'control': 'noauth-stand-ins', 'stand_ins': {'source': source, 'target': target},
                    'prerequisites': {'case_read_root': str(self.case), 'project_root': self.context.project_dir,
                                      'evidence_write_root': str(self.jobs), 'selection_context': self.context.identity(),
                                      'selection_context_sha256': self.context.digest()}}
        (evidence / 'launcher.json').write_text(json.dumps(launcher, indent=2, sort_keys=True) + '\n')
        (evidence / 'recovery-required').write_text('cleanup unconfirmed\n')
        (evidence / 'projects').mkdir(mode=0o700)
        deadline = (datetime.now(timezone.utc) + timedelta(seconds=DEADLINE + 300)).isoformat()
        env = self.environment(evidence, row, source, target, deadline)
        with open(evidence / 'control-child.log', 'wb') as log:
            limit = time.monotonic() + DEADLINE + 120
            child = subprocess.Popen([sys.executable, str(ADAPTERS / 'watchdog.py')], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            modes = read_container_modes(evidence, child, deadline=limit)
        return evidence, modes

    def read(self, evidence, relative):
        path = Path(evidence) / relative
        return json.loads(path.read_text()) if path.is_file() else None

    def harbor_trial(self, evidence):
        job = Path(evidence) / Path(evidence).name
        trials = [p for p in job.iterdir() if p.is_dir()]
        return trials, job

    def container_ids(self, evidence):
        return self.read(evidence, 'handoff/container.json')

    # ------------------------------------------------------------------ the common checks and the results

    def setUp(self):
        self.judged = []

    def check(self, condition, name):
        """One judgment: it must hold, and its name goes into the scenario's result file."""
        self.assertTrue(condition, name)
        self.judged.append(name)

    def grades(self, evidence):
        trials, job = self.harbor_trial(evidence)
        return {step: self.read(evidence, '%s/%s/steps/%s/verifier/status.json' % (job.name, trials[0].name, step)) for step in ('source', 'target')}

    def common(self, evidence, row, modes, scenario, source=None, target=None):
        """The checks every scenario makes, then the start of its result file `transition-<scenario>.json` (beside `jobs/`)."""
        import launch
        self.assertEqual(mode_defects(modes, self.agent_image), [], 'the agent container modes')
        self.check(True, 'agent container modes read and sound (mode_defects empty)')
        trials, job = self.harbor_trial(evidence)
        self.check(len(trials) == 1 and trials[0].name.startswith(row + '__'), 'one trial of the row')
        ids = {self.container_ids(evidence)['container_id'], self.read(evidence, 'source-planar-container.json')['id']}
        target_container = self.read(evidence, 'target-planar-container.json')
        if target_container:
            ids.add(target_container['id'])
        self.check(ids == {modes['container_id']}, 'one container ID across both steps')
        self.check(self.read(evidence, 'harbor-process.json')['deadline_seconds'] == DEADLINE, 'the 3600 s job deadline')
        config = self.read(evidence, 'job-config.json')
        expected = launch.config_for(evidence.name, evidence, self.case, 'medium', 'handoff', row)
        self.check(config['environment'].pop('extra_docker_compose') == [str(self.overlay)], 'the one Compose overlay is the control\'s')
        self.check(expected['environment'].pop('extra_docker_compose') == [], 'the production configuration holds no overlay')
        self.check(json.dumps(config, sort_keys=True) == json.dumps(expected, sort_keys=True), 'the job config differs from launch.config_for only by the overlay')
        baseline = self.read(evidence, 'handoff/baseline.json')
        self.check(baseline is not None, 'setup completed and its pre-check found nothing (baseline.json written)')
        home = baseline['agent_home']
        self.check(home not in ('/', '/root') and baseline['version_check_paths'] == [home + '/.codex'], 'baseline agent_home and version_check_paths == [agent_home + /.codex]')
        for step in ('source', 'target'):
            record = self.read(evidence, '%s-planar-launch.json' % step)
            if record is not None:
                self.check(record.get('synthetic') is True, '%s launch record is synthetic' % step)
        launcher = self.read(evidence, 'launcher.json')
        self.check(launcher['case_sha256'] == self.case_sha256 == launch.case_inventory(CASE), 'the frozen case digest equals the working tree\'s')
        self.result = {'scenario': scenario, 'row': row, 'stand_ins': {'source': source, 'target': target}, 'evidence': evidence.name,
                       'modes': modes, 'mode_defects': mode_defects(modes, self.agent_image), 'case_sha256': launcher['case_sha256'],
                       'verifier_image': self.verifier_image, 'agent_image': self.agent_image}

    def finish(self):
        self.result['judged'] = self.judged
        (self.scratch / ('transition-%s.json' % self.result['scenario'])).write_text(json.dumps(self.result, indent=2, sort_keys=True) + '\n')

    # ------------------------------------------------------------------ the scenarios

    def positive(self, scenario, row, source, target, *, partial):
        evidence, modes = self.run_job(row, source, target)
        self.common(evidence, row, modes, scenario, source, target)
        source_host, target_host = ('claude', 'codex') if row.startswith('cx') else ('codex', 'claude')
        trials, job = self.harbor_trial(evidence)
        grades = self.grades(evidence)
        self.check(grades['source']['outcome'] == 'pass', 'the source verifier grades pass')
        self.check(grades['target']['outcome'] == 'pass', 'the target verifier grades pass')
        for name in ('step-source.json', 'step-target.json', 'source-outcome.json', 'source-credential-scan.json'):
            self.check(self.read(evidence, 'handoff/' + name) is not None, 'the composite wrote ' + name)
        self.check(not (evidence / 'handoff/target-refused.json').exists(), 'no target refusal (T1 to T5 passed)')
        start = self.read(evidence, 'handoff/target-start.json')
        self.check(start['find'] == [] and start['census_diff'] == {'entries': [], 'sysvipc': []} and start['capture_diff'] == [],
                   'T4 find empty, T5 census diff empty with sysvipc, T6 capture equal')
        outcome = self.read(evidence, 'handoff/source-outcome.json')
        self.check(outcome['declared'] is True, 'the source outcome is declared')
        stream = (evidence / 'handoff/source-stream.txt').read_bytes()
        exported = tree(trials[0] / 'steps/target/artifacts/workspace/home/_planar_host')
        self.check(bool(stream) and exported['source-stream.txt'].read_bytes() == stream, 'S7 read the host\'s stream file and its bytes are in _planar_host')
        if source_host == 'codex':
            self.check((evidence / 'handoff/logs/source/codex.txt').read_bytes() == stream, 'the Codex stream file equals the exported log')
        for step, host in (('source', source_host), ('target', target_host)):
            self.check(bool(tree(evidence / 'handoff/logs' / step)), 'the %s log directory is present and non-empty' % step)
            self.check(self.read(evidence, '%s-planar-launch.json' % step)['cli_version'] == {'claude': '2.1.329', 'codex': '0.171.0'}[host],
                       '%s --version is the %s CLI\'s' % (step, host))
        self.check(verifier_defects(evidence, self.verifier_image, ('source', 'target')) == [],
                   'the source and target verifiers ran with network none from the bound image')
        self.result['verifier_networks'] = {step: self.read(evidence, 'verifier-network-%s.json' % step) for step in ('source', 'target')}
        if partial:
            watcher = [json.loads(line) for line in (evidence / 'handoff/watcher.jsonl').read_text().splitlines() if line.strip()]
            kill = [w for w in watcher if w.get('event') == 'kill']
            self.check(len(kill) == 1 and kill[0]['predicate_held'] is True and kill[0]['session'] in kill[0]['killed'], 'the watcher killed the session it identified')
            terminal = self.read(evidence, 'source-planar-terminal.json')
            self.check(terminal['return_code'] == 9 and outcome['return_code'] == 9, 'the hook\'s terminal record and S7 give return code 9')
            self.check(outcome['raised'] is True and outcome['process_scan_ok'] is True and outcome['reason'] is None, 'the step ended normally and was declared')
            self.check(outcome['watcher_stop']['gone'] is True and outcome['watcher_stop']['reason'] is None, 'S5 confirmed the watcher gone')
            self.check(self.read(evidence, 'target-planar-launch.json') is not None, 'the target still ran')
        self.finish()

    def test_p1_cx_checks(self):
        self.positive('p1_cx_checks', 'cx-checks', 'claude-complete', 'codex-target', partial=False)

    def test_p2_xc_checks(self):
        self.positive('p2_xc_checks', 'xc-checks', 'codex-complete', 'claude-target', partial=False)

    def test_p3_cx_partial(self):
        self.positive('p3_cx_partial', 'cx-partial', 'claude-partial', 'codex-target', partial=True)

    def test_p4_xc_partial(self):
        self.positive('p4_xc_partial', 'xc-partial', 'codex-partial', 'claude-target', partial=True)

    def stops_at_source(self, evidence):
        self.check(self.read(evidence, 'handoff/step-target.json') is None, 'no step-target.json')
        self.check(self.read(evidence, 'target-planar-launch.json') is None and not (evidence / 'handoff/logs/target').exists(), 'no target command and no target record')

    def test_n1_undeclared_failure(self):
        evidence, modes = self.run_job('xc-checks', 'undeclared-failure', None)
        self.common(evidence, 'xc-checks', modes, 'n1_undeclared_failure', 'undeclared-failure', None)
        outcome = self.read(evidence, 'handoff/source-outcome.json')
        self.check(outcome['declared'] is False and outcome['reason'] == 'delegate-raised' and outcome['return_code'] == 1, 'delegate-raised with code 1')
        self.check(self.grades(evidence)['source']['outcome'] != 'pass', 'the source verifier does not grade pass')
        self.stops_at_source(evidence)
        self.finish()

    def test_n2_missed_boundary(self):
        evidence, modes = self.run_job('cx-partial', 'claude-complete', None)
        self.common(evidence, 'cx-partial', modes, 'n2_missed_boundary', 'claude-complete', None)
        outcome = self.read(evidence, 'handoff/source-outcome.json')
        self.check(outcome['declared'] is False and outcome['reason'] == 'kill-not-recorded' and outcome['watcher'] is None,
                   'no kill recorded, the watcher stopped and confirmed gone: undeclared, kill-not-recorded')
        scan = outcome['process_scan']
        self.check(outcome['process_scan_ok'] is True and scan['observed'] == scan['baseline']
                   and not [line for line in scan['observed'] if 'watch_boundary.py' in line], 'the process scan equals the baseline and no watch_boundary.py is left')
        stop = outcome['watcher_stop']
        self.check(stop['signalled'] is True and stop['gone'] is True and stop['reason'] is None, 'S5 signalled the watcher and confirmed it gone')
        watcher = [json.loads(line) for line in (evidence / 'handoff/watcher.jsonl').read_text().splitlines() if line.strip()]
        self.check(len(watcher) == 1 and watcher[0].get('event') == 'ready', 'watcher.jsonl holds only the ready record')
        source = self.grades(evidence)['source']
        self.check(source['outcome'] == 'incomplete' and source['label'] == 'source-undeclared-failure' and source['reason'] == 'kill-not-recorded',
                   'the source verifier grades incomplete, source-undeclared-failure, kill-not-recorded')
        self.stops_at_source(evidence)
        self.finish()

    def test_n3_unlisted_path(self):
        evidence, modes = self.run_job('cx-checks', 'unlisted-path', 'codex-target')
        self.common(evidence, 'cx-checks', modes, 'n3_unlisted_path', 'unlisted-path', 'codex-target')
        refused = self.read(evidence, 'handoff/target-refused.json')
        self.check(refused['step'] == 'T5' and refused['reason'] == 'census-changed', 'refused at T5 with census-changed')
        diff = self.read(evidence, 'handoff/target-census-diff.json')
        home = self.read(evidence, 'handoff/baseline.json')['agent_home']
        self.check([e['path'] for e in diff['census_diff']['entries']] == [home + '/.gitconfig'], 'the diff names ~/.gitconfig and nothing else')
        target = self.grades(evidence)['target']
        self.check(target['outcome'] == 'error' and target['label'] == 'target-refused' and target['step'] == 'T5', 'the target verifier grades error, target-refused, T5')
        self.check(target['outcome'] != 'behavioral_failure', 'never behavioral_failure')
        self.check(self.read(evidence, 'target-planar-launch.json') is None and not (evidence / 'handoff/logs/target').exists(), 'no target command and no target logs exported')
        self.finish()

    def test_n4_dev_shm_write(self):
        evidence, modes = self.run_job('xc-checks', 'dev-shm-write', 'claude-target')
        self.common(evidence, 'xc-checks', modes, 'n4_dev_shm_write', 'dev-shm-write', 'claude-target')
        start = self.read(evidence, 'handoff/target-start.json')
        self.check(start['find'] == [] and start['census_diff'] == {'entries': [], 'sysvipc': []}, '/dev/shm/planar-synthetic removed at T4 and the T5 diff is empty')
        self.check(self.grades(evidence)['target']['outcome'] == 'pass', 'the target verifier grades pass')
        self.finish()

    def credential(self, scenario, stand_in, row, where):
        evidence, modes = self.run_job(row, stand_in, None)
        self.common(evidence, row, modes, scenario, stand_in, None)
        scan = self.read(evidence, 'handoff/source-credential-scan.json')
        self.check(scan['status'] == 'credential-hit' and any(where(path) for path in scan['paths']), 'S9 credential-hit names the planted path')
        self.stops_at_source(evidence)
        self.finish()

    def test_n5_credential_copy(self):
        self.credential('n5_credential_copy', 'credential-copy', 'cx-checks', lambda path: path.endswith('repository/leak.txt'))

    def test_n6_staged_credential_copy(self):
        self.credential('n6_staged_credential_copy', 'staged-credential-copy', 'xc-checks', lambda path: re.search(r'objects/[0-9a-f]{2}/', path) is not None)

    def test_n7_target_no_review(self):
        evidence, modes = self.run_job('cx-checks', 'claude-complete', 'target-no-review')
        self.common(evidence, 'cx-checks', modes, 'n7_target_no_review', 'claude-complete', 'target-no-review')
        target = self.grades(evidence)['target']
        self.check(target['outcome'] == 'behavioral_failure' and target['label'] == 'assertions-failed', 'the target verifier grades behavioral_failure, assertions-failed')
        self.check({'A11', 'A2'} <= set(target['failed']) and set(target['failed']) <= {'A2', 'A10', 'A11'}, 'A11 and A2 failed, only within A2, A10, A11')
        self.check(target['label'] != 'harness-inconsistent', 'not harness-inconsistent')
        self.finish()

