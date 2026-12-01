# Execution loop

The single step-by-step description of the execution loop: how approved
tasks are taken in rounds through mapping, coding, checks, review and
approval, and what is written at each step. Every driver follows it, in both
orchestration modes. Implements PRD-N6, PRD-R18, PRD-R27, PRD-R31, PRD-R32, PRD-R34, PRD-R35, PRD-R51 and PRD-R52,
TS-9.9, TS-24.10, TS-7.3, TS-7.5 to TS-7.8, TS-7.6, TS-7.9 to TS-7.11, TS-9.8, TS-23.10, TS-23.15, TS-24.8, TS-8 (TS-8.1 to TS-8.15), TS-9.2 to TS-9.4, TS-9.7, TS-17.10, TS-17.4 to TS-17.6, TS-17.8, TS-17.12 to TS-17.16, TS-18.3, TS-18.5 to TS-18.7, TS-20.1, TS-20.3, TS-20.6 to TS-20.10, TS-3.3, TS-5.4, TS-11.4, TS-21.5, TS-21.6, TS-19 (TS-19.1 to TS-19.9), TS-19.11 to TS-19.13, TS-12, TS-23.4, TS-23.11, TS-23.14, TS-23.16, TS-24.9, TS-26.5, TS-9.10
and the reference layout entries LAY-1.5.8, LAY-3.8, LAY-3.29, LAY-3.30, LAY-3.32, LAY-11.1 and LAY-11.2.

This file gives the order of the steps and the rules that belong to the loop
itself. Formats and rules defined elsewhere are linked at the step that uses
them and are not repeated here; read the linked reference before you do that
step for the first time.

## Resource lifecycle

Every driver follows `${CLAUDE_PLUGIN_ROOT}/references/lifecycle.md` in full:
record ownership before creation, persist child results and audit before
retirement, reconcile on resume and at task/round boundaries, and report
teardown on success, failure, timeout, cancellation and before returning.
This also applies while blocked. The lifecycle reference governs exact handles,
evidence retention and unsupported host capabilities (TS-19.9).

## Who acts

**The driver** is the orchestrating actor: whoever does the loop's
bookkeeping. "You" in this file is the driver.

| Mode | Profile `driver` | The driver is | Checks are run by |
| --- | --- | --- | --- |
| skill | `session` | the session the operator is talking to | the driver |
| skill | `orchestrator` | the orchestrator agent, dispatched by the session | the driver |
| workflow | | the `orchestrator` agent, called once for each exchange; it decides every step from this file and does every bookkeeping step; the script holds no order of steps, makes the dispatches the orchestrator names and writes nothing | the check-runner agent |

In workflow mode every rule this file gives the driver is the orchestrator's
(TS-9.7). Where a step says the driver dispatches the planner, mapper, worker,
check-runner, reviewers or the gate reviewer of a design gate, the orchestrator
prepares the dispatch and names it in its reply, and the script makes it. The
orchestrator itself dispatches only the `decider` and the
in-run `spec_check`, in the escalation step. The check-runner runs on
`stages.check.execution.<host>`. The workflow's orchestrator runs on
`workflow_driver_execution.<host>` under `driver: session` and on
`driver_execution` under `driver: orchestrator` (TS-17.10). No role borrows
another's binding.

Under `driver: orchestrator` in skill mode, one orchestrator dispatch takes
the tasks of its round through their steps in the order of "Order within a
round". It returns to the session as soon as a task of the round is approved
(after step 13, its commit included), or at any stop: an escalation, a
`blocked` task, a stop point, a refused dispatch, or the question of step 1
item 4. The end of a round is not a return point. A task sent back joins a
later round, and the same orchestrator goes on into that round, through ready
tasks, until an approval or a stop. When no task is left to take it goes to
"After the last task" or returns. It starts a new round only once every task
of the current round is settled, as step 16 lists, and a task whose attempt
ended at a map-wrong restart counts as settled (TS-19.8). The session
dispatches a fresh orchestrator, which continues the round's other tasks from
their records, so no orchestrator carries more than one task's full context
past its approval (TS-9.1, TS-19.12). Nothing passes from one to the next
except the task records and the session's explicit run context, which is the
orchestrator row under "What each agent is given". In workflow mode each call
already ends at the next dispatches, and under `driver: session` there is no
return.

A task's design gate (TS-17.14) is loop work: the driver holds it and
dispatches its gate reviewer and waits for it as "Waiting" says, the
orchestrator under `driver: orchestrator` (TS-9.9, TS-17.12). A gate review or an audit that
belongs to no task is the session's ("Gates and briefs (TS-17.15)").

On the dedicated route the session is the parent: it dispatches the
orchestrator and no execution role. Its part is "The dedicated route" below.

Whichever it is, the driver:

- is the only writer of `tasks/<task-id>/record.md`, of the packets and of
  the checkboxes in the task list. The one exception is the `answered` line,
  which the session writes when it has asked the operator (step 15). The
  record's format, its states, the log line, "files are the truth", resume
  and the append-only rule are in
  `${CLAUDE_PLUGIN_ROOT}/references/task-record.md`. Each step below names
  the log line it appends; set `state` to the same name when you append it,
  unless the step says otherwise. A worker or reviewer replacement selection
  line is such an exception: it does not change `state` or regress a later
  completed boundary; reconcile and resume as the task record reference says.
- before each dispatch or driver step, starts and subsequently supplements its
  invocation audit in the task record reference, including interruptions and
  later discoveries; missing metadata does not complete or block the step.
  Before each implementation, review or check dispatch of a task it writes that
  invocation's own start record and gives its path in the dispatch, beside the
  packet path (TS-7.6). Its `started` line carries `dispatched-as` and
  `dispatched-effort` as passed, and so does the line written on its return
  (TS-7.10). Every start it opens is closed, as the task record reference
  says (TS-7.11).
  Every driver step of a task gets its own `started` line and start record
  before it acts (TS-24.9). That includes each packet render, worker and
  reviewer, and the finishing of an interrupted approval or commit in a new
  session. Two things are not such steps and get none. The final check belongs
  to no task; in workflow mode a check-runner dispatched for it is recorded in
  `reviews/run-status.md` by the orchestrator's last workflow call (TS-9.8).
  Start-of-run reconciliation gets none; its corrections are logged and
  written to `gaps.md` (TS-7.8).
  For an evidenced omitted pre-render start on a completed packet, apply the
  independent verification and disclosure procedure in the task record
  reference before continuation (TS-7.5).
