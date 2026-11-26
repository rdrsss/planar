# Task record

The single definition of the task record: its format, its states, who writes
it, and how to resume from it. Implements PRD-R19 (task record), PRD-R35 (run
records), TS-7 (TS-7.1 to TS-7.7 and TS-7.9 to TS-7.11, with the comparison
rule of TS-9.4, the gap rule of TS-12, the Claude dispatch qualifiers of
TS-24.8 and the Codex provenance of TS-24.4), TS-7.3 (resume), TS-8.11,
TS-8.14 (the `not run` word), TS-8.15 (an empty change), TS-17.14 (the design
gate's closing line), TS-18.5 (the second map), TS-18.7 (the plan-length
question), TS-20.10 (stop conditions), TS-24.9 (handoff precision) and TS-23
(TS-23.3, TS-23.5 and TS-23.14) and layout entries LAY-1.5.6, LAY-3.23 and LAY-3.29. Follow it whenever
you create, update or read a record.

## Where it lives

Each task has a directory, `tasks/<task-id>/`, in the project directory. The
record is `tasks/<task-id>/record.md`. The files the steps produce (plan,
symbol maps, packets, worker reports, check results, reviews) sit beside it.
The project reference gives their names and writers
(${CLAUDE_PLUGIN_ROOT}/references/project.md).

## Who writes what

- Whoever completes a step writes that step's file, and nothing else in the
  project directory.
- Only the orchestrating actor writes `record.md`: the session under a
  profile whose driver is `session`, otherwise the orchestrator agent or the
  workflow. When a dispatched agent returns, the orchestrating actor appends
  that step's log line, with the model and effort it dispatched the agent
  with, and updates `state`. The record therefore has one writer even when
  several tasks run at once. The one exception is the `answered` line: the
  session that asked the operator may append it, whoever the orchestrating
  actor is (TS-23.3).
- The task list holds only a done checkbox per task. The orchestrating actor
  ticks it when the task is approved, and writes no other state there
  (${CLAUDE_PLUGIN_ROOT}/references/tasks.md).

## Format

`record.md` is a front matter block followed by a `## Log` section. Create it
when the task is first picked up, with `state: pending`, `attempt: 1` and an
empty log. A record made when the task is planned, before the task has
entered a round, has no `base` yet; `base` is set when the task first enters
a round.

The example shows the state lines and one `started` line. A real log holds a
`started` line before each dispatch or driver step and `session-observed`
lines, and every `started` line is closed, as "Session audit observations"
below says. Every time in it is UTC, `<YYYY-MM-DD>T<HH:MM>Z`, as "Times"
below says. On Claude the result of each dispatched-agent line also
carries the qualifiers of TS-24.8, which the example shows on its
dispatched lines (the host reference gives them).

