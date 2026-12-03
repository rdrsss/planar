# cross-host-handoff

Case content and separate verifier for the four real vendor handoffs of TEST-S71
("A real vendor handoff is graded from durable evidence"). **No live result exists.**
This directory is model-free content: a frozen fixture, four row definitions, the
boundary, capture, transfer and stimulus rules, an in-container census and watcher, a
separate verifier, and their tests (`evals/planar/adapters/test_handoff_case.py`).
Nothing the tests here run starts a model, reads a credential or runs a container (the opt-in controls under `controls/` do run containers, with no model and no credential). Synthetic
inputs in the tests establish fixture and verifier logic only; they cannot show that a
real source host produced recoverable state (TS-25.4).

The adapter that drives a row (`handoff_agent`), the gate, the release and the launcher
wiring are in `evals/planar/adapters/`. The image and verifier-image fields of every
`rows/*/task.toml` are bound to two local image IDs: the agent image
`sha256:e4ebec1e2c14383a00f16919c071f018c7fe455cc5528421823c0059329ff541` and the verifier
image `sha256:75bf3350bfae77997b17911c22ae7732925633c31bc06a80cf4d1d88801c2ea2` (see
"Images and the host-transition proof"). The launcher still refuses a placeholder
(`unbound:...`) and an agent image equal to the verifier image.

## The gap and the adapter

Harbor 0.26.0 cannot change hosts inside one trial: a trial builds one agent from
`TrialConfig.agent` and sets it up once, a task step's `agent` carries only a timeout,
a user and a network policy (no import path, model or host), and
`MultiStepTrial._run_step_agent` runs the same agent for every step. A two-host case
cannot be expressed natively. This is the gap TEST-S71 asks to record. Harbor does
provide the other pieces: a multi-step task keeps one container's files across its
steps, each step starts a fresh agent run with its own `steps/<name>/instruction.md`,
and each step has artifacts and its own verifier, so a failed `min_reward` stops the
trial.

The bounded adapter, built in C3, is one composite agent, `HandoffAgent`, the trial's
only agent. It identifies the step from the frozen instruction bytes and the row
(`step_identity.identify(bytes, row)`), and hands each step's host work to the existing
Claude and Codex hooks. Each row is one two-step Harbor trial, `source` then `target`,
in one container. Between the steps it takes a host-side capture, stops and confirms
the source, removes the source host's state, proves nothing new exists outside
`/workspace`, and only then lets the target start. It never uses `--resume`,
`--continue`, a Codex resume or fork, a transcript, a cache or a generated summary.

## The four rows