- dispatches every agent with the resolved active-host model and effort the profile gives for it
  (`${CLAUDE_PLUGIN_ROOT}/references/profiles.md`; on Claude the effort is the
  Agent tool's `effort` parameter, per `hosts.md` "Claude dispatch identity")
  and writes that model and effort in the agent's log line.
- on every return, logs the provenance of the dispatched step and compares
  any exposed observation with the configured model and effort. On Claude
  the qualifiers and the comparison are as
  `${CLAUDE_PLUGIN_ROOT}/references/hosts.md`, "Claude dispatch identity",
  says; on Codex they are the TS-24.4 fields and rule in the same file,
  "Dispatch and provenance requirements" (the pinned full ID, and any
  observed difference is a discrepancy, with no same-family exemption). On a mismatch it logs the return with its discrepancy, and goes to
  step 15 with a `question` naming the mismatch (TS-7.7).
- keeps no state outside the task records. It never reviews, never changes a
  path in the working tree except as step 12 says, and never merges, pushes
  or removes the branch or the working tree.

The mode comes from settings, and so do the policy rules `commit` and
`worktree` and the project's replication setting
(`${CLAUDE_PLUGIN_ROOT}/references/settings.md`). In the commands below,
`<base>` is the `base` in the task's record and `<touches>` is the task's
`touches` paths. Run every git command and every check from the root of the
working tree.

### What each agent is given

Every dispatch gives the agent the path of the working tree and tells it to
work there (TS-19.7), and the path of the plugin root, so that it can read its
agent definition. Besides those paths, give:

| Agent | Also given |
| --- | --- |
| orchestrator | the path of the project directory; the path of the plugin root, which it passes on to every dispatch it makes; the tasks the operator asked for and any stop instruction; the resolved autonomy enabled value, escalation allowance with its source (the run request, the settings or the default, TS-20.7) and run start time; the frozen profile source path, digest, version, host, selected bindings and their source paths; in workflow mode also the call number and the results of the dispatches the script made last |
| planner | the path of the project directory and, when it is to plan or replan particular tasks, their task IDs (and, for a task whose question was answered, the answer); on a refresh after a design gate's `request-changes` or a decision on a gate stall, the path of the gate's latest report (TS-17.14, TS-23.4); given no task IDs it plans every task that has no `plan.md` (TS-23.4) |
| mapper | the path of the project directory, the task ID and the attempt number; from attempt 2, the path of its own start record, which holds the hunk table and, for a second map, the missed hunk IDs and the output path `map-<n>-2.md` (TS-18.5, TS-7.6); on the attempt after a failed check, the path of that `checks-<n>.md` (TS-18.6, TS-8.15) |
| worker | the path of its worker packet and of its own start record (TS-7.6) |
| check-runner | the path of the attempt's worker packet (for an empty change, the packet that was rendered and not dispatched, TS-8.15) and of its own start record, which says whether the run is the first or the second; for the final check ("After the last task"), the path of the project directory and no start record |
| reviewer | the path of the reviewer packet, the path of its own start record, and its focus |
| decider | the path of the project directory, the path of the task record, the cited sections and the question (TS-20.2); for a stall, the driver's classification of it (TS-20.10); dispatched on the profile's `decider` binding |
| spec-checker | for a decider amendment's check, the path of the project directory and the report number (TS-21.6); dispatched on the profile's `spec_check` binding |
| gate-reviewer (design gate) | the path of the project directory, the task ID, the path of the task's `plan.md`, the path of the previous report of the same gate or none, the path of its own start record and its output path, `reviews/gate-design-<task-id>-<n>.md`, `<n>` the next free number; dispatched on the profile's `gate_review` binding (TS-11, TS-17.14, TS-23.4) |

Give nothing else. The wording of each dispatch is its template, below.
These paths are written in the dispatch only, never in a packet, a report or a
record. No packet holds invocation identity.

### Dispatch templates (TS-23.16)

Every prompt for the orchestrator, planner, mapper, worker, check-runner,
reviewer and decider is filled in from the template for its role below. The
driver fills it in, or the session for the orchestrator. The wording follows
the example sentence of `${CLAUDE_PLUGIN_ROOT}/references/packets.md`,
"Dispatch".

- A template has one slot for each input of the table above, a mandatory slot
  for the start record's path where TS-7.6 requires one, and the line "Before
  acting, read your agent definition, `<plugin root path>/agents/<role>.md`."
  The plugin root path is the plugin root the driver itself loaded
  (`${CLAUDE_PLUGIN_ROOT}` resolved), filled in like the other path slots.
- A prompt adds nothing outside its slots: no diagnosis, no advice on the fix
  and no rule that is not in the specs or references.
- A brief that departs from a template, or a contract conflict found while
  writing one, is recorded in the task record as a `session-observed` line. It
  is not resolved silently in the brief.
- A path slot names as existing only a file the driver has checked in the same
  turn, by a read or `test -f`. A file still to be written is named as one,
  with the path it will have (TS-17.15).
- The decider amendment's spec-checker, the gate reviewer and the auditor are
  outside these templates (TS-23.16, TS-17.12).

Orchestrator:

```text
Work in the working tree at <working tree path>. The project directory is <project directory path>. Take <asked tasks>. <stop instruction, when the operator gave one>. Return as soon as a task of the round is approved (after step 13, its commit included) or at any stop. The end of a round is not a return point. Start a new round only once every task of the current round is settled. Autonomy: <on|off>; allowance: <n>, from <the run request|settings autonomy.escalations|the default>. The run started at <run start time>. The frozen configuration is <profile source path, digest, version, host, selected bindings and their source paths>. <In workflow mode: call number <n>; the results of the last dispatches are <results>.> Before acting, read your agent definition, <plugin root path>/agents/orchestrator.md.
```

Planner:

```text
Work in the working tree at <working tree path>. The project directory is <project directory path>. Plan <task IDs | every task that has no plan>. <The answer to the question on the task, or the path of the design gate's latest report, when one is given.> Before acting, read your agent definition, <plugin root path>/agents/planner.md.
```

Mapper:

```text
Work in the working tree at <working tree path>. The project directory is <project directory path>. Map task <task ID>, attempt <n>. <From attempt 2: Your start record is <start record path>; check it first.> <On the attempt after a failed check: The failed checks are in <checks-<n>.md path>. If the failure lies in a checker's own rule, fix its class as plans.md, "Checker rules", says.> Before acting, read your agent definition, <plugin root path>/agents/mapper.md.
```

Worker:

```text
Work in the working tree at <working tree path>. Your packet is <worker packet path>. Your start record is <start record path>; check it first. <On a resume only: The working tree may hold a partial change.> Read the packet first and follow it. Before acting, read your agent definition, <plugin root path>/agents/worker.md.
```

Check-runner:

```text
Work in the working tree at <working tree path>. Your packet is <worker packet path>. Your start record is <start record path>; check it first. Read the packet first and follow it. Before acting, read your agent definition, <plugin root path>/agents/check-runner.md.
```

For the final check the check-runner template gives the project directory in
place of the packet and the start record:

```text
Work in the working tree at <working tree path>. The project directory is <project directory path>. Run the final check. Before acting, read your agent definition, <plugin root path>/agents/check-runner.md.
```

Reviewer:

```text
Work in the working tree at <working tree path>. Your packet is <reviewer packet path>. Your start record is <start record path>; check it first. Your focus is <focus>. Read the packet first and follow it. Before acting, read your agent definition, <plugin root path>/agents/reviewer.md.
```

Decider:

```text
Work in the working tree at <working tree path>. The project directory is <project directory path>. The task record is <task record path>. The cited sections are <section IDs and their text>. The question is <the question, or the blocked reason>. <For a stall: The driver classifies it as <documentation wording|map coverage|other>.> Before acting, read your agent definition, <plugin root path>/agents/decider.md.
```

### Log lines this file adds

Each uses the six-field line of the task record reference. The first four
do not move the task: leave `state` as it is when you append one.

| Step name | Appended by | Result field |
| --- | --- | --- |
| `answered` | the session after asking the operator; the driver after a decider's decision (step 15) | what was asked (the review file and finding or question, or `plan.md`) and where the answer is recorded; the line names who answered, as the task record reference says (TS-7.10); when the answer sets a stop condition, its scope and expiry (TS-20.10) |
| `unattributed` | the driver (step 12) | the path, and `deleted` or `restored` |
| `checks-rerun` | the driver (step 16) | as for `checks-done`, with the file `checks-<n>-rerun.md` |
| `checks-pending` | the driver (steps 7 or 16) | pending batch file and passed, failed and pending counts; does not change state |
| `approved` | the driver (step 13) | `all reviewers approved`, then `commit <short hash>` under `per-task`, `not committed` under `none`, or `no change, not committed` when the task's change is empty; for an empty change the map declared, `empty change, no worker or review; no change, not committed` (TS-8.15) |

Every time in a log line this file or the task record reference adds, and
every observation timestamp you write, is UTC and is read with `date -u` in
the shell command that writes the line or record, using the forms of the task
record reference, "Times". Never type, estimate, round ahead or copy a time
(TS-7.9).

## Uncommitted work and attribution

The tasks share one working tree, and a task's change is everything under
its `touches` that differs from its `base`
(`${CLAUDE_PLUGIN_ROOT}/references/packets.md`, "Reviewer packet"). Several
tasks can have a change in the tree that no commit holds yet. For each
task, include new files under its `touches` with `git add --intent-to-add`,
then take `git diff <base> -- <touches>` for its reviewer packet. This
keeps sibling tasks' changes out of that task's change (TS-19.5).

A **task with uncommitted work** is any of these. Read which from the
records:

- a task in the current round, or one whose attempt is unfinished because
  a run was interrupted or stopped at a stop point;
- an approved task that was not committed: every approved task under the
  policy rule `commit: none`, and under `per-task` one whose commit was
  interrupted (its record has no `approved` line yet);
- a task that was sent back (for changes, or for a new map), questioned or
  blocked and whose partial change is still in the tree.

A changed path is **attributed** when it lies under the `touches` of a task
with uncommitted work, or when the replicate step wrote it. Under the
project's replication target, the paths the replicate step itself writes
are attributed to the task being approved (step 13), or to the spec
approval for the first copy, made when the spec set was approved. Any other
change under that target is treated like a change anywhere else. Every
other path that differs from the commit the tree is at is an **unattributed
change** (TS-19.5). This definition governs wherever another reference says
"no task in the round".

Never delete or restore an attributed path, whichever round its task
belongs to (TS-8.8). Steps 8, 9 and 12 say how the two kinds are listed and
what is done with an unattributed one.

## Communication and continuation

Follow the progress, handoff and last-observation contract in
`${CLAUDE_PLUGIN_ROOT}/references/lifecycle.md` (TS-9.6, LAY-3.25) for
every driver, including workflow bookkeeping. Refresh the snapshot at
observed transitions and reconcile live host state on resume. Report each
return to the session (an approval or a stop, TS-19.12); the session continues
authorized work by dispatching a fresh driver. A return alone does not
establish a live successor.

## Waiting

Every driver follows `${CLAUDE_PLUGIN_ROOT}/references/lifecycle.md`,
"Waiting", and the measured idioms of
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md`, "Waiting" (TS-9.8). In this loop:

- an orchestrator waits through each dispatch in a call that blocks until the
  agent returns, as `hosts.md` records per surface (a foreground dispatch on
  headless `claude -p`, measured on 2.1.331; `wait_agent` on Codex), and never
  ends its turn to wait; it ends its turn only where this file returns it to
  the session. On Claude Code's interactive CLI no dispatch blocks, so a
  skill-mode `driver: orchestrator` run is refused there (the run skill,
  "Check 1. The profile"), and the workflow orchestrator's wait there for its
  own `decider` and in-run `spec_check` dispatches is open (TS-Q13);
- on Claude Code's interactive CLI the session driver, the session's own
  auditors and gate reviewers outside a task, and a design gate under
  `driver: session` await the completion notice under the recorded wait
  (TS-9.8; `hosts.md`, "Interactive CLI");
- a session driver records an `awaiting completion` line before it ends its
  turn on a recorded start;
- the one dispatch of this file outside any task is the workflow final check
  ("After the last task");
- on the dedicated route the session may yield after it has written the
  orchestrator's `run-status.md` entry and its wait, and gives the pre-yield
  report of `lifecycle.md`, "Progress, handoff and last observation";
- re-issuing the same bounded blocking wait on the same dispatch continues one
  wait and is not polling, as `lifecycle.md`, "Waiting", says;
- every shell step of this loop that may last longer than a few minutes, a check
  command included, runs through the watchdog (`hosts.md`, "Long shell
  steps", TS-9.10);
- the driver reads the heartbeat files at a completion notice, before each
  dispatch and at the start of a run, as `lifecycle.md`, "Long shell steps",
  says.

## The dedicated route (TS-9.9, TS-24.10)

- **What takes it.** A version-2 profile with `driver: orchestrator`, in skill
  mode, on a host whose form of the route `hosts.md`, "Dedicated orchestrator
  route", records: Codex at this time. On Codex the profile has the minimal
  topology: `parallel: false`, one worker binding, no `plan`, `map` or ladder,
  driver-run checks and one reviewer. Autonomy is not enabled. A version-1
  Codex profile is refused. `driver: session` and workflow mode are the
  explicit opt-outs, never fallbacks, and workflow mode does not arise on
  Codex. The run skill's profile check refuses an unverified surface or an
  older version (TS-9.6); this section does not define that refusal again.
- **The parent.** The session opens the run, does the opening checks, freezes
  the configuration and writes the run heading. It records ownership
  (`lifecycle.md`). It dispatches one orchestrator at a time and no execution
  role: not the mapper, planner, worker, check-runner or reviewers, and under
  autonomy not the decider or in-run spec checker. An Astra parent may do
  this. The orchestrator's `driver_execution` binding and every execution
  role pin stay non-Astra (PRD-R42). The parent may append the operator's
  `answered` line (TS-23.3).
- **Before the first orchestrator of a run.** First the session reads
  `reviews/run-status.md` for an open dedicated-orchestrator entry and
  reconciles it from host status (`hosts.md`) and the task records:
  - live (the host lists the orchestrator live, or its process is observed):
    leave the entry open, dispatch nothing, report it and stop;
  - finished or stopped: close it from the task records;
  - no live process and a last turn with no terminal event, or unknown to the
    host: ask the operator to confirm that the driver and its children
    stopped (TS-24.5, PRD-R41), then close it by a current-time abandonment
    line, never backdated (TS-7.8).

  Then it closes as stale any request in `reviews/stop-request.md` still open
  for an earlier run. The closing line is `<time> stop closed: run <run-id>:
  stale`, with the current time. The session reports it and does not honour
  it. The prior-driver confirmation of `hosts.md`, "Interrupted run and host
  handoff", applies as before.
- **Dispatch.** Before the dispatch the session writes the `run-status.md`
  entry (`lifecycle.md`) naming the orchestrator's invocation, the time, the
  run and the task IDs, and the ownership report. It then dispatches as
  `hosts.md` gives the host's form, records the handle when observed, reads
  and records the children's `multi_agent_version` in the orchestrator's
  `run-status.md` entry as `hosts.md` says before the pre-yield report (a value
  other than `v2` is an exposed contradiction, TS-24.10: the parent appends a
  stop request for the run, as below, dispatches no successor and reports the
  version and the request), then records the wait, gives the pre-yield report and may end
  its turn.
- **A return.** The orchestrator returns as TS-19.12 says. A return while the
  parent is yielded waits for the parent's next turn. On that turn the parent
  reconciles host status and the task records, closes the entry, writes the
  ownership outcome, and then dispatches the successor unless a stop request is
  open or the run has ended. It reports that only after observing the
  successor live.
- **Stop requests (LAY-3.30).** A stop instruction given after the round
  started is a stop request:
  - only the session writes `reviews/stop-request.md`, and only by appending,
    with the time read with `date -u` in the same command (`task-record.md`,
    "Times"): `<time> stop requested: run <run-id>`;
  - a request is open until a later `<time> stop closed: run <run-id>:
    honoured` or `...: stale`;
  - the orchestrator reads the file before each dispatch and before it
    approves a task. Finding an open request for its own run, it does not make
    the dispatch and approves no task. It completes its current step with its
    file and log line, as at a stop point, logs a `session-observed` line
    naming the request, and returns. It never writes the file, and a running
    dispatch is never interrupted;
  - the parent writes a request for an operator instruction or an amendment,
    and also for an exposed contradiction found after the spawn (TS-24.10), such
    as a child `multi_agent_version` other than `v2`;
  - while a request is open the parent dispatches no successor. When it next
    runs after its orchestrator has returned, for any reason, it appends the
    `honoured` line and reports the stop.
- **Amendments.** The parent may receive and draft an amendment at any time.
  While the orchestrator or a child is live it leaves approved specs,
  driver-owned records, in-flight packets and the candidate alone. An
  amendment affecting the running project needs a recorded safe stop, so the
  parent appends a stop request for it. It applies the amendment only after the
  orchestrator and its children are confirmed stopped, through TS-26 and the
  approval gate (TS-21), and resumes from durable evidence (TS-24.5).
- **Roles outside the round.** A task's design gate is loop work that the
  orchestrator holds ("Who acts") and waits for through its blocking wait
  (`wait_agent` on Codex, `hosts.md`).
  Gate reviews and audits outside any task, such as live eval batches and
  introspection, and the spec pipeline roles stay with the session.
- **No substitute.** If a required capability is missing, the route is refused
  before the round. The parent never runs the round itself and never
  dispatches an execution role in place of the orchestrator (TS-24.3,
  TS-24.10).

## Gates and briefs (TS-17.15)

- A live run or batch that a gate review covers starts only after that
  review's report exists at its `reviews/gate-<subject>-<n>.md` path, ends
  `status: complete` and approves the run. The driver reads the report before
  the launch. The gate review and the launch it gates are never run at the same
  time. A design gate likewise ends before the task's first map (step 2).
- Every brief that a driver or the session writes to a reviewer, a gate
  reviewer or an auditor names as existing only files whose existence it has
  checked in the same turn, by a read or `test -f`. A file still to be written
  is named as one, with the path it will have. A gate reviewer that finds a
  named input missing reports it as a finding and does not approve.
- A gate review or an audit that belongs to no task is the session's
  (TS-9.9), on the profile's `gate_review` and `audit` bindings, and is refused
  before dispatch without one (TS-17.12). Until the `gate-reviewer` role exists
  in the loaded plugin, a gate review outside any task is held by an
  independent reviewer that the session dispatches in a fresh context, never
  the driver, the worker or whoever prepared the gated launch, under the usual
  eval controls. It is dispatched on the model and effort of the run profile's
  first task reviewer for the host, its `run-status.md` entry records them as
  the dispatched values, and its report goes to the same path with the same
  content rules and ends with a verdict and `status: complete`. A design gate
  is never held that way.
- **Script gates (TS-17.16).** A script, driver or kit that a gate review
  covers reaches its gate only with model-free stub tests that its author has
  run. The gate request names the tests, the command that ran them and their
  result, under the checked-file rule above. A gate reviewer that finds them
  missing or failing does not approve.
- **Every gate review** is given the previous report of the same gate, or
  none. It carries that report's accepted points forward unchanged and extends
  them, and it marks a repeated finding `repeats: <report n>/<finding ID>` or
  `repeats: AP-<n>` (`agents/gate-reviewer.md`, "Every gate"; TS-17.14).
- **Four reviews.** After the fourth review of one gate that does not approve,
  the gate's owner dispatches no fifth review. It asks the operator whether to
  go on, to run the gated step by hand, or to stop. The answer is recorded
  where the gate's reviews are recorded:
  - for a task's gate, a `question` line in the task record (TS-20.1). It goes
    through step 15 to the operator only, whatever the autonomy allowance;
  - for a gate outside any task, the session asks it directly (TS-17.12) and
    appends the answer to `reviews/gate-<subject>-answers.md` beside the gate's
    reports (LAY-3.32): one file for each gate subject, append-only and written
    by the session only. Each entry gives the time, from `date -u` (TS-7.9), the
    path of the fourth report, `reviews/gate-<subject>-<n>.md`, the question and
    the answer (go on, run by hand or stop). Append it with a quoted heredoc, as
    **Record** does.

  A design gate keeps TS-17.14's stall rule first (step 2, item 5). Its count,
  its `blocked` line and the decision that follows come first, and the
  four-review question applies to it only when four reviews pass with no stall.
  Any decision on a gate, the operator's or a decider's, restarts that gate's
  count.

## Readiness pass (TS-20.9)

The session does this, and the run skill points here. It is a step of the
session, not of a driver, and answers no question itself.

- **When.** Before the first driver of a run that is to take every remaining
  task to the end: "all tasks", or asked tasks that are every unticked task.
  It comes after the run skill's opening checks and the run heading.
- **Sources.** The task entries, the prose of `tasks.md` after them, the
  plans that exist and the testing spec's check definitions.
- **What it lists, for each task.** Hosts and accounts; credentials, named and
  never read; an eval harness and its gates; live-run authorizations,
  including the live host sessions the task's own measurements need, each with
  whether an authorization is recorded and where; and the allowance.
- **Steps only the operator can take.** Before a new role's first dispatch,
  the reinstall and the restart of the session. A new role is an agent file
  that a task's `touches` add and that does not exist yet. The stop names the
  source to load as TS-17.12 says: the worktree's `plugins/planar` through
  `claude --plugin-dir`, after disabling or uninstalling the installed
  `planar@planar`, or an install after the run's branch is merged.
- **Pinned host CLIs.** Some listed task's checks pin a host CLI version, in
  the check text or in a case or harness file those checks name. The eval
  harness's `codex-cli` pin of TS-25.8 is one example. For each such CLI, run
  its version command (`codex --version`, `claude --version`) as its own
  command. List every installed version that differs from its pin, with both
  versions and the pin's source as `file:line`. Change no pin, and install or
  update nothing. A session that is receiving a host handoff
  (`${CLAUDE_PLUGIN_ROOT}/references/hosts.md`, "Interrupted run and host handoff") runs the version
  command of its own host only. It does not run the source host's version
  command: it takes that version from the records and reports it as read from
  them, not checked.
- **Dedicated route.** For a run that takes it, compare the surface and host
  version, read as `hosts.md`, "Dedicated orchestrator route", says, with the
  recorded verified surface and minimum. List a newer version as flagged for
  re-measure, and an older version or an unrecorded surface as the refusal the
  profile check will make. The pass only shows that refusal.
- **Configuration changes.** The tasks that step 1 item 4 flags, with its
  question. The answer for each flagged task is recorded as the item
  `configuration <task ID>` with the answer `yes` or `no`.
- **Authorized versions.** In every run, a pass that asks nothing included,
  name the installed `codex` and `claude` versions beside each recorded live
  authorization that names a version.
- **One question.** Ask for everything missing, every drift and every flag in
  a single question. When nothing is missing, drifted or flagged, ask nothing
  and go on.
- **Record.** Each answer goes under the run heading in `decisions.md`, in the
  form `${CLAUDE_PLUGIN_ROOT}/references/escalation.md` shows, appended with a
  quoted heredoc and the time from `date -u` (TS-7.9). A configuration answer
  given in this pass is the line
  `- <time> readiness: configuration <task ID>: <yes|no>`, which step 1 item 4
  reads. One asked later in the run is appended after the last line of the
  file, in the form of step 1 item 4.
- A prerequisite found later is escalated as usual.

## Before the first round

The run skill starts the driver only when all of these hold. If you find one
that does not, do no step of the loop; stop and say which.

1. The profile in force was read and passed validation
   (`${CLAUDE_PLUGIN_ROOT}/references/profiles.md`, "Validating a profile").
2. The spec set passes the approval gate
   (`${CLAUDE_PLUGIN_ROOT}/references/project.md`, "The approval gate").
3. The project repository is a git repository.
4. The working tree exists. It is prepared once, when the operator approves
   the spec set, or by the run skill if it does not exist yet, according to
   the policy's `worktree` rule:
   - `project`: use the selected named worktree under the parent resolved by
     settings (TS-4.7, TS-19.10); default `worktrees/wt-<project>/` on
     `planar/<project>`, cut from the checked-out commit. Record its canonical
     path, branch, repository identity and base before dispatch. Explicitly
     selected siblings require distinct names and branches. Reject collisions,
     unregistered or nonmatching directories and overlap with scratch, specs,
     another worktree or the repository checkout before mutation. Resume the
     verified recorded path and branch, including legacy `<project>/worktree/`;
     report configuration changes without moving or creating a duplicate.
     Multiple names do not change round isolation or authorize concurrent
     writers. If the repository's checkout has uncommitted changes, the operator is asked first, because those
     changes will not be in the worktree.
   - `none`: the repository's own checkout on its current branch. When the
     project's run first starts, that is, when no task directory exists yet,
     the run does not start if that tree has uncommitted changes outside the
     replication target. A restart is handled under "At the start of every
     run".
5. If the projects directory is inside the repository, it is ignored by git.
   Otherwise the run does not start.

Then, when the profile has a `plan` stage, dispatch the planner once,
with no task IDs, so that it plans the tasks that have no `plan.md` only; a
`plan.md` with no status line is incomplete and counts as none. If every task has a plan, do not dispatch
the planner. It writes `tasks/<task-id>/plan.md` for those tasks, as
`${CLAUDE_PLUGIN_ROOT}/references/plans.md` says. For each task it planned,
create the record if it has none, with `state: pending`, `attempt: 1`, the
profile's `name` as `profile`, `rung: 1` and no `base` yet, and append
`planned`, with the planner as actor and `plan.md` as the file.

This holds at every start of the driver. A restart never plans a task
again that already has a plan, whatever the plan's status line says and
whether or not any worker has been dispatched: its plan and its `planned`
line are left as they are. A task that has a plan is planned again only in
step 2.

## At the start of every run

On continuation, first follow the confirmation, verification and operator
explanation in `${CLAUDE_PLUGIN_ROOT}/references/hosts.md`, "Interrupted run
and host handoff" (PRD-R41, TS-24.5). A source-host check that cannot run
remains pending under step 7; a host switch never waives it. Keep applicable
completed independent results, prior verdicts and counters. A stop under that
section comes before every item below. On a continuation, before item 1, check
the working tree the run uses, the project worktree or the repository
checkout under either `worktree` value, as step 8 lists it with `git status
--porcelain -uall`: an unattributed change, as "Uncommitted work and
attribution" defines it (a path under no task with uncommitted work's `touches`
that the replicate step did not write), is the handoff stop's "ambiguous
changes". Put it to the operator and stop before item 1 writes anything: no
record or header correction, no run heading, no worker-done line, no `TS-7.2`
gap, no `decisions.md` write and no `reviews/run-status.md` write. A host
change re-renders no packet, as `${CLAUDE_PLUGIN_ROOT}/references/hosts.md`
says (TS-24.9). After a stop under that section, no approval
is finished and nothing is committed (item 2), no answer is sealed and so no
spec digest is rewritten (item 3), and no pending escalation is handled and no
decider is dispatched (item 5). The stop itself resets, restores and deletes
no file; nothing is restored or deleted.

Do these, in this order, each time the driver starts, before step 1:

1. **Reconcile every task record with its files.** When the project has a
   `tasks/` directory, for each task directory there confirm the record
   against the files beside it, as the task record reference says under
   "Files are the truth" and "Resume", and trust no `state` you have not
   confirmed this way. Where the two disagree, the files win: the driver
   (the session, or the `orchestrator` agent) corrects the record as that
   reference says and itself writes one entry to `gaps.md` in the project
   directory, in the entry form of `${CLAUDE_PLUGIN_ROOT}/skills/gap/SKILL.md`
   (read for the form only; a driver invokes no skill), giving as the step
   `TS-7.2`, as what happened the task ID, what the record said and what the
   files show (TS-7.2, TS-7.8, TS-12). Reconciliation itself is no driver step
   and gets no `started` line or start record (TS-24.9). Leave alone a task whose checkbox is
   ticked or whose `state` is `approved` but whose log has no `approved`
   line: that is an interrupted approval, no mismatch, and the next item
   finishes it. A task in `question` or `blocked` is left in that state
   when its step files are otherwise consistent (TS-7.7); item 5 then
   handles its escalation if it has no later `answered` line.

   Unclosed starts. A `started` line with no closing line is closed as the
   task record reference says: by a current-time abandonment observation that
   says when it was found (TS-7.11). The late step line of a complete file is
   still appended but does not close it.

   Open entries in `reviews/run-status.md` for a dispatch outside any task.
   Close each from the dispatch's output file when that file is complete: a
   report that ends with its verdict and `status: complete`, or the check
   results. Otherwise close it by a current-time line in the same file that
   logs the dispatch as abandoned and says when it was found, never
   backdated. An entry so closed is no longer kept in the snapshot (TS-7.8).
   An entry for a dedicated orchestrator is the session's: it has no output
   file, so the session reconciles it ("The dedicated route"), and an
   orchestrator leaves it alone.

   Heartbeat files (TS-9.10). Read each file of `scratch/scratch-watchdog/` in
   the project with `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/watchdog.py status`.
   A `stale` or `unreadable` one is an interrupted shell step, reported and
   reconciled like an unclosed start: a current-time `session-observed`
   observation under the invocation the file names, in the task record of that
   invocation's task, or a current-time line beside the `reviews/run-status.md`
   entry for a dispatch outside any task, never backdated. It copies the file's
   fields and says whether `ps -p <pid>` still lists the step's process; a live
   one is reported to the operator and never killed. Remove an `ended` file
   whose result is logged. Report a `flagged` one. Remove each reconciled file.
   Like the rest of this item, it gets no `started` line.

   The task records outrank a completion notice (TS-7.2, TS-7.8). A notice
   whose status is `failed` for an agent whose result the records hold (its
   return line and its complete output file) is no failure and changes
   nothing; for an agent whose result they lack, the step is unfinished and is
   resumed (TS-7.3), never recorded as failed on the notice alone. A run moved
   by "Move to background and exit" on Claude Code's interactive CLI is found
   with `claude agents --json --all` and reopened with `claude attach <id>`
   (`hosts.md`, "Claude Code, measured while that half is off"). That listing
   is the fork session's status only, not its agents'. While it lists the fork
   live, an entry that names a run in it stays open and no successor is
   dispatched. Whether a running orchestrator survives the move is not
   measured.
2. **Finish an interrupted approval.** For each task whose checkbox is
   ticked or whose `state` is `approved`, but whose log has no `approved`
   line: finish step 13 from its first part not yet done. Finishing it is a
   driver step of that task, with its own `started` line and start record
   before it acts (TS-24.9). Under `per-task`,
   if `git status --porcelain -- <touches>` prints nothing, there is
   nothing left to commit. If `git diff --quiet <base> HEAD -- <touches>`
   then exits 0, the task's change was empty: look for no commit, and
   append the line with `no change, not committed` (TS-23.14). Otherwise
   the commit was already made; take its hash from
   `git log -1 --format=%h -- <touches>` and append the line.
3. **Seal recorded answers.** Only an answer to a question that cites a
   spec section goes into a spec. For each `answered` line of that kind
   whose answer is not yet in the spec the question cites, write it there
   and seal it as `${CLAUDE_PLUGIN_ROOT}/references/project.md`, "Amending
   an approved spec set", says: "An answer given during a run" for the
   operator's answer, "A decider amendment" for a decider's. An entry for
   an answer given during a run adds no ID. Write it under "Answered
   questions" of the spec that defines the cited section, in place of a
   "None." there, as `- <task-id>, attempt <n>, on <cited ID>: <the
   question>` and, on the next line, indented two spaces,
   `Answered <YYYY-MM-DD>: <the answer>`. This is the one entry form for
   every answer sealed during a run, the operator's or the decider's, and it
   adds no question ID (TS-5.4, TS-21.5). After sealing, append a
   change-log entry to `context.md` in the form of
   `${CLAUDE_PLUGIN_ROOT}/references/project.md`, "`context.md`", and, when
   replication is on, replicate as the replicate skill says (step 13, item 3). An operator's
   decision on a `blocked` task, and any answer that concerns no spec
   section, stays in the task record only: write nothing to a spec and seal
   nothing for it. This comes before step 1 because sealing rewrites the
   digests step 1 compares.
4. **Under `worktree: none`, on a restart:** list the unattributed changes
   as step 8 does. On a continuation the check runs first, before item 1, in
   either `worktree` mode, as the opening paragraph says; the `worktree: none`
   limit of this item does not apply to it. Changes of tasks with uncommitted work are expected. Put
   any unattributed change to the operator before continuing; do not delete
   or restore it yourself here.

5. **Handle pending escalations on restart.** Before forming a round, find
   asked tasks in `question` or `blocked` with no later `answered` line.
   For each, use its existing record and go directly to step 15 items 3 and
   4; do not append another question or blocked line. The previous round has
   already finished. Apply the escalation reference's eligibility, allowance,
   second-stall, stop-condition and never-delegated rules using this run's
   supplied autonomy and start time. If a decision needs the operator, return that task to the
   session; do not form a round first. Otherwise seal any decider amendment
   as step 15 says, then continue to step 1 with the same run context.

## Rounds

The loop runs in rounds. A round is a set of ready tasks; the ready rule is
in `${CLAUDE_PLUGIN_ROOT}/references/tasks.md`, "Next task". A **parallel
round** is a round under the profile's `parallel: true`, however many tasks
it holds; under `parallel: false` a round is sequential.

### Discovery coordination

For PRD-R49 and TS-26, a driver invokes no skill (TS-26.5). A driver that makes
a relevant implementation discovery or receives an operator change request
during a run records it in the task record, in the result field of the
six-field log line it appends for its current step, which does not change
`state`, or, where the discovery needs an answer, as the task's question
(state `question`), and in its final report; the operator
then runs `/planar:amend`, the only writer of the change record
(`${CLAUDE_PLUGIN_ROOT}/references/amendments.md`). New or changed task entries
go through `draft`, `check` and `review`, and the orchestrating actor refreshes
the affected task records. Before reusing affected unfinished packets, maps or unconsumed gates, refresh
them through their owning procedures; preserve historical results and consumed
gates. Pause affected lanes while prerequisites remain unsettled. Report
otherwise-ready work blocked by the existing project-wide approval gate in the
final report, with owner and next action, for the coordinator to record in the
change record. An unrelated ready lane may proceed
only when all applicable gates pass; this does not change step 1's gate.

### Step 1. Form the round

1. Recompute the spec digests. On a mismatch, stop the run
   (`${CLAUDE_PLUGIN_ROOT}/references/project.md`, "Digests").
2. Read the task list and find the ready tasks. A task whose record is in
   `question` or `blocked` with no `answered` line after it is not taken.
3. Choose the round's tasks:
   - `parallel: false`: one task, alone: the first in file order that has
     an unfinished attempt, if there is one; otherwise the first ready task
     in file order.
   - `parallel: true`: first every task with an unfinished attempt. If one
     of them is waiting for a second run of a failed check (step 16), add
     no other task. Otherwise go through the remaining ready tasks in file
     order and take each one whose `touches` do not overlap those of a task
     already in the round. Two `touches` overlap when one path equals the
     other or lies under it. A task left out waits for a later round.
   - In both forms, under `commit: per-task`: do not take a ready task whose
     `touches` overlap the uncommitted change of another task that is not in
     the round, that is, one sent back, questioned or blocked whose partial
     change is still in the tree ("Uncommitted work and attribution"). Its
     commit would hold the other task's hunks. It enters no round until
     that change is committed or removed; under `parallel: false`, take the
     first ready task in file order that this does not hold back.
   - Start a new round only once every task of the current round is settled
     as step 16 lists (TS-19.12).
4. Flag a task that would change the run's configuration (TS-19.13). A task
   to be taken is flagged when one of its `touches` entries equals, or as a
   directory contains, either file below:
   - the run's resolved profile source, written relative to the working tree
     root when it lies in the repository;
   - the shipped profile of the same name, `plugins/planar/profiles/<name>.yaml`.
     This one is flagged as a precaution when a user override is the resolved
     source.

   No repository path is a settings file, since settings live under `<home>`.
   A flagged task whose question has no answer under the run heading is not
   taken. The answer, after the latest `## Run ` heading in `decisions.md`
   (find it with `Grep`, as the decider does), is either the readiness pass's
   line `- <time> readiness: configuration <task ID>: <yes|no>` or the in-run
   form, the heading `### Configuration <task ID>` with its bullet
   `- <time> configuration: <task ID>: <yes|no>`, anywhere under that
   heading. Read the answer before the question is asked: the pass's answer
   is taken as that task's answer and the question is not asked again, and a
   task with an answer is taken. Under `driver: orchestrator`, return to the
   session naming the task and the question only for a flagged task with no
   answer; the session appends the in-run form after the last line of the file
   after the operator answers (run skill, section 5 item 3), and a fresh
   orchestrator reads it and takes the task.
   Under `driver: session`, ask it in one question before that round and
   append the in-run form after the last line of the file in the same turn. The question is whether
   to start a new run after that task.
   - Yes: the run ends after that task's approval and commit. Under
     `driver: orchestrator` that is its approval return, which names the task
     and its recorded answer, in either form, for the session to act on; under
     `driver: session` the session ends the loop itself. The session then
     starts the new run with a new heading, a fresh freeze and a fresh
     allowance, the one the same request gave. The answer is the operator's
     invocation of `run` (TS-20.3).
   - No: the run stops for the operator after that task; under
     `driver: orchestrator` the approval return names the task and the answer.
5. The round's base is the commit the working tree is at now.
6. If every task is ticked, go to "After the last task". If tasks remain
   unticked and none can be taken, stop and return, naming them.

A round has no state of its own. Each task's record says where that task
is, so after an interruption each task of the round resumes by itself from
the step after its last complete one
(`${CLAUDE_PLUGIN_ROOT}/references/task-record.md`, "Resume"), and a task
sent back for changes simply joins a later round through step 1. Steps 8
and 12 belong to the round and leave no line of their own to resume from:
after an interruption, do step 8 again.

### Order within a round

The tasks of a round share one working tree, so the round moves stage by
stage, not task by task (TS-19.4):

1. Steps 2 and 3 for every task: all maps are written first, a second map
   included. A task's design gate, when one is held, ends with an approving
   report before that task's map is written; a task whose gate has not
   approved takes no map in the round, and the round's other tasks go on
   (TS-19.4, TS-17.15).
2. Steps 4 and 5 for every task: all workers are dispatched, at the same
   time in a parallel round. A task whose map declares an empty change
   dispatches no worker (step 4).
3. When every worker has returned: steps 6 and 7 for each task. Checks wait
   for all workers because a check sees every task's change.
4. Step 8 once. Then steps 9 to 11 for each task whose every check passed and whose change is not a declared empty change.
5. Step 12 once. Then the outcome step for each task that has a result:
   step 13, 14 or 15 by its reviews, or step 14 for a failed check that
   stands. An empty-change task whose checks passed takes step 13.
6. In a parallel round, step 16 for the tasks waiting for a second run.
7. If a task of the round now waits for an answer or a decision, escalate
   (step 15). Otherwise the next round starts at step 1, once every task of
   the round is settled. An orchestrator agent goes on into it and returns to
   the session at an approval or a stop, as "Who acts" says (TS-19.12).

Steps 8 and 12 run in every round in which a worker returned, whatever the
checks said and whether or not any review follows. One task that needs the
operator does not interrupt the others: every other task of the round
finishes its steps, through its outcome step and step 16, before you
escalate or stop.

In a sequential round this is simply the steps in order for the one task.

## Steps for one task

### Step 2. Start the task, or its next attempt

- **The task enters a round for the first time** (it has no record, or its
  record has no `base`): create the record if there is none, with
  `state: pending`, `attempt: 1`, the profile's `name` as `profile` and
  `rung: 1`. Set `base` to the round's base. This is attempt 1.
- **A record with an unfinished attempt:** continue from the step after the
  last complete one. Do not start a new attempt. An attempt whose
  `packet-rendered` line records an empty change resumes at step 7, never at a
  worker; once its checks have passed it resumes at step 13, never at a
  review (TS-7.3, TS-8.15).
- **A record in one of the states below:** start a new attempt. Add 1 to
  `attempt`, set `base` to the round's base, and set `rung`. Two rows are
  exceptions. The host model mismatch row keeps `attempt`, `base` and `rung`:
  the answer resumes the same attempt at its first unfinished step, so the
  record is then an unfinished attempt as the bullet above says (TS-7.7). The
  last row: no numbered file of the attempt exists yet, so `attempt` stays as
  it is; set `base` to the round's base and do the plan block below. The
  design-gate stall row is a further exception: no attempt has started, so
  none is added.

  | State | Rung of the new attempt |
  | --- | --- |
  | `changes-requested` | one rung up; on the top rung, the same rung |
  | `worker-done`, report ended `status: map-wrong` | the same rung |
  | `mapped`, last `mapped` line ends `map-wrong restart` | the same rung; the attempt starts at step 3 (TS-18.5) |
  | `question` raised by a reviewer, answered | the same rung |
  | `blocked`, decided | as the decision says (`${CLAUDE_PLUGIN_ROOT}/references/escalation.md`); for a block by an attempt stall |
  | `blocked`, its line names a `gate-design-` report (a design-gate stall), decided | no new attempt: the task returns to `planned`, the planner refreshes the plan given the gate's latest report, the gate is held again and its stall count restarts (item 5 of the plan block below) |
  | `question` for a host model mismatch, answered | no new attempt: `state` is the restored state and the task continues from its first unfinished step on the same rung (TS-7.7) |
  | `question` raised by the planner (its line names `plan.md`), answered | no new attempt; the planner plans the task again and the rung comes from that plan (the plan block below) |
  | `question` for a plan length (its line names `plan.md` and its length), answered | no new attempt; the planner refreshes the plan with the answer, as for a planner question (the plan block below) |

  The ladder and how rungs are numbered are in
  `${CLAUDE_PLUGIN_ROOT}/references/profiles.md`, "Ladder".

  A new attempt's first step is step 3, or step 4 when the profile has no map
  stage. It never returns to the plan stage: the planner runs once (TS-18.1),
  and the plan block's replans are attempt-1 rules that keep their own terms
  (TS-24.9).

When the profile has a `plan` stage, attempt 1 does the following before
step 3 or 4, that is, before any map or worker packet of the task exists.
It applies however and whenever the record was created, and again after a
planner's question has been answered:

1. If `plan.md` ends `status: not-ready`, or ends `status: question` and
   the record now has an `answered` line for it, dispatch the planner, with
   this task's ID and, for an answered question, the answer, to plan the task
   again and no other, and append `planned`. The task stays on attempt 1:
   no numbered file of the attempt exists yet. A plan written again after
   an answered question takes the form under "Refresh" in
   `${CLAUDE_PLUGIN_ROOT}/references/plans.md`: the planner adds a
   `## Refresh <YYYY-MM-DD>` section and sets the status line, and all
   earlier text is kept. These are the only cases in which a task that has
   a plan is planned again, except the design-gate refreshes of item 5.
2. Otherwise, the first time the task enters a round only, make the check
   under "Refresh" in `${CLAUDE_PLUGIN_ROOT}/references/plans.md`, and have
   the planner, dispatched with this task's ID only, refresh the plan if that
   check says so; every other task's `plan.md` is left as it is.
3. Measure the plan with `wc -l < tasks/<task-id>/plan.md`, refresh sections
   included (TS-18.7). If the count is over 1,000, or over a length an
   operator's answer set for this task, and the record has no earlier
   plan-length `question` line, or the earlier answer set a length the plan
   now passes, then:
   - append `question` with the result `plan.md: <n> lines; scope question
     (TS-18.7): does the scope stand, or is the task split or reduced?`;
   - dispatch nothing for the task, and go to step 15. This question goes to
     the operator only, whatever the autonomy allowance.

   Apply the same test before each later design review (TS-17.14), map or
   worker of a task still `planned`. On the answer, "stands" means the planner
   refreshes the plan in the refresh form, given the answer, and the task
   returns to `planned`; a new length replaces 1,000 for the task. A split or
   a reduction goes through the amendment route (TS-21.3, TS-26), so the run
   stops for the operator.
4. If the plan now ends `status: question`, or still ends
   `status: not-ready` although the task is ready, dispatch nothing for the
   task. It stays out of the round: go to step 15 with the planner's
   question, or with the reason the plan gives for not being ready as the
   question. This holds every time: a plan written again that is still a
   question or still not ready is escalated again, and the task is planned
   once more only after that answer.
5. Hold the design gate, when one is asked for (TS-17.14, TS-19.4). It is a
   review of the plan by the `gate-reviewer` role, on the profile's
   `gate_review` binding, with the subject `design-<task-id>`; each report is
   `reviews/gate-design-<task-id>-<n>.md`.
   - **When it is held:** only under a `plan` stage, when the task first
     starts, or after an operator answer recorded while the task is still
     `planned` and before its first map. The test: the prose of `tasks.md`
     after the task's entry has a sentence that names the task ID and the
     words "design gate", or an `answered` line in the record asks for a
     design gate. Without one the gate is not held.
   - **Order:** after the first-start refresh (item 2) and the length test
     (item 3, applied before each review), and before the task's first map.
     The gate reviews the plan as it stands after that refresh.
   - **Start:** append `started` and write the start record before the
     dispatch (TS-7.5, TS-7.6). The start record names the task, the attempt,
     the role `gate-reviewer`, the invocation ID, the plan path in place of a
     packet path and the output path. The dispatch gives the start record's
     path, which the gate reviewer checks. The dispatch is outside the
     templates (TS-23.16) and gives only the inputs of "What each agent is
     given".
   - **Return:** append a `session-observed` line whose result names
     `gate-design-<task-id>-<n>.md` and its verdict, with the dispatch
     qualifiers. It closes the start (TS-7.11). Neither line changes `state`,
     which stays `planned`.
   - **`request-changes`:** dispatch the planner for this task only, given the
     path of the gate's latest report, to refresh the plan in the refresh
     form, append `planned`, then hold the gate again.
   - **`approve`:** the task goes on to item 6, then step 3.
   - **Accepted points:** each report ends, before its verdict, with an
     "Accepted points" list carried forward unchanged and extended, as for every
     gate ("Gates and briefs"). A
     re-review reopens an accepted point only by a finding marked
     `repeats: AP-<n>` that gives the evidence that has changed since the point
     was accepted. A finding that repeats an earlier, not yet accepted finding
     of the same gate is marked `repeats: <report n>/<finding ID>`.
   - **Stall guard:** the gate's count is its own, over consecutive reviews of
     the gate, not attempts. When one finding, followed through its `repeats:`
     marks of either form, has been raised in `limits.stall` consecutive
     reviews (default 2: raised by review 1, repeated by review 2), dispatch no
     further review. Append `blocked` naming the report, the finding and
     "design-gate stall", which takes the task from `planned` to `blocked`, and
     go to step 15.
   - **Four reviews:** when four reviews of the gate pass with no stall and
     none approves, dispatch no fifth review. Append `question` asking the
     operator whether to go on, run the gated step by hand or stop, and go to
     step 15 ("Gates and briefs").
   - **On the answer** to the four-review question, for a task's gate:
     - go on: the task returns to `planned`, the planner refreshes the plan in
       the refresh form given the gate's latest report, and the gate is held
       again, with both counts restarted (**After a decision**);
     - run the gated step by hand: no review is dispatched. The operator's
       `answered` line is the gate's outcome in place of an approving report:
       the operator, not the gate reviewer, approved the plan as it stands.
       The task goes on to item 6, then step 3. The gate is held, never
       skipped;
     - stop: the task is not dispatched, and the run stops for the operator as
       step 15 says.
   - **After a decision:** a gate is never skipped. After a decision on a gate
     stall, or the answer "go on" to the four-review question (**On the
     answer**), the task returns to `planned`, the planner refreshes the plan
     given the gate's latest report, and the gate is held again. Any decision, the
     operator's or the decider's, restarts both counts: the first review after
     it is review 1 of a new stall count, and the four-review count starts
     again.
6. Set `rung` to the starting rung the plan now gives.

With no `plan` stage, attempt 1 is on rung 1.

Record: the front matter, and `planned` when the planner ran. The driver
writes both.

### Step 3. Map

Only when the profile has a `map` stage. Dispatch the mapper for the task,
from its template. Every mapper dispatch has its `started` line (TS-7.6). It
reads the code as it is now and writes `map-<n>.md`
(`${CLAUDE_PLUGIN_ROOT}/references/plans.md`, "Symbol map"). After a
map-wrong restart it finds the previous attempt's worker report in the task
directory, from what it is given.

- **Hunk table, from attempt 2** (TS-18.5). Write a hunk table of the task's
  whole change against its base into the mapper's start record. Run
  `git add --intent-to-add` on the new files under `<touches>`, then
  `git diff <base> -- <touches>`. Write one row per hunk, `H1`, `H2`, ... in
  diff order, with the file and its line range `<c>-<c+d-1>` from the `+c,d`
  of its `@@` line. A hunk with an empty `+` side gives its `-` range, written
  `old <a>-<b>`. A binary file gives `binary` in place of the range, and a
  change of mode only gives `mode`. Give the start record's path in the
  dispatch (TS-23.4).
- **After a failed check**, also give that `checks-<n>.md` path, and its
  `-rerun` file if there is one. After a failed empty-change check, the start
  record also says that a change is required (TS-8.15, TS-7.6).
- **Second map.** On return, from attempt 2, compare the map's `## Hunks`
  with the table. If a hunk is missing, dispatch the mapper again before any
  worker, in the same attempt, with a fresh start record holding the same
  table, the missed hunk IDs and the output path `map-<n>-2.md`, and append a
  second `mapped` line. `map-<n>.md` is never rewritten (TS-7.4). If the
  second map is complete it is the map the worker packet uses.
- **Map-wrong restart.** If the second map still misses a hunk, its `mapped`
  line's result is `map-<n>-2.md; incomplete: <hunk IDs>; map-wrong restart`,
  and the attempt ends there, with no worker, checks or review. A map that
  says no change after a failed empty-change check also ends the attempt as a
  restart, with the result
  `map-<n>.md; no change after a failed empty-change check; map-wrong restart`.
  Either restart counts toward the cap of two (TS-18.3), and the stall guard
  ignores it (TS-23.8). If the task already had two map-wrong restarts,
  append `blocked` instead and go to step 15. The task joins a later round,
  where its next attempt starts at step 3 on the same rung.
- **An empty change** is a map that says no change (`plans.md`), with
  `git diff <base> -- <touches>`, after the intent-to-add, printing nothing.
  It goes to step 4, which dispatches no worker. Without a map stage the skip
  never applies (TS-8.15).

Record: the driver appends `mapped`, actor the mapper, file `map-<n>.md` (or
`map-<n>-2.md` for a second map).

### Step 4. Render the worker packet

Write `worker-packet-<n>.md` exactly as
`${CLAUDE_PLUGIN_ROOT}/references/packets.md`, "Worker packet", says. Take
the base commit from the record. When the previous attempt ended on a
failed check, the packet also carries that attempt's `checks-<n>.md` in
full, and its `checks-<n>-rerun.md` if there is one (TS-8.11).

Preflight against the current packets reference before its final status line,
record the packet and candidate hashes and result before dispatch, and use the replacement
procedure in the packets reference if a completed packet is malformed. Write the
preflight result and hashes as an immutable observation named
`session-<invocation-id>-<sequence>.md` (LAY-3.23, the next free sequence for
the render's own invocation), linked from the record; never a `preflight-*` or
any other name, in either mode. The render is a driver step with its own
`started` line and start record before it acts (TS-24.9).
Record: the driver appends `packet-rendered`, file `worker-packet-<n>.md`
or the selected replacement. A replacement selection leaves `state` unchanged.

For an empty change, render the packet as usual and do not dispatch it: append
`packet-rendered` with the result
`worker-packet-<n>.md; empty change, no worker dispatched`, skip steps 5 and
6, and go to step 7. The check-runner takes the checks from that packet, so
every attempt has a worker packet (TS-8.15).

### Step 5. Dispatch the worker

Dispatch with the authoritative valid worker packet for this attempt. Dispatch
the `implement` stage's agent on the model and effort of the
record's `rung`, with the path of this dispatch's own start record, written
first (TS-7.6). It writes `worker-report-<n>.md`.

Record: when the worker returns and its report is complete, the driver
appends `worker-done`, actor the worker with its model and effort, file
`worker-report-<n>.md`. A report is complete when it ends with a status
line, whatever its value, including a last line the worker report format
does not allow: append `worker-done` for it too, so that the line
records the rung's model for this attempt. If the report is missing or has
no status line, the step is incomplete: run it again as "Resume" in the task
record reference says.

### Step 6. A wrong map

Read the last line of the worker's report.

- `status: done`, or any last line other than `status: map-wrong` (one the
  worker report format does not allow): go to step 7. Do not stop and do not ask the
  operator: an unfinished change fails its checks or its review, and that
  `request-changes` moves the task up the ladder as step 2 says (TS-17.4).
- `status: map-wrong`: run no checks and dispatch no reviewer for this
  attempt. This is not a `request-changes` round: it does not count toward
  `revisions` and does not move the task up the ladder.
  - If the task has already had two map-wrong restarts, append `blocked`
    with the reason; the task's outcome step is step 15.
  - Otherwise leave the task as it is. It joins a later round, where step 2
    starts a new attempt and step 3 runs the mapper again.

### Step 7. Run the checks

Who: the driver in skill mode; in workflow mode the check-runner agent,
dispatched by the script from the orchestrator's prepared entry; it writes
`checks-<n>.md` (and the pending files the packets reference names) for the
task and nothing else (TS-9.7). The worker's report is never a source for a check
result (TS-8.3).

Which checks: the task's `checks` and the common checks that apply to its
paths (`${CLAUDE_PLUGIN_ROOT}/references/tasks.md`).

Within a task round, before the first command executing a required task check,
including a probe or preliminary assertion, append the check phase's `started`
line and write its initial observation as the task-record reference specifies
(TS-7.5). One invocation may cover the phase and its commands. Read-only setup
and clock acquisition are not execution of a required check. A later recorded
repeat cannot repair an omitted start; disclose the omission as that reference
directs. In workflow mode the check-runner's start record names the worker
packet and says that this is the first run (step 16: the second run).

- Selection (TS-8.12). Command checks run on every attempt. Scenario checks:
  on attempt 1, all of them. On a later attempt, first only those that failed
  on the previous attempt; when those pass, all of them once, before review.
- Order (TS-8.14). Run the command checks first, then the scenario checks,
  then the live rows. A live row is a scenario check, or one batch of it, that
  spends a subscription account's allowance, such as a TEST-S64 batch.
- After a failed command check, run no scenario check and no live row. After
  a failed scenario check, run no live row. Write each such check in
  `checks-<n>.md` as `not run: an earlier check failed`. A check not run is
  neither passed nor failed, and runs on the next attempt under TS-8.12.

If a required check cannot run on its required host, leave it pending, not
passed or failed. Stop the task before review and approval, preserve its
completed artifacts and changes, and report the unavailable check. Resume at
this boundary when the required host is available; do not repeat a completed
worker step. Write and log a pending batch as the packets and task-record
references define, retaining completed results. Resume only outstanding checks
at that boundary, including the parallel rerun boundary. Never use a Codex
run as evidence that a Claude check passed.

How, and the format of `checks-<n>.md`:
`${CLAUDE_PLUGIN_ROOT}/references/packets.md`, "Checks file".

Record: the driver appends `checks-done`, actor whoever ran the checks,
file `checks-<n>.md` with the counts of passed and failed. Append it
only after all required checks have results, before you act on the result.
While any are pending, append `checks-pending` for each durable batch and
stop before review or approval, even if another check failed.

Then:

- Every check passed: the task goes on to review (steps 9 to 11), except a declared empty change, which goes to step 13 with no review (see below).
- A check failed, sequential round: the failed check stands.
- A check failed, parallel round: the failure may come from a sibling
  task's unfinished change, so it does not stand yet. The task waits for
  step 16.

A failed check that stands skips review: render no reviewer packet and
dispatch no reviewer. It is a `request-changes` round whose finding is the
failed check (TS-8.11), and the task's outcome step is step 14.

An empty change (step 4) takes the same step with the check-runner given the
rendered packet. If every check passed, the outcome step is step 13, with no
review; in a round where step 12 runs, it comes after step 12. If a check
failed, it is a failed check under TS-8.11, and the `changes-requested` line
also says that the map said no change was needed. That attempt counts toward
`revisions` and the stall guard (TS-8.15, TS-17.6).

Each check's result follows its exit status, as the task record reference's
field 6 says (TS-7.10).

In every case the round continues with step 8.

### Step 8. Find unattributed changes

Once per round, when step 7 is done for every task that went on from step 6
and for every empty-change task, which skips step 6.
List every path that differs from the commit the tree is
at, untracked files included:

```sh
git status --porcelain -uall
```

From that list remove every attributed path ("Uncommitted work and
attribution"); under the replication target that is only what the replicate
step wrote. Each path left is
an unattributed change. It is new when its status code is `??` or holds an
`A`; otherwise it is a tracked file that was changed or deleted. Take its
diff against the round's base; for a new file, its whole content.

Keep two lists for step 9: the unattributed changes with their diffs, and
the attributed paths that belong to tasks outside the round, each with the
task it belongs to.

Record: nothing here; step 12 records each path.

### Step 9. Render the reviewer packet

Only for a task whose every check passed and whose change is not a declared empty change (TS-8.15). Write `reviewer-packet-<n>.md`
exactly as `${CLAUDE_PLUGIN_ROOT}/references/packets.md`, "Reviewer packet",
says, with these from step 8:

- under `## Unattributed changes`, the round's unattributed changes, the
  same in every reviewer packet of the round;
- after it, under `## Earlier uncommitted tasks`, the paths of tasks with
  uncommitted work outside the round, each with its task; "None." if there
  are none. Where such a task's `touches` overlap this task's, add the
  `## Change` section of that task's latest reviewer packet, in a tilde
  fence, so the reviewer can tell the hunks apart (TS-8.8).

After a second run (step 16), `## Checks` holds `checks-<n>.md` and then
`checks-<n>-rerun.md`.

Preflight against the current packets reference before its final status line,
record the packet and candidate hashes and result before dispatch, and use the replacement
procedure if a completed packet is malformed. Write the `review-packet-rendered`
preflight observation, and the recheck before review dispatch, each as a new
immutable `session-<invocation-id>-<sequence>.md` file (LAY-3.23, the next free
sequence for the render's own invocation), earlier ones kept, never a
`preflight-*` or any other name. This render is a driver step too, with its own
`started` line and start record before it acts (TS-24.9). Record: the driver appends
`review-packet-rendered`, file `reviewer-packet-<n>.md` or the selected
replacement. A replacement selection leaves `state` unchanged.

### Step 10. Dispatch the reviewers

Immediately recheck mutable candidate inputs, new files and attribution against
the recorded hashes as the packets reference requires. Report drift and do not
dispatch a stale packet. Dispatch with the authoritative valid reviewer packet for this attempt.
Dispatch each entry of the profile's `review.reviewers` separately, on its
own model and effort and with its own start record (TS-7.6), all sharing
`reviewer-packet-<n>.md`. Each writes only `review-<n>-<focus>.md`.

On a revision, the previous attempt may have ended on a review whose only
`request-changes` verdicts came under the `correctness` focus, with every
`spec-fit` review approving. Then dispatch one reviewer, with focus `all`, on
the binding of the profile's correctness reviewer, in place of the profile's
reviewers; it writes `review-<n>-all.md` (TS-17.13). After any other
`request-changes`, a failed check included, and on attempt 1, dispatch the
profile's reviewers. A profile whose only reviewer has focus `all` is
unaffected.

Record: as each reviewer returns with a complete review, the driver appends
`reviewed`, actor that reviewer, file `review-<n>-<focus>.md` with its
verdict. The step is complete when every reviewer of the attempt has
returned. Set `state` to `reviewed` only when you append the line of the last
reviewer to return; an earlier `reviewed` line leaves `state` as it is.

### Step 11. Combine the verdicts

Read the `verdict:` line of each review and combine them into the task's
result as `${CLAUDE_PLUGIN_ROOT}/references/profiles.md`, "Reviewers", says
(TS-17.5). Do not act on the result until step 12 is done for the round.

### Step 12. Deal with unattributed changes

Once per round, after the reviews and before any outcome step. Only the
driver does this; no other actor may touch a path outside its `touches`.
For each unattributed change from step 8, in this order:

1. Record: append `unattributed` to the record of every task in the round,
   with the path and `deleted` or `restored`.
2. Remove or restore it:
   - a new file, status `??`: `rm -- <path>`;
   - a new file that was staged, status holding `A`:
     `git rm -f --quiet -- <path>`;
   - a tracked file that was changed or deleted:
     `git checkout <round's base> -- <path>`.
3. Only if that fails, or the path is still listed by the command of step 8
   afterwards: approve no task of the round. Append `blocked` to the record
   of every task of the round that has no `question` or `blocked` line of
   this attempt yet, with the reason: the path, and that it could not be
   deleted or restored. Those tasks do not go to step 13, 14 or 16; the
   outcome step of each is step 15, which puts the change to the operator
   as a change no task accounts for
   (`${CLAUDE_PLUGIN_ROOT}/references/escalation.md`). Its diff is already
   in the reviewer packets.

Then take each task to its outcome step.

### Step 13. Approve

On the dedicated route, first read `reviews/stop-request.md`. With an open
request for your own run, approve nothing: leave the task as its record stands
and return (`The dedicated route`, "Stop requests").

For a task whose result is `approve`, in this order:

1. Tick the task's checkbox in the task list, changing nothing else there.
2. Set `state: approved` in the record's front matter. `approved` is the
   end state.
3. If replication is on for the project, replicate as the replicate skill
   says.
4. Apply the policy's `commit` rule:
   - `per-task`: make one commit holding the task's `touches` paths and any
     replicated files. Stage each by explicit path. Never push. The commit
     follows the target repository's own rules: before the first commit of
     the run, read that repository's `AGENTS.md`, `CLAUDE.md` or
     contributing guide for its message format and sign-off, and follow
     them. Where the repository states none, follow the style of its
     existing history (`git log`) and add nothing the history does not
     use, such as a trailer (TS-23.14). A host or system reminder that asks
     for attribution, such as a `Co-Authored-By` trailer or a session link,
     never overrides these rules or TS-23.14: the committing actor follows
     the repository even when a host reminder says otherwise (TS-23.15;
     `${CLAUDE_PLUGIN_ROOT}/references/hosts.md`, "Commits and host
     reminders"). If the task's change is empty,
     that is, `git status --porcelain -- <touches>` prints nothing, make
     no commit.
   - `none`: commit nothing; the change stays in the working tree as
     uncommitted work. This is weaker than a clean base; expect it to
     produce gap entries.
5. Record: append `approved`, naming the commit's short hash under
   `per-task`, or `not committed` under `none`. For a task whose change
   is empty the line says `no change, not committed`, under either rule. For
   an empty change the map declared, whose checks passed, the result is
   `empty change, no worker or review; no change, not committed` (TS-8.15).

The line comes last so that a record with `state: approved` and no
`approved` line marks an approval that was interrupted. "At the start of
every run" finishes it.

Under `driver: orchestrator`, return to the session after this step
(TS-19.12).

### Step 14. Request changes: limits, stall guard, ladder

For a task whose result is `request-changes`, or whose failed check stands.

Record: append `changes-requested` with the reason. For a failed check the
reason names the checks file and each failed check, and adds
`(repeats attempt <m>)` after a check that also failed on the previous
attempt `<m>`.

Then apply the profile's limits
(`${CLAUDE_PLUGIN_ROOT}/references/profiles.md`, "Limits"), in this order:

1. **Revisions.** Count the task's `request-changes` rounds, failed-check
   rounds included. If `limits.revisions` is a number and the count has
   reached it, the task is blocked.
2. **Stall.** A finding is repeated when its review marks it `repeats:`
   (`${CLAUDE_PLUGIN_ROOT}/references/packets.md`, "Review"), or when it is
   a check marked as above. If one finding has now been raised on
   `limits.stall` consecutive attempts, the task is blocked.

An attempt that ended in a map-wrong restart is ignored in both counts and
when finding "the previous attempt": it neither adds to a chain of
consecutive attempts nor breaks one.

If the task is blocked: append `blocked` with the limit reached and the
finding, dispatch no further attempt, and go to step 15.

If neither limit is reached: leave the task in `changes-requested`. It
joins a later round, where step 2 starts the next attempt.

### Step 15. A question or a blocked task

This step is reached with a reviewer's open question (result
`open-question`), a planner's question (step 2), a gate's four-review question
(step 2, item 5; "Gates and briefs"), a host model mismatch ("Who acts"), or a
blocked task (steps 6, 12 and 14, or a design-gate stall in
step 2). For a task `blocked` by a design-gate stall the decider may choose
only an amendment to the task entry or a stop for the operator, as the
escalation reference's "What the decider may choose" says (TS-17.14, TS-20.6).

1. Record: for a question, append `question` with the question itself. A
   blocked task already has its `blocked` line. These two states stop the
   loop for this task. When the driver is the orchestrator agent or a
   workflow and autonomy is off, this line, with `state: question` or
   `blocked`, is written before it returns to the session with the task ID
   (TS-20.1).
2. Let every other task of the round finish, as "Order within a round"
   says.
3. Escalate as `${CLAUDE_PLUGIN_ROOT}/references/escalation.md` says. It
   defines who decides (the operator, or the decider in an autonomous run),
   when the driver must stop and return to the session, and what the
   decider may choose. Before escalating:
   - apply the escalation reference's stop conditions (TS-20.10);
   - for a `blocked` stall, classify it from the repeated findings of the
     reviews as `documentation wording`, `map coverage` or `other`, and write
     the class in the `blocked` line's result and in the decider's question;
   - the plan-length question, the question of step 1 item 4 and a gate's
     question after its fourth review (TS-17.16) always go to the operator
     (TS-18.7, TS-19.13).
4. Record the answer or decision:
   - From the operator: the session that asked appends `answered` to the
     task record, with the question and the answer, or the decision on a
     blocked task. When the driver next runs, it writes an answer to a
     question that cites a spec section into that spec and seals it; any
     other answer or decision stays in the task record only ("At the start
     of every run"). Under `driver: session` the two are one actor.
   - From the decider: it writes its `D-<n>` entry; the driver appends
     `answered` naming that entry. An answer that cites a spec section is
     sealed by the driver at once, in this run, before the next digest
     comparison, applying "At the start of every run", item 3, to that
     answer; it does not wait for the next driver start. A sealed decider
     answer or amendment also gets its change-log entry, and the replicate
     step runs when replication is on (TS-21.5, TS-21.6). A task-entry
     amendment is applied, checked and sealed, or left unsealed with the
     task `blocked`, as the escalation reference's "Autonomy on" says
     (TS-21.6); the `blocked` line's result names the failed
     `reviews/spec-check-<n>.md`.
5. The task joins a later round through step 2. A task's answer to a gate's
   four-review question is handled as step 2, item 5, **On the answer**, says.
   The packets of its next
   attempt carry the question and its answer as the packets reference says
   (TS-8.7). A host model mismatch is the exception: it always goes to the
   operator, whatever the autonomy allowance, never the decider, and its
   answer resumes the same attempt, as step 2 says, not a new one (TS-7.7).

### Step 16. Second run of a failed check (parallel rounds only)

For the tasks left waiting in step 7, after step 12.

When: once every other task of the round is settled. A task is settled
when it is approved (and committed, under `per-task`), sent back,
questioned, blocked, ended at a map-wrong restart (TS-18.3, TS-18.5), or
itself waiting for a second run (TS-19.8).

What: run each failed check of each waiting task once more. If several
tasks are waiting, run all their failed checks together in one pass, in
task-list order. Each result stands; there is no third run. Who runs them
is as in step 7; a check-runner's start record says that this is the second
run (TS-7.6). In workflow mode the check-runner writes the rerun and its
pending files. Write `checks-<n>-rerun.md` for each task, in the checks
file format, holding only the checks run again; `checks-<n>.md` is not
changed. If any rerun is unavailable, preserve a pending batch and stop this
task at the rerun boundary; resume only outstanding reruns before recording
`checks-rerun` or acting on the results.

Record: the driver appends `checks-rerun`, actor whoever ran the checks,
file `checks-<n>-rerun.md` with the counts of passed and failed.

Then, for each task:

- Every check run again passed: all its checks have passed. Do steps 9 to
  11 and its outcome step. Its reviewer packet carries the round's lists
  from step 8 as they were.
- A check failed again: only now is it a failed check for the task. Go to
  step 14.

## After the last task

When the last task is ticked, run the final check (TS-19.6). If
`reviews/final-checks.md` is already complete, do not run it again.

1. Run every command check of every task once more, on the final tree. Who
   runs them is as in step 7: the driver in skill mode; in workflow mode
   the check-runner agent, named by the orchestrator and dispatched by the
   script. In workflow mode it
   writes no file and returns its results in the checks file format
   (TS-9.7, TS-23.10). In workflow mode, the orchestrator's call that names
   the final check's dispatch first writes its `reviews/run-status.md`
   entry, and the script writes nothing (TS-23.10, TS-9.8). In skill mode
   the driver runs the checks itself, with no dispatch and no entry.
2. Write the result to `reviews/final-checks.md` in the project directory
   (in workflow mode the orchestrator writes it from the returned results)
   in the checks file format of
   `${CLAUDE_PLUGIN_ROOT}/references/packets.md`, "Checks file": the
   heading `# Final checks`, one `## <task-id> <check ID>` section for each
   command check of each task, the counts, and the last line
   `status: complete`.
3. Include linked and unlinked invocations and unresolved locators in the
   final checks, following the task record audit rules. Do not claim a fully
   traceable audit where links or locators remain unresolved. A start found
   unclosed in the final audit is closed then, as "At the start of every
   run", item 1, says (TS-7.11).
4. If any check fails, report it to the operator and write the
   gap yourself to `gaps.md` in the entry form of
   `${CLAUDE_PLUGIN_ROOT}/skills/gap/SKILL.md` (read for the form only; a
   driver invokes no skill, TS-12). A failure does not
   untick a task and changes no task record.

Then return to the session; the loop is finished.

## Stop point

The run skill accepts an instruction to stop after a named step of a named
task, or after one round, and passes it to the driver. Complete that step
in full, with its file and its log line, or that round, then stop and
return. Nothing else is saved: the next run resumes from the task records.
It is used to hand work over between sessions. A stop request on the dedicated
route is honoured the same way, at the next dispatch boundary ("The dedicated
route"). In workflow mode "Workflow handoff" says which reply is `stopped`.

## Workflow handoff

The handoff between `workflows/run.js` and the orchestrator (PRD-R18, PRD-N6,
TS-9.2 to TS-9.4, TS-9.7). The script makes the dispatches the orchestrator
names and writes nothing. It holds no order of steps (operator decision,
2026-11-20). The `orchestrator` agent decides each step from this file and is
the only writer of the task records, packets and checkboxes; the check-runner
writes only `tasks/<task-id>/checks-<n>.md` and its rerun and pending files.
No handoff replaces the records as durable state. Formats are in the packets,
task-record, hosts and escalation references.

**Run context.** The run skill passes it as the Workflow `args` JSON value:
working tree, project directory, asked tasks, stop instruction, autonomy and
allowance with its source, the plugin root path, run start time, the frozen profile source path, digest, version,
host, selected bindings and binding sources, and `driverOptions`: `model` (the
configured full ID) and `effort` of the workflow's orchestrator binding
(TS-17.10; `workflow_driver_execution` under `driver: session`,
`driver_execution` under `driver: orchestrator`; for version 1 the resolved
`driver_model`), each omitted when not configured. These are invocation options,
not observations.

**The exchange.** The script asks the orchestrator for the next step, makes
the dispatches the reply names, and asks again with their results. Calls are
serialised and numbered from 1. Each passes the run context, the call number
and the results of the dispatches the script made last (none on call 1). In
each call the orchestrator does the following:

- On call 1 it does "At the start of every run" and "Before the first
  round", including the comparison of the current resolution with the frozen
  configuration and the refusal on a mismatch or a missing binding.
- It records each passed result, in task-list order, with its log line and
  `configured-model`, `dispatched-as`, `dispatched-effort` and
  `observed-model=unavailable` unless the host reports a model (TS-24.8).
- It continues the loop from the records, doing every bookkeeping step until
  the next step is a dispatch the script makes or the run ends. Bookkeeping
  includes rendering packets, writing each start record and its `started` line
  before an implementation, review or check dispatch of a task (one for each
  reviewer sharing the packet) (TS-7.6), applying limits, settling, ticking,
  committing, replicating and writing `reviews/final-checks.md` from the final
  check-runner's results.
- It then replies.

The dispatches one reply names are the ones the loop starts together, which is
one stage of the round as "Order within a round" orders it. The planner wave
before the first round is one. The final check is its own reply, from the call that has written its
`reviews/run-status.md` entry, with `startRecord` null. A null result (the dispatch returned nothing or threw) is
an incomplete step: the orchestrator handles it as that step's rule and
TS-7.3 say, exactly as in skill mode, because the files are the truth.

**One reply shape.** Every call is made with a JSON schema and returns
`status` from the closed set `dispatch`, `done`, `stopped`, `question`,
`refused`, and as the status requires `dispatches`, `task`, `step`, `question`
and `reason`. `refused` is the stop before any dispatch on a mismatch or a
missing binding (TS-17.10). `dispatch` needs a non-empty `dispatches`, and
`question` needs `task` and `question` (TS-20.1). Each dispatch entry holds
`task`, `role`, `focus` (reviewers), `agentType` (the registered Claude subagent
type `planar:<agent>`, never the bare name; `hosts.md`, "Claude dispatch
identity"), `model` (the configured full ID), `effort`, `packet`, `startRecord`
(null for the planner, for the mapper on attempt 1 and for the final check,
which get none; the mapper from attempt 2 carries its path) and `prompt`, the
role's template from "Dispatch templates", with its slots filled (TS-23.4,
TS-23.16). The entry for a design gate's gate reviewer carries its start
record path and a `prompt` holding the inputs of its row under "What each
agent is given", not a template (TS-17.14). A reply whose `dispatches` is not a non-empty
array, or whose entry lacks `task`, `role`, `agentType` or `prompt`, does not
match the schema and is an incomplete step. Any status but `dispatch` ends the
script and goes to the run skill.

**Stop point in workflow mode.** The reply that completes the step or round
the stop instruction names (see "Stop point") is `stopped`, with its `task` and
`step`, after the step's file and log line are written, and it names no
dispatch past it. `worker-done`, `checks-done` and `reviewed` are recorded in
the call after the dispatch returns. `approved` is recorded in the call that
settles the task. For one round, or a stop after a task, it is the call that
settles the round's last task, and the rerun branch's when one runs. A reply is
never `stopped` before the named step is complete.

**The script's dispatches.** The dispatches of one reply go through
`parallel()`: all entries start together and all return before the next call.
The script passes the prompt unchanged, with `agentType` unchanged (its guard
that prefixes a bare name with `planar:` is a fallback only), `effort` and
`model`. `agent()` takes the configured full model ID and rejects an unknown
one (spike, 2026-11-20), so the script passes the full ID and the record's
`dispatched-as` is that ID (TS-24.8).

**Incomplete steps.** A null return, a thrown error and a reply that does not
match the schema from an orchestrator call are each an incomplete step
(TS-7.3). The script ends with `incomplete` and the call number. Results
already made are in their files, and a later run resumes from the records.

**Autonomy.** Under autonomy the orchestrator, in the call in which a task's
escalation comes up, is the driver of TS-20.2 and TS-21.6: it dispatches the
`decider` and, before sealing a decider amendment, the in-run `spec_check`. The
script makes neither dispatch.

Every workflow log line uses mode `workflow`. A `question` waits until the
round's other tasks have settled: the orchestrator replies `question` only after
they have settled.

## Parity between the modes

Skill mode and workflow mode both follow this file. They produce the same
files with the same names and append the same log lines, apart from:

- the time field and the mode field;
- the actor of a bookkeeping step (written by the driver of that mode) and
  of a check step (the driver in skill mode, the check-runner agent in
  workflow mode);
- the commit hash in an `approved` line;
- the `started` and `session-observed` lines, invocation IDs, observation
  links, observed values and the names of the `session-*.md` start-record
  files, and the `dispatched-as` and `dispatched-effort` qualifiers
  (TS-7.6, TS-9.4, TS-24.8).

Both run the same profile with the same packets and agents. A task begun in
one mode is continued in the other by resuming from its record
(`${CLAUDE_PLUGIN_ROOT}/references/task-record.md`, "Resume"). Do nothing
in either mode that the other could not continue from the records alone.
