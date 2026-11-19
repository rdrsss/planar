# Resource lifecycle

This is the canonical lifecycle rule for every run and driver. Implements
PRD-R19, PRD-R28, PRD-R35, PRD-R24, TS-19.9, TS-19.11, TS-7.5 and TS-9.6; layout entries
LAY-1.5.13, LAY-3.24 and LAY-3.25. Use the host contract for verified capabilities and
`task-record.md` for the six-field log and invocation audit.

## Ownership and dispatch

Before creating a child agent, process, container, temporary authentication,
config or cache copy, scratch fixture or generated output, record its owner,
purpose, intended lifetime and exact planned locator in the task record or a
run cleanup report. When the host assigns the handle on creation, record that
fact before creation and append the exact returned handle as soon as observed.
Record observations with actual clock output. Never put secrets in a report.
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
observations and enough exact identity and ownership evidence to support the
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
meaningful progress at intervals no longer than 60 seconds. Include the last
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
progress, stop, completion and handoff. Record the actual clock time and source;
run, task, attempt and stage; observed actor and host IDs and their source; last
real event and evidence link; next expected milestone/action; input needed and
its owner; continuation owner; and cleanup and pending checks. Mark unavailable
time, identity or host status unknown. This is a replaceable last-observed
convenience snapshot, not authoritative task state or proof of liveness; task
records and immutable evidence remain authoritative. On resume reconcile it
with live host state before asserting current status. Never refresh it on an
invented timer.

Before the parent turn ends, report observed active work with exact ownership
and observation time, stopped awaiting input, externally blocked, or completed
/stopped with the next action. Include pending tests/acceptance and cleanup as
applicable, distinguishing implementation, static review, runtime subcase and
full acceptance. Do not ask again for routine permission already granted.
The host may not support wakeup, polling or unsolicited delivery after the turn
ends; promise notification only when a supported delivery mechanism is actually
established. Do not introduce a watcher, daemon, scheduler or connector. An
unexpected host termination can prevent a final update; reconcile and record
that limitation on the next observed resume.
