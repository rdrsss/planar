# Resource lifecycle

This is the canonical lifecycle rule for every run and driver. Implements
PRD-R19, PRD-R28, PRD-R35, PRD-R24, TS-19.9, TS-19.11, TS-7.5, TS-7.8, TS-7.9, TS-9.6, TS-9.8, TS-23.10, TS-24.9, TS-9.9, TS-24.10 and TS-9.10; layout entries
LAY-1.5.13, LAY-3.24, LAY-3.25, LAY-3.30 and LAY-11.2. Use the host contract for verified capabilities and
`task-record.md` for the six-field log and invocation audit.

## Ownership and dispatch

Before creating a child agent, process, container, temporary authentication,
config or cache copy, scratch fixture or generated output, record its owner,
purpose, intended lifetime and exact planned locator in the task record or a
run cleanup report. When the host assigns the handle on creation, record that
fact before creation and append the exact returned handle as soon as observed.
Record observations with actual clock output, by the UTC rule and the forms of
`task-record.md`, "Times" (TS-7.9). Never put secrets in a report.
Do not act on an unknown owner or guess a handle. Limit active workers to
available slots, give parallel workers disjoint file ownership, and reuse a
suitable idle agent for related non-independent work where appropriate. A
review still requires a fresh independent context: never share the worker's
conversation with its reviewer.

After each child result, cancellation or failure, persist its required output,
verdict, provenance and audit links before retiring it. Completed, interrupted,
closed and archived are distinct observations; record only what the host
actually establishes. Close or archive an individual child only through a
verified native capability and a proven mapping to its exact handle. A
collaboration path is not itself such a handle. If individual closure is
unsupported, record the host limitation once and report the child's completed
status where observed; do not repeatedly attempt closure or archive the user's
parent conversation as a proxy. Never interrupt another task's children.

## Teardown and resume

At each task or round boundary and before returning control, reconcile owned
resources; do so on success, failure, timeout, cancellation and blocked work,
without waiting for final approval. On resume, recheck identity and ownership
of leftovers before acting: a stale handle alone grants no permission. If a
resource is already absent, record the observation. Stop owned processes and
children before removing their resources, remove temporary credential copies
promptly, and verify exact owned process and container handles are absent: a
stop request alone is not proof. If stop or verification fails, retain dependent
resources and record the failure and next recovery action. Never claim clean
teardown while known owned processes or temporary credentials remain.

Remove only verified owned temporary resources whose evidence and dependents
are safe. Never blanket-prune containers, delete unrelated sessions, rewrite
user config, recursively remove unverified paths, or delete user or other-task
changes or project directories. Worktree removal, branch deletion, merge,
push and publication remain subject to their existing ownership and
operator-authorization boundaries. Attribute and report a dirty tree rather
than forcibly cleaning it.

Keep durable task records, numbered evidence, review verdicts and needed
failure artifacts; link existing evidence rather than duplicating it. Retain
scratch containing the sole remaining evidence with a reason until a durable
copy is verified. Preserve counterevidence and valid audit links. Generated
Python caches/environments and run outputs belong outside source or in ignored
paths; fixtures and dependency locks remain versioned. This rule implies no
general transcript retention or deletion policy.

## Record the outcome

Append a concise outcome for each owned resource: **released**, with evidence;
**retained**, with reason; **unsupported**, with the host limitation; or
**failed/pending**, with the next recovery action. Include actual clock
observations (UTC, as `task-record.md`, "Times", says) and enough exact identity and ownership evidence to support the
outcome without secrets. For a run-wide report write an immutable
`reviews/cleanup-<run-id>-<sequence>.md`, link it from affected task logs using
the existing six-field grammar, and create a new numbered supplement for a
later attempt rather than editing a completed report. `<run-id>` is the run
heading time: the run start time that `run` writes as the heading in
`decisions.md`, whether or not that heading has been written yet, in a
path-safe form that drops the colons, so the heading
`## Run 2026-11-14T10:32Z` gives `2026-11-14T1032Z`. Every fresh driver of the
run uses the same run ID (TS-19.11). Under `driver: orchestrator` the session
records the resources it creates itself, such as the orchestrator it
dispatches, in run cleanup reports: the ownership entry is a new numbered
report written before creation and its outcome a later supplement, never an
edit. Separate delivery and
test verdicts from teardown status: a cleanup failure does not retroactively
change the implementation or test verdict.

## Progress, handoff and last observation

