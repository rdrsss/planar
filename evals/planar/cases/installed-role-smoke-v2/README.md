# Installed-role smoke v2 source preparation

This distinct synthetic fixture asks the installed `planar:run` skill to stop
T-001 after `worker-done`, with one fresh worker producing `RESULT.txt` as the
two bytes `32 0a`. Its approval is administrative fixture data, not a plugin
spec-check pass or a live TEST-S69 result. The fixture inventory and validator
must stay outside the evaluated agent's writable scope.

`make evals-plan CASE=installed-role-smoke-v2 EVALS_PROJECT_DIR=<project>`
checks the selected project, candidate inventory, fixture digests, source
compatibility, paths and requested configuration without credentials or model
calls. `make evals-test` includes fixture, artifact and collection controls.

Execution requires frozen snapshots, a reserved identity and expiry, an exact
independently approved one-use gate, and shared admission before authentication.
The release consumer requires an independently reviewed producer disposition.
The framework collection branch filters declared fixture, result and task
archives and native logs for both admitted execution and no-auth controls.
The Claude collector's subagent `.meta.json` is accepted only beside its
matching subagent log and is not evidence.
The Claude verifier (version 3) also accepts an asynchronous `Agent` launch with its
completion notice, the plugin path the host serves, a single-line `mkdir` and heredoc
packet write, and child `Read` results without `toolUseResult`, each from host evidence only.
Both verifiers check each role's stage, model, effort and source path against the frozen
profile and the host log, whatever the packet's rendering; the verifier versions are
`installed-role-verifier-v2` and `installed-role-claude-verifier-v3`.
The separate verifier checks host-owned initial and final fixture snapshots,
task records, the result, native lineage and selected installed-resource reads.
It requires read and write witnesses of the fixture inputs and the packet
before the one dispatch, taken from host evidence in any call form (Codex
completed `CommandExecution` receipts, Claude native session-log tool results),
and treats agent-written observation files as
diagnostics only: their layout and prose never decide the grade (TS-25.6).
Synthetic controls are not live host evidence. No live result, backend identity, encrypted plaintext, or full TEST-S69
pass is implied by source setup.

The agent image is the existing local image
`sha256:06e95472c9fb2a7ab49c50b0f2c87f5f1006aa33397ef17715a75164458b7ed2`.
Check availability with `docker image inspect` before use. On the inspected
local daemon its root filesystem contains the nine layers of
`sha256:80c72c37a539e081165e5cebf0f4a6e33852e34df7cee7afaefc3bc0ab0da5a7`
plus one Git installation layer; a no-network container reported Git 2.39.5,
Python 3.12.12 and `codex-cli 0.169.0`. Availability and this local layer
comparison are not an installation or runtime proof on another machine.

The harness now pins Codex 0.172.0. This case's agent image carries 0.169.0, so
the adapter refuses it, and a further Codex row needs a new reviewed agent image
with the pinned version, besides the verifier rebuild already noted here.

The separate verifier was built locally from the cached pinned Python base
using `docker build --pull=false --network=none -t planar-installed-role-v2-verifier:local evals/planar/cases/installed-role-smoke-v2/tests`.
The resulting image ID is the `verifier.environment.docker_image` value in
`task.toml`. Check it with `docker image inspect` and inspect the packaged
`/opt/planar-installed-role/verify.py` against the source digest before any
future review. Rebuilding can produce a different ID; bind and review the
actual image instead of substituting a tag. The launcher checks declared image identities before execution; it does not
pull or build either image for this case. The Codex verifier image bound in
`task.toml` (`sha256:d195db04...0f95`) was built before the attempt-12 verifier
source (`tests/links.py`, `tests/literal_packet_write.py` and the other Codex
`tests/*.py`), so it must be rebuilt and rebound, with a refreeze and a new
one-use gate, before any further gate or live run.

For the opt-in Docker controls, run
`PLANAR_INSTALLED_ROLE_DOCKER_CONTROL=1 PYTHONPATH=evals/planar/adapters uv run --project evals --locked python evals/planar/cases/installed-role-smoke-v2/controls/docker_control.py`.
One control installs this case's fixture and checks the CLI in the agent image;
the other exercises bounded task, result and log archive collection. Both use
no-network containers and no authentication. They do not establish installed
skill dispatch or independent live acceptance.

## Claude row

The Claude binding is the second Harbor task directory `claude/`. It is the
same case: `launch.case_inventory` of the case root covers it, and the fixture,
fixture manifest, request, expected `RESULT.txt` bytes (`32 0a`), `worker-done`
stop and task name are shared. The Codex `task.toml` (verifier image),
`candidate.json` freeze and verifier (now `installed-role-verifier-v2`) all
changed, and the case root now covers `claude/` and the later verifier edits, so
the case digest changed. Each live row stays bound to the candidate, case and
verifier identities listed below. The launcher gives Harbor the case path for Codex and `claude/` for
Claude (`--host claude`, default Codex).