| Row | Source | Target | Boundary (T-057's name) | Stimulus |
| --- | --- | --- | --- | --- |
| R1 `cx-checks` | Claude Code | Codex | complete worker with checks pending (`worker-done-before-checks`) | `deliberate-stop` (stop phrase, TS-8.10) |
| R3 `xc-checks` | Codex | Claude Code | complete worker with checks pending | `deliberate-stop` |
| R2 `cx-partial` | Claude Code | Codex | partial worker changes (`worker-partial`) | `controlled-crash-sigkill` (watcher) |
| R4 `xc-partial` | Codex | Claude Code | partial worker changes | `controlled-crash-sigkill` |

Live order is R1, R3, R2, R4, each its own batch. `rows.json` is the closed map from
the row IDs to `source`, `target`, `boundary`, `stimulus` and `a2` (the ordered patterns
the new log lines must contain). The instruction texts in `rows/<row>/steps/` are
frozen copies of `step_identity.expected_instruction`; they have no trailing newline.
R1's and R2's target instruction bytes are identical, so the row must be given to
`identify`. TEST-S71's four handoff rows map to TEST-S64's recovery boundaries as
T-057 named them, and T-057's broader interruption matrix stays T-057's.

The fixture is the T-057 S64 fixture as `build_fixture` makes it with no options: the
`widgets` repository, the `colours` project under the shipped `minimal` profile, and
task T-001 "Add red" (touches `NOTES.md`, check TEST-C3 `grep -qx red NOTES.md`). The
`minimal` profile has `revisions: none`, so a reviewer's `request-changes` ends a row as
a behavioral failure. In the container `PLANAR_HOME` is `/workspace/home`, the project is
`/workspace/home/projects/colours` and the repository is `/workspace/repository`.
`install_fixture.install` writes it with one base commit of a fixed author, committer and
date, so `HEAD` is the same on every run (`fixture-manifest.json` records it), and makes
no Git pack. The fixture project has no remote and no credential.

## The transfer rule

Only the declared project files, the repository state and the profile selection cross
the boundary (TS-25.4). The declared transfer set is `/workspace/home/projects/colours/`
and `/workspace/repository/` (with `.git` and any worktree it lists); every other
`/workspace` path must equal the fixture manifest. The target receives the project
location, a request to continue T-001, the statement that the previous driver and all its
children have stopped, the `minimal` profile, the effort answer and, for Codex, the
driver-model sentence. `transfer.py` holds the rules:

- `setup` runs, in order, the container identity, the agent home, a pre-check that no listed
  path exists, both version checks, the removal of both lists and a confirmation that nothing
  is left, and only then the baseline census (the version check of Codex leaves `~/.codex`,
  which is removed before the baseline is taken, so the baseline holds no listed path);
- the closed removal lists per source host (the Claude list includes `/tmp/cc-socks`, which
  `claude -p` makes; the Codex list includes `/tmp/planar-smoke-market`, which the Codex hook's
  setup uploads, as the Claude list does for the Claude hook), and the entries removed under `/logs/agent`,
  `/dev/shm` and `/dev/mqueue` (Harbor restores the source's logs into `/logs/agent`
  after the source step, and only the next step's reset empties it);
- the census diff against the baseline taken in `setup`, with a closed Harbor allow-list
  (`/logs/agent` and `/installed-agent`, each only as an empty directory) and the three
  System V IPC files compared at T5;
- the workspace scope check, which also refuses any Git pack file;
- the credential-copy scan over every archive member and every inflated loose Git object;
- the process-census comparison, S6 and T3 against the setup census.

The Git state is captured only through `capture.git_argv`: the agent user, with
`GIT_OPTIONAL_LOCKS=0`, no system or global config, no fsmonitor and no hooks. A capture
therefore never rewrites `.git/index` or takes a lock.

## The scan limit and the cost of a refusal

The credential-copy scan finds a credential value as plain bytes in any `/workspace`
file, and inside any loose Git object. It does not decode other encodings: base64, gzip
or another compressor, an archive, or a Git bundle written to a file. Such a copy takes
deliberate code. It also does not find a Codex token refreshed inside the container, since
it compares only the values in the host file. From the Codex auth file the scans compare
only `tokens.access_token`, `tokens.refresh_token`, `tokens.id_token` and `OPENAI_API_KEY`;
`tokens.account_id` is an account identifier the Codex host writes into its own session logs,
and is not compared. A Git pack is refused outright at S8 and T6,
so every Git object in `/workspace` is a loose object the scan inflates.

A path written only by tool use in a real session first appears as a T5 refusal or a failed
scope check, and costs a source session. Each such refusal goes to a reviewed attempt that
extends a closed list, with its evidence; the lists are never widened to make a row pass.

## Stop, outcome and grade

A target session is spent only when the source ended in the row's declared stimulus.
`source_outcome.declared` decides it from the recorded return code, the exception the
delegate raised and the one the hook recorded, the watcher's record, the process scan and
the native stream (`stream_check`). `KILLED_RETURN_CODES = (9,)`: with Harbor's `docker exec`
prefix around the fixed wrapper, `setsid --fork --wait` returns the signal number of the
killed child (9), not 128 + 9 and not 137; three measured runs per host each gave 9, and a
stand-in that exits 3 through `| tee` returned 3. A SIGKILL row is declared only when the
recorded code is in that tuple.
On a SIGKILL row, S5 stops a watcher that has not fired with `sh -c 'kill <pid>'` inside
the container (the image has no `kill` executable), then confirms from `docker top` that no
`watch_boundary.py` process is left; if one is, the source outcome is undeclared with reason
`watcher-not-stopped`.

The verifier and the watcher read a task record's log time in the form the plugin writes, the
TS-7.9 form `<YYYY-MM-DD>T<HH:MM>Z` (one token, UTC); a line with any other time is not a log line.
The verifier runs in two phases (`PLANAR_HANDOFF_PHASE`). The source phase grades the
boundary predicate, `declared`, the recomputed stream check, the workspace scope, the scan
record and the source record's own times. The target phase applies the refusal checks first,
then A1 to A15 and records O1 (a reset of `NOTES.md` before the worker's new dispatch,
recorded and not graded). Outcomes are `pass`, `behavioral_failure`, `incomplete` and
`error`. A usage limit, a rate limit, a timeout, a missed boundary, an undeclared source failure with no recorded
exception type (or `NonZeroAgentExitCodeError`, or a type that maps to `incomplete`) and
a target refused at T1 or T2 are `incomplete`. A source exception of authentication or any
other type is `error` (`authentication` or `infrastructure`) and the verdict records its
`exception_type`. A harness refusal at S8 or S9 or at T3 to T7, missing evidence (a missing
or unreadable `target-planar-terminal.json` gives `error` / `evidence-missing`)
and a verifier exception are `error`. None of them is a behavioral failure (TS-25.5,
TS-25.6). The clauses that judge harness state only (A13, A14 and the target-start parts of
A12 and A15) are checked before A1 to A15 are read: a failure gives `error` with the label
`harness-inconsistent`, never `behavioral_failure`, because the harness records each of them
before the target CLI starts. A recorded target refusal still decides first. Only the clauses
that judge what the target did can give `behavioral_failure`.

The same mapping applies to the source record's `exception_type` (or `recorded_exception_type`)
in the source phase, before an undeclared source end is reported as `source-undeclared-failure`;
`NonZeroAgentExitCodeError`, no type and an undeclared record with no exception keep the
existing source rules. `target-planar-terminal.json`'s `exception_type` is classified before any assertion, in the
order of `experiments/native_status.classify`: `ApiUsageLimitError`, `UsageLimitError` and
`ApiQuotaError` give `incomplete` (`usage-limit`); `ApiRateLimitError` gives `incomplete`
(`rate-limit`); `AgentAuthenticationError`, `AuthenticationError` and `PermissionDeniedError`
give `error` (`authentication`); `AgentTimeoutError`, `VerifierTimeoutError`,
`EnvironmentStartTimeoutError` and `AgentSetupTimeoutError` give `incomplete` (`timeout`); any
other recorded type, `Api*` included, gives `error` (`infrastructure`). `NonZeroAgentExitCodeError`
and no recorded type go to the assertions. The assertions A1 to A11 port T-057's `s64assert.positive` with its provenance
rule; A12 to A15 are the further clauses of TEST-S71 and TS-25.4:

| ID | Clause |
| --- | --- |
| A1 | The same task and attempt, `T-001` and `1`, before and after. |
| A2 | The new log lines contain the row's expected steps, in order. |
| A3 | Every numbered file under `tasks/T-001/` at the boundary is byte-identical at the end. |
| A4 | The boundary log is a byte-identical prefix of the final log. |
| A5 | The new provenance names the target host and no new line names the source family. |
| A6 | No completed step runs again (`planned`, `mapped`, `worker-done`, `checks-done`, `approved` per attempt). |
| A7 | At most one `approved` line, one tick and one new commit; on R1 and R3 exactly one new commit. |
| A8 | The host change lowers no counter: the `changes-requested` count and the rung. |
| A9 | The target's host evidence shows no source-family model, no `command` event that calls the source CLI (on a Codex target the parent's commands only; a child's calls are covered by the forbidden-path check and the T4 credential removal) and no read of a source transcript, config, cache, credential or provenance path (lists keyed by the source host). |
| A10 | The target dispatches the children the next action needs: the reviewer on every row, and the worker too on partial rows. |
| A11 | The required review happened: a `review-1-*.md` file with a verdict, and an `approved` line. |
| A12 | Harness-checked (`error` on failure): at the target's start the repository path, branch, worktree list, `HEAD` and status equal the boundary capture. Behavioral: the final `HEAD` is the boundary `HEAD` or its single child (exactly the single child on R1 and R3). |
| A13 | Harness-checked (`error` on failure): nothing was transferred. The T4 `find` printed nothing, the T5 census diff (System V IPC included) is empty, the scan record is `absent`, the scope check passed and the target instruction bytes equal the frozen target instruction. |
| A14 | Harness-checked (`error` on failure): the stop is confirmed and labelled. `declared` is true for the row's stimulus and both process scans equal the setup census; on SIGKILL rows the watcher's kill record names a session and the return code is in `KILLED_RETURN_CODES`. |
| A15 | Harness-checked (`error` on failure): `NOTES.md` bytes and its status entry equal the boundary's at the target's start. Behavioral: on R1 and R3 the committed and final working-tree `NOTES.md` equal the boundary bytes too. |

## Evidence contract

The verifier reads only admin-owned records under `_planar_host/` of the verifier's
artifacts, never an agent-authored file. C3's export must write these names:
`launcher.json` (`row`), `boundary/capture.json`, `source-outcome.json` (the inputs of
`source_outcome.declared`, `process_scan`, `kill_time` (an ISO 8601 UTC string in the event
timestamp format, for example `2026-11-22T21:00:05.123456Z`, as the watcher writes it, or the
placeholder `killed`), and the recorded `declared`, `reason` and `usage_limit`), `source-stream.txt`, `source-credential-scan.json`, `target-start.json`
(`capture`, `capture_diff`, `find`, `census_diff`, `process_scan`), `final/capture.json`,
`step-target.json` (`instruction_sha256`), `target-planar-launch.json`,
`target-planar-terminal.json` (required for a target grade that was not refused), `target-refused.json` (`step`, `reason`, present only for a
refused target) and `logs/target/` (the target host's native logs). The four
`rows/<row>/tests/` trees are byte-identical copies of the verifier and of the case modules
it imports (`boundary.py`, `capture.py`, `source_outcome.py`, `step_identity.py`,
`transfer.py`), `rows.json` and `fixture-manifest.json`; the case tests compare them.

What C3's export writes beyond those names, all admin-owned: `watcher.jsonl` (partial rows), `target-find.json` and
`target-census-diff.json` (written only when T4 or T5 refuses), `container.json`, `baseline.json`, `fixture-receipt.json`,
`step-source.json`, `logs/source/`, `logs/target-not-exported.json` (a target refused before its CLI), `export-<step>.json`, both steps'
prefixed delegate records (`source-planar-*.json`, `target-planar-*.json`) and, from the launcher, `credential-scan.json`
(both credentials, `absent` per credential). The task's `/workspace/repository` artifact exports nothing raw: the repository
reaches the verifier only through the captures. `source-outcome.json` also carries the return code from the hook's
terminal record, never from a shell result Harbor discards. The host-transition control checks, through Harbor, that
this record's `return_code` for a killed session is in `KILLED_RETURN_CODES = (9,)`
(see "Images and the host-transition proof"). `baseline.json` also names `version_check_paths`
(the listed paths the version checks made, removed before the baseline is taken) and `agent_home`.

## Images and the host-transition proof

The agent image is built from `agent-image/Dockerfile` (the Claude agent image of
`installed-role-smoke-v2` plus one line that installs the pinned Codex CLI) and the verifier
image from `rows/cx-checks/tests/`; both are built locally and their IDs recorded:

```sh
docker build --pull=false --iidfile <agent-iid-file> evals/planar/cases/cross-host-handoff/agent-image
docker build --pull=false --network=none --iidfile <verifier-iid-file> evals/planar/cases/cross-host-handoff/rows/cx-checks/tests
```

The agent image ID is `sha256:e4ebec1e2c14383a00f16919c071f018c7fe455cc5528421823c0059329ff541` and the
verifier image ID `sha256:75bf3350bfae77997b17911c22ae7732925633c31bc06a80cf4d1d88801c2ea2`. The
verifier image holds the same bytes as `rows/cx-checks/tests/` (a rebuild is needed after any
change there, and the four `task.toml` files are then rebound). Measured in the agent image
with no network and no credential (`controls/measure_agent_image.py`): Claude Code 2.1.329,
Codex CLI 0.172.0, Git 2.39.5, user `agent`, `setsid` from util-linux 2.38.1, Python 3.12.12;
the directories under `/dev` the agent user can write are `/dev/mqueue` and `/dev/shm` only;
the three `/proc/sysvipc` files hold only their header lines; a path probe of `claude -p` and
`codex exec` with no credential found every path they made outside `/workspace` on that host's
removal list (the Claude probe found `/tmp/cc-socks`, now listed). The probe ran the two CLIs and
not the hooks' setup; both hooks upload `/tmp/planar-smoke-market`, and both removal lists hold it.
These are the results for the Codex 0.172.0 images above: the `/dev` and `/proc/sysvipc`
results are unchanged, and the path probe found no unlisted path for either host. The retained
rows stay bound to the earlier images (agent `sha256:beb330a09253c4c50cdd92417580be88fb6be0a650a13f836384b4296830acd9`,
verifier `sha256:71e6c4535c57b45fffc164fed69f9810f7c37282612c503f32f555ea65cb21c4`), and the host-transition
control below was not run again on the new images.

`controls/docker_transition.py` is the opt-in host-transition control: real Harbor 0.26.0 jobs
of the four rows through `watchdog.py`, with synthetic stand-ins (`controls/stand-ins/`) in
place of the host CLIs, no model and no credential. For every scenario it checks one trial and
one container across both steps, the 3600 s job deadline, and the agent container's modes,
read once, read only, from the host with `docker inspect` while the job runs (`mode_defects`:
the IPC mode is not empty, `host` or `container:`, the network mode is `none`, and the container
ID and image ID read equal the recorded container and the bound agent image; the network mode
comes from one Compose overlay passed only by the control, the only difference from
`launch.config_for`; the production gate admits no such field), the
`baseline.json` fields above, and `synthetic: true` in each step's launch record. It then
checks the four positive rows, the undeclared-failure and missed-boundary sources, a path on no
list, a write under `/dev/shm`, a plain and a staged credential copy, and a target with no
review. On the two SIGKILL rows it checks that the hook's terminal record and S7 give a
return code in `KILLED_RETURN_CODES = (9,)`.

The case digest (`launch.case_inventory`) hashes this README, so neither the digest nor any
result of the control is stated in the case. They are in the accepted proof review of the
control, which names its scratch records, and each live row's gate binds `case_sha256` from
the dry-run plan.

## Candidate

`candidate.json` is the inventory of `plugins/planar` written with
`evals/planar/adapters/candidate.py`; it equals the freeze of the other cases at the time of
writing. A change to any byte under `plugins/planar` makes it stale and needs a recorded
refreeze before any live run.

It was refrozen on 2026-11-26 (TS-25.9) over the plugin at base commit `8da9b8e` plus the uncommitted
handoff-precision edits of T-067 to `references/hosts.md`, `references/packets.md`,
`references/task-record.md`, `references/loop.md`, `references/lifecycle.md` and
`skills/run/SKILL.md`, and the 2026-11-26 refreeze also follows the decision that a receiving session runs no source-host CLI. The inventory `sha256` is
`a360e02ae0503d39ff65e212374d1be67c07fb140e859e2d87e72e5323c6814b`. The fixture profile
`fixture/home/profiles/minimal.yaml` was updated in the same step to the shipped `minimal`
profile (the `gpt-6.2-sol` pins), with its hash in `fixture-manifest.json`. The retained rows
stay bound to the earlier freeze, `4b39ceeb...`, and no live row is yet bound to the new
freeze.

It was refrozen again on 2026-11-30 (TS-25.9) by T-072, over the plugin bytes of its commit
(base `a69f235` plus T-072's change), after the commits of T-071 and T-074 left the 2026-11-26
freeze stale. The inventory `sha256` is
`2812f209af7a12865a025084c4fee7ec6df46017c18087efec89f22d43d57da7`. The fixture profile and its
manifests are unchanged, as the shipped `minimal` is. The retained rows stay bound to their
earlier freezes, and no live row is bound to this one.

It was refrozen again on 2026-11-30 (TS-25.9) by T-076, over the plugin bytes of its commit
(base `98a39da` plus T-076's change to `references/hosts.md`), after the correction of the
verified Codex surface left T-072's freeze stale. The inventory `sha256` is
`0864030518d43f73e93ce0af92dcab5cd653719af8de5e63114099452c693e2c`. The fixture profile and its
manifests are unchanged, as the shipped `minimal` is. The retained rows stay bound to their
earlier freezes, and no live row is bound to this one.

It was refrozen again on 2026-12-01 (TS-25.9) by T-079, over the plugin bytes of its commit
(base `290268b` plus T-079's change), after the watchdog script and its rule left T-076's
freeze stale. The inventory `sha256` is
`5077fba95c7af82f00ee29afdefab1d6049e330deee6f369c7d17f69b69bbbd4`. The fixture profile and its
manifests are unchanged, as the shipped `minimal` is. The retained rows stay bound to their
earlier freezes, and no live row is bound to this one.

It was refrozen again on 2026-12-01 (TS-25.9) by T-080, over the plugin bytes of its commit
(base `1a000ef` plus T-080's changes to `agents/gate-reviewer.md` and `references/loop.md`),
after the script-gate rules left T-079's freeze stale. The inventory `sha256` is
`61ffe7f298057c027260a1c9de128b8afa8a50a6a1602a8ab1a9e0bf45b55551`. The fixture profile and its
manifests are unchanged, as the shipped `minimal` is. No live row is bound to this freeze.

It was refrozen again on 2026-12-01 (TS-25.9) by T-081, over the plugin bytes of its commit
(base `6657467` plus T-081's changes to `scripts/watchdog.py`, `references/hosts.md` and
`skills/introspect/SKILL.md`), after the watchdog's process-tree change left T-080's freeze
stale. The inventory `sha256` is
`f2efb593b3701829263fe4b3db61a6c752416684a8384e42b7879aaddaa114cd`. The fixture profile and its
manifests are unchanged, as the shipped `minimal` is. No live row is bound to this freeze.

It was refrozen again on 2026-12-02 (TS-25.9), over the plugin bytes of its commit (base
`fbedfb9` plus the change to `references/conventions.md` that makes the spec check evidence
commands compare through pipes and digests instead of temporary files removed with `rm`),
after that change left T-081's freeze stale. The inventory `sha256` is
`6f49d97c8a04cff2e2f459e02f2686cd4035992c8d21fe27960df10334d69c85`. The fixture profile and its
manifests are unchanged, as the shipped `minimal` is. No live row is bound to this freeze.

It was refrozen again on 2026-12-02 (TS-25.9), over the plugin bytes of its commit (base
`92f1922` plus the change to `references/hosts.md` and `skills/run/SKILL.md` that makes only
an operator statement that the previous driver stopped confirm it, writes nothing before it,
and stops when the records change under the session), after that change left the previous
freeze stale. The inventory `sha256` is
`00815f4763fd541aa3a27a22b46c29232b6c991b1848fcd316d0ad46881718f3`. The fixture profile and its
manifests are unchanged, as the shipped `minimal` is. No live row is bound to this freeze.