Before dispatch, state the next bounded milestone, its owner and whether input
is needed. During an active parent turn, relay meaningful observed milestone,
child failure, blocker and stop transitions visibly; when tools permit, give
meaningful progress at intervals no longer than 60 seconds, except while
blocked in one call, as "Waiting" says. Include the last
actual event, next expected boundary and any finite job deadline. A queued or
running job alone is not progress. Do not invent timestamps or repeat empty
updates.

Each coordinator reports every completed step, blocker, failed job or stop to
its parent through an available host channel before returning: task, result
evidence, last observed child/process status, next action and whether an actor
actually continues. A parent relays meaningful transitions while active. A
normal round return (TS-9.1) is not a run stop: the session starts the next
round when authorized work remains. Continue within scope or hand off to a
verified live successor. A planned action, queued message or formerly active
actor does not establish continuation; if the coordinator has stopped and no
successor is verified, say no implementation is running. For a failed process
report an actionable cause or explicitly unknown diagnosis.

The driver replaces `reviews/run-status.md` on observed dispatch, meaningful
progress, stop, completion and handoff, rewriting the file whole with the `>`
form and a `date -u` time of `task-record.md`, "Times". A refusal of the run
skill's opening checks, the handoff stop included, writes nothing, this file
included (TS-9.6, TS-24.9). Record the actual clock time and source;
run, task, attempt and stage; observed actor and host IDs and their source; last
real event and evidence link; next expected milestone/action; input needed and
its owner; continuation owner; and cleanup and pending checks. Mark unavailable
time, identity or host status unknown. Each replacement carries over an
`## Open dispatches` list, with one entry for each dispatch outside any task
and its recorded wait. An entry is `- <time> | <dispatch> | <output path> |
started`, and its wait is `- <time> | <dispatch> | awaiting completion | <what
next>`. An entry stays until the dispatch is reconciled by its result or an
abandonment: closed from the dispatch's output when it returns during the run,
or at start-of-run reconciliation (`loop.md`, "At the start of every run",
item 1; TS-7.8, TS-9.6, LAY-3.25). This is a replaceable last-observed
convenience snapshot, not authoritative task state or proof of liveness; task
records and immutable evidence remain authoritative. On resume reconcile it
with live host state before asserting current status. Never refresh it on an
invented timer.

On the dedicated route (`loop.md`, "The dedicated route"; TS-9.9) the session
writes one more entry before it dispatches an orchestrator, as `- <time> |
orchestrator <handle or "handle pending"> run <run-id> tasks <IDs> | task
records | started`. It fills in the handle as soon as it is observed, and on
Codex adds the thread ID and the children's `multi_agent_version`. Its wait line has the same form as any other. The
entry has no output path, since the task records stand in for one. It is
closed only from the host's agent or thread status and the task records, and
never as abandoned while the host lists the orchestrator live (TS-7.8,
TS-9.8). An entry whose orchestrator has no live process and no terminal event
is closed, after the operator's confirmation of TS-24.5 that the driver and its
children stopped, by a current-time abandonment line. A stop request is never kept in this file but in
`reviews/stop-request.md`, which only the session writes, by appending
(LAY-3.30). Before it yields to await an orchestrator, the session reports who
continues, what the next step is and what wakes it: a completion notice only
where `hosts.md` shows the host delivers one, otherwise the operator's next
turn (TS-9.6, TS-9.9). Closing a child handle was not exercised on Codex, so
record once that individual closure is unsupported there.

Before the parent turn ends, report observed active work with exact ownership
and observation time, stopped awaiting input, externally blocked, or completed
/stopped with the next action. Include pending tests/acceptance and cleanup as
applicable, distinguishing implementation, static review, runtime subcase and
full acceptance. Do not ask again for routine permission already granted.
The host may not support wakeup, polling or unsolicited delivery after the turn
ends; promise notification only when a supported delivery mechanism is actually
established. Do not introduce a watcher, daemon, scheduler or connector. The watchdog of
`hosts.md`, "Long shell steps", is none of these: it lives only as long as the
step it runs, inside the caller's shell call. An
unexpected host termination can prevent a final update; reconcile and record
that limitation on the next observed resume. "Waiting" says how the recorded
wait for a completion notice is written.

## Waiting (TS-9.8)

- A driver never ends its turn while work it must do is outstanding, with one
  exception. A session driver (`driver: session`, TS-17.2) may end its turn to
  await the host's completion notice of a dispatch whose start is already
  recorded, and only after it has recorded that wait: the `awaiting
  completion` line of `task-record.md`, which names the awaited invocation,
  the time and what is expected next (TS-7.11).
