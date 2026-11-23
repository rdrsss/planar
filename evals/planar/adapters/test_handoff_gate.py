"""Model-free tests of the closed handoff gate binding (plan step C3). Every snapshot is synthetic."""
import copy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import handoff_gate
import launch
from handoff_fakes import bound_case

HANDOFF = 'cross-host-handoff'
EID = 'planar-t044-' + '7' * 32


class GateBase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.case = bound_case(self.root, codes=True)
        for p in (patch.dict(launch.CASES, {HANDOFF: self.case}), patch.object(launch, 'source_digest', return_value='f' * 64)):
            p.start(); self.addCleanup(p.stop)
        self.later = (datetime.now(timezone.utc) + timedelta(seconds=4000)).isoformat()
        self.snapshot = launch.plan(HANDOFF, candidate_root=launch.CANDIDATE, case_root=self.case, trial_deadline=3600, host='handoff',
                                    row='cx-partial', execution_id=EID, absolute_deadline=self.later)
        self.effective = launch.config_for(EID, self.root / 'jobs' / EID, self.case, 'medium', 'handoff', 'cx-partial')
        self.snapshot['prerequisites']['effective_configuration_sha256'] = __import__('hashlib').sha256(handoff_gate.canonical(self.effective)).hexdigest()

    def binding(self, snapshot=None, effective=None):
        return handoff_gate.expected(snapshot or self.snapshot, EID, self.later, effective or self.effective)


