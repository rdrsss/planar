# Methodology

This document describes how work is done with Planar. It is written for
people and is kept in step with the system: when the method changes, this
document changes with it.

> **Status.** The plugin contains instructions for this method. The Claude
> scenarios have passed in the checks of the tasks that own them: the
> skill-mode loop under `minimal`; the planner, mapper, worker ladder, two
> reviewers and the hand-back to the operator under `basic`; autonomy with the
> decider; parallel rounds, including tasks held back for overlapping files
> and a stray change that is recorded and removed; workflow mode producing the
> same files as skill mode, under `minimal` and `basic`; a workflow-mode run
> stopped after a step and continued in skill mode; and the fall-back to skill
> mode when workflows are disabled. Codex installation and explicit skill
> invocation and one tracked minimal task loop have bounded verification. A
> fresh installed Codex session resumed a task at its first check after worker
> completion. A separate read-only session verified the selected packet and
> completed check. Four bounded live cross-host handoff rows are accepted, in
> both directions (deliberate stop and SIGKILL). T-046 closes Part B and Part
> C's four cross-host handoff rows (Claude to Codex and Codex to Claude;
> deliberate stop and SIGKILL), with the TS-25.2 host-transition proof and the
> local TS-25.5 report. Open: full cross-vendor TEST-S71 acceptance, deferred
> under TS-25.5; the Claude-to-Codex reviewer-verdict cell, which belongs to
> T-057 and is not shown; multi-session behavior, which is not claimed. The
> facts and limits are in `evals/planar/README.md`, "Cross-host handoff".
> Still pending: automatic Codex skill activation and complete plaintext
> role-prompt delivery, and an acceptance run of the final checks over all
> tasks.

For the parts the method uses, see [architecture.md](architecture.md).

