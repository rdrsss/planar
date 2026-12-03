# Architecture

This document describes how Planar is put together. It is written for people
and is kept in step with the system: when the system changes, this document
changes with it.

> **Status.** The plugin contains the skills, agents, profiles, references and
> workflow described here. The Claude scenarios have passed in the checks of
> the tasks that own them: the skill-mode loop under `minimal`; the planner,
> mapper, worker ladder, two reviewers and the hand-back to the operator under
> `basic`; autonomy with the decider; parallel rounds, including tasks held
> back for overlapping files and a stray change that is recorded and removed;
> workflow mode producing the same files as skill mode, under `minimal` and
> `basic`; a workflow-mode run stopped after a step and continued in skill
> mode; and the fall-back to skill mode when workflows are disabled. Bounded
> Codex installation, explicit installed skill use and one tracked minimal
> task loop are verified. A fresh Codex session resumed a task at its first
> check after worker completion. A separate read-only session verified the
> selected packet and completed check. Four bounded live cross-host handoff
> rows are accepted, in both directions (deliberate stop and SIGKILL). T-046
> closes Part B and Part C's four cross-host handoff rows (Claude to Codex and
> Codex to Claude; deliberate stop and SIGKILL), with the TS-25.2
> host-transition proof and the local TS-25.5 report. Open: full cross-vendor
> TEST-S71 acceptance, deferred under TS-25.5; the Claude-to-Codex
> reviewer-verdict cell, which belongs to T-057 and is not shown;
> multi-session behavior, which is not claimed. The facts and limits are in
> `evals/planar/README.md`, "Cross-host handoff". Still pending: automatic
> Codex skill activation and complete plaintext role-prompt delivery, and an
> acceptance run of the final checks over all tasks.

For how the pieces are used, see [methodology.md](methodology.md).

The TLA+ models of three concurrent protocols and their TLC results are in [formal/README.md](formal/README.md); they are not a standing check.

The Codex host contract and its bounded capability evidence are
summarized in [hosts.md](../plugins/planar/references/hosts.md). The local app-server and
native collaboration probes establish separate primitives, not a complete
Planar integration or cross-host handoff. No engine or shipped runner is
added for this support.

## The short version

Planar packages the same Markdown core for Claude Code and the serial minimal
Codex loop. The plugin has five kinds of parts:

- **Skills** carry the method: how to draft specs, how to check them, how
  to run a task.
- **Agents** do bounded jobs with a fresh context: plan the tasks, implement
  one task, review one result, review one spec set.
- **Profiles** say which stages the work goes through and which agent and
  model does each.
- **References** are the single definition of each format and rule, read
  by skills and agents alike.
- **Markdown files** hold everything that must outlast a session: specs,
  the task list, and a record for each task.

The skills are the commands the operator runs:

- **`/planar:project`** starts a project, or reports the policy, profile and
  next task of an existing one.
- **`/planar:draft`** drafts or revises the specs, one at a time, and records
  answers to open questions.
- **`/planar:check`** runs the ID, citation and traceability check on the
  spec set.
- **`/planar:review`** has the spec set reviewed and takes the operator's
  approval, including for amendments.
- **`/planar:run`** executes an approved project's tasks in rounds and resumes
  an interrupted run.
- **`/planar:gap`** records a step that would have been safer, faster or
  simpler with an engine, a database or a compiled format.
- **`/planar:replicate`** copies a project's files into its repository when
  replication is on; the run and review skills call it.
- **`/planar:amend`** captures a discovery or change request and coordinates
  its propagation through the existing routes.
- **`/planar:introspect`** audits a span of session logs against the plugin's
  contracts with process auditors and reports findings with proposed routes;
  it changes nothing.

There is no engine binary, no database and no compiled format. Planar ships
no scripts, apart from three: one workflow script that makes the dispatches the
orchestrator names and writes nothing, the digest helper of process
introspection, which condenses and redacts session logs into project scratch,
and the watchdog, which runs a long shell step under the limits of its declared
kind and writes a heartbeat file to project scratch. Every step is done by a skill or an agent, and that choice is reviewed once
there is experience to judge it by. An agent may still write a throwaway
script to get a step done.