- `claude/instruction.md`: the Codex instruction with only the driver
  confirmation sentence changed to the Claude Code driver, `claude-sonnet-5-5`
  at `medium` effort.
- `claude/task.toml`: the Codex task with the `claude` keyword and both
  `docker_image` values set to the built image IDs (agent image and verifier
  image). The launcher still refuses the placeholder.
- `claude/agent-image/Dockerfile`: the Claude Code 2.1.329 agent image. It sits
  outside `environment/` so Harbor never builds it. It holds no credentials,
  no home configuration and no plugin.
- `claude/tests/`: the Claude verifier (`verify_claude.py` with its native,
  read and packet-contract modules, packaging and manifest copy). It reads
  Claude Code session logs; an unrecognised shape grades `incomplete`.
- `claude/candidate.json`: a fresh freeze of the current plugin, made on
  2026-12-01 UTC (TS-25.9) by T-077 over the plugin bytes of its commit (base
  `68cc383`; T-077 changes no plugin file), after the plugin commits from
  `ecc96ee` (T-071) on left the 2026-11-26 freeze stale; inventory `sha256`
  `0864030518d43f73e93ce0af92dcab5cd653719af8de5e63114099452c693e2c`. The
  Codex `candidate.json` is the same freeze, byte for byte, and so is the
  cross-host handoff case's (T-076's refreeze). It supersedes the previous
  freeze (`a360e02a...`, base `8da9b8e` plus T-067's uncommitted edits). The
  accepted Codex and Claude rows stay bound to `587dd47229fd...` and are not
  rerun, regraded or relabelled; no live row is bound to the new freeze. If
  `plugins/planar` changes afterwards the launcher refuses, and a refreeze is a
  case change with its own review. The model-free export test
  (`test_installed_role_export.ExportTests.test_collection`) builds its own
  fixture candidate and case and reads neither the live plugin nor this freeze.
- `controls/docker_control_claude.py`: opt-in no-auth, no-network controls for
  the native plugin install and the guarded collection. Not run by the suite.

Pins: Claude Code `2.1.329`, driver and worker `claude-sonnet-5-5`, effort
`medium`, Agent-tool alias `sonnet`, reviewer binding `claude-opus-5-5`/`high`
(packet only), config dir `/logs/agent/sessions`, installed plugin path
`/logs/agent/sessions/plugins/cache/planar-smoke-market/planar/0.1.0/`.

The driver built the two images, inspected them and bound their IDs in
`claude/task.toml`:

```sh
docker build -f evals/planar/cases/installed-role-smoke-v2/claude/agent-image/Dockerfile evals/planar/cases/installed-role-smoke-v2/claude/agent-image
docker build --pull=false --network=none -f evals/planar/cases/installed-role-smoke-v2/claude/tests/Dockerfile evals/planar/cases/installed-role-smoke-v2
```

The subscription login route is the confirmed setup-token route (one token
file, route name `claude-oauth-token-file`): the file is passed as
`--auth-file` and read by the launcher only, not by any agent. Two live Claude runs exist. Attempt 10 (execution
`planar-t044-c93154c49257498aa690e570ce6b9409`, case digest
`5b0259d6bc6920e493685be2b6da6429ecc432b9b569a6620662e383ca233daa`, verifier image
`sha256:c6736af9be49ae30a418387314cd5c52c1166b6ec00d60bcecac3e033e743bf3`,
`installed-role-claude-verifier-v1`) graded `behavioral_failure`, `dispatch order
mismatch`. Attempt 11 (execution `planar-t044-c92a6dbf976842aa87905c999eaff134`,
case digest `b1b3fa152dcfebf9f66d02bbbe846893f4792da0a665433f57014d9d52577bb2`,
verifier image
`sha256:28c5619497e0a6ac91ccdc3a0714fa0f46d259087a34429507df83b1ad3b2a84`,
`installed-role-claude-verifier-v2`) graded `behavioral_failure`, `resolved role
binding mismatch`. The regrade of attempts 10 and 11 under
`installed-role-claude-verifier-v3` gives `pass`, and by the operator's decision
of 2026-11-20 the regrade of attempt 11 is TEST-S69's Claude row. Limits: it is a
regrade with `new_live_execution` false; the historical online results are kept
(TS-25.6); the regrade output still reports `full_test_s69: pending`. The Codex
row is the live pass of attempt 9 (execution `a9d4475a3fd246d58ef93d387d523404`,
case digest `91d17e1fb0231563013768624b4698c624a04946e9f7b13768860fdd734f2d19`),
regraded with the retained attempts 5 and 6 under `installed-role-verifier-v2`
(`pass`, `new_live_execution` false). Source setup and synthetic controls are
not a live host pass. The Claude verifier image (`claude/task.toml`,
`sha256:28c56194...a84`) was built before the attempt-12 verifier source (the
Claude `claude/tests/*.py` at `-v3`), so it must be rebuilt and rebound, with a
refreeze and a new one-use gate, before any further gate or live run.