```markdown
---
task: T-003
state: approved
attempt: 2
base: 4f2a9c1
profile: basic
rung: 2
---

## Log

- 2026-11-14T16:00Z | planned | attempt 1 | planner claude-opus-5-5/high | skill | plan.md; configured-model=claude-opus-5-5, dispatched-as=opus, dispatched-effort=high, observed-model=unavailable
- 2026-11-14T16:02Z | mapped | attempt 1 | mapper claude-sonnet-5-5/medium | skill | map-1.md; configured-model=claude-sonnet-5-5, dispatched-as=sonnet, dispatched-effort=medium, observed-model=unavailable
- 2026-11-14T16:05Z | packet-rendered | attempt 1 | orchestrator claude-sonnet-5-5 | skill | worker-packet-1.md
- 2026-11-14T16:06Z | started | attempt 1 | orchestrator claude-sonnet-5-5/medium | skill | inv-t003-a1-worker: dispatch of worker claude-haiku-5-5/high; dispatched-as=haiku, dispatched-effort=high; initial observation session-inv-t003-a1-worker-1.md
- 2026-11-14T16:19Z | worker-done | attempt 1 | worker claude-haiku-5-5/high | skill | inv-t003-a1-worker: worker-report-1.md, completion observation session-inv-t003-a1-worker-2.md; configured-model=claude-haiku-5-5, dispatched-as=haiku, dispatched-effort=high, observed-model=unavailable
- 2026-11-14T16:24Z | checks-done | attempt 1 | orchestrator claude-sonnet-5-5 | skill | checks-1.md: 1 passed, 1 failed
- 2026-11-14T16:24Z | changes-requested | attempt 1 | orchestrator claude-sonnet-5-5 | skill | checks-1.md: TEST-C6 failed
- 2026-11-14T16:26Z | mapped | attempt 2 | mapper claude-sonnet-5-5/medium | skill | map-2.md; configured-model=claude-sonnet-5-5, dispatched-as=sonnet, dispatched-effort=medium, observed-model=unavailable
- 2026-11-14T16:29Z | packet-rendered | attempt 2 | orchestrator claude-sonnet-5-5 | skill | worker-packet-2.md
- 2026-11-14T16:44Z | worker-done | attempt 2 | worker claude-sonnet-5-5/medium | skill | worker-report-2.md; configured-model=claude-sonnet-5-5, dispatched-as=sonnet, dispatched-effort=medium, observed-model=unavailable
- 2026-11-14T16:48Z | checks-done | attempt 2 | orchestrator claude-sonnet-5-5 | skill | checks-2.md: 2 passed, 0 failed
- 2026-11-14T16:50Z | review-packet-rendered | attempt 2 | orchestrator claude-sonnet-5-5 | skill | reviewer-packet-2.md
- 2026-11-14T16:58Z | reviewed | attempt 2 | reviewer claude-opus-5-5/medium | skill | review-2-spec-fit.md: approve; configured-model=claude-opus-5-5, dispatched-as=opus, dispatched-effort=medium, observed-model=unavailable
- 2026-11-14T16:59Z | reviewed | attempt 2 | reviewer claude-opus-5-5/medium | skill | review-2-correctness.md: approve; configured-model=claude-opus-5-5, dispatched-as=opus, dispatched-effort=medium, observed-model=unavailable
- 2026-11-14T17:00Z | approved | attempt 2 | orchestrator claude-sonnet-5-5 | skill | all reviewers approved, commit 9b3e5d2
```

### Front matter

| Field | Value |
| --- | --- |
| `task` | The task ID. |
| `state` | Where the task stands now; one of the states below. |
| `attempt` | The number of the current attempt, from 1. |
| `base` | The commit the current attempt started from. Absent until the task first enters a round. |
| `profile` | The name of the profile in force for this run. |
| `rung` | The rung of the profile's worker ladder the current attempt uses, counted from 1. The profiles reference says how rungs are chosen and when they change (${CLAUDE_PLUGIN_ROOT}/references/profiles.md). |

Update the front matter whenever one of these changes.

### Log line

Append a start line before each new dispatch or driver step and a result line
as it completes, using the invocation rules below. A line is
six fields separated by ` | `, in this order:

