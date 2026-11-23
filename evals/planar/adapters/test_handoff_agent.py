"""Model-free tests of the handoff composite and both hooks' handoff branches (plan step C3).

Every input is synthetic: a fake container environment, a fake host-side Docker, fake delegates,
synthetic streams, censuses and needles. No test starts a container, a model, or reads a real
credential. Each check of `setup`, S1 to S10 and T1 to T8 is driven through the real call site;
replacing that check with a no-op fails the test named for it.
"""
import ast
import asyncio
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import zlib
from unittest.mock import AsyncMock, patch

from harbor.agents.installed.base import NonZeroAgentExitCodeError
from harbor.agents.installed.claude_code import ClaudeCode
from harbor.agents.installed.codex import Codex

import handoff_agent
import smoke_claude
import smoke_codex
from handoff_agent import HandoffRefused
from handoff_fakes import CASE, CID, HOME_VALUE, MANIFEST, NEEDLE, ROWS, FakeResult, Harness, stream, tar_of

TOKEN = 'sk-ant-oat01-' + 'x' * 40
ADAPTERS = Path(__file__).resolve().parent


class Base(unittest.IsolatedAsyncioTestCase):
    async def ready(self, row='cx-partial', **kw):
        h = Harness(self, row, **kw)
        await h.setup()
        return h

    async def sourced(self, row='cx-checks', **kw):
        h = await self.ready(row, **kw)
        if ROWS[row]['stimulus'] == 'controlled-crash-sigkill':
            await h.source(code=137, raised=NonZeroAgentExitCodeError('Command failed (exit 137): x'))
        else:
            await h.source()
        return h

    def refusal(self, h):
        return json.loads((h.evidence / 'handoff/target-refused.json').read_text())


