# Execution loop

The single step-by-step description of the execution loop: how approved
tasks are taken in rounds through mapping, coding, checks, review and
approval, and what is written at each step. Every driver follows it, in both
orchestration modes. Implements PRD-N6, PRD-R18, PRD-R31, PRD-R32, PRD-R34 and PRD-R35,
TS-7.5 to TS-7.8, TS-7.6, TS-7.9 to TS-7.11, TS-9.8, TS-23.10, TS-23.15, TS-24.8, TS-8 (TS-8.1 to TS-8.12), TS-9.2 to TS-9.4, TS-9.7, TS-17.10, TS-17.4 to TS-17.6, TS-17.8, TS-20.1, TS-3.3, TS-5.4, TS-11.4, TS-21.5, TS-21.6, TS-19 (TS-19.1 to TS-19.9), TS-19.11, TS-12, TS-23.4, TS-23.11, TS-23.14, TS-26.5
and the reference layout entries LAY-1.5.8 and LAY-3.8.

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
check-runner or reviewers, the orchestrator prepares the dispatch and names it
in its reply, and the script makes it. The orchestrator itself dispatches only the `decider` and the
in-run `spec_check`, in the escalation step. The check-runner runs on
`stages.check.execution.<host>`. The workflow's orchestrator runs on
`workflow_driver_execution.<host>` under `driver: session` and on
`driver_execution` under `driver: orchestrator` (TS-17.10). No role borrows
another's binding.

Under `driver: orchestrator` in skill mode, an orchestrator agent drives one
round only. It returns to the session after every round, and the session
dispatches a fresh orchestrator agent for the next (TS-9.1). Nothing passes
from one to the next except the task records and the session's explicit run
context, which is the orchestrator row under "What each agent is given".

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
work there (TS-19.7). Besides that path, give:

| Agent | Also given |
| --- | --- |
| orchestrator | the path of the project directory; the tasks the operator asked for and any stop instruction; the resolved autonomy enabled value, escalation allowance and run start time; the frozen profile source path, digest, version, host, selected bindings and their source paths; in workflow mode also the call number and the results of the dispatches the script made last |
| planner | the path of the project directory and, when it is to plan or replan particular tasks, their task IDs (and, for a task whose question was answered, the answer); given no task IDs it plans every task that has no `plan.md` (TS-23.4) |
| mapper | the path of the project directory, the task ID and the attempt number |
| worker | the path of its worker packet and of its own start record (TS-7.6) |
| check-runner | the path of the attempt's worker packet and of its own start record, which says whether the run is the first or the second; for the final check ("After the last task"), the path of the project directory and no start record |
| reviewer | the path of the reviewer packet, the path of its own start record, and its focus |
| decider | the path of the project directory, the path of the task record, the cited sections and the question (TS-20.2); dispatched on the profile's `decider` binding |
| spec-checker | for a decider amendment's check, the path of the project directory and the report number (TS-21.6); dispatched on the profile's `spec_check` binding |

Give nothing else. The wording for the worker and the reviewers is in
`${CLAUDE_PLUGIN_ROOT}/references/packets.md`, "Dispatch". These paths are
written in the dispatch only, never in a packet, a report or a record. No
packet holds invocation identity.

### Log lines this file adds

Each uses the six-field line of the task record reference. The first four
do not move the task: leave `state` as it is when you append one.

| Step name | Appended by | Result field |
| --- | --- | --- |
| `answered` | the session after asking the operator; the driver after a decider's decision (step 15) | what was asked (the review file and finding or question, or `plan.md`) and where the answer is recorded; the line names who answered, as the task record reference says (TS-7.10) |
| `unattributed` | the driver (step 12) | the path, and `deleted` or `restored` |
| `checks-rerun` | the driver (step 16) | as for `checks-done`, with the file `checks-<n>-rerun.md` |
| `checks-pending` | the driver (steps 7 or 16) | pending batch file and passed, failed and pending counts; does not change state |
| `approved` | the driver (step 13) | `all reviewers approved`, then `commit <short hash>` under `per-task`, `not committed` under `none`, or `no change, not committed` when the task's change is empty |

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
round return to the session; the session continues authorized work by starting
the next round. A round return alone does not establish a live successor.

