"""Opt-in, no-auth, no-network Docker controls for the Claude binding. Not run by the worker.

Set PLANAR_INSTALLED_ROLE_DOCKER_CONTROL=1 and PLANAR_T044_CLAUDE_AGENT_IMAGE to the
locally built Claude agent image ID. No model, no authentication and no network.
"""
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from guarded_docker import GuardedDocker
import smoke_claude

ENABLED = os.environ.get('PLANAR_INSTALLED_ROLE_DOCKER_CONTROL') == '1'
IMAGE = os.environ.get('PLANAR_T044_CLAUDE_AGENT_IMAGE', '')


def start_container(test):
    if not IMAGE.startswith('sha256:'): test.fail('PLANAR_T044_CLAUDE_AGENT_IMAGE must be a local image ID')
    cid = subprocess.check_output(['docker', 'create', '--network=none', IMAGE, 'sleep', '120'], text=True).strip()
    test.addCleanup(subprocess.run, ['docker', 'rm', '-f', cid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(['docker', 'start', cid], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(['docker', 'exec', '--user', 'root', cid, 'sh', '-c', 'mkdir -p /logs/agent/sessions && chown -R agent:agent /logs'], check=True)
    return cid


def frozen_case(test):
    import launch
    source = Path(__file__).resolve().parents[1]
    temporary = tempfile.TemporaryDirectory(); test.addCleanup(temporary.cleanup)
    case = Path(temporary.name).resolve() / 'case'
    shutil.copytree(source, case, ignore=shutil.ignore_patterns('__pycache__'))
    test.assertEqual(launch.case_inventory(case), launch.case_inventory(source))
    return case


@unittest.skipUnless(ENABLED, 'explicit no-auth Docker control')
class ClaudeInstall(unittest.TestCase):
    def test_cli_fixture_and_native_plugin_install(self):
        cid = start_container(self)
        case = frozen_case(self)
        expected = json.loads((case / 'claude/candidate.json').read_text())
        candidate = Path(__file__).resolve().parents[5] / 'plugins/planar'
        from candidate import inventory
        self.assertEqual(inventory(candidate), expected, 'the live plugin changed after the freeze')
        version = subprocess.check_output(['docker', 'exec', cid, 'claude', '--version'], text=True).strip()
        self.assertEqual(version, smoke_claude.CLI_BANNER)
        for name in ('fixture', 'fixture-manifest.json', 'fixture_check.py', 'install_fixture.py'):
            subprocess.run(['docker', 'cp', str(case / name), cid + ':/tmp/'], check=True)
        script = 'import sys,json; sys.path.insert(0,"/tmp"); from install_fixture import install; print(json.dumps(install("/workspace")))'
        receipt = json.loads(subprocess.check_output(['docker', 'exec', cid, 'python3', '-c', script], text=True))
        self.assertEqual(receipt['base_commit'], '47810f09dcd931aed3735a45f6735608c42c2da4')
        self.assertEqual((receipt['initial_result'], receipt['task_evidence']), ('absent', 'absent'))
        with tempfile.TemporaryDirectory() as temp:
            market = Path(temp) / 'market'
            shutil.copytree(candidate, market / 'plugins/planar')
            (market / '.claude-plugin').mkdir()
            (market / '.claude-plugin/marketplace.json').write_text(json.dumps({'name': smoke_claude.MARKET_NAME, 'owner': {'name': 'planar-smoke'},
                'plugins': [{'name': 'planar', 'source': './plugins/planar', 'description': 'Candidate Planar plugin'}]}))
            subprocess.run(['docker', 'cp', str(market), cid + ':' + smoke_claude.MARKET], check=True)
        subprocess.run(['docker', 'cp', str(Path(__file__).resolve().parents[3] / 'adapters/candidate.py'), cid + ':/tmp/planar-inventory.py'], check=True)
        env = ['--env', 'CLAUDE_CONFIG_DIR=' + smoke_claude.CONFIG_DIR]
        for arguments in (['plugin', 'marketplace', 'add', smoke_claude.MARKET], ['plugin', 'install', 'planar@' + smoke_claude.MARKET_NAME]):
            subprocess.run(['docker', 'exec', *env, cid, 'claude', *arguments], check=True)
        listing = subprocess.check_output(['docker', 'exec', *env, cid, 'claude', 'plugin', 'list', '--json'], text=True)
        json.loads(listing)
        self.assertIn('planar@' + smoke_claude.MARKET_NAME, listing)
        installed = subprocess.check_output(['docker', 'exec', cid, 'python3', '/tmp/planar-inventory.py', smoke_claude.PLUGIN_PATH.rstrip('/')], text=True)
        self.assertEqual(json.loads(installed), expected)


@unittest.skipUnless(ENABLED, 'explicit no-auth Docker control')
class ClaudeCollection(unittest.TestCase):
    def test_guarded_collection_exports_only_session_projects(self):
        cid = start_container(self)
        case = frozen_case(self)
        from unittest.mock import patch
        case_env = patch.dict(os.environ, {'PLANAR_T044_CASE_SNAPSHOT': str(case)})
        case_env.start(); self.addCleanup(case_env.stop)
        script = """from pathlib import Path
s=Path('/logs/agent/sessions'); p=s/'projects/-workspace-repository'
(p/'abc/subagents').mkdir(parents=True); (p/'abc.jsonl').write_text('{}\\n'); (p/'abc/subagents/agent-x.jsonl').write_text('{}\\n')
(s/'.claude.json').write_text('{"secret":"synthetic"}'); (s/'plugins').mkdir(); (s/'plugins/cache.txt').write_text('cache')
"""
        subprocess.run(['docker', 'exec', cid, 'python3', '-c', script], check=True)
        class Platform:
            async def _resolve_service_container(self, name): return cid
        class Fake:
            _platform = Platform()
            _static_verifier = False
            _case_name = 'installed-role-smoke-v2'
            _host = 'claude'
            _archive = GuardedDocker._archive
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            fake = Fake(); fake._evidence_root = root / 'evidence'; fake._evidence_root.mkdir()
            asyncio.run(GuardedDocker.download_dir(fake, '/logs/agent', root / 'logs'))
            names = sorted(path.relative_to(root / 'logs').as_posix() for path in (root / 'logs').rglob('*') if path.is_file())
            self.assertEqual(names, ['sessions/projects/-workspace-repository/abc.jsonl', 'sessions/projects/-workspace-repository/abc/subagents/agent-x.jsonl'])
            self.assertFalse(any('.claude.json' in name or 'plugins' in name for name in names))
            subprocess.run(['docker', 'exec', cid, 'sh', '-c', 'ln -s /etc/passwd /logs/agent/sessions/projects/-workspace-repository/link.jsonl'], check=True)
            fake._evidence_root = root / 'second'; fake._evidence_root.mkdir()
            with self.assertRaises(ValueError):
                asyncio.run(GuardedDocker.download_dir(fake, '/logs/agent', root / 'second-logs'))


if __name__ == '__main__':
    unittest.main()