class BindingTests(GateBase):
    def test_gate_binds_every_listed_field(self):
        binding = self.binding()
        for key in ('row', 'case_sha256', 'candidate_sha256', 'image_id', 'verifier_image_id', 'claude_version', 'codex_version', 'models',
                    'efforts', 'budgets_seconds', 'account_scope_id', 'execution_id', 'expires_at', 'closed_configuration', 'steps',
                    'source_min_reward', 'killed_return_codes', 'effective_configuration_sha256', 'fixture_manifest_sha256', 'implementation_sha256'):
            self.assertIn(key, binding, key)
        self.assertEqual(binding['row'], 'cx-partial')
        self.assertEqual(binding['steps'], ['source', 'target'])
        self.assertEqual(binding['source_min_reward'], 1)
        self.assertEqual(binding['budgets_seconds'], {'agent': 1200, 'verifier': 300, 'job': 3600, 'grace': 15,
                                                       'step_agent': [1200, 1200], 'step_verifier': [300, 300], 'sessions': 2})
        self.assertEqual(binding['models'], {'claude': 'claude-sonnet-5-5', 'codex': 'gpt-6.1-terra'})
        self.assertEqual(binding['killed_return_codes'], [137])

    def test_gate_refuses_job_budget_other_than_3600(self):
        for job in (1500, 3599, 3601, 1050):
            snapshot = copy.deepcopy(self.snapshot)
            snapshot['prerequisites']['budgets_seconds']['job'] = job
            with self.subTest(job=job), self.assertRaisesRegex(ValueError, 'invalid finite caps'):
                self.binding(snapshot)
        for key, value in (('agent', 600), ('verifier', 60), ('step_agent', [1200, 600]), ('step_verifier', [300, 60]), ('sessions', 1)):
            snapshot = copy.deepcopy(self.snapshot)
            snapshot['prerequisites']['budgets_seconds'][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'invalid finite caps'):
                self.binding(snapshot)

    def test_gate_refuses_unbound_killed_return_codes(self):
        snapshot = copy.deepcopy(self.snapshot)
        snapshot['killed_return_codes'] = []
        with self.assertRaisesRegex(ValueError, 'KILLED_RETURN_CODES is unbound'):
            self.binding(snapshot)
        # the real case, whose tuple C4 bound to the measured code
        real = handoff_gate.killed_codes(launch.ROOT / 'evals/planar/cases' / HANDOFF)
        self.assertTrue(real)
        self.assertEqual(real, (9,))
        self.assertEqual(handoff_gate.killed_codes(self.case), (137,))

    def test_binding_refuses_config_with_compose_overlay(self):
        config = copy.deepcopy(self.effective)
        config['environment']['extra_docker_compose'] = ['/scratch/no-network.yaml']
        # only the canonical hash binding refuses; the key is not recognised by name
        with self.assertRaisesRegex(ValueError, 'reservation or effective configuration mismatch'):
            self.binding(effective=config)

    def test_gate_refuses_each_open_configuration(self):
        changes = {'verifier.disable': lambda c: c['verifier'].update(disable=True),
                   'resume_trajectory': lambda c: c['agents'][0].update(resume_trajectory=True),
                   'override_error_policy': lambda c: c.update(override_error_policy={'X': {'retry': False}}),
                   'mount': lambda c: c['environment'].update(mounts=['/host:/guest']),
                   'auto_mounting': lambda c: c['environment']['kwargs'].update(auto_mounting=True),
                   'agent kwargs': lambda c: c['agents'][0]['kwargs'].update(extra=1),
                   'import path': lambda c: c['agents'][0].update(import_path='smoke_codex:SmokeCodex'),
                   'retries': lambda c: c['retry'].update(max_retries=2),
                   'two agents': lambda c: c['agents'].append(copy.deepcopy(c['agents'][0]))}
        for name, change in changes.items():
            config = copy.deepcopy(self.effective)
            change(config)
            self.assertTrue(handoff_gate.configuration_defects(config, 'cx-partial'), name)
            snapshot = copy.deepcopy(self.snapshot)
            snapshot['prerequisites']['effective_configuration_sha256'] = __import__('hashlib').sha256(handoff_gate.canonical(config)).hexdigest()
            with self.subTest(name), self.assertRaisesRegex(ValueError, 'closed configuration|exactly one'):
                self.binding(snapshot, config)

    def test_task_defects_refuse_a_third_step_and_a_missing_min_reward(self):
        def step(name, min_reward=None, agent=1200, verifier=300):
            return SimpleNamespace(name=name, min_reward=min_reward, agent=SimpleNamespace(timeout_sec=agent), verifier=SimpleNamespace(timeout_sec=verifier))
        def task(steps, agent=1200, verifier=300):
            return SimpleNamespace(steps=steps, agent=SimpleNamespace(timeout_sec=agent), verifier=SimpleNamespace(timeout_sec=verifier))
        good = [step('source', 1), step('target')]
        self.assertEqual(handoff_gate.task_defects(task(good)), [])
        self.assertIn('step names', handoff_gate.task_defects(task(good + [step('extra')])))
        self.assertIn('source min_reward', handoff_gate.task_defects(task([step('source'), step('target')])))
        self.assertIn('source min_reward', handoff_gate.task_defects(task([step('source', 0.5), step('target')])))
        self.assertIn('step caps', handoff_gate.task_defects(task([step('source', 1, agent=600), step('target')])))
        self.assertIn('task caps', handoff_gate.task_defects(task(good, verifier=60)))

    def test_gate_refuses_unbound_or_equal_images(self):
        for key, value, message in (('image_id', 'unbound:x', 'image identities'), ('verifier_image_id', None, 'image identities'),
                                    ('verifier_image_id', self.snapshot['image_id'], 'must differ')):
            snapshot = copy.deepcopy(self.snapshot)
            snapshot[key] = value
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, message):
                self.binding(snapshot)

    def test_gate_refuses_a_reservation_or_configuration_mismatch(self):
        with self.assertRaisesRegex(ValueError, 'reservation or effective configuration mismatch'):
            handoff_gate.expected(self.snapshot, 'planar-t044-' + '8' * 32, self.later, self.effective)
        snapshot = copy.deepcopy(self.snapshot)
        snapshot['prerequisites']['effective_configuration_sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'reservation or effective configuration mismatch'):
            self.binding(snapshot)
        with self.assertRaisesRegex(ValueError, 'invalid execution identity'):
            handoff_gate.expected(self.snapshot, 'bad', self.later, self.effective)
        with self.assertRaisesRegex(ValueError, 'invalid expiry'):
            handoff_gate.expected(self.snapshot, EID, '2100-01-01T00:00:00', self.effective)

    def test_validate_is_exact_and_needs_the_remaining_budget(self):
        binding = self.binding()
        self.assertEqual(len(handoff_gate.validate(copy.deepcopy(binding), binding)), 64)
        for key in ('row', 'image_id', 'killed_return_codes', 'models'):
            bad = copy.deepcopy(binding)
            bad[key] = 'changed' if key != 'killed_return_codes' else [9]
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'gate binding mismatch'):
                handoff_gate.validate(bad, binding)
        with self.assertRaisesRegex(ValueError, 'gate binding mismatch'):
            handoff_gate.validate({**binding, 'extra': 1}, binding)
        late = datetime.now(timezone.utc) + timedelta(seconds=1000)
        with self.assertRaisesRegex(ValueError, 'remaining job budget'):
            handoff_gate.validate(copy.deepcopy(binding), binding, now=late)
        self.assertTrue(handoff_gate.validate(copy.deepcopy(binding), binding, now=late, min_seconds=900))

    def test_binding_is_canonical_and_json_stable(self):
        binding = self.binding()
        self.assertEqual(json.loads(handoff_gate.canonical(binding)), binding)

    def test_runtime_binding_does_not_need_the_whole_job_remainder(self):
        self.assertEqual(handoff_gate.expected_runtime(self.snapshot, EID, self.later, self.effective), self.binding())


if __name__ == '__main__':
    unittest.main()