1. Time: UTC, `<YYYY-MM-DD>T<HH:MM>Z`, read from the clock as "Times" below says.
2. Step: the name of the state the step moved the task to (see States), or
   `started`, `session-observed`, `answered`, `unattributed`, `checks-pending` or `checks-rerun` (see "Lines that are not
   states").
3. Attempt: `attempt <n>`.
4. Actor: the agent or driver that did the step, then its model, then its
   effort after a `/` when one was set: `worker claude-haiku-5-5/high`,
   `mapper claude-sonnet-5-5`. Give the model and effort the actor was
   dispatched or run with. For Claude and classified legacy behavior, use the full model ID, never an
   alias; a stage with no model logs the driver's full model ID. On Claude a
   dispatched step's result field also records the dispatch qualifiers
   `configured-model`, `dispatched-as`, `dispatched-effort` and
   `observed-model`; the alias is never the actor model (TS-24.8; the host
   reference gives the rule, ${CLAUDE_PLUGIN_ROOT}/references/hosts.md). The
   `started` line of every dispatch and the line written on its return both
   carry `dispatched-as` and `dispatched-effort`. Each is the value actually
   passed on the dispatch, or `unavailable` when the tool took none, and
   neither is ever the profile's intent (TS-7.10, TS-24.8). For
   Codex, the provenance exception below takes precedence.
5. Mode: `skill` or `workflow`, the mode the run is in.
6. Result: the file the step wrote, if any, and after `: ` a short outcome.
   Checks: the counts of passed and failed. A review: the reviewer's verdict
   as its file gives it. `changes-requested`, `question` and `blocked`: why,
   and for a question the question itself. A `changes-requested` line for a
   failed check names the checks file and each failed check, and marks a
   check that also failed on the previous attempt as a repeat, with
   `(repeats attempt <m>)` after it (TS-8.11). `approved`: that all reviewers
   approved, then `commit <short hash>` when the task's change was committed,
   `not committed` when the policy commits nothing, or
   `no change, not committed` when the task's change is empty (TS-23.14), or
   `empty change, no worker or review; no change, not committed` when the map
   declared an empty change and its checks passed (TS-8.15). A
   `packet-rendered` line for an empty change has the result
   `worker-packet-<n>.md; empty change, no worker dispatched` (TS-8.15). A
   second map's `mapped` line names `map-<n>-2.md`; when that map still
   leaves a hunk unaccounted for, its result is
   `map-<n>-2.md; incomplete: <hunk IDs>; map-wrong restart`, and a map that
   says no change after a failed empty-change check has the result
   `map-<n>.md; no change after a failed empty-change check; map-wrong restart`
   (TS-18.5, TS-8.15). A check's result follows its exit status, or for a scenario its `Then`
   steps. A check that did not pass is `failed`. A check that did not run is
   `not run: <reason>`, the one word of TS-8.14, and is neither passed nor
   failed. A failure the driver attributes to another cause is still
   `failed`, with the attribution beside it, never recorded as passed.
   `checks-pending` keeps its meaning: an attempt whose required checks could
   not all run, so that it waits with those checks `not run`. An `answered`
   line names who answered: the operator only when the operator gave the
   answer, otherwise the session's ruling or the decider's `D-<n>` entry,
   named as such (TS-7.10). An `answered` line that sets a stop condition adds
   `stop condition: <scope>; expires: <expiry>`, the scope being the task and
   the check, finding or step it covers. When the operator states neither, it
   is `stop condition: <task-id>; expires: end of run <run-id>` (TS-20.10).

For Codex preserve these six fields. Dispatched-agent actor model and effort
are the configured full ID and effort; the result includes
`model-source=configured`, `effort-source=configured`, observed model and
effort (or `unavailable`), and an evidence reference when available. For
driver and bookkeeping steps the actor uses host-observed model and effort,
or `unavailable` for each missing value; label each source `observed` or
`unavailable` in the result. The result field of every dispatched-step line
and every driver line on Codex carries `host=codex`, `model-source=<value>`
and `effort-source=<value>`, spelled exactly so, with only the values
`configured`, `observed` or `unavailable` (TS-24.4, TS-7.10). For example:

```markdown
- 2026-11-25T10:06Z | worker-done | attempt 1 | worker gpt-6.1-terra/medium | skill | worker-report-1.md; host=codex, model-source=configured, effort-source=configured, observed-model=unavailable, observed-effort=unavailable, observation-source=unavailable, dispatched-as=gpt-6.1-terra, dispatched-effort=medium
```

Configured fields are `unavailable` unless the
session configuration was explicitly established. Follow the host reference
for discrepancy handling and metadata (${CLAUDE_PLUGIN_ROOT}/references/hosts.md).
Read legacy records without requiring these qualifications; do not rewrite them.

Two runs are compared by their log lines without the time and mode fields.
The comparison also leaves out the actor of a bookkeeping step and of a check
step, which differs with the mode, and the commit hash in an `approved` line
(TS-9.4, TS-23.5). It also leaves out `started` and `session-observed` lines,
invocation IDs, observation links, observed values, the names of the
`session-*.md` start-record files and the `dispatched-as` and
`dispatched-effort` qualifiers (TS-7.6, TS-9.4). Keep the rest of the other
four fields exact. Together
with `profile`, the lines show the model and effort at each step, the number of
attempts and every verdict.

### Times (TS-7.9)

Every time written to a task record, an observation or start record,
`reviews/run-status.md`, `decisions.md` or a cleanup report is UTC, written
`<YYYY-MM-DD>T<HH:MM>Z`, or `<YYYY-MM-DD>T<HH:MM:SS>Z` where a format already
uses seconds. It is read with `date -u` in the same shell command that writes
the line or file. A time is never typed, estimated, rounded ahead or copied
from another line.

The same holds for every date or time that the session or any agent writes in
the project's files, not only in run records: the change log and the
decisions list of `context.md`, change records, `gaps.md`, review and check
reports under `reviews/` (spec reviews, spec checks, audits, gate reviews),
the `Date:` line of `ids.md`, the dates in `project.yaml` (the `created` date
included) and `decisions.md`, its run heading included. A date alone is read
with `date -u +%Y-%m-%d`.

A timed line is written by a shell command, not typed into a `Write`, `Edit`
or `apply_patch` call. The safe form takes the time from `printf` and the text
from a quoted heredoc, so that backticks and `$` in the text are not run. An
unquoted heredoc would run every backticked span in a record.

```sh
{ printf '%s ' "$(date -u +%Y-%m-%dT%H:%MZ)"; cat <<'EOF'
<the rest of the line>
EOF
} >> <file>
```

A whole file rewritten with a time, such as `reviews/run-status.md`, takes the
same form with `>` in place of `>>`:

```sh
{ printf '%s ' "$(date -u +%Y-%m-%dT%H:%MZ)"; cat <<'EOF'
<the rest of the file>
EOF
} > <file>
```

A timed field changed in place passes the time through the command's
environment. The single quotes keep the shell from expanding the Perl text,
and Perl reads the time from `$ENV{t}`. This changes the `Date:` line of
`ids.md`; the same form with the pattern `^created: ` changes the `created`
date of `project.yaml`:

```sh
t=$(date -u +%Y-%m-%d) perl -pi -e 's/^Date: [0-9-]+/Date: $ENV{t}/' ids.md
t=$(date -u +%Y-%m-%d) perl -pi -e 's/^created: [0-9-]+/created: $ENV{t}/' project.yaml
```

A writer whose entry holds no time, such as the decider's `D-` entry
(${CLAUDE_PLUGIN_ROOT}/references/escalation.md), needs no shell for it. Lines
written before this rule keep their times as history (TS-7.4); where their
zone is not stated it is unknown, and a current-time supplement, never an
edit, records a time found to be wrong. Every skill or agent that writes a
timed line points here.

### Session audit observations

For every new dispatch or driver step assign a project-local unique invocation
ID before work starts. Append a six-field `started` line without changing
state; its result names the invocation and its initial observation file. Use a
fresh ID for a retry and link its predecessor; reuse of a host session does
not reuse an invocation. Link a child invocation to its parent invocation when
known. An umbrella coordination start does not establish a later step's
start. Append completion,
interruption and later discovery lines as
`session-observed` without changing state, linking their observation files in
the result. The ordinary completion line and its state transition still apply;
a start or observation alone never completes a step.

Every driver step of a task gets its own `started` line and start record
before it acts (TS-24.9). That includes each packet render, worker and
reviewer, and the finishing of an interrupted approval or commit in a new
session. Two things are not such steps and get none. The final check belongs to
no task; in workflow mode a check-runner dispatched for it is recorded in
`reviews/run-status.md` by the orchestrator's last workflow call (TS-9.8).
Start-of-run reconciliation gets none; its corrections are logged and written
to `gaps.md` (TS-7.8).

Every start is closed (TS-7.11). A later line closes each `started` line,
under the same invocation ID: either the step line, which links the completion
observation, or a `session-observed` line linking an observation that says the
invocation was abandoned or interrupted, and why. The record writer appends
the closing line when the dispatch returns, or when it gives the invocation
up, including at a stop or a handoff. It ends its turn with a start still open
only as `${CLAUDE_PLUGIN_ROOT}/references/lifecycle.md`, "Waiting", allows,
and first records the wait: a `session-observed` line whose result begins
`awaiting completion` and names the awaited invocation and what is expected
next. The wait line leaves the start open; only a step line, or a
`session-observed` line whose observation says the invocation was abandoned or
interrupted, closes a start. A design gate's start (TS-17.14) has no step line
of its own: the `session-observed` line whose result names the gate's report,
`gate-design-<task-id>-<n>.md`, and its verdict closes it. That line is a
completion line, not a wait, and neither line changes `state`, which stays
`planned`. A start found with no closing line, at the final audit or at the
next run's reconciliation, is closed then by a `session-observed` line, under
the same invocation ID, that links a current-time observation saying when the
start was found and that the invocation is treated as abandoned. It is never
backdated. A late step line appended under "Files are the truth" restores the
missing step line and does not close the start.

Within a task round, before the first command executing a required task check,
including a probe or preliminary assertion, append the check phase's `started`
line and write its initial observation. One invocation may cover the phase and
its commands; no separate audit file is required for each shell command.
Read-only setup and clock acquisition are not execution of a required check.
If the start was omitted, preserve the omission and actual execution evidence
in an immutable current-time supplement and report the original invocation as
unlinked. Never backdate it: a later recorded repeat is a new execution and
cannot repair the original audit gap (TS-7.5).

Before each implementation, review or check dispatch of a task, the record
writer writes that invocation's start record (TS-7.6): its initial observation,
`tasks/<task-id>/session-<invocation-id>-1.md`, with its `started` line in
`record.md`. It names the task, attempt, role, a reviewer's focus, the
invocation ID, the predecessor invocation of a retry, the packet path and, for
a check-runner, whether the run is the attempt's first check run or its second
run (TS-19.8). The dispatch gives the start record's path beside the packet
path (TS-23.4); no packet holds invocation identity. The receiver reads it and
checks that its task, attempt, role, focus and packet path match its dispatch
and that a `started` line in `record.md` names its invocation; on a mismatch
it writes no result file and replies with the blocker only. The final-check
dispatch belongs to no task and gets no start record; its stand-in for a
`started` line is an entry in `reviews/run-status.md`, as
`${CLAUDE_PLUGIN_ROOT}/references/lifecycle.md`, "Waiting", says. Packets stay immutable
and shared: one reviewer packet serves every reviewer of the attempt, each
with its own start record. Records written before this rule stay valid as
history: a packet that names an invocation is not rewritten, and the rule
applies from each task's next attempt.

The record writer creates immutable `session-<invocation-id>-<sequence>.md`
files beside the record, sequences starting at 1 for each invocation. Each is
a separate observation, written at dispatch acceptance, completion or
interruption, and when later metadata is discovered. Never rewrite one or a
completed packet or result. Each observation records task, attempt, step,
role, invocation ID, parent invocation ID, predecessor invocation ID for a
retry, host and host version, timestamp (UTC with `Z`, as "Times" says), phase, packet and result
paths, known candidate/base identity, and the resolved configuration evidence
and model provenance required by the packets and host references. Mark unknown
values `unavailable` with a reason. Record driver session ID, dispatched native
session/thread ID, host agent ID and collaboration agent name as distinct
fields, each with its evidence source; a bare model self-report is not a
source. A child may supplement the driver's observation with its own
tool-sourced values; do not depend on its report for dispatch evidence.

For a transcript locator record its source, storage scope (host, local,
container or remote), checked time and availability (`verified`, `missing`,
`inaccessible` or `unavailable`). Verify only from host metadata or an
exact-ID lookup whose content metadata confirms that native identity. Preserve
any host-exposed parent/child relationship; never substitute a parent locator
for a child, infer a locator from a path pattern, or treat a collaboration name
as a native ID. Use home-relative or configured-root-relative local paths.
If bytes are exported or hashed, record capture time and scope. Live files may
grow; a locator does not guarantee retention. Do not copy transcripts by
default, scan unrelated content, repeatedly probe a known-unavailable surface,
or add a collector, hook or service. Record a necessary collector as a gap.

Audit from task and attempt log links through invocation and parent links;
check the exact native ID before opening a transcript. Missing metadata is an
explicit audit gap, not a reason to erase results or stop normal continuation.
Keep all earlier observations immutable. A discovery supplement uses the current
time, links its actual invocation, and names its reconstruction source and
confidence. Legacy evidence stays unchanged. A later
discovery does not show that an earlier dispatch return contained those values.
Resume does not depend on provider transcripts. For every final task or attempt
audit, enumerate known invocations and their linked or unlinked status, the
required start, acceptance and completion or interruption observations, missing
phases and unresolved locators. A worker-done state, complete report or
accepted dispatch does not establish a timely completion observation. Distinguish
supplied or reconstructed outcomes from observed native completion; report
missing completion capture as a gap (TS-7.5, TEST-I12). Before advertising a
host as audit-linked, demonstrate real driver
and two distinct child-role captures and an exact-ID locator lookup or explicit
host limitation. Synthetic controls do not establish host capture.

For example, a synthetic final audit may retain `worker-done` with its complete
report while listing invocation `<local-invocation-id>` as incomplete: its
start and dispatch acceptance observations are linked, but its native completion
or interruption observation is missing. The report supplies the worker outcome;
it does not supply a native completion observation. Report that missing phase
and any unresolved locator as gaps, without inventing a completion time or a
provider ID.

### Packet preflight evidence (TS-8.13)

Link a separate immutable task-local observation recording the preflight result,
packet hash, candidate input hashes and coverage/version evidence before
dispatch, using the existing six-field log grammar. Keep later drift or
replacement evidence as new observations. Do not rewrite completed packets,
prior observations or history; follow the packets reference for replacement.
Unavailable optional host observations remain unavailable, not dispatch failures.

### Completed packet with an omitted start (TS-7.5)

When durable evidence shows that a completed worker or reviewer packet was
rendered without its required pre-render start entry and initial observation,
obtain an attributable independent verification before continuing. The
verifier must inspect durable evidence and establish each of: completion,
required packet content (using the packets reference), candidate identity, and
ownership. Retain its result and evidence sources. The driver's own assertion
of completeness is not independent verification. If any dimension or the
omission is missing or ambiguous, stop recovery. A content-invalid packet
follows the separate immutable replacement procedure; this rule does not make
it valid.

After verification, append a new immutable current-time observation and a
`session-observed` line linking it, without changing state. Identify the packet,
the omitted start and observation, the evidence and sources including the
independent verification result, and the time and source of the discovery.
Use the observation fields above; mark unknowns unavailable with reasons. If
an identifier is needed for the observation file, assign a fresh project-local
ID explicitly identified as a disclosure identifier, not evidence of a
historical invocation. Do not append a historical start, backdate anything,
or imply the observation preceded rendering. Preserve the packet and every
existing log line and observation. Report the original unrecoverable
start-audit violation and the invocation as unlinked; this disclosure does not
cure the violation or establish full traceability.

Continue only from the next unfinished step, with a fresh start and observation
for new work. Apply all ordinary recovery, ownership, candidate, profile,
approval, configuration, check-host and policy-limit gates (TS-7.3, TS-24.5).
Do not reset attempts or counters, rerender a completed packet, or treat this
as a general waiver or retry.

### Lines that are not states

Besides the steps in the table under "States", the log has six lines that
do not move the task: `started`, `session-observed`, `answered`,
`unattributed`, `checks-pending` and `checks-rerun` (TS-7.5, TS-23.5). Each is
a six-field line like any other. Leave `state` as it is when you append one.
"Session audit observations" above says when `started` and `session-observed`
are appended and what their result field holds. A `session-observed` line
whose result begins `awaiting completion` records a wait and does not close a
start. The loop reference says the same for the other four
(${CLAUDE_PLUGIN_ROOT}/references/loop.md, "Log lines this file adds").

## States

`state` is the step most recently completed, or a stop. Write it with
hyphens, as in the log. A state a profile has no stage for is skipped: with no
plan stage there is no `planned`, and with no map stage there is no `mapped`,
so wherever the table sends a task to `mapped` it goes to `packet-rendered`
instead, and a task leaves `pending` for the first of `planned`, `mapped` and
`packet-rendered` that the profile has a stage for. Never log a skipped state.

| From | To | Cause |
| --- | --- | --- |
| (none) | `pending` | The orchestrating actor creates the record. |
| `pending` | `planned` | The planner finished: `plan.md` is complete. |
| `planned` | `planned` | The planner planned the task again or refreshed its plan. The attempt number does not change. |
| `planned` | `question` | The plan ends `status: question`, or still ends `status: not-ready` although the task is ready, or the plan first passed 1,000 lines and the scope question was raised (TS-18.7). Nothing is dispatched for the task. |
| `question` | `planned` | A planner's question was answered and the planner planned the task again, or the plan-length question was answered and the plan refreshed. The attempt number does not change. |
| `planned` | `blocked` | A design gate stalled (TS-17.14). |
| `blocked` | `planned` | The stall was decided, the plan refreshed and the gate is held again. |
| `planned` | `mapped` | The mapper finished: `map-<n>.md` is complete. |
| `mapped` | `packet-rendered` | The orchestrating actor wrote `worker-packet-<n>.md`. |
| `packet-rendered` | `worker-done` | The worker returned: `worker-report-<n>.md` is complete. |
| `packet-rendered` | `checks-done` | An empty change: the packet was rendered and no worker dispatched, and `checks-<n>.md` is complete (TS-8.15). |
| `worker-done` | `mapped` | The worker's report ends `status: map-wrong`. A new attempt starts and the mapper runs again. |
| `worker-done` | `checks-done` | All required checks at the first boundary have results and `checks-<n>.md` is complete. The state is `checks-done` whether checks passed or failed; pending batches leave it `worker-done`. |
| `checks-done` | `review-packet-rendered` | Every check passed and `reviewer-packet-<n>.md` was written. |
| `checks-done` | `approved` | An empty change and every check passed: no review (TS-8.15). Tick the task's checkbox. |
| `checks-done` | `changes-requested` | A check failed (in a parallel round, failed again on its second run). No reviewer is dispatched. A check that also failed on the previous attempt is marked as a repeat in the log line. |
| `review-packet-rendered` | `reviewed` | Every reviewer of the attempt returned a complete review. |
| `reviewed` | `approved` | Every reviewer approved. Tick the task's checkbox. `approved` is the end state. |
| `reviewed` | `changes-requested` | Any reviewer asked for changes. |
| `reviewed` | `question` | A reviewer raised an open question. |
| any state but `approved`, `blocked` and `question` | `question` | An exposed observation contradicts a dispatch's configured model or effort (TS-7.7). The return that shows it is logged first with its discrepancy, so its step counts when its file is complete. |
| `question` (host model mismatch) | the restored state | The operator answered. Append `answered` and set `state` to the state of the last step whose file and log line are both complete. Attempt, rung, revision and stall counts are unchanged. The resumed dispatch gets a fresh start record naming the interrupted invocation. |
| `changes-requested` | `mapped` | The next attempt begins. |
| `changes-requested` | `blocked` | A profile limit was reached, or the loop stalled on the same finding. |
| `worker-done` | `blocked` | The cap on map-wrong restarts was reached. |
| `mapped` | `mapped` | The first map left a hunk unaccounted for, so the second map `map-<n>-2.md` is written in the same attempt (TS-18.5). |
| `mapped` | `mapped` | The second map is still incomplete, or a no-change map followed a failed empty-change check: a map-wrong restart. A new attempt starts on the same rung (TS-18.5, TS-8.15). |
| `mapped` | `blocked` | Such a restart would pass the cap of two (TS-18.5, TS-17.6; the TS-7 diagram draws no such edge). |
| `question` | `mapped` | A reviewer's question was answered. |
| `blocked` | `mapped` | A decision was made on how to go on. |

Rules that apply to the table:

- Going back to `mapped` always starts a new attempt: add 1 to `attempt`,
  update `base` and `rung`, and write new numbered files. The exception is the
  second map of the first `mapped` row above, which stays in the same attempt.
- Before setting `question` or `blocked`, append its log line with the question
  or the reason. These two states stop the loop and hand the task to the
  operator, or to the decider in an autonomous run. The escalation reference
  says who decides and what happens next
  (${CLAUDE_PLUGIN_ROOT}/references/escalation.md). The profiles reference
  defines the limits and the stall rule
  (${CLAUDE_PLUGIN_ROOT}/references/profiles.md), and the plans reference
  defines a map-wrong restart (${CLAUDE_PLUGIN_ROOT}/references/plans.md).
- The `question` to `mapped` edge, which starts a new attempt, applies to
  reviewer and planner questions only. A host model mismatch goes to the
  operator, never the decider, whatever the autonomy allowance, and its
  answer resumes the same attempt from its first unfinished step (TS-7.7).
- A new attempt starts at `mapped` when the profile has a map stage, and at
  `packet-rendered` otherwise, as the new-attempt edges show (TS-24.9). The
  planner runs once (TS-18.1), so a new attempt never re-enters `planned`. A
  replan under TS-23.11 keeps its own rule, in the loop reference, step 2, the
  plan block.

## Files are the truth

A step is complete only if its file exists and its last line is
`status: <value>`. A review's last two lines are `verdict: <value>` and
`status: complete`. If the front matter or the log and the files disagree, the
files win: set `state` to match them, and record the mismatch as a gap in the
project's gap log. A step that writes no file (`changes-requested`,
`question`, `blocked`, `approved`, and the lines that are not states) is
taken from its log line. The one exception is `approved`: a record with
`state: approved`, a ticked checkbox and no `approved` line is not a
mismatch. It is an interrupted approval, which the loop reference's "At the
start of every run" finishes (${CLAUDE_PLUGIN_ROOT}/references/loop.md); change
neither `state` nor the checkbox and record no gap for it here. Likewise a
`question` or `blocked` state is left as it is when the step files are
otherwise consistent: a task waiting on an answer is not a mismatch (TS-7.7). A complete
file whose step has no log line is a mismatch too: append the missing line,
then record the gap. The late line has the time it is written, the session
as actor using the host-specific driver provenance rules under "Log line",
and a result that says it was appended on resume (`<file>: appended on
resume`). For Codex, use the observed model and effort or `unavailable` as
those rules require; do not guess the session identity.

