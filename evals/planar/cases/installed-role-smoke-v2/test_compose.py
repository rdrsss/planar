"""Model-free check of the separate verifier's Harbor Compose path."""
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import yaml
from harbor.environments.docker.docker import DockerEnvironment
from harbor.models.task.config import EnvironmentConfig, NetworkMode, NetworkPolicy
from harbor.models.trial.paths import TrialPaths
from guarded_docker import GuardedDocker

CASE = Path(__file__).resolve().parent


class VerifierCompose(unittest.IsolatedAsyncioTestCase):
    async def test_harbor_selects_network_disabled_override(self):
        with tempfile.TemporaryDirectory() as temp:
            evidence = Path(temp) / ('planar-t044-noauth-' + 'a' * 32)
            evidence.mkdir()
            variables = {'PLANAR_T044_EVIDENCE_DIR': str(evidence),
                         'PLANAR_T044_CASE': 'installed-role-smoke-v2',
                         'PLANAR_T045_NOAUTH_CONTROL': '1'}
            with patch.dict(os.environ, variables, clear=True):
                env = GuardedDocker(environment_dir=CASE / 'tests', environment_name='verifier',
                    session_id='trial__verifier__', trial_paths=TrialPaths(evidence / 'trial'),
                    task_env_config=EnvironmentConfig(), network_policy=NetworkPolicy(network_mode=NetworkMode.NO_NETWORK),
                    auto_mounting=False)
                paths = env._docker_compose_paths
                override = CASE / 'tests/docker-compose.yaml'
                self.assertIn(override, paths)
                # Compose scalar overrides apply in order; inspect Harbor's actual selected files.
                main = {}
                for path in paths:
                    main.update((yaml.safe_load(path.read_text()) or {}).get('services', {}).get('main', {}))
                self.assertEqual(main.get('network_mode'), 'none')
                env._platform._resolve_service_container = AsyncMock(return_value='synthetic-container')
                inspected = [SimpleNamespace(stdout='none\n'), SimpleNamespace(stdout='sha256:synthetic\n')]
                with patch.object(DockerEnvironment, 'start', new_callable=AsyncMock), \
                     patch('guarded_docker.subprocess.run', side_effect=inspected):
                    await env.start(False)
                self.assertTrue((evidence / 'verifier-network.json').is_file())


if __name__ == '__main__':
    unittest.main()