The Codex minimal loop
uses a selected non-Astra driver, a pinned worker, independent checks and a
separate pinned reviewer. Configured model and effort are recorded separately
from host observations; unavailable observations are recorded as such, never
guessed. See [the host contract](../plugins/planar/references/hosts.md) for the tested
surfaces, restrictions and remaining acceptance work. Richer Codex profiles
remain deferred. Skills select the host first and stop before project writes
when the required Codex capability cannot be honoured. Codex skills read the
host contract relative to their discovered installed location; the contract
resolves bundled links from the package root. Each bundled role's complete
instructions and bounded inputs go to a fresh context, with its write and
review restrictions preserved. The installed Planar skill and bundled
reference reads were observed in an isolated Codex 0.169.0 run. A separate
tracked task verified that the configured worker, independent check and
fresh configured reviewer produced complete artifacts before approval.
The retained parent run ended with an error after it wrote the approval
and tick. Native dispatch requests establish configured pins, while the
backend model and effort remained unavailable. See the
[installation status](../README.md#installation-and-status) and host contract
for the tested procedure and limits.

## The idea

Long-running work fails when the understanding of it lives in one
conversation. Planar moves that understanding into Markdown specs, then
executes the work in small tasks. Each task is done by a worker that sees
only what the specs give it, and judged by a reviewer that did not write it.

The method has two phases:

1. **Specs.** Agree what is being built, in writing, before building it.
2. **Execution.** Build it one task at a time, with independent review.

```mermaid
flowchart TD
    A[Operator states the work] --> B[Gather context]
    B --> C[Draft the five specs]
    C --> D[Check IDs, citations and traceability]
    D --> E{Spec reviewers}
    E -- request changes --> C
    E -- approve --> F{Operator}
    F -- changes --> C
    F -- approve --> G[Pick next task]
    G --> H[Render worker packet]
    H --> I[Worker implements]
    I --> J[Checks run independently]
    J -- pending --> P[Preserve results and resume outstanding checks]
    P --> J
    J -- all results available, a check fails --> H
    J -- pass --> K[Render reviewer packet]
    K --> L{Reviewer}
    L -- request changes --> H
    L -- open question --> Q[Ask operator]
    Q --> H
    L -- approve --> M[Tick the task]
    M --> N{Tasks left?}
    N -- yes --> G
    N -- no --> O[Report to operator]
```

## Roles

- **Operator.** The person directing the work. Answers open questions,
  approves the specs and decides what merges.
- **Session.** The host session the operator is talking to. Runs the
  skills and reports. Under the minimal profile it also drives the loop. On
  the Codex dedicated route it is the parent: it dispatches the orchestrator
  and no execution role, and stays free to take operator turns.
- **Orchestrator.** An agent that drives the loop and keeps the task
  records, under the basic profiles (refused in skill mode on Claude Code's
  interactive CLI, where no dispatch blocks). On the Codex dedicated route it also
  reads `reviews/stop-request.md` before each dispatch and before it approves
  a task, and on an open request for its run makes no dispatch and approves no
  task.
- **Spec checker** and **spec reviewer.** Agents that check and judge a spec
  set before the operator is asked to approve it.
- **Planner** and **mapper.** Agents that write each task's plan and symbol
  map, under the basic profiles, which hand the loop to the orchestrator and
  so are refused in skill mode on Claude Code's interactive CLI.
- **Worker.** An agent that implements one task.
- **Reviewer.** An agent that judges one task's result.
- **Process auditor.** An agent that, when the operator asks for a process
  introspection, audits a span of session logs against the plugin's contracts
  and reports findings. It changes nothing but its report.
- **Auditor.** An agent that audits records, evidence or a finished run
  against the plugin's contracts, outside the task loop, and writes one report.
- **Gate reviewer.** An agent that reviews an eval gate or a release before a
  live run or a publication, for whether the run is safe to start and whether it
  would pass, replaying retained evidence first. It also holds a task's design
  gate. A gated live eval run or a design gate starts its next step only after
  the gate's report exists and approves it, and every brief to a gate reviewer,
  reviewer or auditor names as existing only files checked in the same turn.
  Every gate review carries the accepted points forward, and a script, driver
  or kit reaches its gate only with run stub tests named in the request.
- **Decider.** An agent that takes the operator's decisions in an
  autonomous run, within limits.

No role approves its own work. Whoever drives the loop does not review, the
worker does not approve, and no reviewer makes the fixes it asks for.

## Phase 1: specs

### 1. Name the project

The work gets a project name and a directory. The name is derived from
context unless settings or the operator say otherwise. The operator is told
the name before anything is written, and is asked what to do if it is
already taken.

### 2. Gather context

Before drafting, the draft skill, in the operator's session, collects what
the specs will cite: the relevant code, existing documents and what the
operator has said, and writes it to `context.md`. Specs make claims, and
claims need sources.

### 3. Draft the five specs

The specs are drafted in order, each building on the last:

1. **PRD**: what is wanted and why, with acceptance scenarios in Gherkin.
2. **Tech spec**: how it will be built.
3. **Layout**: the files and directories involved.
4. **Testing spec**: how each requirement is checked.
5. **Tasks**: ordered units of work, each small enough for one worker.

While drafting:

- give every referable section a stable ID;
- cite a source for every factual claim, or mark it as an assumption;
- write down open questions instead of guessing, and record the operator's
  answers with the date;
- when a task's `cites` or `checks` change, or the order of work is decided,
  re-derive that task's `touches` and `after` in the same edit, and update both
  dependency graphs; the change-log entry names what was re-derived.

### 4. Check IDs, citations and traceability

Before review, a check confirms that:

- every section ID is unique;
- no existing ID has changed or disappeared without being marked withdrawn;
- every citation resolves to a real section, file or decision;
- every requirement is built by a task and tested by a check, or says why
  not; every task cites what it implements; every check is used.

An ID counts as defined where it starts a heading, a bullet (a task entry
included), a scenario tag in the testing spec, or a row of its own file's entry
table; a coverage row or a cross-reference row only cites it.

A withdrawn ID keeps a one-line stub in its file; a withdrawn ID with no stub
fails the check. A spec set that fails this check does not go to review.

Counting 300 IDs by eye is unreliable, so the checker saves the script it
counts with, at `reviews/spec-check-<n>-script.<ext>`, and the report carries
that script and its whole output, copied in by one shell command, not retyped.
Before it accepts a pass, the `check` skill confirms that the script in the
report is byte-identical to the saved file, then runs the saved script again
and requires the same output, all before it updates the ID index, since the
script reads the index and the update would change what it prints. The `review`
skill confirms the script too, and runs it again only when the index names an
earlier report; when the index already names this one, it relies on the
`check` skill's run, which the check status in `project.yaml` records. A
missing script, a mismatch or a differing re-run leaves the index and status
unchanged and no reviewer is dispatched.

### 5. Spec review

Separate spec-review agents read the set adversarially. The project's
profile says how many there are and what each looks at. There are three
standard focuses:

| Focus | Looks for |
| --- | --- |
| Intent | Each thing the operator asked for, matched to the sections that carry it out, or reported as a gap. Also anything specified that nobody asked for, and questions that should have been asked. |
| Consistency | Places where the specs disagree, requirements nothing implements, parts no task builds, and checks that could not actually fail. Also the specs against the task list: for an amended set, each changed section against the open task that builds it, and a changed section that no open task builds and nothing accounts for is a blocker. |
| Feasibility | Steps that cannot be done as written, and claims about the platform or codebase that need to be tried first. A run note, a brief or a chat is not a source for a claim until a probe settles it; until then it is a spike, and an unsettled spike that an open task depends on blocks approval. |

The minimal profile uses one reviewer for all three; the basic profile uses
one each. A project can add lenses for what its work touches: API and
interfaces, security, and stored data and migration.

Each reviewer writes its own report and returns approve or request changes.
If any asks for changes, the set goes back to drafting. No reviewer
rewrites the specs. On later rounds a reviewer that has an earlier report
first says which of its earlier findings are closed, then looks only at what
changed since, by time; a reviewer new to the set reviews all of it.

### 6. Operator approval

Only after every spec reviewer approves is the operator asked to approve.
Execution does not start without both.

## Phase 2: execution

By default the work is done in a git worktree for the project, on its own
branch. A policy can instead select the repository checkout and can leave
changes uncommitted. Which stages run depends on the
project's **profile**. The steps below are the ones every profile has; the
basic profiles add two before them:

- **Plan.** After approval, a planner writes an implementation plan for
  every task that has none. A plan is refreshed later if the files it names
  have changed. If the planner finds a task cannot be done as specified, it
  says so before any coding starts. Once the question is answered, the task
  is planned again, for that task only, and the planner is given the answer.
  A plan that passes 1,000 lines goes to the operator before the task's next
  design review, map or worker, as a question whether the scope stands or is
  split or reduced; the decider never answers it. When the task or the
  operator asks for one, a design gate, a review of the plan by the gate
  reviewer, comes before the task's first map. Its reports carry forward the
  points already accepted and reopen one only as a marked repeat, so the gate
  converges. A gate with four non-approving reviews and no stall goes to the
  operator.
- **Map.** Before a task is coded, a mapper writes its symbol map: what to
  change, where new code goes and what to imitate. The worker may change
  only what the map names. From the second attempt the mapper is given a
  hunk table of the task's change so far and accounts for every hunk, in a
  second map in the same attempt if the first missed one; it also checks its
  map against the earlier reviews. After a failed check caused by one of the
  checker's own rules, the map names the kind of rule and lists every rule of
  that kind, and the attempt fixes them together. When a map says a task
  needs no change, no worker or reviewer is dispatched: the checks run, and
  if they pass the task is approved with nothing to commit.

Tasks are taken from the task list in order. Under a parallel profile, all
the tasks that are ready and touch different files are coded at the same
time, then checked and reviewed. A changed path outside the `touches` of
every task with uncommitted work is an unattributed change. The driver shows
it to the reviewers, records it in each task of the round and removes or
restores it, and the round's tasks are then judged as usual; only if it cannot
be removed does the round go to the operator. For each task:

### 1. Render the worker packet

The packet holds the task, the spec sections it cites, the files it may
touch and the checks it must pass. It is written so that a worker with no
other context can do the task.

### 2. The worker implements

The worker makes the change and returns it. It does not mark the task done
and does not approve its own work.

### 3. The checks are run independently

The checks named in the testing spec for this task are run, cheapest first
(command checks, then scenario checks, then live rows that spend a
subscription account's allowance), by someone other than the worker: whoever drives the loop in skill mode, a check-runner agent
in workflow mode. The worker's own report of the results is not used. When
the last task is approved, the same runner runs every task's command checks
once more on the finished work; in workflow mode the check runner returns
those results and the orchestrator writes the report.

When a required check is unavailable, the runner preserves obtained results
and pending entries in an immutable batch. The task stays at the checks
boundary, even if another check failed. On resume, the runner retains completed
results and runs the outstanding checks; the aggregate is written when all
required results are available. Only then does a failed check send the task
back to a worker without review. In a parallel round a failed check is first
run once more when the other tasks of the round have settled, because a
sibling's unfinished change can make it fail; only a second failure counts.
The same pending boundary applies to that rerun.

### 4. Render the reviewer packet

This packet holds the task, the cited spec sections, the diff and the check
results from that independent run.

### 5. The reviewer judges

Each reviewer returns one verdict, with findings that cite spec sections. A
profile may have several reviewers looking at different things; if any of
them asks for changes, the task goes back. When the only requests for change
came from the correctness reviewer, the next attempt is judged by one
reviewer on that binding instead of all of them.

| Verdict | What happens next |
| --- | --- |
| Approve | The task's checkbox is ticked in the task list and, under the default policy, the change is committed. |
| Request changes | The task goes back to a worker with the findings, on a stronger model if the profile has one. There is no limit on rounds by default, but if the same finding is raised on two attempts running, the loop stops and escalates. |
| Open question | The operator is asked (or the decider, in an autonomous run), the answer is recorded in the task record (and in the spec too, when it settles a point a spec section covers), and the task continues. |

The commit follows the repository's own rules. A host or system reminder that
asks for attribution, such as a `Co-Authored-By` trailer, never overrides them
(TS-23.15).

### Recording as you go

Every step above is written to the task's own record as it happens: the
packets, each attempt, the check results and each verdict. The task list is
touched only once, when the task is approved. Every time in a record is UTC,
read from the clock in the command that writes it. Every date the spec skills
and spec agents write in the project's files, the change log, decisions, gap
entries, report dates, the `ids.md` date line and the dates in `project.yaml`
among them, is read from the UTC clock in the command that writes it, never
typed. A dispatch's start and
return lines state the model and effort actually passed, and every start
is closed by a completion or an abandonment. A check that did not pass is
recorded as `failed`, and one that did not run as `not run` with its reason
(TS-7.9 to TS-7.11, TS-8.14).

## Seeing dependencies

Every task list includes a complete Mermaid flowchart derived from task entries:
each task, including isolated tasks, has a label with its ID and current title,
and each `after` dependency is an arrow from prerequisite to dependent. The
entries are authoritative. Complete-graph titles omit inline code backticks
and normalize whitespace for mechanical comparison. Authors create the graph
with the tasks and update it in the same edit as task or dependency changes,
including label changes for renamed tasks. Large graphs can be grouped or split with explicit boundary IDs;
a labelled subset overview may use shorter titles and accompany, but cannot
replace, the complete graph. Subset overviews are excluded from complete-graph
checks. An empty list says no tasks are defined. The graph carries no execution
state. The spec checker compares its nodes and edges to the entries and rejects
drift, unknown or self dependencies and cycles before review.

Alongside the graph, explain potential parallel paths and shared files or
directory overlaps that constrain them. Shared paths do not add dependency
arrows. Independent paths alone do not authorize dispatch: readiness, profile
concurrency and file ownership determine each round.

## Stopping and resuming

Sessions can stop at any step, including after a usage limit, cancellation,
crash, connectivity failure or deliberate stop. Before a replacement run,
the operator confirms the previous driver and all its children have stopped;
an explicit confirmation already given is sufficient, but a bare "continue"
is not one. Without it, the driver dispatches and writes nothing and asks
once. If the records change before its first write, the previous driver is
still running, and it stops. A parent reaching its limit alone does not
establish that its children stopped.

A fresh session can continue with the project location and request. It reads
specs, task records, packets, artifacts and Git state, verifies the approval
digests, working tree, profile and attribution, and explains the recovered
task, attempt, completed steps, next step and blockers before dispatch. It
needs no old conversation, handoff summary, provider cache or source-vendor
model call. It also runs no command of the source host's CLI, not even its
version command, and takes the source host's CLI version from the records.
Missing evidence, changed digests, an unrelated tree or ambiguous
changes stop recovery rather than being guessed. Ambiguous changes are the
unattributed changes of the loop reference (paths the replicate step wrote are
attributed); they are checked in whichever working tree the run uses and put to
the operator before any record, run heading, gap, `decisions.md` or
`reviews/run-status.md` write, and the stop resets, restores and deletes no
file. The stop says one fixed sentence: "The working tree has changes no task
accounts for: `<paths>`. Nothing was run; say how to treat them." Like any
refusal of the run's opening checks, it writes nothing.

Each new step starts with an invocation recorded before work. The driver adds
immutable sourced observations for acceptance, completion or interruption and
later locator discoveries. Each implementation, review and check dispatch gets
its own start record, whose path the dispatch gives; packets carry no
invocation and are shared by reviewers and retries. Each packet render, and the
finishing of an interrupted approval or commit in a new session, is a driver
step with its own start record too; the final check and start-of-run
reconciliation get none. On Claude the log keeps the
full model ID either way. The Agent tool is given the family alias, so skill
mode records the alias as dispatched, while the workflow's `agent()` takes the
full model ID, so workflow mode records the full ID. The effort is passed as
the Agent tool's `effort` parameter, and a contradicting host
observation goes to the operator, whose answer resumes the same attempt. Native IDs and collaboration names are distinct;
unavailable or unverifiable locators remain audit gaps. Final checks report
linked and unlinked invocations and unresolved locators. Recovery uses durable
project evidence, independently of provider transcripts.

Changing host re-renders no packet. A retried worker or reviewer is given the
same selected packet, which keeps the configuration of the dispatch it was
rendered for; the new host and model go in the retry's own start record and log
line. A new attempt starts at the map step, or at the packet render when the
profile has no map stage, and never goes back to planning.

A completed worker report leads to checks without repeating the worker. An
installed Codex session demonstrated this transition on a restored scratch
candidate using the prior task records and attributable uncommitted change.
The driver reads the complete selected packet before resuming any stage and
preserves applicable completed checks. A partial worker is restarted with the
same packet and a note about partial changes. An unfinished check or review is
rerun, retaining completed independent results for the same candidate. Pending
check batches retain their completed results. The driver reconciles a
completed file with a stale log and finishes interrupted approval or commit
bookkeeping without duplicates. Past evidence, verdicts, attempts and revision
limits survive a host change. A compatible profile change affects future
dispatches. A change is compatible when the stages, reviewer focuses and
limits stay the same and only the host bindings differ; swapping a substituted
test agent for the real agent, or back, also counts, and is recorded as a
change of the reviewer's identity, with a review in progress run again. An
incompatible one blocks the affected dispatch, and clears no
revision or stall limit and does not unblock a blocked task. The run skill
keeps its re-read rule and stop pointer in its first 2048 bytes. Codex was seen
to cut a long skill at about 8 KB in T-057, and codex-cli 0.172.0 injected
36,000 bytes whole in T-067's measure, so the placement stays as a precaution.
A required check
on an unavailable source host stays pending and blocks approval. Live
cross-host recovery is accepted for four bounded rows, one credited execution
each. T-046 closes Part B and Part C's four cross-host handoff rows (Claude to
Codex and Codex to Claude; deliberate stop and SIGKILL), with the TS-25.2
host-transition proof and the local TS-25.5 report. Open: full cross-vendor
TEST-S71 acceptance, deferred under TS-25.5; the Claude-to-Codex
reviewer-verdict cell, which belongs to T-057 and is not shown; multi-session
behavior, which is not claimed. See `evals/planar/README.md`, "Cross-host
handoff", for the facts and limits.

## Changing a spec after approval

Approval is of the exact text, apart from ticking tasks off. If any spec
changes afterwards, the run stops. The edit comes first, then the ID and
citation check, and the operator is then asked to either sign off a small
amendment, such as a typo, or send a changed requirement back through spec
review. An amendment that changes a task's `cites` or `checks`, or decides the
order of work, re-derives that task's `touches` and `after` in the same edit and
updates both dependency graphs. The check records its report in the spec
set's check status on a pass, even for an approved set, whose status it leaves
as `approved`.

An answer the operator gives to a question during a run is its own
sign-off: it is written into the spec and the task record, and the run
continues. In an autonomous run the decider can answer questions raised
during the run and adjust task entries, which are checked before they are
sealed, but never answers a spec's open question or changes requirements, and
the operator is shown each one.

## Autonomous runs

By default a run stops whenever a decision is the operator's. If the
operator asks for an autonomous run, a decider agent takes those decisions
instead, up to a set number per run, and records each with its reasoning, one
decision per entry. The operator may give an allowance in the request that
starts the run; it replaces the configured number for that run only and the
settings file is left alone, and a decision to stop does not count against
it. The decider never approves a spec set, pushes, merges or changes settings.
Before a run that is to take every task to the end, a readiness pass asks in
one question for whatever the tasks need from outside the project, lists any
installed host tool that differs from the version a task's checks pin (a
session receiving a host handoff compares only its own host's tool and reports
the source host's version as read from the records, not checked), and
flags a task that would change the profile the run was frozen on, and records the answer under the run heading. An answer
that sets a stop condition is recorded with its scope and expiry, by default
that task until the end of the run. A stall over documentation wording or map
coverage alone still goes to the decider. Dispatch prompts are filled in from
fixed templates. The question after a gate's fourth non-approving review always goes to the
operator. At the end of the run the operator is shown what was decided.

## Skill mode and workflow mode

The execution loop can be run by Planar's own orchestration skill or by a
Claude Code dynamic workflow. Codex is scoped to the minimal skill-mode
profile, which runs through the dedicated orchestrator route when its driver is
`orchestrator`; workflow mode, richer profiles and autonomy are deferred there. The
instructions specify the same steps, packets, agents and records in both, and
both read the same profile. Skill mode is the default.

In workflow mode the run skill starts the saved workflow `planar:run-loop`,
whose script asks the orchestrator agent for the next step, makes the
dispatches it names (in parallel when there are several), hands their results
back, holds no order of steps and writes nothing. The orchestrator decides each
step from the loop reference, does every bookkeeping step and is the only
writer of task records, packets and checkboxes. Under autonomy it dispatches
the decider and the in-run spec check itself. A stop instruction ends the run
at the reply that completes the named step, and a failed call is an
incomplete step that is resumed from the records. Workflow mode is used only
when the session has the Workflow tool and `CLAUDE_CODE_DISABLE_WORKFLOWS` is
not set; otherwise the run uses skill mode and says so.

The Claude scenarios have passed for both modes: the same files under
`minimal` and `basic`, a workflow-mode run stopped after a step and continued
in skill mode, and the fall-back when workflows are disabled.

## Replication

If replication is turned on for the project, its Planar files are copied into
the repository: first when the operator approves the spec set, then again
after a sign-off, after a sealed in-run amendment and each time a task
completes. It is off unless the operator turns it on.

## Resource lifecycle

The driver records ownership and intended lifetime before creating run
resources, and preserves results and audit evidence before retiring children.
It reconciles owned resources on resume and at boundaries, including failures
and cancellations, and reports retained, unsupported or failed cleanup as
well as releases. It protects user changes and sole evidence. The
[lifecycle reference](../plugins/planar/references/lifecycle.md) defines the
rules and their host capability limits (TS-19.9).

## Progress and stops

Before dispatch the driver names the next bounded milestone, its owner and
any needed input. While a parent turn is active it reports observed progress,
failures and stops, including the next boundary. A coordinator returns its
result and evidence to its parent; an approval return lets the session start
the next orchestrator. Planned work alone does not mean an actor is still
running. The final report identifies who actually continues, or why work has
stopped, plus pending acceptance and cleanup.

The replaceable `reviews/run-status.md` records the last observation and its
clock and identity sources, evidence, next action, input and owner, and pending
checks and cleanup. It is a convenience, not live status; on resume the driver
checks the host and task records. Unknown observations stay unknown. The host
may not deliver an unsolicited update after the turn ends, and an unexpected
termination may prevent a final report. No background watcher is implied; the one exception is the watchdog around a long shell step, which lives only as long as that step. See
the [lifecycle reference](../plugins/planar/references/lifecycle.md) (TS-9.6).

A driver does not end its turn while work is outstanding. Only a session
driver may end its turn, and only to await the host's completion notice of a
dispatch already recorded as started, after recording that wait. A dispatched
orchestrator waits through a dispatch that blocks until the agent returns, as
the [host reference](../plugins/planar/references/hosts.md) records per
surface (a foreground dispatch on headless `claude -p`, measured on 2.1.331;
`wait_agent` on Codex). On Claude Code's interactive CLI no dispatch blocks, so
the [run skill](../plugins/planar/skills/run/SKILL.md), "Check 1. The
profile", refuses a skill-mode run whose profile sets `driver: orchestrator`
there. A completion notice never outranks the task records: a `failed` notice
for an agent whose result the records hold changes nothing, and a run moved by
"Move to background and exit" is found with `claude agents --json --all` and
reopened with `claude attach <id>` (TS-7.8). A dispatch outside any task
is entered in `reviews/run-status.md` first, and the snapshot keeps that entry
until the dispatch is reconciled. A driver never waits by polling, except by
the one idiom the [host reference](../plugins/planar/references/hosts.md)
names for work that is not a dispatch (TS-9.8).

Every actor of a run runs a shell step that may last longer than a few minutes
through the watchdog script, declaring its kind. A `work` step is meant to make
progress and is killed when neither its output nor its process tree's CPU time
has grown for its idle limit (300 seconds unless the caller gives one), or at its
hard limit. A `wait` step is meant to wait on a named process, log or file, and
silence never kills it: it is killed only at an explicit hard deadline, and
otherwise a target that shows no life is flagged and reported. A step with no
declared kind is only reported. The idle check and a kill cover the step's whole
process tree, found by parent links, with descendants that started their own
session included. The CPU time of descendants that have exited counts as
progress. A `work` step whose CPU time cannot be read is never killed at its
idle limit, and is reported as unmeasured, not stale. The script
writes a heartbeat file in the project's scratch directory, rewritten only by
the step's own progress, so a fresh heartbeat proves the step and not a watcher
is alive. The driver reads the heartbeat files at the points it already wakes at
(a completion notice, before a dispatch, the start of a run) and treats a stale
one as an interruption to report and reconcile, never as a kill of its own.
A heartbeat that no task or run entry accounts for, such as one left by an
interrupted introspection, is reported and removed by the next introspection.
Anything uncertain goes to the driver or the operator as a question. No
monitoring agent runs for ordinary steps. On Claude Code a stop of a dispatched
agent may only be queued, so a replaced agent counts as live until its completion
notice arrives. See the [host reference](../plugins/planar/references/hosts.md),
"Long shell steps" (TS-9.10), and the
[lifecycle reference](../plugins/planar/references/lifecycle.md).

On the Codex dedicated route the parent session may yield once it has written
its orchestrator's `reviews/run-status.md` entry and its wait. Before it yields
it reports who continues, the next step and what wakes it; an orchestrator that
returns while the parent is yielded waits for the parent's next turn. The
operator steers by a stop request, a line appended to `reviews/stop-request.md`
that only the session writes. The orchestrator honours it at its next boundary
between dispatches and never interrupts a running one, and the session closes
it as `honoured`, or as `stale` when an earlier run left it open. An amendment
affecting the running project is drafted at any time but applied only at a
stopped boundary, once the orchestrator and its children have stopped.

## Process introspection

The operator can ask for a process introspection of a run, a date range or the
time since the last one. It audits how the run went against the plugin's own
contracts, not the work product: briefing, contract adherence, waits, rework,
escalation, cost, test isolation and safety. Nothing starts it automatically;
the run may only suggest it.

A quick introspection sends one process auditor the digest index and the lines
marked as errors, refusals, stops or deviations. A full one splits the agents
into groups and sends one auditor to each, in parallel. The session merges
their reports into one, costliest finding first. Each finding carries its
evidence, impact, whether it was already captured, whether it recurred from
the last introspection, and a proposed route: an amendment, a gap, a practice
or nothing. The operator chooses; the introspection changes no spec, record,
gap or setting.

A small helper condenses the logs into digests and replaces every
credential-shaped string with `[REDACTED]` before writing. It reads only the
sessions that have a line in the span and checks only those, so an older log of
another shape never stops an introspection; it names the sessions it skips, and
it accepts an agent launched with the host's defaults, recording no model for
it. The digests live in project scratch, stay local and are never replicated.

## When the method falls short

Planar has no engine by choice. When a step goes wrong, or goes slowly, in a
way that validation, identities or a database would have prevented, the
driver (the session or the orchestrator) writes the gap down with the evidence: what happened, what it
cost and what would have helped. It does not build the missing tool.

The record of gaps is reviewed after the first release. Tooling is added only
where that record shows it is needed.

## Packet preflight and complete evidence

The driver checks each packet against the current canonical packet reference
before dispatch, records its outcome and packet/candidate hashes, and rechecks
mutable review inputs immediately before dispatch. The review packet includes
the complete base-relative change, including new files, applicable check
definitions and results, ownership and overlap accounts, and full prior
reviews and answers. Missing required content or candidate drift blocks that
dispatch; unavailable optional host observations alone do not. A malformed
completed packet is preserved and replaced through immutable recovery.

When evidence exceeds an output limit, the driver reads sequential bounded
ranges and tracks coverage against the actual file hash, returning to any
truncated ranges. Full historical reviews remain available; unread material
is remaining work. Durable progress supports continuation or resume across
turns. These rules implement TS-8.13 using existing files and shell operations.

## Discoveries and propagation

A driver invokes no skill during a run: it records a discovery or operator
request in the task record and its final report, and the operator then runs
`planar:amend`, the only writer of the change record. Classify it and trace its impact through requirements, coverage, dependency graphs, consumers
and migration. Contract defects can follow a scoped fix and verification without
spec churn. Changed requirements use the existing amendment and approval
routes. Track unresolved work and deferred checks separately; do not claim
propagation complete until its applicable work and verification are resolved.
An unsealed spec edit blocks the next round under the existing approval gate;
once restored, unaffected ready work can proceed independently of an affected
lane that still has unresolved prerequisites.

## Keeping these documents true

`architecture.md` and `methodology.md` describe the system as it is. A change
to how Planar works is not finished until these two documents say the same
thing.