A packet's status line establishes file completion, but does not establish that
its required content is valid for dispatch. Validate and, if necessary, replace
it under the packets reference, "Replacing a malformed completed packet".
The latest unambiguous replacement selection log line identifies the packet to
use for that kind and attempt; retain the original and all earlier selections.
For both worker and reviewer replacements, the selection line is an exception
to the usual state update: leave `state` unchanged when appending it. A completed
replacement without its selection line is verified and selected on resume as
described there. Reconcile all applicable later completed files and log-only
states as usual, retaining the latest valid boundary; selection never regresses
it. Preserve valid worker reports, checks and reviews and continue from the first
unfinished step without redispatching completed work. If later-result
applicability or selection is ambiguous, stop and report it. This is a repair
within the same attempt, not a new attempt or a reset.

A complete pending checks batch is evidence of a partial boundary, not a
`checks-done` or `checks-rerun` result. Reconcile each such batch with a
`checks-pending` log line naming its file and counts; append a missing line
on resume under the same late-line provenance rule. Keep the state at
`worker-done` for the first boundary or `checks-done` for a parallel rerun.
If the final checks file exists, reconcile its corresponding completion line
as usual; the earlier pending batches remain unchanged. Never infer a pass
from a pending entry or from a completion marker on a pending batch.

## Resume