## Waiting

Every driver follows `${CLAUDE_PLUGIN_ROOT}/references/lifecycle.md`,
"Waiting", and the measured idioms of
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md`, "Waiting" (TS-9.8). In this loop:

- an orchestrator waits through each foreground dispatch and never ends its
  turn to wait; it ends its turn only where this file returns it to the
  session;
- a session driver records an `awaiting completion` line before it ends its
  turn on a recorded start;
- the one dispatch of this file outside any task is the workflow final check
  ("After the last task").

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
gap and no `decisions.md` write. After a stop under that section, no approval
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
   files show (TS-7.2, TS-7.8, TS-12). Leave alone a task whose checkbox is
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
2. **Finish an interrupted approval.** For each task whose checkbox is
   ticked or whose `state` is `approved`, but whose log has no `approved`
   line: finish step 13 from its first part not yet done. Under `per-task`,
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
   second-stall and never-delegated rules using this run's supplied autonomy
   and start time. If a decision needs the operator, return that task to the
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
4. The round's base is the commit the working tree is at now.
5. If every task is ticked, go to "After the last task". If tasks remain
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

1. Steps 2 and 3 for every task: all maps are written first.
2. Steps 4 and 5 for every task: all workers are dispatched, at the same
   time in a parallel round.
3. When every worker has returned: steps 6 and 7 for each task. Checks wait
   for all workers because a check sees every task's change.
4. Step 8 once. Then steps 9 to 11 for each task whose every check passed.
5. Step 12 once. Then the outcome step for each task that has a result:
   step 13, 14 or 15 by its reviews, or step 14 for a failed check that
   stands.
6. In a parallel round, step 16 for the tasks waiting for a second run.
7. If a task of the round now waits for an answer or a decision, escalate
   (step 15). Otherwise the next round starts at step 1; an orchestrator
   agent returns to the session first, and a fresh one is dispatched for
   that round ("Who acts").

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
  last complete one. Do not start a new attempt.
- **A record in one of the states below:** start a new attempt. Add 1 to
  `attempt`, set `base` to the round's base, and set `rung`. Two rows are
  exceptions. The host model mismatch row keeps `attempt`, `base` and `rung`:
  the answer resumes the same attempt at its first unfinished step, so the
  record is then an unfinished attempt as the bullet above says (TS-7.7). The
  last row: no numbered file of the attempt exists yet, so `attempt` stays as
  it is; set `base` to the round's base and do the plan block below.

  | State | Rung of the new attempt |
  | --- | --- |
  | `changes-requested` | one rung up; on the top rung, the same rung |
  | `worker-done`, report ended `status: map-wrong` | the same rung |
  | `question` raised by a reviewer, answered | the same rung |
  | `blocked`, decided | as the decision says (`${CLAUDE_PLUGIN_ROOT}/references/escalation.md`) |
  | `question` for a host model mismatch, answered | no new attempt: `state` is the restored state and the task continues from its first unfinished step on the same rung (TS-7.7) |
  | `question` raised by the planner (its line names `plan.md`), answered | no new attempt; the planner plans the task again and the rung comes from that plan (the plan block below) |

  The ladder and how rungs are numbered are in
  `${CLAUDE_PLUGIN_ROOT}/references/profiles.md`, "Ladder".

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
   a plan is planned again.
2. Otherwise, the first time the task enters a round only, make the check
   under "Refresh" in `${CLAUDE_PLUGIN_ROOT}/references/plans.md`, and have
   the planner, dispatched with this task's ID only, refresh the plan if that
   check says so; every other task's `plan.md` is left as it is.
3. If the plan now ends `status: question`, or still ends
   `status: not-ready` although the task is ready, dispatch nothing for the
   task. It stays out of the round: go to step 15 with the planner's
   question, or with the reason the plan gives for not being ready as the
   question. This holds every time: a plan written again that is still a
   question or still not ready is escalated again, and the task is planned
   once more only after that answer.
4. Set `rung` to the starting rung the plan now gives.

With no `plan` stage, attempt 1 is on rung 1.

Record: the front matter, and `planned` when the planner ran. The driver
writes both.

### Step 3. Map

Only when the profile has a `map` stage. Dispatch the mapper for the task.
It reads the code as it is now and writes `map-<n>.md`
(`${CLAUDE_PLUGIN_ROOT}/references/plans.md`, "Symbol map"). After a
map-wrong restart it finds the previous attempt's worker report in the task
directory, from what it is given.

Record: the driver appends `mapped`, actor the mapper, file `map-<n>.md`.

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
the driver's invocation), linked from the record; never a `preflight-*` or any
other name, in either mode.
Record: the driver appends `packet-rendered`, file `worker-packet-<n>.md`
or the selected replacement. A replacement selection leaves `state` unchanged.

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

- Command checks run on every attempt.
- Scenario checks: on attempt 1, all of them. On a later attempt, first
  only those that failed on the previous attempt; when those pass, all of
  them once, before review (TS-8.12).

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

- Every check passed: the task goes on to review (steps 9 to 11).
- A check failed, sequential round: the failed check stands.
- A check failed, parallel round: the failure may come from a sibling
  task's unfinished change, so it does not stand yet. The task waits for
  step 16.

A failed check that stands skips review: render no reviewer packet and
dispatch no reviewer. It is a `request-changes` round whose finding is the
failed check (TS-8.11), and the task's outcome step is step 14.

Each check's result follows its exit status, as the task record reference's
field 6 says (TS-7.10).

In every case the round continues with step 8.

### Step 8. Find unattributed changes

Once per round, when step 7 is done for every task that went on from step 6.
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

Only for a task whose every check passed. Write `reviewer-packet-<n>.md`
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
immutable `session-<invocation-id>-<sequence>.md` file (LAY-3.23), earlier ones
kept, never a `preflight-*` or any other name. Record: the driver appends
`review-packet-rendered`, file `reviewer-packet-<n>.md` or the selected
replacement. A replacement selection leaves `state` unchanged.

### Step 10. Dispatch the reviewers

Immediately recheck mutable candidate inputs, new files and attribution against
the recorded hashes as the packets reference requires. Report drift and do not
dispatch a stale packet. Dispatch with the authoritative valid reviewer packet for this attempt.
Dispatch each entry of the profile's `review.reviewers` separately, on its
own model and effort and with its own start record (TS-7.6), all sharing
`reviewer-packet-<n>.md`. Each writes only `review-<n>-<focus>.md`.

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
   is empty the line says `no change, not committed`, under either rule.

The line comes last so that a record with `state: approved` and no
`approved` line marks an approval that was interrupted. "At the start of
every run" finishes it.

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
`open-question`), a planner's question (step 2), a host model mismatch ("Who
acts"), or a blocked task (steps 6, 12 and 14).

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
   decider may choose.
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
5. The task joins a later round through step 2. The packets of its next
   attempt carry the question and its answer as the packets reference says
   (TS-8.7). A host model mismatch is the exception: it always goes to the
   operator, whatever the autonomy allowance, never the decider, and its
   answer resumes the same attempt, as step 2 says, not a new one (TS-7.7).

### Step 16. Second run of a failed check (parallel rounds only)

For the tasks left waiting in step 7, after step 12.

When: once every other task of the round is settled. A task is settled
when it is approved (and committed, under `per-task`), sent back,
questioned, blocked, or itself waiting for a second run (TS-19.8).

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
It is used to hand work over between sessions. In workflow mode "Workflow
handoff" says which reply is `stopped`.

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
allowance, run start time, the frozen profile source path, digest, version,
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
(null for the planner, the mapper and the final check, which get none) and
`prompt`, the wording of `packets.md`, "Dispatch", with the packet path and the
start record path (TS-23.4). A reply whose `dispatches` is not a non-empty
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