```mermaid
flowchart LR
    subgraph Plugin["Planar plugin (plugins/planar/)"]
        S[Skills]
        A[Agents]
    end
    subgraph Home["~/.planar/"]
        ST[settings.yaml]
        subgraph P["projects/&lt;project&gt;/"]
            SP[Five specs]
            TL[Task list]
            TR[Task records]
        end
    end
    subgraph Repo["Project repository"]
        C[Code]
        D["docs/planar/&lt;project&gt;/ (optional copy)"]
    end
    O((Operator)) --> S
    S --> A
    S <--> P
    S --> ST
    A <--> P
    A --> C
    P -. replication, off by default .-> D
```

## Where things live

### The plugin

The plugin lives under `plugins/planar/`. Its Claude manifest supports Claude
Code distribution; a portable root `plugin.json` identifies the same
package for Codex. A discovered installed skill bootstraps the host contract
relative to its own directory; subsequent bundled links resolve from the
package root. Codex dispatch loads the complete bundled role instructions into
a fresh context with bounded inputs and required restrictions. An isolated
Codex 0.169.0 run verified explicit invocation of the installed skill and
its bundled host and profile reference reads. The [installation results](../README.md#installation-and-status)
record the exact supported scope. The plugin manifest,
skills, agents, profiles and references are scoped to that directory; future
workflows and example settings belong there too. The manifest keeps the `planar` namespace. The two manifests,
`plugins/planar/plugin.json` and `plugins/planar/.claude-plugin/plugin.json`,
carry the same name, version and description and are changed together.

The repository-level `.claude-plugin/marketplace.json` points to
`./plugins/planar`. The README, repository guidance and this documentation
stay at the repository root, so another plugin can have its own directory
under `plugins/` and manifest namespace. For local development, load the plugin with
`claude --plugin-dir ./plugins/planar` from the repository root.

### The Planar directory

Everything Planar writes for a user goes under `~/.planar/` by default. Setting
`PLANAR_HOME` to an existing directory moves the default home, settings file
included. Settings can also override the projects directory or an individual
project path.

```text
~/.planar/
├── settings.yaml            user settings (optional)
└── projects/
    └── <project>/           one self-contained directory per project
        ├── project.yaml     the project's identity and spec approval status
        ├── context.md       what the operator asked for, sources, decisions
        ├── prd.md
        ├── tech-spec.md
        ├── layout.md
        ├── testing-spec.md
        ├── tasks.md         the task list
        ├── ids.md           every section ID ever issued
        ├── gaps.md          the gap log
        ├── decisions.md     decisions taken for the operator in autonomous runs
        ├── reviews/         spec check reports and their counting scripts, spec review reports, introspection reports
        ├── tasks/
        │   └── <task>/      one directory per task
        │       ├── record.md
        │       └── …        plan, symbol maps, packets, reports, check results, reviews
        ├── scratch/
        │   └── scratch-<purpose>/  local scratch
        └── worktrees/
            └── wt-<project>/  default named git worktree
```

A project is one piece of work, not one repository: a repository can have
many projects. Each has one directory under `projects/`, so a project is
easy to find and the top level stays uncluttered. A project directory is
self-contained: its specs, its task list and its task records are all there.

By default Planar puts nothing in the project's own repository.

### Project names

The `<project>` name is chosen in one of three ways:

| Method | Example | When |
| --- | --- | --- |
| Derived from context | `add-colour-list` | The default. A short slug of the operator's description of the work, or the repository name if that gives nothing better. |
| Tracker key and task | `ABC-123-add-export` | When settings prefer it and the work comes from a tracker issue. |
| Given by the operator | `billing-v2` | Whenever the operator names it. This always wins. |

Planar tells the operator the name before writing anything. If the
repository already has projects, Planar lists them and asks whether to
continue one or start a new one. If the name is already taken, it asks what
to do and offers an example, such as adding a number suffix. It does not
decide for the operator.

### Settings

Settings are read from one user file, `settings.yaml` in the Planar home:
`~/.planar/` by default, or the directory `PLANAR_HOME` names, in which case no
other settings file is read. The file is optional. Without it, the defaults
described in this document apply.

Settings cover:

- where the projects directory is, if not `~/.planar/projects/`; a relative
  projects directory or project path is refused, not resolved against the
  directory a skill runs from;
- the preferred project naming method;
- which orchestration mode and which profile to use;
- whether runs may be autonomous, and how many decisions an autonomous run
  may take for the operator;
- policies;
- per project: its profile, its policy, any extra spec review lenses, and
  replication.

A **policy** is a named set of rules for what is allowed. The first rules
are whether each approved task is committed and where the work is done. The
built-in `default` policy commits each approved task, without pushing, and
does the work in a selected named git worktree on its own branch. Its parent
resolves from project `worktrees_dir`, global `worktrees_dir`, then the project
directory’s `worktrees/`; the default child is `wt-<project>`. Recorded trees,
including legacy `worktree/`, are resumed without an implicit move. A project can name a different policy, for example
one that works in the repository's own checkout. Planar never merges or
pushes; the operator does. A host or system reminder that asks for
attribution, such as a `Co-Authored-By` trailer, never overrides a
repository's own commit rules (TS-23.15).

### Profiles

A **profile** is a YAML file that says how the work is staged: which stages
run, which agent and model does each, how many revision rounds are allowed,
and whether tasks are coded one at a time or in parallel. Policies say what
is allowed; profiles say how the work is done. Profiles exist so that
different ways of working can be tried and compared. Three ship with the
plugin, and an operator can add their own under `~/.planar/profiles/`.

| Profile | What it does |
| --- | --- |
| `minimal` | The session drives. One worker, the checks, one reviewer. One task at a time. |
| `basic` | An orchestrator agent drives. A planner writes a plan for every task first. Before each task a mapper writes a symbol map. Workers start on a small model and move up after a failed review. Two reviewers, one for fit to the spec and one for correctness. |
| `basic-parallel` | As `basic`, with every ready task coded at the same time, provided the tasks touch different files. |

Every task record notes the profile and the model used at each step, so two
runs can be compared afterwards.

Version-2 profiles also bind the check-runner and, under a session driver, the
workflow's orchestrator, which only workflow mode dispatches. A decider binding
is needed only when autonomy can be enabled for the run. Two more bindings,
`audit` and `gate_review`, are for the auditor and the gate reviewer (see
[Agents](#agents)); each is needed only when such a review is asked for, a
missing binding refuses before dispatch, and neither falls back to a
general-purpose agent or another role's binding. The shipped profiles bind both
on Claude only, on the binding of their first task reviewer.

The repository ships an example settings file. A user profile of the same
name replaces the shipped profile. The shared `minimal` profile contains
explicit Claude and Codex model and effort bindings; missing required bindings
block dispatch. A tracked Codex scratch task verified the minimal worker,
independent check and fresh reviewer sequence.

### Recovery and handoff

Task records, numbered artifacts, approved specs and the working tree carry
recovery state across sessions and hosts. The receiving session verifies the
approval, tree, profile and attribution, reconciles complete files with their
logs (a record that disagrees with its files is corrected, and the driver, the
session or the orchestrator, logs the mismatch as a gap itself), and reports
the next unfinished step before dispatch. It requires the previous driver and
children to have stopped, but no old chat or source-vendor model call. It also
runs no command of the source host's CLI, not even its version command
(`codex --version` or `claude --version`), and takes the source host's CLI
version from the records. Without
the operator's statement that they stopped, it dispatches and writes nothing
and asks once; a bare request to continue is not that statement. If the
records change under it before its first write, the previous driver is
still running and it stops. Changed
digests, an unrelated tree or ambiguous changes stop it before any file is
reset, restored or deleted. Ambiguous changes are the unattributed changes of
the loop reference (paths the replicate step wrote are attributed); they are
checked in whichever working tree the run uses and put to the operator before
any record, header, gap, `decisions.md` or `reviews/run-status.md` write. The
stop says one fixed sentence, "The working tree has changes no task accounts
for: `<paths>`. Nothing was run; say how to treat them.", and like every
refusal of the run's opening checks it writes nothing, `run-status.md`
included. A host change re-renders no packet: a retried worker or reviewer gets
the same selected packet, which keeps the configuration of the dispatch it was
rendered for, and the new dispatch's host and binding go in its own start
record and log line. Every driver step of a task, each packet render and the
finishing of an interrupted approval or commit included, gets its own start
record; the final check and start-of-run reconciliation get none. A new
attempt starts at `mapped`, or at `packet-rendered` when the profile has no map
stage, and never re-enters `planned`. Partial work is retained; a
partial worker, check or review is restarted according to its boundary, while
completed applicable evidence and pending check batches are preserved.
Approval and commit bookkeeping is reconciled without duplication. A required
unavailable host check stays pending and blocks approval. A profile switch
affects future dispatches only and must retain required stages; it is
compatible when it has the same stages, reviewer focuses and limits and differs
only in host bindings, and swapping a substituted test agent for the real one
(or back) also counts, recorded as a change of the reviewer's identity with a
review in progress run again. Blocking an incompatible one
clears no revision or stall limit and does not unblock a blocked task. The run
skill keeps its re-read rule and stop pointer in its first 2048 bytes. Codex
was seen to cut a long skill at about 8 KB in T-057, and codex-cli 0.172.0
injected 36,000 bytes whole in T-067's measure, so the placement stays as a
precaution. Live
interrupted handoff is accepted for four bounded rows, one credited execution
each. T-046 closes Part B and Part C's four cross-host handoff rows (Claude to
Codex and Codex to Claude; deliberate stop and SIGKILL), with the TS-25.2
host-transition proof and the local TS-25.5 report. Open: full cross-vendor
TEST-S71 acceptance, deferred under TS-25.5; the Claude-to-Codex
reviewer-verdict cell, which belongs to T-057 and is not shown; multi-session
behavior, which is not claimed. See `evals/planar/README.md`, "Cross-host
handoff", for the facts and limits. A Codex recovery check used a restored Git
candidate with the original commit, product bytes and task history. A fresh
installed session ran the first outstanding check and preserved the worker and
approval records. The selected worker packet stayed unread in that session. A
separate read-only session read the complete packet, verified the retained
check against the same candidate and identified review as the next pending
stage.

### Resource lifecycle

The shared [lifecycle reference](../plugins/planar/references/lifecycle.md)
defines ownership, evidence retention and teardown for both drivers (TS-19.9).
Records and immutable cleanup reports carry outcomes and recovery actions;
they are Markdown bookkeeping, not a registry or cleanup engine. Host
capabilities determine whether an individual child can be retired.

### Progress and last observation

Drivers follow the [lifecycle reference](../plugins/planar/references/lifecycle.md)
for visible progress, parent handoffs and truthful stops (TS-9.6). The
replaceable `reviews/run-status.md` is a sourced last-observed snapshot
(LAY-3.25), not authoritative task state or a liveness guarantee. Resume
reconciles it with live host state. Post-turn delivery depends on actual host
capabilities; this design adds no watcher, scheduler or messaging connector.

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
until the dispatch is reconciled. Drivers never wait by polling, except by the
one idiom the [host reference](../plugins/planar/references/hosts.md) names
for work that is not a dispatch; that reference records the idioms as
measured (TS-9.8).

On the Codex dedicated route (TS-9.9, TS-24.10) the session is the parent of
its orchestrator. Before it dispatches the orchestrator it writes that
orchestrator's entry in `reviews/run-status.md`, with its handle and run, then
records the wait and yields. The entry has no output path, since the task
records stand in. It is reconciled from the host's status and those records,
and never closed as abandoned while the host lists the orchestrator live. A
stop request is a line appended to `reviews/stop-request.md`, which only the
session writes. The orchestrator reads it before each dispatch and before it
approves a task. Finding an open request for its run, it makes no dispatch and
approves no task, completes its current step and returns, and the session
closes the request as `honoured`, or as `stale` when an earlier run left it
open (LAY-3.30).

### Long shell steps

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

### Replication

Because specs live outside the repository, they are not versioned or
published with the code. That is the accepted default.

For a project where the specs should travel with the code, replication can be
turned on in settings. Planar then copies that project's whole directory
into the repository, by default under `docs/planar/<project>/`. The first
copy is made when the operator approves the spec set. After that, the copy is
refreshed after a sign-off, after a sealed in-run amendment and as tasks
complete and update the files. Replication is:

- **off by default**, and turned on per project;
- **one way**: the files under `~/.planar/` remain the source of truth;
- **a copy**: regular files, not links, with machine-specific paths replaced
  and nothing else changed;
- **careful**: the copy leaves out `project.yaml`, which holds a local path,
  scratch, default and legacy worktrees, and configured or recorded local
  worktrees, and will not overwrite a directory that is
  not already a Planar copy.

The first copy is committed by itself when the spec set is approved, as is
one made after a sign-off. After that the copied files are committed together
with the task that changed them, and a copy made after a sealed in-run
amendment goes with the next task's commit.

## The files

### Specs

A project has five specs, all Markdown:

| Spec | Answers |
| --- | --- |
| PRD | What is wanted, and why? Includes acceptance scenarios in Gherkin. |
| Tech spec | How will it be built? |
| Layout | Which files and directories exist or will exist, and what does each hold? |
| Testing spec | How is each requirement checked? |
| Tasks | What are the units of work, in order? |

Three rules make the specs usable by agents that have not seen the
conversation:

- **Stable section IDs.** Any section another document may refer to has an
  ID, such as `PRD-R9`, that never changes. A section that is dropped is
  marked withdrawn, not renumbered.
- **Evidence.** A factual claim cites its source: a file and section, a file
  and line, or a dated operator decision. A claim with no source is marked
  as an assumption.
- **Open questions.** Each spec lists its open questions with IDs, and
  records the operator's answers with a date.

Diagrams are written in Mermaid inside the Markdown.

### The task list

The task list says what each task is. The only state it holds is a checkbox
per task: done or not done. It is a declaration of the work, not a log of it.
A complete Mermaid graph shows all tasks and their `after` dependencies,
including isolated tasks, with each stable ID and current title in its label.
Complete-graph titles omit inline code backticks and normalize whitespace for
mechanical comparison; labelled subset overviews may use shorter titles and
are excluded from complete-graph checks. Entries remain authoritative and the
spec checker checks the complete graph against them. Authors keep it
synchronized with task and dependency changes and explain possible parallel paths and shared-path
constraints. The graph carries no execution state or permission to dispatch.
When a task's `cites` or `checks` change, or the order of work is decided, the
same edit re-derives that task's `touches` and `after` and updates both graphs;
`draft` and `amend` apply this rule, and the change-log entry names what was
re-derived.

### Task records

Each task has its own directory under `tasks/`. Its `record.md` holds the
task's state and a log of every step, written only by whoever is driving
the loop, so it has a single writer even when tasks run in parallel. Beside it are the files those steps
produced: each packet, each worker report, each set of check results and
each review, numbered by attempt. Nothing in a task directory is edited or
deleted after it is written; a new attempt gets new files. A map that leaves
a hunk of the task's change unaccounted for is followed, in the same attempt,
by a second map file. When a map says a task needs no change, the worker
packet is still rendered but no worker or reviewer is dispatched: the checks
run, and if they pass the task is approved with nothing to commit, and an
interrupted attempt of this kind resumes at its checks or its approval, never
at a worker or a review.

Each new dispatch or driver step has a project-local invocation and append-only
start and observation links in the six-field log. Immutable session observation
files distinguish sourced host identities, collaboration names and transcript
locators; unavailable links remain explicit gaps. They supplement completed
evidence and do not make transcripts a recovery dependency. Final checks report
audit coverage.

Every time in a record is UTC, read from the clock in the command that writes
it; the same rule covers the dates the spec skills and spec agents write in
the project's files (change log, decisions, change records, gap entries,
report dates, the `ids.md` date line and `project.yaml` dates). The `started` line of a dispatch and the line written on its return carry
the model and effort actually passed, or `unavailable`, and every start
is closed by a completion or an abandonment line, or is left open only while a
recorded wait awaits that dispatch's completion notice. A check's result
follows its exit status: a check that did not pass is `failed`, and one that
did not run is `not run` with its reason (TS-7.9 to TS-7.11, TS-8.14).

Each implementation, review and check dispatch of a task gets its own start
record, and the dispatch gives its path beside the packet path. Packets carry
no invocation: one reviewer packet serves every reviewer of an attempt, and a
retry gets the same packet with a fresh start record naming its predecessor. On
Claude the log keeps the full model ID either way. The Agent tool is given the
family alias, so skill mode records the alias as dispatched, while the
workflow's `agent()` takes the full model ID, so workflow mode records the full
ID. The effort is passed as the Agent tool's `effort` parameter. An exposed host observation that contradicts the configured model
or effort sends the task to the operator, and the answer resumes the same
attempt from its first unfinished step.

A step counts as done only when its file exists and is complete. If the
record and the files ever disagree, the files win.

This split keeps the two concerns apart. The task list changes when the plan
changes. A task record changes when work happens. A new session reads the
task list to find what is next and the task record to find how far it got.

### Packets

A packet is the complete input for one agent doing one job.

- A **worker packet** holds the task, the spec sections it cites, the files
  it may touch and the checks it must pass.
- A **reviewer packet** holds the task, the cited spec sections, the diff and
  the check results.

Packets never contain absolute paths; the agent is told where the working
tree is when it is dispatched.

A packet must be enough by itself. A worker that needs to ask for missing
context is a sign the packet, or the specs behind it, are incomplete.

## Agents

| Agent | Job | Does not |
| --- | --- | --- |
| Spec checker | Confirms section IDs are unique and unchanged, that every citation resolves, that every requirement is built by a task and tested by a check, and that the task dependency graph matches the entries. It saves the script it counts with and includes that script and its complete output in its report, so that the `check` and `review` skills can confirm the script and re-run it. | Judge the content. |
| Spec reviewer | Judges a drafted spec set from one focus: fit to the operator's intent, consistency (including each changed section against the open task that builds it), or feasibility (a run note is a spike, not a source); or through a lens such as API, security or data. An unaccounted changed section and an unsettled spike an open task depends on are blockers. The profile says which run. | Rewrite the specs. |
| Orchestrator | Drives the tasks through the stages and keeps the records, when the profile asks for one. In skill mode it takes the tasks of its round through their steps and returns after each approval or at a stop, and the session starts a fresh one, so none carries more than one task's full context; it reads `reviews/stop-request.md` before each dispatch and before it approves a task, and honours an open request for its run by making no dispatch, approving no task and returning; in workflow mode it decides each next step and names the dispatches the script makes. | Keep any state outside the records. |
| Planner | Writes an implementation plan for each task after approval, and says so when a task cannot be done as specified. | Write code. |
| Mapper | Before a task is coded, writes its symbol map: what to change, where new code goes, what to imitate. | Write code. |
| Decider | In an autonomous run, takes a decision that would otherwise go to the operator and appends it, one decision per entry, with its reasoning. | Approve specs, push, merge, or change settings. |
| Worker | Implements one task from its packet and returns the change. | Approve its own work. |
| Check runner | In workflow mode, runs a task's checks and records the full output in the task's checks file; for the final checks it returns its results without writing a file. | Change anything else. |
| Reviewer | Judges one task's result against the cited spec sections. Returns approve, request changes, or open question. | Implement fixes. |
| Process auditor | When the operator runs an introspection, audits a group of redacted session-log digests against the plugin's contracts and writes one report of findings with evidence. | Change anything but its report. |
| Auditor | Audits records, evidence or a finished run against the plugin's contracts, outside the task loop, and writes one report, `reviews/audit-<subject>-<n>.md`, ending with a verdict. | Change anything but its report, or approve its own work. |
| Gate reviewer | Reviews an eval gate or a release before a live run or a publication, answering whether the run is safe to start and whether it would pass, replaying retained evidence or a model-free dry run first, and writes one report, `reviews/gate-<subject>-<n>.md`. It also holds a task's design gate. It carries the accepted points forward on every gate and does not approve a script, driver or kit gate without run stub tests. | Start a live run, call a model, read a credential, or change anything but its report. |

The session the operator is talking to runs the skills and reports back.
Under the minimal profile it also drives the loop itself; under the basic
profiles it hands that to the orchestrator agent and steps in only when the
operator is needed; on Claude Code's interactive CLI such a run is refused in
skill mode by the [run skill](../plugins/planar/skills/run/SKILL.md). In workflow mode the orchestrator decides each step and the
workflow makes the dispatches it names, whatever the driver. On the Codex
dedicated route the session is the parent of the orchestrator: it dispatches
only that orchestrator, never an execution role, and so stays free for the
operator while a round runs. Its steering is a stop request or a drafted
amendment, applied at a stopped boundary.

### Symbol maps and plans

A plan and a symbol map are constraints, not hints. The worker's packet
carries both, the worker changes only what the map names, and the reviewer
checks the change against the map. A worker that finds its map wrong stops
and says so; the map is redone, and the worker does not go exploring. From
the second attempt the mapper is given a table of the hunks of the task's
change so far and accounts for each one, and it checks its map against the
earlier reviews. After a failed check whose cause is one of the checker's own
rules, such as a test that matched an output's wording, the map names the
kind of rule and lists every rule of that kind, and the attempt fixes them
together. A plan that passes 1,000 lines goes to the operator, who decides
whether the task's scope stands or is split or reduced; the decider never
answers that.

A task can ask for a **design gate**: a review of its plan, by the gate
reviewer, before its first map. It is held only when the task's entry in the
task list prose, or an operator answer, asks for one, and after the plan's
first-start refresh. Each report ends with a list of accepted points. A later
review does not reopen an accepted point unless a finding is marked
`repeats: AP-<n>` and gives the evidence that has changed; a finding that
repeats an earlier unaccepted one is marked `repeats: <report n>/<finding>`.
After `request-changes` the planner refreshes the plan, given the gate's latest
report, and the gate reviews it again. The gate has its own stall count over
consecutive reviews; when it stalls the task is `blocked`, and a decision
returns it to `planned` with the gate held again, never skipped. If four
reviews pass with no stall and none approves, the operator is asked whether to
go on, run the gated step by hand or stop.

Every gate review, not only a design gate, carries the accepted points and the
`repeats:` marks forward. A script, driver or kit reaches its gate only with
stub tests its author has run, named in the request with the command and the
result. After the fourth review of one gate that does not approve, its owner
asks the operator.

### When the operator is needed

Some decisions are the operator's: a reviewer's open question, a planner's
objection, a task that keeps failing review, a design gate that stalls (for
which the decider may only amend the task entry or stop), a gate whose fourth
review does not approve (which the decider never answers). By default the run stops and
the session asks. The operator can instead ask for an **autonomous** run.
Then a decider agent takes those decisions, up to an allowed number per
run, and writes each one down with its reasoning for the operator to read
afterwards. The operator may give an allowance for one run in the request that
starts it; it replaces the configured number for that run only and the
settings file is left alone, and a decision to stop for the operator does not
count against it. Before a run that is to take every task to the end, a
readiness pass lists what each task needs from outside the project and asks
for whatever is missing in one question; it compares each installed host tool
with the version a task's checks pin and lists any drift (a session receiving
a host handoff compares only its own host's tool, and reports the source
host's version as read from the records, not checked), and it flags a task
that would change the profile the run was frozen on, asking whether to start a
new run after it; the answer is recorded under the run heading. An answer that sets a stop condition for later events is
recorded with its scope and expiry, by default that task until the end of the
run, and while it covers an event the decider is not asked. Under autonomy a
stall whose only repeated findings are documentation wording or map coverage
still goes to the decider. Every dispatch prompt is filled in from a fixed
template of the loop reference, which gives the plugin root path for the agent definition, so a brief adds nothing outside its slots.

## Two ways to run the loop

The execution loop can be driven in two ways:

- **Skill mode.** Planar's own orchestration skill drives the loop using only
  skills and subagents. Whoever drives the loop runs the checks, including
  the final check after the last task.
- **Workflow mode.** A Claude Code dynamic workflow drives the same loop.
  The run skill starts the saved workflow `planar:run-loop`
  (`plugins/planar/workflows/run.js`) with the run context as the workflow's
  arguments. The script asks the orchestrator for the next step, makes the
  dispatches it names (in parallel when there are several), hands their
  results back, holds no order of steps, and writes nothing.

In workflow mode the orchestrator decides each step and does every bookkeeping
step, whatever the profile's driver. It prepares each dispatch, names it in
its reply, records each result, and is the only writer of task records, packets and
checkboxes. The check runner writes only a task's checks file and its rerun
and pending files; for the final checks it returns its results and the
orchestrator writes the final-checks report. Under autonomy the orchestrator
dispatches the decider and the in-run spec check itself; the script never
does. A stop instruction ends the run at the reply that completes the named
step, and a failed or malformed call is an incomplete step that is resumed
from the records. The workflow's orchestrator runs on its own profile binding
(`workflow_driver_execution` under a session driver, `driver_execution` under
an orchestrator driver), and the check runner on the check stage's binding.

Workflow mode is used only when the session has the Workflow tool and
`CLAUDE_CODE_DISABLE_WORKFLOWS` is not set; otherwise the run uses skill mode
and says so. The instructions specify the same packets, agents and task
records for both modes, and a run begun in one mode can be continued in the
other from the records. Workflow mode is Claude-only; Codex is limited to the
intended minimal skill-mode profile, which with `driver: orchestrator` runs by
the dedicated route on its verified surface. The Claude scenarios for both modes, the
continuation between them and the fall-back have passed in the checks of the
tasks that own them.

## What is deliberately missing

- **No engine, database or compiled format.** When a step would have been
  safer, faster or simpler with one, the gap is written down with the
  evidence for it. Nothing is built until that record justifies it.
- **Two scoped exceptions.** The digest helper of process introspection and
  the watchdog for long shell steps are the shipped scripts besides the
  workflow script. The digest helper is recorded as a gap with its reason, and
  it only reads logs and writes redacted digests to scratch. The watchdog
  starts a step, kills only by its declared kind's rules, and writes only a
  heartbeat file to scratch.
- **No claims or leases.** One run works a project at a time, though that
  run may code several tasks in parallel.
- **No issue tracker sync.** A tracker key can name a project, and that is
  all.
- **Other harnesses.** The bounded Codex support is described under
  [installation and status](../README.md#installation-and-status). Other
  harnesses are not supported yet.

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

## Discovery and amendment coordination

A driver invokes no skill during a run: it records a discovery or change
request in the task record and its final report, and the operator then runs
`planar:amend`, the only writer of the change record. `planar:amend` keeps a
project-local change record and traces affected
contracts, consumers, tasks, gates and migration. It routes spec changes
through the existing draft, check and review owners; it does not seal approvals
or replace task records. It routes a change to a task's `cites` or `checks`,
or a decision on the order of work, through `draft`, which re-derives that
task's `touches` and `after` and both graphs; an unre-derived task blocks a
propagation-complete claim. The run driver refreshes affected unfinished artifacts
before reuse and retains historical evidence. The existing approved-content
gate applies to every round, including otherwise unrelated work.
