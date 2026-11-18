import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('fixture_check', HERE / 'fixture_check.py')
fixture_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture_check)


class FixtureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / 'fixture'
        shutil.copytree(HERE / 'fixture', self.source)
        self.manifest = self.root / 'manifest.json'
        shutil.copyfile(HERE / 'fixture-manifest.json', self.manifest)
        self.addCleanup(self.tmp.cleanup)

    def test_valid_fixture(self):
        self.assertEqual(fixture_check.validate(self.source, self.manifest)['initial_result'], 'absent')

    def test_modified_spec_and_preseeded_result_rejected(self):
        specfile = self.source / 'home/projects/installed-role/prd.md'
        specfile.write_text('changed')
        with self.assertRaises(ValueError): fixture_check.validate(self.source, self.manifest)
        shutil.copyfile(HERE / 'fixture/home/projects/installed-role/prd.md', specfile)
        (self.source / 'repository/RESULT.txt').write_bytes(b'2\n')
        with self.assertRaises(ValueError): fixture_check.validate(self.source, self.manifest)

    def test_link_and_changed_approved_digest_rejected(self):
        (self.source / 'repository/link').symlink_to('README.md')
        with self.assertRaises(ValueError): fixture_check.validate(self.source, self.manifest)
        (self.source / 'repository/link').unlink()
        cfg = self.source / 'home/projects/installed-role/project.yaml'
        cfg.write_text(cfg.read_text().replace('  status: approved', '  status: draft'))
        data = json.loads(self.manifest.read_text())
        import hashlib
        data['files']['home/projects/installed-role/project.yaml'] = hashlib.sha256(cfg.read_bytes()).hexdigest()
        self.manifest.write_text(json.dumps(data))
        with self.assertRaises(ValueError): fixture_check.validate(self.source, self.manifest)


if __name__ == '__main__': unittest.main()

class InstallTests(unittest.TestCase):
    def test_install_and_refuse_nonempty_workspace(self):
        spec = importlib.util.spec_from_file_location('install_fixture', HERE / 'install_fixture.py')
        installer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(installer)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            result = installer.install(root)
            self.assertEqual(len(result['base_commit']), 40)
            self.assertFalse((root / 'repository/RESULT.txt').exists())
            self.assertFalse((root / 'home/projects/installed-role/tasks/T-001').exists())
            with self.assertRaises(ValueError): installer.install(root)

class CompatibilityTests(unittest.TestCase):
    def test_driver_confirmation_matches_frozen_profile_and_launcher(self):
        import launch
        import yaml

        profile = yaml.safe_load((HERE / 'fixture/home/profiles/installed-role.yaml').read_text())
        driver = profile['driver_execution']['codex']
        config = launch.config_for('installed-role-control', HERE, HERE, driver['effort'])
        agent = config['agents'][0]
        self.assertEqual(agent['model_name'], driver['model'])
        self.assertEqual(agent['kwargs']['reasoning_effort'], driver['effort'])
        expected = (
            'I confirm that this session is configured for the Codex driver '
            f"model `{driver['model']}` with `{driver['effort']}` reasoning effort."
        )
        self.assertIn(expected, ' '.join((HERE / 'instruction.md').read_text().split()))

    def test_candidate_and_missing_resource(self):
        spec = importlib.util.spec_from_file_location('compatibility', HERE / 'compatibility.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        candidate = HERE.parents[3] / 'plugins/planar'
        self.assertTrue(all(module.inspect(candidate).values()))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError): module.inspect(tmp)
