---
name: run
description: "Planar plugin: execute an approved project's tasks. Checks the profile, the approval gate and the working tree, then takes tasks in profile-defined rounds through worker, checks, review, approval and commit, writing every step to the task's record; resumes an interrupted run from those records. Use when the operator asks to run a task, the next task or all tasks of a Planar project, or to continue or resume its run, as /planar:run."
---

# Run a project's tasks

Before acting, select the host. On Claude Code, read
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md`. On Codex, use this discovered
installed skill file's directory and read `../../references/hosts.md` relative
to it. Follow that contract for all subsequent resource resolution and
dispatch. If the file or a required capability is unavailable, stop and report
it before the affected action.

If a file you read, this skill included, comes back truncated, read the rest in ranges until you have read it whole, and act on no part before that. The run's stops are in section 3, "Opening checks", and section 5, "When the run needs the operator, or reaches a stop point", and a refusal of the opening checks writes nothing.

Provenance: implements PRD-R16, PRD-R18, PRD-R19, PRD-R23, PRD-R26, PRD-R27, PRD-R28, PRD-R31, PRD-R32, PRD-R33, PRD-R34, PRD-R35, PRD-R50, PRD-R51, PRD-R52 and PRD-N6;
TS-3.2, TS-4.2, TS-4.5, TS-4.6, TS-4.8, TS-6.3, TS-7.2, TS-7.3, TS-7.6, TS-7.7, TS-7.8, TS-23.15, TS-24.8, TS-24.9, TS-12, TS-19.11, TS-26.5, TS-8.6 to TS-8.8,
TS-8.10 to TS-8.15, TS-9.1, TS-9.2, TS-9.3, TS-9.4, TS-9.5, TS-9.7, TS-9.9, TS-24.10, TS-17.2, TS-17.4, TS-17.5, TS-17.6, TS-17.7, TS-17.8, TS-17.10, TS-17.11, TS-17.13, TS-18.5 to TS-18.7, TS-19.1 to TS-19.4, TS-19.12, TS-19.13,
TS-11.4, TS-27.1, TS-19.5 to TS-19.7, TS-19.9, TS-20.1 to TS-20.10, TS-21.6, TS-21.1, TS-21.2, TS-21.5, TS-7.9 and TS-23 (TS-23.16); layout
entry LAY-1.3.5.

You are the session the operator is talking to. Do these steps in order.
The plugin's references are the definitions and are not repeated here: when
a step names a reference, read that file in full and follow it exactly.

## Rules for the whole run

- **Only these means.** Use file reads and writes, shell commands, and
  dispatching a subagent with a prompt and, when the profile gives them, a
  model and effort. Use nothing else: no other skill invocation, never ask for a
  background task (the one exception is the dedicated orchestrator's dispatch on Codex, as TS-24.10 and `loop.md`, "The dedicated route", say; a dispatch the host makes asynchronous, as every Agent dispatch is on Claude Code's interactive CLI (`hosts.md`, "Waiting"), breaks no rule and is awaited as `lifecycle.md`, "Waiting", says; TS-9.5), no task-list or planning tool. A workflow is used only
  for workflow mode as described below. To ask the
  operator something, end your reply with the question and wait. A shell step of the run that may last longer than a few minutes, a check or live work included, runs through the watchdog, and the heartbeat files are read at each wake, as `hosts.md` and `lifecycle.md`, "Long shell steps", say (TS-9.10).
- **Where you write.** Write only inside the project directory and the
  working tree. Never edit the settings file or a profile.
- **Git.** Never push, merge, rebase, or remove a branch or a worktree. The
  operator does those.
- **Paths.** Absolute paths are kept out of packets, reports, checks files
  and records as `${CLAUDE_PLUGIN_ROOT}/references/packets.md` says.
- **Preflight and complete reads (TS-8.13).** Follow `${CLAUDE_PLUGIN_ROOT}/references/packets.md`,
  "Preflight and complete reads", before each worker or reviewer dispatch;
  write each preflight observation as a `session-<invocation-id>-<sequence>.md`
  file (LAY-3.23), no other name.
- **A refusal is final.** When an opening check fails, write nothing and
  create nothing, `reviews/run-status.md` included. Your whole final reply is the plain statement that check
  gives, followed, only when `<home>` is not the default, by the one-line
  notice of section 2, item 1 naming the directory in use. Do not repair the cause,
  and do not go on to a later check.

After the opening checks permit work, read and follow
`${CLAUDE_PLUGIN_ROOT}/references/lifecycle.md` in full. The session owns
its own dispatches and resources even when it delegates a round: record
ownership before creation, persist results before retirement, reconcile on
resume, and report teardown at boundaries and before returning on success,
failure, timeout or cancellation. The orchestrator follows the same rule for
its resources. Keep teardown status separate from task outcomes (TS-19.9).

## 1. Work out what is asked

From the operator's words take:

- **The project**, if named.
- **The tasks**: named task IDs ("run task T-003", "T-001 and then T-002");
  "the next task", which is the one next task; or "all tasks", which is
  every unticked task. The ready rule and "next task" are defined in
  `${CLAUDE_PLUGIN_ROOT}/references/tasks.md`, "Next task".
- **A resume.** A task is **in flight** when it is unticked and its record
  has a `base`. "Continue", "resume", "carry on" or "pick up where it
  stopped", with no task named, asks for every task in flight; if none is
  in flight, it asks for the next task. "The next task" on a project with a
  task in flight is the first of those in file order, not a new one.
- **A stop instruction**, if any (one given after a dedicated round started is a stop request, appended to `reviews/stop-request.md` as `loop.md`, "The dedicated route", says). It takes one of three forms:
  - "stop after `<step>` of `<task>`" ("run T-003 and stop after the
    worker-done step"). `<step>` is a step name of the task record. Plain
    words name the step they describe: "the worker" is `worker-done`,
    "the checks" is `checks-done`, "the review" is `reviewed`. If you
    cannot tell which step is meant, ask before starting.
  - "one round", "after one round": stop when the first round is complete.
  - "stop after `<task>`": stop when that task's round is complete.
- **Answers given in advance**, if any ("if asked X, answer Y"). Keep each
  with the question it is for. It is used only as section 5 says.
- **Autonomy**, if the operator asks for an autonomous run.
- **An allowance**, if the request gives one ("with an allowance of 6").
- **The mode**, if the operator asks for skill or workflow mode.

## 2. Resolve home, settings, project, policy and profile

Read `${CLAUDE_PLUGIN_ROOT}/references/settings.md` and
`${CLAUDE_PLUGIN_ROOT}/references/project.md`, then:

1. Resolve `<home>` first, as its own command run alone: `printenv PLANAR_HOME`,
   before any command or message naming a settings file or `~/.planar`. With it
   set, `~/.planar/settings.yaml` is never displayed, listed, tested or read
   (settings.md, TS-4.2). If it is not the default, say which directory you
   use, in one line, once, in the final reply.
2. Only after item 1, read `<home>/settings.yaml` if it exists, in no combined
   command touching the default location. With no file, every default applies.
   Report an unknown key or bad value as settings.md says; carry on.
3. Find the project directory, as the project reference and the settings
   keys `projects_dir` and `projects.<project>.path` define it. A relative
   `projects_dir` or `projects.<project>.path` is refused before anything is
   read from the project, as the settings reference says (TS-4.8), and ends
   the run as "A refusal is final" says.
   - Project named: if its directory or its `project.yaml` does not exist,
     say so and stop. Create nothing.
   - Project not named: read `project.yaml` in each directory under the
     projects directory and take the project whose `repository` is the
     current git repository, compared as the project reference compares
     repositories: `repository.remote` against `git remote get-url origin`
     first, and `repository.path` against `git rev-parse --show-toplevel`
     only when the project has no remote. If there is not exactly one, list
     the projects and ask which.
4. Read `project.yaml`. The repository is its `repository.path`.
5. Resolve the policy in force and its rules `commit` and `worktree` ("Policy in force"), the mode
   (`orchestration.mode`, unless the operator asked for one; on Claude, workflow mode with no
   Workflow tool or with `CLAUDE_CODE_DISABLE_WORKFLOWS` set becomes skill mode, and the final reply
   says workflows are disabled; TS-9.3), and the project's `replication` setting. Never assume a
   rule's value; use the one resolved here wherever the loop names the rule.
6. Resolve autonomy from the operator's request for this run or
   `autonomy.enabled`, and the allowance: the request's, else
   `autonomy.escalations` from settings. Never edit the settings file to raise
   an allowance (TS-20.7). Keep these values and the allowance's source for
   the whole run.
7. Writing nothing, resolve the name of the profile in force ("Profile in force") and find
   its file as `${CLAUDE_PLUGIN_ROOT}/references/profiles.md`, "Resolving a
   profile to a file", says. Shipped profiles are
   `${CLAUDE_PLUGIN_ROOT}/profiles/<name>.yaml`, for example
   `${CLAUDE_PLUGIN_ROOT}/profiles/minimal.yaml`. Read the profile file now,
   before any check.

## 3. Opening checks

Do the three checks in this order: the profile, the approval gate, the
working tree. All are read-only except the last action of check 3. The
first one that fails ends the run as "A refusal is final" says, and no
`tasks/` directory may exist afterwards that did not exist before.

### Check 1. The profile

Validate the profile file read in section 2, item 7 against
`${CLAUDE_PLUGIN_ROOT}/references/profiles.md`, "Validating a profile" and the
key table for the profile's version ("Version 2 keys", or "Version 1 keys and
shared topology"): every key at every level, every stage name, every value,
every required key and stage, and every `agent`. The requirement rules use the
resolved mode (item 5) and autonomy (item 6). With autonomy possible, refuse a
missing `decider` binding and, in a version-2 profile on Claude, a missing
`spec_check` binding. In
workflow mode, refuse before dispatch a missing check-runner binding
(`stages.check.execution.<host>`) or, under `driver: session`, a missing
`workflow_driver_execution.<host>` binding on the active host (TS-17.10,
TS-17.11).

- An `agent: <name>` exists when the bundled `agents/<name>.md` exists and
  the selected host can honour its role. Claude dispatches it as the
  registered subagent type `planar:<name>`; Codex loads its complete
  instructions into a fresh context as the host contract specifies. Otherwise
  an agent of exactly that name must be available to this session.
- On any failure, stop. Say which stage, agent or key it is, that it is
  unknown (or what else is wrong with it). Identify the actual resolved input
  path and, when established, its digest and selection source, separately from
  the installed profile definition path. If resolution is not established,
  say it is unresolved rather than guessing. For example: "Profile `<name>`
  was refused because stage `<stage>` is unknown. I read `<path>` from
  `<source>`. Its digest is `<digest>`. The installed definition is `<path>`.
  Nothing was run." Mark any unavailable provenance as unresolved. Do not
  repair the file, substitute another profile, or run with part of it.

Codex supports only the serial minimal skill-mode loop; reject workflow mode, autonomy, ladders and richer profiles before dispatch.
`driver: session` keeps the rules of TS-24.3. A version-2 `driver: orchestrator` profile with that topology takes the dedicated route (TS-24.10): read the surface and codex-cli version as `hosts.md`, "Dedicated orchestrator route", says, and run `codex features list`. Refuse an unverified surface or a version below the recorded minimum, and refuse a version-1 Codex profile with `driver: orchestrator`.
The refusal names the surface, version and feature state found and the opt-out `driver: session`, for example: "The dedicated orchestrator route is not verified on this surface: `<originator>`, `<source>`, codex-cli `<version>`, features `<state>`. Nothing was run. A profile with `driver: session` is the opt-out." Like every refusal of the opening checks it writes nothing (TS-9.6). An Astra parent may open the round; refuse before dispatch an Astra `driver_execution` binding or execution role pin. Do not use a fallback to `driver: session` or a parent-run round, or any fallback, to make an unsupported Codex request appear supported.

On Claude Code, in skill mode, a profile with `driver: orchestrator` is refused on the interactive CLI until a later amendment verifies how an orchestrator waits there (TS-9.6, TS-9.9): run `printenv CLAUDE_CODE_ENTRYPOINT` as its own command; when it prints `cli`, at any version, refuse with exactly this sentence on that line: "Under `driver: orchestrator` the orchestrator cannot wait for its dispatches on Claude Code's interactive CLI (`CLAUDE_CODE_ENTRYPOINT` is `cli`), where no dispatch blocks. Nothing was run. A user or project profile with `driver: session` runs on this surface." It writes nothing; it refuses on no other value (unset, `sdk-cli` or another runs as before) and never in workflow mode. This is the one place the refusal is defined.

For PRD-R49 and TS-26, a driver invokes no skill (TS-26.5). When it makes a
relevant discovery or receives a change request during a run, it records it in
the task record, in the result field of the log line for its current step or,
where it needs an answer, as the task's question, and in its final report
(section 6); the operator then runs
`/planar:amend`, the only writer of the change record, as
`${CLAUDE_PLUGIN_ROOT}/references/amendments.md` describes for durable impact,
stale artifacts and gate-blocked work. The existing approval gate still
applies before each round.

### Check 2. The approval gate

Defined in `${CLAUDE_PLUGIN_ROOT}/references/project.md`, "The approval
gate" and "Digests".

1. If `spec_set.status` in `project.yaml` is not `approved`, stop. Say:
   "The spec set of project `<project>` is not approved (its status is
   `<status>`). Nothing was run." Approving the spec set is the operator's,
   and autonomy does not change that: the reply says the spec set needs the
   operator's approval. Write no run heading; section 4 writes it only after
   the opening checks pass (TEST-S39).
2. Recompute the digest of each of the five spec files, with the commands
   of "Digests", run from the project directory. `tasks.md` is hashed with
   every checkbox read as unticked.
3. Compare each printed digest with the same file's entry in
   `spec_set.digests`. A missing file or a missing entry is a mismatch. On
   any mismatch, stop. Say, naming every such file: "`<file>` no longer
   matches what was approved. Nothing was run. The spec set has to be
   amended or reviewed again before a run."

The loop repeats this comparison before every round (its step 1), with the
same commands; a mismatch there stops the run with the same statement.

### Check 3. The working tree

Defined in `${CLAUDE_PLUGIN_ROOT}/references/loop.md`, "Before the first
round", items 3 to 5, and the `worktree` rule in
`${CLAUDE_PLUGIN_ROOT}/references/settings.md`.

1. The repository must be a git repository:
   `git -C "<repository>" rev-parse --show-toplevel`. If it fails, stop and
   say the project's repository is not a git repository.
2. If the projects directory is inside the repository, it must be ignored
   by git (`git -C "<repository>" check-ignore -q "<projects directory>"`).
   If not, stop and say so.
3. Under `worktree: project`, resolve the parent as settings specifies
   (TS-4.7); refuse invalid configuration and collisions before mutation.
   Select `wt-<project>` and branch `planar/<project>` by default. Another
   `wt-*` name and distinct branch require explicit selection. Reject overlap
   with scratch, specs, another worktree or the repository checkout, and reject
   unregistered or nonmatching directories. Record the canonical path, branch,
   repository identity and base before dispatch (TS-19.10).
   - On resume verify and use the recorded path and branch, including legacy
     `<project>/worktree/`. Report a changed configured parent; do not move
     the tree or create a duplicate.
   - For a new tree, check `git -C "<repository>" status --porcelain`. If
     it prints anything, ask the operator first, naming the paths; those
     changes will not be in the worktree. Continue only on a yes. Create the
     selected tree from the checked-out commit with `git worktree add`,
     quoting the resolved path. If the branch or path collides, stop and
     report it; remove nothing. Multiple names do not change round isolation
     or authorize simultaneous writers.
4. Under `worktree: none`, the working tree is the repository's own
   checkout on its current branch. When the project directory has no
   `tasks/` directory yet, run `git -C "<repository>" status --porcelain`;
   if it lists any path outside the project's replication target, stop.
   Say: "The working tree has uncommitted changes: `<paths>`. Under
   `worktree: none` a run starts only from a clean tree. Nothing was run."
   When `tasks/` exists, this is a restart: the loop reference, "At the start of every run", says what to do. On a continuation, under either `worktree` value, an unattributed change in the working tree in use (the loop reference's definition; replicate-written paths are attributed) is the handoff stop's "ambiguous changes". The stop says exactly: "The working tree has changes no task accounts for: `<paths>`. Nothing was run; say how to treat them." It writes no run heading, record, header, gap, `decisions.md` or `reviews/run-status.md` entry (TS-9.6, TS-24.9), restores and deletes nothing, and puts the change to the operator.
5. If replication is enabled for the project, do the target check of
   `${CLAUDE_PLUGIN_ROOT}/skills/replicate/SKILL.md`, "Check the target",
   now, writing nothing. If it asks the operator a question, stop with that
   question and run nothing (PRD-R23, TS-11.4).

## 4. Drive the loop

For workflow mode, after the opening checks, start the saved workflow `planar:run-loop` with the working tree and
project directory, asked tasks, stop instruction, resolved autonomy and allowance, run start time, frozen profile
configuration and `driverOptions` from the TS-17.10 workflow orchestrator binding as the workflow handoff specifies,
passed as the Workflow tool's `args` JSON value, not a string. Write the run heading first, as "The run heading" below says. Derive the run ID from that
heading time as `${CLAUDE_PLUGIN_ROOT}/references/lifecycle.md`, "Record the outcome", defines it, and pass the same run
start time to every fresh driver. The workflow follows the handoff in `${CLAUDE_PLUGIN_ROOT}/references/loop.md`,
"Workflow handoff". It asks the orchestrator for each next step, makes the dispatches named, and returns when the run
ends or needs the operator. Follow sections 5 and 6 for its result; on an answer, record it as section 5 says and start
the workflow again with the same run context. The workflow and skill modes use the same loop and task records, so a
later run can resume in either mode (TS-9.2 to TS-9.4).

For skill mode, follow the remainder of this section. After the opening checks pass, execute the next required loop
step; finishing the whole run or obtaining a fully traceable audit in this turn is not a prerequisite for starting. For
a new minimal task, create its pending record and initial invocation observation and start entry before rendering its
worker packet. Record unavailable metadata with reasons as the task-record reference requires. Continue in loop order
until completion, an operator stop point, a required question, an actual capability blocker or interruption. Report an
interruption from the durable boundary actually reached.

When the profile has `driver: session`, you are the driver: the "orchestrating actor" of every reference. When it has
`driver: orchestrator`, the orchestrator agent is the driver for each round and you are the session around it (item 10);
items 1 to 9 still describe what the driver does, and the orchestrator does them. The session confirms driver model and
effort only as driver and in skill mode as run (after item 5's TS-9.3 fallback); in `workflow` mode the orchestrator
gets them through `driverOptions`, so the session asks no effort question. Take them from host configuration or the
session's start; ask once, only when neither shows them, after the home and settings reads.

**The run heading.** After the opening checks succeed, and on a continuation after item 1's handoff verification finds no
stop, and before dispatching a driver, write the run heading and the autonomy line to `decisions.md` in one shell command,
in the form of `${CLAUDE_PLUGIN_ROOT}/references/escalation.md`, "Autonomy on", with the time from `date -u` (TS-7.9).
Read the heading's time back from the file with `grep` and `tail -1` and pass it as the run start time. Then, for a run
that is to take every remaining task to the end, do the readiness pass (`loop.md`, "Readiness pass"): it asks for every
external prerequisite in one question, including the live host sessions a task's measurements need and the operator's
reinstall and restart before a new role's first dispatch. In every run, name the installed `codex` and `claude` versions
beside each recorded authorization that names one. Write the answer to a flagged task's configuration question as the readiness line `- <time> readiness: configuration <task ID>: <yes|no>`. Pass the run start time, the resolved autonomy enabled value and the
allowance with its source to each fresh orchestrator, together with the plugin root path and the frozen profile source
path, digest, version, host, selected bindings and their source paths. Pass the same frozen configuration in the workflow run context.

1. **Read once.** Read `${CLAUDE_PLUGIN_ROOT}/references/loop.md` in full,
   and the references it needs for the bookkeeping:
   `${CLAUDE_PLUGIN_ROOT}/references/task-record.md` (the record, who
   writes, files are the truth),
   `${CLAUDE_PLUGIN_ROOT}/references/packets.md` (packets, checks file,
   dispatch wording) and `${CLAUDE_PLUGIN_ROOT}/references/tasks.md`. You
   have now read the loop reference, the profile and this skill; do not
   read any of the three again during a task. Read the others below only
   when the loop first sends you to them:
   `${CLAUDE_PLUGIN_ROOT}/references/escalation.md`,
   `${CLAUDE_PLUGIN_ROOT}/references/plans.md`,
   `${CLAUDE_PLUGIN_ROOT}/references/conventions.md`.

   Before reconciliation or dispatch on a continuation, follow the interrupted run and host handoff protocol in
   `${CLAUDE_PLUGIN_ROOT}/references/hosts.md`. Dispatch and write nothing until the operator states that the prior
   driver and children stopped; a bare request to continue is not that statement. Check unattributed changes in the working tree in use and put them to the operator before anything is written; the run heading
   waits for this verification and a stop writes none. Explain the recovered boundary and blockers before dispatch.
   Never rely on a prior conversation or source-host model access (PRD-R41, TS-24.5).

2. **Reconcile first.** Follow the first item of the loop reference's "At the
   start of every run" before any step of the loop; do not restate it here.
   Under `driver: orchestrator` the orchestrator does this and every
   correction of a record, and writes the `TS-7.2` gap itself; the session only
   reads the records, as item 10 says. Then work out which tasks are in
   flight (section 1). A task in `question` or `blocked` with no `answered`
   line after it is handled by item 5 of "At the start of every run", in its
   order.
3. **Follow the loop reference yourself**, from "At the start of every run"
   through the rounds, step by step, doing each step's file and log line
   before the next. It is the whole procedure, from the record to the tick
   and the commit. Do not skip, merge or reorder steps, and do not do a
   worker's or a reviewer's work yourself.
4. **Which tasks.** Only the tasks the operator asked for (section 1) may
   enter a round; in the loop's step 1 read "ready tasks" as the ready
   tasks among them. A named task that is already ticked is reported, not
   run. If an asked task is not ready because a task outside those asked
   for is unticked, say which and stop before writing anything for it; do
   not widen the run yourself. The run ends when every asked task is
   ticked, or when none of them can be taken.
5. **Dispatches.** Dispatch the `implement` stage's agent and each reviewer
   as the subagent type worked out in check 1, filling the template in
   `loop.md`, "Dispatch templates" (TS-23.16), and nothing else about the
   task. Pass model and effort as hosts.md says: on Claude the family alias as `model` and
   the profile effort as `effort`, both explicitly ("Claude dispatch identity"), on Codex the pinned full ID (TS-24.4). A resumed worker also gets the "Resume" note.
6. **Session audit.** Before each dispatch or driver step, and before each
   implementation, review or check dispatch write that dispatch's start
   record (TS-7.6), follow the invocation and immutable observation rules in
   `${CLAUDE_PLUGIN_ROOT}/references/task-record.md` (PRD-R35, TS-7.5).
   Include audit coverage in final checks; missing metadata does not prevent
   continuation. For a completed packet with an evidenced omitted pre-render
   start, follow that reference’s independent verification and disclosure
   procedure before continuation; report the unrecoverable violation and gap.
7. **Models in the record.** Every log line names a model by its full ID,
   for example `claude-sonnet-5-5`, never an alias as the actor model. A
   dispatched step's result field carries the host qualifiers; for driver and
   dispatched-agent provenance, use the host reference; never infer an observation from a configured value. The mode field of every line is `skill`.
8. **Gaps.** Where the loop or the task record reference says to record a
   gap, write the entry yourself to `gaps.md` in the project directory, in
   the entry form of `${CLAUDE_PLUGIN_ROOT}/skills/gap/SKILL.md`, which you
   read for that form only. A driver invokes no skill (TS-12, TS-26.5);
   `/planar:gap` remains the operator's way to add an entry.
9. **Everything else is the loop's.** Each of these is defined in full at
   the place named; go there when you reach it and do exactly that. This
   skill adds only section 5.

   | When | Where it is defined |
   | --- | --- |
   | Which checks run on an attempt; a failed check | loop reference, step 7, then step 14 |
   | Changes requested; the revision limit; the stall guard | loop reference, step 14 |
   | A reviewer's open question; a blocked task | loop reference, step 15, and the escalation reference |
   | A task in flight, or an interrupted approval | task record reference, "Resume"; loop reference, "At the start of every run" and step 2 |
   | A stop instruction | loop reference, "Stop point" |
   | The last asked task is ticked | loop reference, step 1 once more: when every task of the project is ticked it leads to "After the last task", the final check |
10. **Under `driver: orchestrator`.** Do not reconcile or correct any record
    yourself: only the orchestrator writes `record.md`, apart from the
    `answered` line of section 5. Read the task records only to find asked
    tasks in `question` or `blocked` with no `answered` line after it, and if
    there is one, handle any operator answer given in advance as section 5
    says. Otherwise dispatch a fresh orchestrator on the resolved driver model
    and effort using the selected host's contract: on Claude Code use the
    registered subagent type `planar:orchestrator`; on Codex load and deliver
    the complete bundled `agents/orchestrator.md` instructions to a fresh,
    separate context as the host reference requires. Preserve the role's
    restrictions and output ownership, and stop if the host cannot honour
    them or the required pins. Give it only the orchestrator template of
    `loop.md`, "Dispatch templates", filled in, with the plugin root path. On a
    restart it handles pending escalations before forming a round, as the
    loop reference says. It takes the tasks of its round through their steps
    and returns after an approval or at any stop, with the task IDs finished
    and any task waiting for the operator (TS-19.12, TS-9.1). Then:
    - if a task waits for the operator, or the orchestrator returned with the
      question of a flagged task (`loop.md`, step 1 item 4), ask it in section
      5 and act on the answer; or if the approval return names a flagged task
      and its answer: on yes, after that task's approval and commit start the
      new run from section 2, with a new heading, a fresh freeze and a fresh
      allowance; on no, stop for the operator after that task;
    - otherwise, if asked tasks remain unticked and the stop instruction
      does not end the run, dispatch a fresh orchestrator the same way, with
      the same resolved autonomy values, run start time and frozen run
      configuration;
    - otherwise the run has ended: go to section 6.

    Before dispatching each orchestrator, write a new numbered
    `reviews/cleanup-<run-id>-<sequence>.md` ownership entry for it, and after
    it returns a supplement with its outcome, never an edit, as the lifecycle
    reference's "Record the outcome" says (TS-19.11).

    On the dedicated route follow `loop.md`, "The dedicated route". Before the first orchestrator, reconcile an open orchestrator entry and close stale stop requests. Before each dispatch, write the `reviews/run-status.md` entry naming the orchestrator's invocation, the time, the run and the task IDs. Dispatch in the background as the host's form says, read and record the child version as `hosts.md` says (a version other than `v2` stops the orchestrator by a stop request, never an interrupt), give the pre-yield report and end the turn. On the next turn reconcile before any successor (an entry whose orchestrator the host does not list live and whose last turn has no terminal event needs the operator's confirmation, TS-24.5), and while a stop request is open dispatch no successor.

    Dispatch the orchestrator and nothing else yourself; it dispatches the
    planner, mapper, worker and reviewers. A log line of a step the
    orchestrator does names it as the actor, with its configured model and effort, qualified as the host reference requires.

Follow the communication and last-observation contract in
`${CLAUDE_PLUGIN_ROOT}/references/lifecycle.md` (TS-9.6, LAY-3.25). Before
dispatch state the bounded milestone, owner and input need; relay observed
transitions while this parent turn is active. On an approval return,
continue authorized work by dispatching the next orchestrator; report continuation
only after observing a live successor. Reconcile the snapshot with live host
state on resume. Before ending this turn report the actual state, next owner
and action, pending acceptance and cleanup. Host support may not provide a
post-turn notification; do not promise one without an established mechanism.

## 5. When the run needs the operator, or reaches a stop point

Read `${CLAUDE_PLUGIN_ROOT}/references/escalation.md` and follow it for
autonomy, the allowance and the decisions that always need the operator.
Each operator start or restart of `run` has a fresh allowance, the request's or
the settings' (TS-20.7); count this run's `D-` entries other than a decision to
stop across all rounds. With autonomy on, the driver dispatches the profile's
decider for each eligible escalation, as the escalation reference says. A
decision to stop, an exhausted allowance, a second stall (except the
documentation-wording and map-coverage stalls of TS-20.10) or a never-delegated
decision goes to the operator, and so do the plan-length question (TS-18.7) and
the configuration question (TS-19.13). A return to the operator does not end
the run when you, in the same reply in which you record the answer, dispatch a
fresh driver or, under `driver: session`, continue the loop yourself; a new
invocation of `run` by the operator is a new run.

**A question or a blocked task.** First do what the loop's step 15 says:
the `question` or `blocked` line is in the record, and every other task of
the round has finished its steps. Then:

1. If the operator gave an answer in advance for this very question (section
   1), take it as the operator's answer, word for word, and go to item 3.
   Never use one for a different question, and never answer for the
   operator yourself.
2. Otherwise stop: end your reply with the report of section 6, and after
   it:
   - the task ID and its title;
   - for a question: the question in full, as the review or the plan has
     it, with the section it cites and the file it is in;
   - for a blocked task: the reason in full, as its `blocked` line has
     it, the attempts made, and the checks file or review that holds the
     detail;
   - what you need: for a question, the answer; for a blocked task, what
     to do with it, asked as a question ("What should be done with
     T-003?") with the choices: allow one more attempt, change the task
     or the spec first, or leave it blocked.
3. When the operator answers, in this session or a later one, append the
   `answered` line to the task's record: what was asked and where (the
   review file and its question, `plan.md`, or the `blocked` line), the
   answer or decision in the operator's words, and where it is recorded
   (the spec that owns the cited section, or this record only). An answer that
   sets a stop condition is recorded with its scope and expiry; when it states
   neither, say in the same reply that it covers this task until the end of
   this run (TS-20.10). For a configuration question asked during the run, also append the answer after the last line of `decisions.md` as
   `loop.md`, step 1 item 4, gives it, in one quoted heredoc with the time from `date -u` (TS-7.9). Then go on in the
   same reply. Under `driver: session`, return to the loop
   reference's "At the start of every run", which seals an answer that
   cites a spec section before the digests are compared again, and
   continue the rounds from step 1; write to a spec only there. Under
   `driver: orchestrator`, go to item 10 of section 4 and dispatch a fresh
   orchestrator, which does that sealing and the rounds, with the same run
   start time and allowance and no new run heading. If the decision is to leave a task blocked, drive
   the other asked tasks and report this one as pending. If the operator
   allows one more attempt, it runs on the next rung of the ladder when
   there is one, and otherwise on the same rung.

**A stop point.** Complete the named step in full, with its file and its
log line, or the round; do no step after it, not even the next one of the
same round; then end with the report of section 6. Add: the task, the step
you stopped after, and that asking to continue the project resumes from
the records. Ask the operator nothing. A stop instruction holds for this
run only and is written nowhere.

## 6. Report to the operator

When the run ends, for whatever reason, your final reply states:

- each task ticked in this run, and each asked task that was already ticked;
- each commit made: its short hash, its task and the branch it is on; or
  that nothing was committed because the policy's `commit` rule is `none`;
- anything left pending: each asked task not ticked, with its `state` from
  its record and the reason (changes requested, a question, blocked, not
  ready), and any question waiting for the operator, asked in full;
- where the work is: the working tree and its branch, and that nothing was
  pushed or merged;
- for each task driven in this run, the number of attempts made, from its
  record;
- the final check's result when it ran: every check passed, or each check
  that failed, with its task; and each gap entry recorded in this run;
- the `D-` entries made in this run and any amendments they sealed, with the
  `reviews/spec-check-<n>.md` report of each decider amendment checked in this
  run;
- each discovery or change request recorded in this run, with the task it was
  recorded on, and that the operator runs `/planar:amend` for it (TS-26.5);
- when the run stopped for the operator, or the ticked tasks in `tasks.md` exceed the `approved tasks:` count of the newest `reviews/introspect-<n>.md` (0 if none) by ten or more, that the operator may run `/planar:introspect`; never run it (TS-27.1);
- whatever else the loop reference or the escalation reference says to
  report at the end of a run.

Take all of it from the task list, the records and `git log`, not from
memory.