After confirming the previous driver and its children stopped and verifying
the project and working tree as the host reference requires
(${CLAUDE_PLUGIN_ROOT}/references/hosts.md), reconstruct from durable files,
not conversation or a provider cache (PRD-R41, TS-24.5). Report the recovered
task, attempt, completed steps, first unfinished step and capability blockers
before dispatch. Missing required evidence or ambiguous attribution blocks
recovery; do not infer it.

To continue a task, the orchestrating actor:

1. Reads `record.md`.
2. Confirms it against the files in the task directory, applying the rule
   above.
3. Continues from the step after the last complete one.

An incomplete step is run again from its start, except a checks boundary with
complete pending batches: retain their completed results and run only the
outstanding checks as the packets reference defines. For a worker that means a new
worker is given the authoritative packet for that attempt, its own new start
record naming the interrupted invocation as its predecessor (TS-7.6), and a
note that the working tree may hold a partial change. A complete worker report
resumes at checks. An incomplete review is run again from its start with the
same reviewer packet and a fresh start record naming its predecessor; retain
completed independent results for the same candidate (TS-7.3). An attempt
whose `packet-rendered` line records an empty change resumes at its checks,
never at a worker, and once those checks have passed at approval, never at a
review (TS-7.3, TS-8.15).
Preserve prior verdicts, attempt history and counters: changing host alone is
not a failed review. Changing host re-renders no packet, worker or reviewer, as
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says (TS-24.9). Never run a complete
step again. Resume works only from the record and the files; a workflow's own
run cache is not used.

## Append only

Never edit or delete a log line or a numbered file. The front matter is the
one part of `record.md` you update in place. A new attempt gets a new number,
and so new files.