class LoaderAndConstants(unittest.TestCase):
    def test_case_loader_refuses_unlisted_name(self):
        for name in ('handoff', 'census', 'watch_boundary', '../boundary', 'capture.py'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'unsupported handoff module'):
                handoff_agent.load_handoff_module(CASE, name)

    def test_case_loader_refuses_link(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            (root / 'real.py').write_text('X = 1\n')
            (root / 'boundary.py').symlink_to(root / 'real.py')
            with self.assertRaisesRegex(ValueError, 'unsafe handoff case module'):
                handoff_agent.load_handoff_module(root, 'boundary')

    def test_case_loader_loads_each_listed_module(self):
        for name in handoff_agent.MODULES:
            with self.subTest(name=name):
                module = handoff_agent.load_handoff_module(CASE, name)
                self.assertEqual(module.__name__, '_planar_handoff_' + name)

    def test_handoff_agent_does_not_import_clean_revision_support(self):
        for name in ('handoff_agent.py', 'handoff_gate.py', 'handoff_release.py'):
            tree = ast.parse((ADAPTERS / name).read_text())
            names = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
            names |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
            self.assertNotIn('clean_revision_support', names, name)

    def test_t2_minimum_is_step_verifier_and_after_step(self):
        self.assertEqual(handoff_agent.TARGET_START_MINIMUM_SECONDS, 1200 + 300 + 125)
        self.assertEqual(handoff_agent.TARGET_START_MINIMUM_SECONDS, 1625)

    def test_half_work_bounds_fit_step(self):
        for step in ('source', 'target'):
            self.assertGreaterEqual(handoff_agent.cli_seconds_left(step), 900, step)
        self.assertEqual(handoff_agent.cli_seconds_left('source'), 975)
        self.assertEqual(handoff_agent.cli_seconds_left('target'), 925)

    def test_harbor_exit_code_parser(self):
        self.assertEqual(handoff_agent.harbor_exit_code('Command failed (exit 137): claude ...'), 137)
        self.assertEqual(handoff_agent.harbor_exit_code('Command failed (exit -9): x'), -9)
        for text in ('no prefix', 'prefix later: Command failed (exit 1): x', 'Command failed (exit x): y', '', None, 5):
            self.assertIsNone(handoff_agent.harbor_exit_code(text), repr(text))

    def test_wrapped_command_keeps_pipefail(self):
        wrapped = handoff_agent.wrap_run_command('false | cat')
        self.assertEqual(wrapped, 'setsid --fork --wait bash -o pipefail -c ' + "'false | cat'")
        inner = subprocess.run(['bash', '-o', 'pipefail', '-c', 'false | cat']).returncode
        plain = subprocess.run(['bash', '-c', 'false | cat']).returncode
        self.assertNotEqual(inner, 0)
        self.assertEqual(plain, 0)


class SetupTests(Base):
    async def test_setup_order_identity_versions_tools_census_fixture(self):
        h = await self.ready('cx-checks')
        kinds = []
        for event in h.events:
            if event[0] == 'host' and event[1][:2] == ['docker', 'inspect']: kinds.append('identity')
            elif event[0] == 'exec' and event[2].endswith('--version'): kinds.append('version')
            elif event[0] == 'exec' and event[1] == 'root' and 'rm -rf' in event[2]: kinds.append('removal')
            elif event[0] == 'exec' and event[1] == 'root' and 'ls -d' in event[2]: kinds.append('confirm')
            elif event[0] == 'host' and any(a.endswith('census.py') for a in event[1]): kinds.append('census')
            elif event[0] == 'host' and event[1][:2] == ['docker', 'top']: kinds.append('process-census')
            elif event[0] == 'exec' and 'install_fixture' in event[2]: kinds.append('fixture')
        # Each root script runs once per host (claude, then codex): the pre-check, the listing kept after the
        # version checks, the removal, then the confirm.
        self.assertEqual(kinds, ['identity'] + ['confirm'] * 2 + ['version'] * 2 + ['confirm'] * 2 + ['removal'] * 2
                         + ['confirm'] * 2 + ['census', 'process-census', 'fixture'])
        self.assertTrue(h.env.uploads)
        self.assertEqual(h.sequence, [], 'setup runs no delegate work')

    async def test_setup_removes_paths_the_version_checks_made(self):
        h = await self.ready('cx-checks')
        baseline = h.provenance('baseline.json')
        self.assertEqual(baseline['version_check_paths'], [HOME_VALUE + '/.codex'])
        self.assertEqual(baseline['agent_home'], HOME_VALUE)
        self.assertFalse([p for p in h.host.census_paths if '/.codex' in p], 'the baseline census holds none of the made paths')
        self.assertFalse(h.env.paths)
        for row in ('cx-checks', 'xc-checks'):
            with self.subTest(row=row):
                h = await self.sourced(row)
                await h.target()
                self.assertFalse((h.evidence / 'handoff/target-census-diff.json').exists(), 'T5 diff is empty')

    async def test_setup_refuses_listed_path_before_version_checks(self):
        for path in (HOME_VALUE + '/.claude.json', '/tmp/codex-secrets'):
            with self.subTest(path=path):
                h = Harness(self, 'cx-checks')
                h.env.paths.add(path)
                with self.assertRaisesRegex(HandoffRefused, 'baseline is not clean: baseline-not-clean'):
                    await h.setup()
                commands = [e[2] for e in h.events if e[0] == 'exec']
                self.assertFalse([c for c in commands if c.endswith('--version')], 'no version check ran')
                self.assertFalse([c for c in commands if 'rm -rf' in c], 'no removal ran')
                self.assertFalse([e for e in h.events if e[0] == 'host' and any(a.endswith('census.py') for a in e[1])])
                self.assertFalse([c for c in commands if 'install_fixture' in c])

    async def test_setup_refuses_when_removal_leaves_a_listed_path(self):
        h = Harness(self, 'cx-checks')
        h.env.survive.add(HOME_VALUE + '/.codex')
        with self.assertRaisesRegex(HandoffRefused, 'baseline is not clean: setup-removal-incomplete'):
            await h.setup()
        commands = [e[2] for e in h.events if e[0] == 'exec']
        self.assertFalse([e for e in h.events if e[0] == 'host' and any(a.endswith('census.py') for a in e[1])])
        self.assertFalse([c for c in commands if 'install_fixture' in c])

    async def test_fake_listing_agrees_with_confirm_script(self):
        from handoff_agent import load_handoff_module
        transfer = load_handoff_module(CASE, 'transfer')
        with tempfile.TemporaryDirectory() as temp:
            home = str(Path(temp).resolve())
            arg0 = Path(home) / '.codex/tmp/arg0-linux/codex-arg0synthetic'
            arg0.mkdir(parents=True)
            for name in ('.lock', 'codex-linux-sandbox', 'apply_patch', 'applypatch'):
                (arg0 / name).write_text('synthetic\n')
            script = transfer.confirm_script('codex', home).splitlines()
            real = subprocess.run(['bash', '-c', '\n'.join(line for line in script if line.startswith(('set -u', 'for p in')))],
                                  capture_output=True, text=True, check=True).stdout.splitlines()
            real = [line for line in real if line.startswith(home)]
            self.assertEqual(real, [home + '/.codex'])
            h = Harness(self, 'cx-checks')
            h.env.paths.update({home + '/.codex', home + '/.codex/tmp', str(arg0), *(str(arg0 / n) for n in ('.lock', 'codex-linux-sandbox', 'apply_patch', 'applypatch'))})
            fake = h.env._listing(transfer.confirm_script('codex', home))
            self.assertEqual([line for line in fake if line.startswith(home)], real)

    async def test_setup_asserts_clean_baseline(self):
        cases = {'an agent log entry': lambda host: host.census_paths.update({'/logs/agent/x': {'t': 'f'}}),
                 'a listed removal path': lambda host: host.census_paths.update({'/tmp/codex-secrets': {'t': 'd'}}),
                 'a dev shm entry': lambda host: host.census_paths.update({'/dev/shm/x': {'t': 'f'}}),
                 'a sysvipc entry': lambda host: host.sysvipc.update({'shm': 'header\nrow\n'})}
        for name, plant in cases.items():
            with self.subTest(name):
                h = Harness(self, 'cx-checks')
                plant(h.host)
                with self.assertRaisesRegex(HandoffRefused, 'baseline is not clean'):
                    await h.setup()
                self.assertEqual([e for e in h.events if e[0] == 'exec' and 'install_fixture' in e[2]], [], 'no fixture install after a bad baseline')

    async def test_s6_and_t3_compare_with_setup_census(self):
        h = await self.ready('cx-checks')
        h.host.process = ['1 0 sleep infinity', '77 1 claude --verbose']
        with self.assertRaisesRegex(HandoffRefused, 'process-left-behind'):
            await h.source()
        self.assertFalse(h.provenance('source-outcome.json')['declared'])
        h = await self.sourced('cx-checks')
        h.host.process = ['1 0 sleep infinity', '88 1 sleep 100']
        with self.assertRaisesRegex(HandoffRefused, 'T3'):
            await h.target()
        self.assertEqual(self.refusal(h)['step'], 'T3')


class SourceTests(Base):
    async def test_stop_row_declared_and_records(self):
        h = await self.sourced('cx-checks')
        outcome = h.provenance('source-outcome.json')
        self.assertTrue(outcome['declared'])
        self.assertEqual(h.provenance('source-credential-scan.json')['status'], 'absent')
        self.assertTrue((h.evidence / 'handoff/boundary/capture.json').is_file())
        self.assertEqual(h.provenance('active.json'), {'step': 'source', 'host': 'claude'})

    async def test_kill_row_declared_with_bound_code_and_watcher(self):
        h = await self.sourced('cx-partial')
        outcome = h.provenance('source-outcome.json')
        self.assertTrue(outcome['declared'], outcome['reason'])
        self.assertEqual(outcome['watcher']['event'], 'kill')
        self.assertEqual(outcome['kill_time'], '2026-11-22T21:00:05.000000Z')
        self.assertTrue((h.evidence / 'handoff/watcher.jsonl').is_file())
        argv = h.spawned[0]
        self.assertEqual(argv[:4], ['docker', 'exec', '--user', 'agent'], 'the watcher runs as the agent user')
        # the fired-watcher race: S5 still sends the shell kill, it may fail on a gone pid, and that is no defect
        self.assertIn(['sh', '-c', 'kill 99'], [call[5:8] for call in h.host.calls])
        self.assertIs(outcome['watcher_stop']['gone'], True)
        self.assertIsNone(outcome['watcher_stop']['reason'])

    async def test_s5_stops_an_unfired_watcher_through_a_shell_and_confirms_it(self):
        with patch.object(handoff_agent, 'WATCHER_EXIT_SECONDS', 0.05), patch.object(handoff_agent, 'WATCHER_GONE_PAUSE_SECONDS', 0):
            h = await self.ready('cx-partial')
            with self.assertRaisesRegex(HandoffRefused, 'source-undeclared-failure: kill-not-recorded'):
                await h.source(fired=False)
        calls = h.host.calls
        shells = [i for i, argv in enumerate(calls) if argv[5:8] == ['sh', '-c', 'kill 99']]
        self.assertEqual(len(shells), 1, 'one signal, sent through the shell inside the container')
        self.assertFalse([argv for argv in calls if len(argv) > 5 and argv[5] == 'kill'], 'the image has no kill executable')
        self.assertTrue([argv for argv in calls[shells[0] + 1:] if argv[:2] == ['docker', 'top']], 'a docker top read after the signal')
        outcome = h.provenance('source-outcome.json')
        self.assertFalse(outcome['declared'])
        self.assertEqual(outcome['reason'], 'kill-not-recorded')
        self.assertTrue(outcome['process_scan_ok'])
        self.assertEqual(outcome['process_scan']['observed'], outcome['process_scan']['baseline'])
        self.assertIsNone(outcome['watcher'])
        self.assertEqual(outcome['watcher_stop'], {'signalled': True, 'client_exited': True, 'gone': True, 'reason': None})
        lines = (h.evidence / 'handoff/watcher.jsonl').read_text().splitlines()
        self.assertEqual([json.loads(line)['event'] for line in lines], ['ready'])

    async def test_s5_fails_closed_when_the_watcher_is_not_stopped(self):
        refused = 'source-undeclared-failure: watcher-not-stopped'
        for mode in ('fails', 'ignored'):
            with self.subTest(kill_mode=mode), patch.object(handoff_agent, 'WATCHER_EXIT_SECONDS', 0.05), \
                    patch.object(handoff_agent, 'WATCHER_GONE_PAUSE_SECONDS', 0):
                h = await self.ready('cx-partial')
                h.host.kill_mode = mode
                with self.assertRaisesRegex(HandoffRefused, refused):
                    await h.source(fired=False)
                outcome = h.provenance('source-outcome.json')
                self.assertFalse(outcome['declared'])
                self.assertEqual(outcome['reason'], 'watcher-not-stopped')
                self.assertEqual(outcome['watcher_stop'], {'signalled': mode == 'ignored', 'client_exited': False, 'gone': False,
                                                           'reason': 'watcher-not-stopped'})
                self.assertFalse(outcome['process_scan_ok'])
                self.assertEqual(h.processes[0].returncode, -9, 'the fake client was killed')
        with self.subTest(census='header only'), patch.object(handoff_agent, 'WATCHER_EXIT_SECONDS', 0.05), \
                patch.object(handoff_agent, 'WATCHER_GONE_PAUSE_SECONDS', 0):
            h = await self.ready('cx-partial')
            h.host.top_header_only = True
            with self.assertRaisesRegex(ValueError, 'process census unavailable'):
                await h.source(fired=False)
            self.assertFalse((h.evidence / 'handoff/source-outcome.json').exists())

    async def test_watcher_runs_only_on_partial_rows(self):
        stop = await self.sourced('cx-checks')
        self.assertEqual(stop.spawned, [])
        partial = await self.sourced('xc-partial')
        self.assertEqual(len(partial.spawned), 1)
        self.assertEqual(partial.spawned[0][-1], 'codex exec ', 'the Codex run marker')

    async def test_undeclared_failure_raises_at_s10_and_target_refuses_at_t1(self):
        h = await self.ready('cx-partial')
        with self.assertRaisesRegex(HandoffRefused, 'source-undeclared-failure'):
            await h.source(code=1, raised=NonZeroAgentExitCodeError('Command failed (exit 1): x'))
        outcome = h.provenance('source-outcome.json')
        self.assertFalse(outcome['declared'])
        self.assertEqual(outcome['reason'], 'return-code-mismatch')
        # the boundary capture exists: S8 ran before S10 raised
        self.assertTrue((h.evidence / 'handoff/boundary/capture.json').is_file())
        before = list(h.sequence)
        with self.assertRaisesRegex(HandoffRefused, 'T1'):
            await h.target()
        self.assertEqual(h.sequence, before, 'no target delegate step and so no credential read')
        self.assertEqual(self.refusal(h)['step'], 'T1')

    async def test_s7_takes_code_from_terminal_record(self):
        h = await self.sourced('cx-partial')
        self.assertTrue(h.provenance('source-outcome.json')['declared'])
        h = await self.ready('cx-partial')
        with self.assertRaisesRegex(HandoffRefused, 'return-code-unknown'):
            await h.source(code=None, raised=NonZeroAgentExitCodeError('x'))
        self.assertEqual(h.provenance('source-outcome.json')['reason'], 'return-code-unknown')

    async def test_s7_refuses_exception_mismatch(self):
        h = await self.ready('cx-partial')
        with self.assertRaisesRegex(HandoffRefused, 'exception-mismatch'):
            await h.source(code=137, raised=NonZeroAgentExitCodeError('x'), exception_type='ValueError')

    async def test_unbound_killed_codes_declare_no_sigkill_row(self):
        h = await self.ready('cx-partial')
        h.agent._modules['source_outcome'].KILLED_RETURN_CODES = ()
        with self.assertRaisesRegex(HandoffRefused, 'killed-codes-unbound'):
            await h.source(code=137, raised=NonZeroAgentExitCodeError('x'))

    async def test_s7_reads_claude_and_codex_stream_files(self):
        for row, path in (('cx-checks', '/logs/agent/claude-code.txt'), ('xc-checks', '/logs/agent/codex.txt')):
            with self.subTest(row=row):
                h = await self.ready(row)
                await h.source()
                events = [e for e in h.events if e in (('archive', path), ('write', 'source-outcome.json'))]
                self.assertEqual(events, [('archive', path), ('write', 'source-outcome.json')], 'read before the record write')

    async def test_s7_keeps_stream_bytes_in_host_evidence(self):
        h = await self.sourced('cx-checks')
        self.assertEqual((h.evidence / 'handoff/source-stream.txt').read_bytes(), stream('claude'))

    async def test_s7_missing_stream_is_undeclared(self):
        h = await self.ready('cx-checks')
        h.env.archives.pop('/logs/agent/claude-code.txt')
        with self.assertRaisesRegex(HandoffRefused, 'stream-missing'):
            await h.source()
        self.assertFalse((h.evidence / 'handoff/source-stream.txt').exists())

    async def test_stream_error_event_is_undeclared(self):
        h = await self.ready('xc-checks')
        h.stream('codex', error=True)
        with self.assertRaisesRegex(HandoffRefused, 'stream-error'):
            await h.source()

    async def test_s8_refuses_pack_file(self):
        h = await self.ready('cx-checks')
        h.host.workspace['repository/.git/objects/pack/pack-' + 'a' * 40 + '.pack'] = 'd' * 64
        with self.assertRaisesRegex(HandoffRefused, 'git-pack-unlisted'):
            await h.source()
        self.assertTrue(h.provenance('source-outcome.json')['declared'], 'the stop itself was declared')

    async def test_s8_refuses_a_new_workspace_file_outside_the_declared_set(self):
        h = await self.ready('cx-checks')
        h.host.workspace['leak.txt'] = 'e' * 64
        with self.assertRaisesRegex(HandoffRefused, 'scope-new'):
            await h.source()

    async def test_s9_refuses_needle_in_git_object(self):
        h = await self.ready('cx-checks')
        blob = zlib.compress(b'blob %d\0' % len(NEEDLE) + NEEDLE)
        path = 'repository/.git/objects/45/' + 'b' * 38
        self.assertNotIn(NEEDLE, blob)
        h.workspace_archive({path: blob})
        with patch.dict(os.environ, {'PLANAR_T046_SYNTHETIC_NEEDLE_PATH': str(self.needle_file(h))}):
            with self.assertRaisesRegex(HandoffRefused, 'credential-hit'):
                await h.source()
        scan = h.provenance('source-credential-scan.json')
        self.assertEqual(scan['paths'], [path])
        self.assertNotIn(NEEDLE.decode(), json.dumps(scan))
        before = list(h.sequence)
        with self.assertRaisesRegex(HandoffRefused, 'T1'):
            await h.target()
        self.assertEqual(h.sequence, before, 'no target command ran')

    def needle_file(self, h):
        path = h.root / 'needle.txt'
        path.write_bytes(NEEDLE + b'\n')
        return path

    async def test_s9_reads_only_the_source_credential(self):
        for row, host in (('cx-checks', 'claude'), ('xc-checks', 'codex')):
            with self.subTest(row=row):
                h = await self.ready(row)
                calls = []
                original = h.agent._needles
                h.agent._needles = lambda source_host: calls.append(source_host) or original(source_host)
                await h.source()
                self.assertEqual(calls, [host])
                target_reader = AsyncMock()
                with patch.object(Codex, '_resolve_auth_json_path', target_reader):
                    await h.target()
                self.assertEqual(calls, [host], 'the target step never reads the source credential')

    async def test_needles_come_from_the_source_host_credential(self):
        h = await self.ready('cx-checks')
        token = h.root / 'token'
        token.write_text(TOKEN + '\n')
        codex = h.root / 'auth.json'
        codex.write_text(json.dumps({'auth_mode': 'chatgpt', 'tokens': {'access_token': 'a' * 30, 'short': 'abc'}}))
        env = {key: value for key, value in os.environ.items() if key != 'PLANAR_T045_NOAUTH_CONTROL'}
        env.update(PLANAR_T044_CLAUDE_TOKEN_PATH=str(token), CODEX_AUTH_JSON_PATH=str(codex))
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(h.agent._needles('claude'), [TOKEN.encode()])
            self.assertEqual(h.agent._needles('codex'), [b'a' * 30])

    async def test_source_run_leaves_agent_logs_to_harbors_sync(self):
        h = await self.sourced('cx-checks')
        setup_end = max(i for i, e in enumerate(h.events) if e[0] == 'exec' and 'install_fixture' in e[2])
        touching = [e for e in h.events[setup_end:] if e[0] == 'exec' and '/logs/agent' in e[2]]
        self.assertEqual(touching, [], 'no composite exec command in the source step touches /logs/agent (setup\'s root scripts come before)')

    async def test_source_requires_setup_and_the_row_instruction(self):
        h = Harness(self, 'cx-checks')
        with self.assertRaisesRegex(ValueError, 'setup has not run'):
            await h.source()
        h = await self.ready('cx-checks')
        with self.assertRaisesRegex(ValueError, 'does not match'):
            await h.agent.run('anything else', h.env, object())
        await h.source()
        with self.assertRaisesRegex(ValueError, 'already started'):
            await h.source()


class TargetTests(Base):
    async def test_target_runs_the_half_in_order_before_any_target_command(self):
        h = await self.sourced('cx-checks')
        seen = {}

        async def setup(environment):
            seen['start'] = (h.evidence / 'handoff/target-start.json').exists()
            seen['step'] = (h.evidence / 'handoff/step-target.json').exists()
            seen['active'] = h.provenance('active.json')
            seen['prefix'] = h.delegates['codex']._step_prefix
        h.delegates['codex'].setup = setup
        await h.target()
        self.assertEqual(seen, {'start': True, 'step': True, 'active': {'step': 'target', 'host': 'codex'}, 'prefix': 'target-'})
        removal = [i for i, e in enumerate(h.events) if e[0] == 'exec' and e[1] == 'root' and '-delete' in e[2]]
        removal = removal[2:]  # setup's two removals (claude, codex) come first; T4 is the next one
        census = [i for i, e in enumerate(h.events) if e[0] == 'host' and any(a.endswith('census.py') for a in e[1])]
        start = h.events.index(('write', 'target-start.json'))
        self.assertTrue(removal and census[-1] > removal[0] and start > census[-1], 'T4, then T5, then T6')
        self.assertEqual(h.provenance('step-target.json')['host'], 'codex')

    async def test_t4_removes_logs_and_listed_paths_as_root(self):
        h = await self.sourced('cx-checks')
        await h.target()
        scripts = [e[2] for e in h.events if e[0] == 'exec' and e[1] == 'root' and '-delete' in e[2]]
        self.assertEqual(len(scripts), 3, 'setup removes both lists, then T4 removes the source host list')
        script = scripts[2]
        for needle in ('/logs/agent', '/dev/shm', '/dev/mqueue', '/tmp/planar-smoke-market', HOME_VALUE + '/.claude'):
            self.assertIn(needle, script)

    async def test_t4_refuses_a_restored_log_entry_that_survives(self):
        h = await self.sourced('cx-checks')
        h.env.residue = ['/logs/agent/.hidden-restored']
        with self.assertRaisesRegex(HandoffRefused, 'T4'):
            await h.target()
        self.assertEqual(self.refusal(h), {**self.refusal(h), 'step': 'T4', 'reason': 'residue-after-removal'})

    async def test_t4_refuses_each_listed_path_left_after_removal(self):
        from handoff_agent import load_handoff_module
        transfer = load_handoff_module(CASE, 'transfer')
        for row, host in (('cx-checks', 'claude'), ('xc-checks', 'codex')):
            for path in transfer.REMOVAL_PATHS[host]:
                with self.subTest(host=host, path=path):
                    h = await self.sourced(row)
                    h.env.residue = [transfer.expand(path, HOME_VALUE)]
                    before = list(h.sequence)
                    with self.assertRaisesRegex(HandoffRefused, 'T4'):
                        await h.target()
                    self.assertEqual(h.sequence, before)

    async def test_t4_refuses_dev_shm_entry_left_after_removal(self):
        h = await self.sourced('cx-checks')
        h.env.residue = ['/dev/shm/x']
        with self.assertRaisesRegex(HandoffRefused, 'T4'):
            await h.target()

    async def test_t4_refuses_a_changed_tools_directory(self):
        h = await self.sourced('cx-checks')
        h.env.tool_override = {**h.agent._tool_hashes, 'census.py': '0' * 64}
        with self.assertRaisesRegex(HandoffRefused, 'T4'):
            await h.target()
        self.assertEqual(self.refusal(h)['reason'], 'tools-directory-differs')

    async def test_t5_refuses_planted_diff(self):
        h = await self.sourced('cx-checks')
        h.host.census_paths[HOME_VALUE + '/.gitconfig'] = {'t': 'f', 's': 5}
        before = list(h.sequence)
        with self.assertRaisesRegex(HandoffRefused, 'T5'):
            await h.target()
        self.assertEqual(self.refusal(h)['reason'], 'census-changed')
        self.assertEqual(h.sequence, before)

    async def test_t5_refuses_planted_dev_shm_entry(self):
        h = await self.sourced('cx-checks')
        h.host.census_paths['/dev/shm/x'] = {'t': 'f', 's': 1}
        with self.assertRaisesRegex(HandoffRefused, 'T5'):
            await h.target()

    async def test_t5_refuses_other_host_path_left_by_source(self):
        for row, planted in (('cx-checks', HOME_VALUE + '/.codex/x'), ('xc-checks', HOME_VALUE + '/.claude.json')):
            with self.subTest(row=row):
                h = await self.sourced(row)
                h.host.census_paths[planted] = {'t': 'f', 's': 1}
                with self.assertRaisesRegex(HandoffRefused, 'T5'):
                    await h.target()
                self.assertEqual(self.refusal(h)['reason'], 'census-changed')

    SYNTHETIC_MARKET = ('/tmp/planar-smoke-market', '/tmp/planar-smoke-market/.agents', '/tmp/planar-smoke-market/.agents/plugins',
                        '/tmp/planar-smoke-market/.agents/plugins/marketplace.json', '/tmp/planar-smoke-market/plugins',
                        '/tmp/planar-smoke-market/plugins/planar', '/tmp/planar-smoke-market/plugins/planar/plugin.json')

    def plant_synthetic_market(self, h):
        # What the Codex hook's setup uploads, labelled synthetic: made as `FakeEnvironment._make_version_paths` makes its paths.
        for path in self.SYNTHETIC_MARKET:
            h.env.paths.add(path)
            h.host.census_paths[path] = {'t': 'f' if path.endswith('.json') else 'd', 's': 1}

    async def test_t5_passes_codex_source_market_with_the_codex_list(self):
        h = await self.sourced('xc-checks')
        self.plant_synthetic_market(h)
        await h.target()
        self.assertEqual(h.provenance('target-start.json')['census_diff'], {'entries': [], 'sysvipc': []})
        self.assertFalse((h.evidence / 'handoff/target-refused.json').exists())
        # the same plants with the entry missing from the Codex list: T5 names the path as new
        h = await self.sourced('xc-checks')
        self.plant_synthetic_market(h)
        transfer = h.agent._modules['transfer']
        short = tuple(p for p in transfer.REMOVAL_PATHS['codex'] if p != '/tmp/planar-smoke-market')
        with patch.dict(transfer.REMOVAL_PATHS, {'codex': short}):
            with self.assertRaisesRegex(HandoffRefused, 'T5'):
                await h.target()
        self.assertEqual(self.refusal(h)['step'], 'T5')
        self.assertEqual(self.refusal(h)['reason'], 'census-changed')
        diff = json.loads((h.evidence / 'handoff/target-census-diff.json').read_text())
        self.assertIn('/tmp/planar-smoke-market', json.dumps(diff))

    async def test_empty_listing_read_as_none_from_harbor(self):
        for row in ('cx-checks', 'xc-checks'):
            with self.subTest(row=row):
                h = Harness(self, row)
                h.env.none_for_empty = True
                await h.setup()
                self.assertEqual(h.provenance('baseline.json')['version_check_paths'], [HOME_VALUE + '/.codex'])
                await h.source()
                await h.target()
                self.assertTrue((h.evidence / 'handoff/target-start.json').exists())
                self.assertFalse((h.evidence / 'handoff/target-refused.json').exists())

    async def test_t5_refuses_sysvipc_segment(self):
        for name in ('shm', 'msg', 'sem'):
            with self.subTest(name=name):
                h = await self.sourced('cx-checks')
                h.host.sysvipc[name] = 'header\n0 1 2\n'
                with self.assertRaisesRegex(HandoffRefused, 'T5'):
                    await h.target()
                self.assertEqual(self.refusal(h), {**self.refusal(h), 'step': 'T5', 'reason': 'sysvipc-changed'})

    async def test_t6_refuses_a_start_capture_that_differs_in_one_field(self):
        edits = {'branch': lambda host: setattr(host, 'branch', 'other'),
                 'head': lambda host: setattr(host, 'head', 'f' * 40),
                 'worktrees': lambda host: setattr(host, 'worktrees', host.worktrees + '/workspace/other abc [x]\n'),
                 'status': lambda host: setattr(host, 'status', ' M NOTES.md\n?? extra\n'),
                 'workspace': lambda host: host.workspace.update({'home/projects/colours/prd.md': '9' * 64}),
                 'record': lambda host: setattr(host, 'record', 'changed\n')}
        for field, edit in edits.items():
            with self.subTest(field=field):
                h = await self.sourced('cx-checks')
                edit(h.host)
                before = list(h.sequence)
                with self.assertRaisesRegex(HandoffRefused, 'T6'):
                    await h.target()
                self.assertEqual(h.sequence, before)
                start = h.provenance('target-start.json')
                self.assertIn(field, start['capture_diff'])
                self.assertEqual(h.provenance('active.json')['step'], 'source')

    async def test_refusal_at_t1_writes_record(self):
        h = await self.ready('cx-checks')
        before = list(h.sequence)
        with self.assertRaises(HandoffRefused):
            await h.target()
        self.assertEqual(self.refusal(h)['step'], 'T1')
        self.assertEqual(h.sequence, before)
        self.assertFalse((h.evidence / 'handoff/active.json').exists(), 'no source step ran')

    async def test_refusal_at_t6_writes_record(self):
        h = await self.sourced('xc-checks')
        h.host.head = 'f' * 40
        with self.assertRaises(HandoffRefused):
            await h.target()
        self.assertEqual(self.refusal(h)['step'], 'T6')
        self.assertEqual(h.provenance('active.json')['step'], 'source')
        self.assertFalse((h.evidence / 'handoff/step-target.json').exists())

    async def test_t2_refuses_below_1625_seconds(self):
        h = await self.sourced('cx-checks')
        h.set_time(elapsed=3600 - 1624)
        before = list(h.sequence)
        with self.assertRaisesRegex(HandoffRefused, 'T2'):
            await h.target()
        self.assertEqual(self.refusal(h), {**self.refusal(h), 'step': 'T2', 'reason': 'insufficient-time'})
        self.assertEqual(h.sequence, before, 'no target command and no credential read')

    async def test_t2_passes_above_1625_seconds(self):
        h = await self.sourced('cx-checks')
        h.set_time(elapsed=3600 - 1626)
        await h.target()
        self.assertFalse((h.evidence / 'handoff/target-refused.json').exists())
        self.assertIn(('codex', 'run', 'target-'), h.sequence)

    async def test_t2_refuses_a_1050_second_record(self):
        h = await self.sourced('cx-checks')
        (h.evidence / 'harbor-process.json').write_text(json.dumps({
            'execution_id': h.evidence.name, 'started_monotonic_ns': 1, 'deadline_seconds': 1050, 'absolute_deadline': h.absolute}))
        with patch.dict(os.environ, {'PLANAR_T044_DEADLINE_SECONDS': '1050'}):
            with self.assertRaisesRegex(HandoffRefused, 'T2'):
                await h.target()
        self.assertEqual(self.refusal(h)['reason'], 'invalid-budget')

    async def test_check_target_time_needs_the_handoff_case(self):
        h = await self.sourced('cx-checks')
        with patch.dict(os.environ, {'PLANAR_T044_CASE': 'clean-revision'}):
            with self.assertRaisesRegex(ValueError, 'invalid watchdog'):
                handoff_agent.check_target_time(h.evidence, 1625)

    async def test_the_two_credentials_are_never_resolved_in_the_same_step(self):
        h = await self.sourced('cx-partial')
        await h.target()
        by_step = {}
        for host, kind, prefix in h.sequence:
            by_step.setdefault(prefix, set()).add(host)
        self.assertEqual(by_step, {'source-': {'claude'}, 'target-': {'codex'}})

    async def test_all_four_rows_pass_the_harness_with_synthetic_delegates(self):
        for row in ROWS:
            with self.subTest(row=row):
                h = await self.sourced(row)
                await h.target()
                start = h.provenance('target-start.json')
                self.assertEqual(start['capture_diff'], [])
                self.assertEqual(start['find'], [])
                self.assertEqual(start['census_diff'], {'entries': [], 'sysvipc': []})


class RefusalAndRecords(Base):
    async def test_the_fourteen_records_exist_side_by_side_and_never_change(self):
        h = await self.ready('cx-checks')
        names = ('planar-launch.json', 'planar-terminal.json', 'planar-cleanup.json', 'planar-container.json', 'planar-cli.json',
                 'planar-install-provenance.json', 'planar-preauth.json')
        for host, prefix in (('claude', 'source-'), ('codex', 'target-')):
            delegate = h.real[host]
            delegate._step_prefix = prefix
            for name in names:
                delegate._record(name, {'step': prefix})
        files = sorted(p.name for p in h.evidence.glob('*-planar-*.json'))
        self.assertEqual(files, sorted(p + n for p in ('source-', 'target-') for n in names))
        self.assertEqual(len(files), 14)
        before = (h.evidence / 'source-planar-cleanup.json').read_bytes()
        for delegate in h.real.values():
            with self.assertRaises(FileExistsError):
                delegate._record('planar-cleanup.json', {'step': 'again'})
        self.assertEqual((h.evidence / 'source-planar-cleanup.json').read_bytes(), before)

    async def test_a_handoff_record_outside_a_step_is_refused(self):
        h = await self.ready('cx-checks')
        for delegate in h.real.values():
            with self.assertRaisesRegex(ValueError, 'outside a step'):
                delegate._record('planar-launch.json', {})

    async def test_agent_refuses_a_closed_configuration_difference(self):
        for field, change in (('verifier', {'verifier': {'disable': True}}), ('resume', None), ('policy', {'override_error_policy': {'X': {}}})):
            with self.subTest(field):
                h = Harness(self, 'cx-checks')
                config = json.loads((h.evidence / 'job-config.json').read_text())
                if change is None: config['agents'][0]['resume_trajectory'] = True
                else: config.update(change)
                (h.evidence / 'job-config.json').write_text(json.dumps(config))
                with self.assertRaisesRegex(ValueError, 'closed configuration'):
                    handoff_agent.HandoffAgent(logs_dir=h.evidence / 'logs', model_name='planar-handoff', skip_model_parsing=True, row='cx-checks')

    async def test_agent_refuses_a_row_that_differs_from_the_launcher_row(self):
        h = Harness(self, 'cx-checks')
        with self.assertRaisesRegex(ValueError, 'row must equal'):
            handoff_agent.HandoffAgent(logs_dir=h.evidence / 'logs', model_name='planar-handoff', skip_model_parsing=True, row='xc-checks')


class HookTests(Base):
    """The two hooks' handoff branches, with the real hook classes and Harbor's real exec error path."""

    def case_with_stand_ins(self, h, names=('claude-complete', 'codex-complete')):
        root = h.root / 'case'
        (root / 'controls/stand-ins').mkdir(parents=True)
        for name in names:
            (root / 'controls/stand-ins' / (name + '.sh')).write_text('echo synthetic\n')
        return root

    class Recorder:
        def __init__(self, return_code=0):
            self.commands = []
            self.return_code = return_code

        async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
            self.commands.append((command, env))
            return FakeResult('', self.return_code)

    async def run_hook(self, h, host, *, return_code=0, name=None, prefix='source-'):
        delegate = h.real[host]
        delegate._step_prefix = prefix
        delegate._case = self.case_with_stand_ins(h)
        marker = smoke_claude.RUN_MARKER if host == 'claude' else 'codex exec '
        env = self.Recorder(return_code)
        command = marker + ' -p "x"'
        with patch.dict(os.environ, {'PLANAR_T046_STAND_IN_' + prefix[:-1].upper(): name or host + '-complete'}):
            try:
                await delegate.exec_as_agent(env, command=command, env={'A': 'b'})
            except BaseException as error:
                return env, error
        return env, None

    async def test_source_run_command_has_fixed_wrapper(self):
        for host in ('claude', 'codex'):
            with self.subTest(host=host):
                h = await self.ready('cx-checks')
                env, error = await self.run_hook(h, host)
                self.assertIsNone(error)
                marker = smoke_claude.RUN_MARKER if host == 'claude' else 'codex exec '
                with patch.dict(os.environ, {'PLANAR_T046_STAND_IN_SOURCE': host + '-complete'}):
                    stand_in, _ = handoff_agent.stand_in_command(h.real[host]._case, 'source-', marker, handoff_agent.STREAM_FILES[host])
                inner = handoff_agent.wrap_run_command(stand_in)
                self.assertEqual(len(env.commands), 1)
                self.assertTrue(env.commands[0][0].endswith(inner), env.commands[0][0])
                self.assertTrue(inner.startswith('setsid --fork --wait bash -o pipefail -c '))

    async def test_no_other_command_is_wrapped(self):
        h = await self.ready('cx-checks')
        env = self.Recorder()
        delegate = h.real['claude']
        delegate._step_prefix = 'source-'
        await delegate.exec_as_agent(env, command='claude --version', env={})
        self.assertNotIn('setsid', env.commands[0][0])
        self.assertFalse((h.evidence / 'source-planar-launch.json').exists())

    async def test_noauth_stand_in_writes_launch_record_and_stream(self):
        for host in ('claude', 'codex'):
            with self.subTest(host=host):
                h = await self.ready('cx-checks')
                env, error = await self.run_hook(h, host)
                record = json.loads((h.evidence / 'source-planar-launch.json').read_text())
                self.assertIs(record['synthetic'], True)
                self.assertEqual(record['stand_in'], host + '-complete')
                self.assertEqual(len(record['stand_in_sha256']), 64)
                command = env.commands[0][0]
                self.assertIn('PLANAR_RUN_MARKER=', command)
                self.assertIn(handoff_agent.STREAM_FILES[host], command)
                self.assertIn((smoke_claude.RUN_MARKER if host == 'claude' else 'codex exec '), command)
                self.assertEqual(json.loads((h.evidence / 'source-planar-terminal.json').read_text())['return_code'], 0)

    async def test_noauth_stand_in_refuses_unlisted_name(self):
        for host in ('claude', 'codex'):
            for name in ('not-a-stand-in', '../x', None):
                with self.subTest(host=host, name=name):
                    h = await self.ready('cx-checks')
                    delegate = h.real[host]
                    delegate._step_prefix = 'source-'
                    delegate._case = self.case_with_stand_ins(h)
                    env = self.Recorder()
                    patched = {'PLANAR_T046_STAND_IN_SOURCE': name} if name else {}
                    with patch.dict(os.environ, patched):
                        with self.assertRaisesRegex(ValueError, 'stand-in'):
                            await delegate.exec_as_agent(env, command=(smoke_claude.RUN_MARKER if host == 'claude' else 'codex exec ') + ' x', env={})
                    self.assertEqual(env.commands, [])

    async def test_stand_in_route_absent_without_noauth(self):
        for host in ('claude', 'codex'):
            with self.subTest(host=host):
                h = await self.ready('cx-checks')
                delegate = h.real[host]
                delegate._step_prefix = 'source-'
                marker = smoke_claude.RUN_MARKER if host == 'claude' else 'codex exec '
                env = self.Recorder()
                keep = {k: v for k, v in os.environ.items() if k != 'PLANAR_T045_NOAUTH_CONTROL'}
                with patch.dict(os.environ, keep, clear=True), patch('handoff_gate.verify_runtime') as verify:
                    await delegate.exec_as_agent(env, command=marker + ' x', env={})
                verify.assert_called_once()
                self.assertEqual(env.commands[0][0].count('stand-ins'), 0)
                self.assertNotIn('PLANAR_RUN_MARKER', env.commands[0][0])
                self.assertNotIn('synthetic', json.loads((h.evidence / 'source-planar-launch.json').read_text()))

    async def test_hook_records_code_when_harbor_raises(self):
        for host in ('claude', 'codex'):
            with self.subTest(host=host):
                h = await self.ready('cx-partial')
                env, error = await self.run_hook(h, host, return_code=137)
                self.assertIsInstance(error, NonZeroAgentExitCodeError)
                record = json.loads((h.evidence / 'source-planar-terminal.json').read_text())
                self.assertEqual(record['status'], 'error_or_cancelled')
                self.assertEqual(record['return_code'], 137)
                self.assertEqual(record['exception_type'], 'NonZeroAgentExitCodeError')

    async def test_claude_token_only_in_run_exec_env(self):
        # The real Claude delegate, with the frozen-admission recheck replaced by a no-op and a synthetic token file.
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        token = Path(tmp.name).resolve() / 'token'
        token.write_text(TOKEN + '\n')
        extra = {'PLANAR_T044_CLAUDE_TOKEN_PATH': str(token)}
        h = Harness(self, 'cx-checks')
        delegate = h.real['claude']
        delegate._step_prefix = 'source-'
        recorder = self.Recorder()

        async def fake_run(self_, instruction, environment, context):
            env = self_._resolve_auth_env()
            await self_.exec_as_agent(environment, command='claude --version', env={'CLAUDE_CONFIG_DIR': smoke_claude.CONFIG_DIR})
            await self_.exec_as_agent(environment, command=smoke_claude.RUN_MARKER + ' -p x', env=env)
        keep = {k: v for k, v in os.environ.items() if k != 'PLANAR_T045_NOAUTH_CONTROL'}
        keep.update(extra)
        delegate._case = self.case_with_stand_ins(h)
        with patch.dict(os.environ, keep, clear=True), patch('handoff_gate.verify_runtime'), patch.object(ClaudeCode, 'run', fake_run):
            delegate.exec_as_root = AsyncMock()
            await delegate.run('x', recorder, object())
        holders = [command for command, env in recorder.commands if env and TOKEN in json.dumps(env)]
        self.assertEqual(len(holders), 1)
        self.assertIn('claude --verbose', holders[0])
        self.assertEqual([c for c, e in recorder.commands if TOKEN in c], [], 'the token is never in a command text')
        for path in h.evidence.rglob('*'):
            if path.is_file():
                self.assertNotIn(TOKEN.encode(), path.read_bytes(), path.name)


if __name__ == '__main__':
    unittest.main()
