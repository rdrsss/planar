"""Opt-in measurements of the handoff agent image. No model, no authentication, no network. Not run by `make evals-test`.

Set PLANAR_T045_NOAUTH_CONTROL=1, PLANAR_T046_AGENT_IMAGE to the locally built agent image ID and
PLANAR_T046_SCRATCH to a directory outside the working tree, and run it from `evals/` with the locked environment:

    uv run --project evals --locked python -m unittest planar/cases/cross-host-handoff/controls/measure_agent_image.py

It records, to the scratch directory only (`measure-agent-image.json`):

* the CLI, Git, user, `setsid` and Python versions;
* the writable directories under /dev for the agent user, and the three `/proc/sysvipc` files;
* the return code `docker exec ... bash -c` gives for a killed source session, three times per host, under the
  fixed session wrapper and the watcher, and the code of a stand-in that exits 3 through `| tee`;
* the path probe: what `claude -p` and `codex exec` leave outside /workspace in a container with no credential,
  and whether each path is on that host's removal list.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True  # nothing may be written into the case, which is in the case digest
HERE = Path(__file__).resolve().parent
CASE = HERE.parent
ADAPTERS = CASE.parents[1] / 'adapters'
sys.path.insert(0, str(ADAPTERS))
sys.path.insert(0, str(CASE))

ENABLED = os.environ.get('PLANAR_T045_NOAUTH_CONTROL') == '1'
IMAGE = os.environ.get('PLANAR_T046_AGENT_IMAGE', '')
SCRATCH = os.environ.get('PLANAR_T046_SCRATCH', '')
RUNS = 3
HARBOR_PREFIX = '(set -o pipefail) 2>/dev/null && set -o pipefail; '
HOME = '/' + 'home' + '/agent'  # the agent user's home, never a literal machine path


def docker(*argv, check=True, timeout=120, text=True):
    return subprocess.run(['docker', *argv], check=check, capture_output=True, text=text, timeout=timeout)


def start_container(test):
    """A no-network container of the agent image, set up as the composite's setup does (tools, fixture)."""
    if not IMAGE.startswith('sha256:'):
        test.fail('PLANAR_T046_AGENT_IMAGE must be a local image ID')
    cid = docker('create', '--network=none', '--user', 'root', IMAGE, 'sleep', '1800').stdout.strip()
    test.addCleanup(subprocess.run, ['docker', 'rm', '-f', cid], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    docker('start', cid)
    docker('exec', cid, 'sh', '-c', 'mkdir -p /logs/agent /installed-agent /opt/planar-handoff && chown agent:agent /logs/agent /installed-agent')
    return cid


def upload_tools(cid):
    for name in ('census.py', 'watch_boundary.py'):
        docker('cp', str(CASE / name), cid + ':/opt/planar-handoff/' + name)
    docker('cp', str(CASE / 'controls/stand-ins'), cid + ':/opt/planar-handoff/stand-ins')
    docker('exec', cid, 'chmod', '-R', 'a+rX', '/opt/planar-handoff')


def install_fixture(cid):
    docker('exec', cid, 'mkdir', '-p', '/tmp/fixture-stage')
    for name in ('install_fixture.py', 'fixture-manifest.json', 'fixture'):
        docker('cp', str(CASE / name), cid + ':/tmp/fixture-stage/' + name)
    docker('exec', cid, 'chmod', '-R', 'a+rX', '/tmp/fixture-stage')
    script = 'import sys,json; sys.path.insert(0,"/tmp/fixture-stage"); from install_fixture import install; print(json.dumps(install("/workspace")))'
    return json.loads(docker('exec', '--user', 'agent', cid, 'python3', '-I', '-c', script).stdout)


def census(cid):
    return json.loads(docker('exec', '--user', 'root', cid, 'python3', '-I', '-S', '/opt/planar-handoff/census.py', timeout=150).stdout)


def agent_env(host):
    env = ['-e', 'PLANAR_HOME=/workspace/home']
    if host == 'claude':
        env += ['-e', 'CLAUDE_CONFIG_DIR=/logs/agent/sessions', '-e', 'ANTHROPIC_API_KEY=', '-e', 'ANTHROPIC_AUTH_TOKEN=', '-e', 'CLAUDE_CODE_OAUTH_TOKEN=']
    else:
        env += ['-e', 'CODEX_HOME=/installed-agent/codex-home', '-e', 'OPENAI_API_KEY=', '-e', 'CODEX_API_KEY=']
    return env


def stand_in(host, name):
    """The wrapped stand-in command, built by the production functions, and the marker it carries."""
    import handoff_agent
    marker = 'claude --verbose --output-format=stream-json' if host == 'claude' else 'codex exec '
    stream = handoff_agent.STREAM_FILES[host]
    os.environ['PLANAR_T046_STAND_IN_SOURCE'] = name
    try:
        command, _ = handoff_agent.stand_in_command(CASE, 'source-', marker, stream)
    finally:
        del os.environ['PLANAR_T046_STAND_IN_SOURCE']
    return handoff_agent.wrap_run_command(command), marker


@unittest.skipUnless(ENABLED, 'explicit no-auth, no-network measurement')
class AgentImage(unittest.TestCase):
    def setUp(self):
        if not SCRATCH or not Path(SCRATCH).is_absolute():
            self.fail('PLANAR_T046_SCRATCH must be an absolute directory outside the working tree')
        self.scratch = Path(SCRATCH)
        self.scratch.mkdir(parents=True, exist_ok=True)
        self.record = {}

    def tearDown(self):
        path = self.scratch / 'measure-agent-image.json'
        existing = json.loads(path.read_text()) if path.is_file() else {}
        existing.update(self.record)
        path.write_text(json.dumps(existing, indent=2, sort_keys=True) + '\n')

    def test_versions_dev_and_sysvipc(self):
        cid = start_container(self)

        def out(*argv, user='root'):
            return docker('exec', '--user', user, cid, *argv).stdout.strip()
        versions = {'claude': out('claude', '--version'), 'codex': out('codex', '--version').splitlines()[-1],
                    'git_version': out('sh', '-c', 'git --version'), 'user': out('id', '-un', user='agent'),
                    'setsid': out('setsid', '--version'), 'python3': out('python3', '--version')}
        self.assertEqual(versions['claude'], '2.1.329 (Claude Code)')
        self.assertEqual(versions['codex'], 'codex-cli 0.171.0')
        self.assertEqual(versions['git_version'], 'git version 2.39.5')
        self.assertEqual(versions['user'], 'agent')
        writable = sorted(out('find', '/dev', '-type', 'd', '-writable', user='agent').split())
        self.assertTrue(writable and set(writable) <= {'/dev/shm', '/dev/mqueue'}, writable)
        sysvipc = {}
        for name in ('shm', 'msg', 'sem'):
            text = out('cat', '/proc/sysvipc/' + name)
            sysvipc[name] = text
            self.assertEqual(len([line for line in text.splitlines() if line.strip()]), 1, 'sysvipc ' + name + ' holds more than its header')
        self.record['versions'] = {**versions, 'dev_writable_directories': writable, 'sysvipc_header_lines_only': True}

    def killed_code(self, host, name, watched):
        """One run: the watcher (when `watched`) identifies and kills the stand-in's session; return `docker exec`'s code."""
        import handoff_agent
        cid = start_container(self)
        upload_tools(cid)
        install_fixture(cid)
        manifest = json.loads((CASE / 'fixture-manifest.json').read_text())
        command, marker = stand_in(host, name)
        watcher = None
        if watched:
            argv = ['docker', 'exec', '--user', 'agent', cid, 'python3', '-I', '-S', handoff_agent.TOOLS + '/watch_boundary.py',
                    handoff_agent.PROJECT, handoff_agent.NOTES, manifest['files']['repository/NOTES.md'], marker]
            watcher = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            self.assertEqual(json.loads(watcher.stdout.readline())['event'], 'ready')
        result = subprocess.run(['docker', 'exec', '-w', '/workspace', *agent_env(host), '--user', 'agent', cid, 'bash', '-c', HARBOR_PREFIX + command],
                                capture_output=True, text=True, timeout=120)
        final = None
        if watcher is not None:
            for line in watcher.stdout.read().splitlines():
                row = json.loads(line)
                if row.get('event') in ('kill', 'session-ambiguous'):
                    final = row
            watcher.wait(timeout=10)
            watcher.stdout.close()
        return result.returncode, final, result.stdout

    def test_return_codes_of_a_killed_session(self):
        out = {}
        for host in ('claude', 'codex'):
            codes = []
            for _ in range(RUNS):
                code, final, stdout = self.killed_code(host, host + '-partial', True)
                self.assertTrue(final and final['event'] == 'kill' and final['predicate_held'] and final['killed'], (host, final))
                codes.append(code)
            out[host] = codes
        flat = {code for codes in out.values() for code in codes}
        self.assertEqual(len(flat), 1, 'the runs disagree: %r' % (out,))
        self.assertNotIn(0, flat)
        self.assertNotIn(3, flat)
        code, _, stdout = self.killed_code('claude', 'exit-three', False)
        self.assertEqual(code, 3, 'the return code did not survive `| tee`')
        self.record['killed_return_codes'] = {'per_host_runs': out, 'observed': sorted(flat), 'exit_three_through_tee': code}

    def test_path_probe(self):
        import transfer
        result = {}
        for host, argv in (('claude', ['claude', '-p', 'probe']), ('codex', ['codex', 'exec', '--skip-git-repo-check', 'probe'])):
            cid = start_container(self)
            upload_tools(cid)
            if host == 'codex':
                docker('exec', '--user', 'agent', cid, 'mkdir', '-p', '/installed-agent/codex-home')  # the hook's own _ensure_agent_owned_dir
            before = census(cid)
            docker('exec', '--user', 'agent', *agent_env(host), '-w', '/workspace', cid, 'timeout', '25', *argv, check=False, timeout=60)
            after = census(cid)
            diff = transfer.census_diff(before, after)
            unlisted = [e for e in diff['entries'] if not any(transfer._listed(e['path'], h, HOME) for h in [host])]
            result[host] = {'new_or_changed_paths': len(diff['entries']), 'unlisted_on_its_host_list': unlisted, 'sysvipc_changed': diff['sysvipc']}
            self.assertEqual(unlisted, [], host + ' left paths its removal list does not name')
            self.assertEqual(diff['sysvipc'], [])
        self.record['path_probe'] = result


if __name__ == '__main__':
    unittest.main()