- A dispatched orchestrator (`driver: orchestrator`) waits through a dispatch
  that blocks until the agent returns, as `hosts.md` records per surface (a
  foreground dispatch on headless `claude -p`, measured on 2.1.331; `wait_agent`
  on Codex). Ending its turn ends it and returns to the session, which TS-9.1
  allows only at the loop's return points. So it never ends its turn to wait.
  On Claude Code's interactive CLI no dispatch blocks, so a skill-mode
  `driver: orchestrator` run is refused there (the run skill, "Check 1. The
  profile"), and the workflow orchestrator's wait there for its own `decider`
  and in-run `spec_check` dispatches is open (TS-Q13).
- A dispatch outside any task has no `started` line. These are the final
  check's check-runner in workflow mode (TS-23.10), and an auditor or a gate
  reviewer whose review belongs to no task (TS-17.12). For it, an entry in
  `reviews/run-status.md` written before the dispatch stands in. It names the
  dispatch, its time and its output path. The wait is recorded in the same
  file in the same way.
- That entry is written by whoever makes the dispatch. For the final check it
  is the orchestrator, in its last workflow call, the one that names the
  dispatch; the script writes nothing (TS-9.2). For an auditor or a gate
  reviewer it is the session or driver that dispatches it.
- A session under `driver: orchestrator` is not a driver. It may end its turn
  to await such an auditor or gate reviewer that it dispatched itself, under
  the same entry rule.
- A session that has dispatched a dedicated orchestrator (TS-9.9) is the third
  case in which a session under `driver: orchestrator` may end its turn. It may
  do so after the entry of "Progress, handoff and last observation" and its
  wait are written.
- Re-issuing the same bounded blocking wait on the same dispatch continues one
  wait and is not a polling loop. Each call uses the longest bound `hosts.md`
  records, and nothing but this section's reports comes between calls: no
  status-file read and no sleep (TS-9.8).
- The snapshot keeps both lines until the dispatch is reconciled by its result
  or an abandonment (TS-9.6, TS-7.8). The awaited start stays open until the
  notice comes.
- The host may not wake the driver on the notice; that is a known host
  limitation. The recorded wait is what lets the next session or run find the
  awaited dispatch and reconcile it.
- Where the host lets one call block until a dispatch returns, or a bounded
  wait ends within the host's call limit, the driver waits that way. It acts
  on an agent's output only after the agent has returned, never on a file's
  status line or a promise to look later.
- On Claude Code's interactive CLI the session driver, the session's own
  auditors and gate reviewers outside a task, and a design gate under
  `driver: session` await the completion notice under the recorded wait above
  (TS-9.8; `hosts.md`, "Interactive CLI").
- Never wait by a polling loop, with one exception: work that is not a
  dispatch, such as an eval job or a build, and that may outlast the host's
  call limit. That work may use the polling idiom that
  `${CLAUDE_PLUGIN_ROOT}/references/hosts.md`, "Waiting", names as the host's
  only way, with its bound. No other wait polls.
- A bounded wait uses the host's idiom for a time limit that does not rely on
  a `timeout` command, with quoting that is safe in zsh and bash.
- While blocked in one call, the interim reports of "Progress, handoff and
  last observation" are not possible. Report before the call what is awaited
  and the bound, and report again when it returns. Each idiom is in
  `hosts.md`.

## Long shell steps (TS-9.10)

- Every actor of a run, the session, the driver and every dispatched role, runs a
  shell step that may last longer than a few minutes through the watchdog,
  declaring its kind, as `hosts.md`, "Long shell steps", says. That section is
  the single definition of the kinds, the heartbeat fields and the `status`
  states.
- The driver reads `scratch/scratch-watchdog/` in the project (LAY-11.2), with
  `watchdog.py status`, at the points it already wakes at: a completion notice,
  before a dispatch, and at the start of a run.
- A stale heartbeat is an interrupted shell step. The driver reports it and
  reconciles it as `loop.md`, "At the start of every run", item 1 says
  (TS-7.8). It never kills on a stale heartbeat alone; a still-live process the
  file names is reported to the operator.
- A `flagged` wait is reported.
- The driver removes a heartbeat file once it has logged the step's result or
  reconciled it, after copying the file's fields into that log line, so no
  evidence is lost.
- A heartbeat that is still `live` for an agent that has returned or been
  replaced means the agent's step goes on: it counts as live (`hosts.md`,
  "Stopping an agent on Claude Code").
