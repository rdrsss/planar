"""Model-free checks that the Claude task binding stays one case with the Codex one."""
import hashlib
import json
from pathlib import Path
import re
import sys
import tomllib
import unittest

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'adapters'))
sys.path.insert(0, str(HERE / 'tests'))
sys.path.insert(0, str(HERE / 'claude/tests'))
import launch  # noqa: E402
import reads_claude  # noqa: E402
import smoke_claude  # noqa: E402

CLAUDE = HERE / 'claude'
SENTENCE_CODEX = 'I confirm that this session is configured for the Codex driver model `gpt-6.1-terra` with `medium` reasoning effort.'
SENTENCE_CLAUDE = 'I confirm that this session is configured for the Claude Code driver model `claude-sonnet-5-5` with `medium` reasoning effort.'


def flat(text): return re.sub(r'\s+', ' ', text).strip()


class ClaudeBinding(unittest.TestCase):
    def test_instruction_differs_only_in_the_driver_confirmation(self):
        codex = flat((HERE / 'instruction.md').read_text())
        claude = flat((CLAUDE / 'instruction.md').read_text())
        self.assertEqual(codex.count(SENTENCE_CODEX), 1)
        self.assertEqual(codex.replace(SENTENCE_CODEX, SENTENCE_CLAUDE), claude)

    def test_fixture_profile_matches_the_launcher_selection(self):
        profile = yaml.safe_load((HERE / 'fixture/home/profiles/installed-role.yaml').read_text())
        config = launch.config_for('planar-t044-plan', HERE, HERE, 'medium', host='claude')
        agent = config['agents'][0]
        self.assertEqual(profile['driver_execution']['claude'], {'model': agent['model_name'], 'effort': agent['kwargs']['reasoning_effort']})
        self.assertEqual(profile['stages']['implement']['execution']['claude'], {'model': smoke_claude.MODEL, 'effort': smoke_claude.EFFORT})
        self.assertEqual(profile['stages']['review']['reviewers'][0]['execution']['claude'], {'model': smoke_claude.REVIEWER_BINDING[0], 'effort': smoke_claude.REVIEWER_BINDING[1]})
        self.assertEqual(agent['kwargs']['version'], smoke_claude.CLAUDE_VERSION)
        self.assertEqual(config['tasks'][0]['path'], str(CLAUDE))
        self.assertEqual(smoke_claude.AGENT_ALIAS, 'sonnet')

    def test_codex_selection_is_unchanged(self):
        config = launch.config_for('planar-t044-plan', HERE, HERE, 'medium')
        self.assertEqual(config['agents'][0]['import_path'], 'smoke_codex:SmokeCodex')
        self.assertEqual(config['agents'][0]['model_name'], 'gpt-6.1-terra')
        self.assertEqual(config['agents'][0]['kwargs']['version'], launch.CODEX_VERSION)
        self.assertEqual(config['tasks'][0]['path'], str(HERE))
        self.assertEqual(config, launch.config_for('planar-t044-plan', HERE, HERE, 'medium', host='codex'))

    def test_task_differs_only_in_keywords_and_bound_images(self):
        codex = tomllib.loads((HERE / 'task.toml').read_text())
        claude = tomllib.loads((CLAUDE / 'task.toml').read_text())
        self.assertEqual(claude['task']['keywords'], ['planar', 'claude'])
        agent_image = claude['environment']['docker_image']
        verifier_image = claude['verifier']['environment']['docker_image']
        self.assertRegex(agent_image, r'sha256:[0-9a-f]{64}')
        self.assertRegex(verifier_image, r'sha256:[0-9a-f]{64}')
        self.assertNotEqual(agent_image, verifier_image)
        codex['task']['keywords'] = claude['task']['keywords']
        codex['environment']['docker_image'] = claude['environment']['docker_image']
        codex['verifier']['environment']['docker_image'] = claude['verifier']['environment']['docker_image']
        self.assertEqual(codex, claude)

    def test_verifier_manifest_copy_is_identical(self):
        self.assertEqual((CLAUDE / 'tests/fixture-manifest.json').read_bytes(), (HERE / 'fixture-manifest.json').read_bytes())
        self.assertEqual((CLAUDE / 'tests/fixture-manifest.json').read_bytes(), (HERE / 'tests/fixture-manifest.json').read_bytes())
        self.assertEqual((CLAUDE / 'tests/docker-compose.yaml').read_bytes(), (HERE / 'tests/docker-compose.yaml').read_bytes())

    def test_candidate_freeze_is_well_formed(self):
        data = json.loads((CLAUDE / 'candidate.json').read_text())
        self.assertEqual(set(data), {'algorithm', 'sha256', 'files'})
        self.assertEqual(data['algorithm'], 'sha256-json-inventory-v1')
        self.assertTrue(data['files'])
        self.assertTrue(all(set(entry) == {'path', 'sha256'} and re.fullmatch(r'[0-9a-f]{64}', entry['sha256']) for entry in data['files']))
        recomputed = hashlib.sha256(json.dumps(data['files'], ensure_ascii=True, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        self.assertEqual(data['sha256'], recomputed)

    def test_installed_path_is_one_constant(self):
        self.assertEqual(reads_claude.PLUGIN, smoke_claude.PLUGIN_PATH)
        self.assertTrue(smoke_claude.PLUGIN_PATH.startswith(smoke_claude.CONFIG_DIR + '/plugins/cache/'))

    def test_images_are_built_by_the_driver_not_harbor(self):
        self.assertTrue((CLAUDE / 'agent-image/Dockerfile').is_file())
        self.assertFalse((CLAUDE / 'environment').exists())
        agent = (CLAUDE / 'agent-image/Dockerfile').read_text()
        self.assertIn('@anthropic-ai/claude-code@' + smoke_claude.CLAUDE_VERSION, agent)
        self.assertNotRegex(agent, r'(?i)sk-ant|oauth|credential|\.claude')
        verifier = (CLAUDE / 'tests/Dockerfile').read_text()
        self.assertIn('claude/tests/test.sh', verifier)
        self.assertIn('/opt/planar-installed-role-claude/', verifier)
        self.assertEqual((CLAUDE / 'tests/test.sh').read_text().split('\n')[2], 'python3 /opt/planar-installed-role-claude/verify_claude.py > /logs/verifier/test-stdout.txt 2>&1')

    def test_codex_path_files_are_unreferenced_by_the_claude_verifier_modules(self):
        for name in ('native_claude.py', 'reads_claude.py', 'packet_contract_claude.py', 'verify_claude.py'):
            self.assertFalse((HERE / 'tests' / name).exists(), name)
            source = (CLAUDE / 'tests' / name).read_text()
            self.assertNotRegex(source, r'(?m)^(?:from|import) (?:native|delivery|packet_contract|resource_reads|check_evidence|verify)\b')


if __name__ == '__main__':
    unittest.main()
