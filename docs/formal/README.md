# Formal models of Planar's concurrent protocols

This directory holds a spike (TS-K7): three small TLA+ models of the protocols
in which more than one actor writes the same files, and the result of checking
them with TLC, the TLA+ model checker. They are documentation for people and
a record of one experiment. They are not an engine, a database or a compiled
format, no script runs them, and they are not a standing check; the last
section recommends whether they should become one and adopts nothing.

A TLA+ model is a state machine written in mathematics: the variables, the
steps that change them, the properties that must always hold (invariants) and
those that must eventually happen (temporal properties). TLC tries every
reachable state of a bounded version of it, and either reports that no
property was violated or prints a counterexample, the shortest sequence of
steps that violates one.

```mermaid
flowchart LR
    spec[Spec and plugin prose] --> model[TLA+ model and .cfg]
    model --> tlc[TLC, bounded search]
    tlc --> pass[No error: properties hold in the bounds]
    tlc --> cex[Counterexample: the shortest violating trace]
```

## What each model covers

| Model | Files | Spec sections | Plugin passages (read only) |
| --- | --- | --- | --- |
| (a) the dedicated orchestrator route | `DedicatedRoute.tla`, `DedicatedRoute.cfg`, `DedicatedRoute_item2.cfg`, `DedicatedRoute_item3.cfg` | TS-9.9, TS-24.10, TS-7.8, LAY-3.25, LAY-3.30 | `loop.md` "The dedicated route"; `hosts.md` "The parent's idioms" and "Another session"; `lifecycle.md` "Progress, handoff and last observation"; `agents/orchestrator.md` (stop-request bullet); `skills/run/SKILL.md` section 4 |
| (b) the task lifecycle | `TaskLifecycle.tla`, `TaskLifecycle.cfg` | TS-7.3, TS-7.6, TS-7.11, TS-24.5 | `task-record.md` "Log", "States", "Files are the truth", "Resume"; `lifecycle.md` "Ownership and dispatch"; `hosts.md` "Interrupted run and host handoff"; `loop.md` "At the start of every run" and "Step 2" |
| (c) amend, check, review and seal | `SpecGate.tla`, `SpecGate.cfg`, `SpecGate_item1.cfg` | TS-3.2, TS-11.5, TS-21.2, TS-21.3, TS-21.5, TS-21.6 | `skills/check/SKILL.md` "4. On a pass"; `skills/review/SKILL.md` steps 1 and 7; `conventions.md` "Spec check evidence"; `project.md` "The approval gate", "Digests", "Amending an approved spec set"; `escalation.md` "Autonomy on" |

The plugin files are under `plugins/planar/`. The models follow the plugin as
committed at the base of task T-075 (`2d96ed7`), which is the "current" design
of each model.

Each model has the constant `Design` and also bound constants that its `.cfg`
sets: `MaxDisp` and `MaxCrash` in (a), `MaxInv` and `MaxCrash` in (b), and
`MaxRep`, `MaxUserAmend`, `MaxDeciderAmend`, `MaxFake` and `MaxRounds` in (c).
A model's own `.cfg` sets `Design` to `"current"`. A variant's `.cfg` differs
from its model's `.cfg` only in `Design`, which it sets to `"item1"`, `"item2"`
or `"item3"`; the bounds, invariants and properties are the same. The variant
therefore differs from the current design only in the rule or rules that
item's fix changed, which `Design` selects: one action or more (`item1` and
`item3` change two each, as the paragraph under the evidence table says). Each
`.tla` file says in its opening comment what those rules were.

### Properties

Safety properties are invariants, listed under `INVARIANTS` in the `.cfg`.
Liveness properties are temporal properties, listed under `PROPERTIES`.

| Model | Property | Kind | Says |
| --- | --- | --- | --- |
| (a) | `NoActAfterContradiction` | invariant | once the parent has recorded a child `multi_agent_version` other than `v2`, no orchestrator of the run dispatches or approves (TS-24.10) |
| (a) | `NoAbandonWhileLive` | invariant | no entry is closed by an abandonment line while its orchestrator's process is live (TS-7.8) |
| (a) | `CrashedEntryClosable` | invariant | an entry whose orchestrator crashed, with the operator's confirmation that it stopped, can still be closed: a reconciliation step is enabled for it (TS-7.8); item 2's bug as a safety property, so that TLC names it |
| (a) | `ForeignCloseReported` | invariant | a session whose turn has ended has no unreported close of an entry it did not open |
| (a) | `NoSuccessorWhileStopOpen` | invariant | no successor is dispatched while a request for the run is open (TS-9.9, LAY-3.30) |
| (a) | `OneLiveOrchestrator` | invariant | at most one orchestrator of the run is live |
| (a) | `EntryClosedAfterStop` | temporal | an entry whose orchestrator has returned or crashed is eventually closed |
| (b) | `NoAbandonWhileRunning` | invariant | no start is closed as abandoned while its invocation runs, and none is closed by a step line without a complete file (TS-7.11) |
| (b) | `OneDriver` | invariant | at most one driver, with its children, drives the project; the next starts only after the prior driver is confirmed stopped (TS-24.5) |
| (b) | `ResumeFromLastComplete` | invariant | a resumed driver continues after the last complete step and never runs a complete step again (TS-7.3) |
| (b) | `EveryStartClosed` | temporal | every `started` line is eventually closed (TS-7.11) |
| (c) | `NoGenuinePassRefused` | invariant | no genuine check pass, one that adds IDs included, is refused by a later accepting actor |
| (c) | `SealedOnlyWithAcceptedEvidence` | invariant | nothing is sealed without a genuine report whose re-run was accepted (TS-11.5, TS-21.3, TS-21.6) |
| (c) | `NoRoundOnUnsealedSet` | invariant | no round starts while a spec file differs from its sealed digest (TS-3.2, TS-21.2) |

### Fairness

A temporal property holds only if the system keeps taking the steps it can.
Each assumption is written in the model's `Fairness` formula, and only the
temporal property needs it; the invariants assume none.

- `EntryClosedAfterStop` (a): weak fairness of the parent's reconciliation, and
  of the operator's confirmation that a crashed orchestrator and its children
  stopped. If an enabled reconciliation could be postponed forever, no
  entry would ever close.
- `EveryStartClosed` (b): weak fairness of a running invocation finishing or
  being cut off (the host), of the record writer's close of a start, of the
  operator's confirmation, and of the next driver starting after it.

### Modelling assumptions

- Granularity. The parent's read of the child version, its record in the entry
  and, in the current design, its append of a stop request are one step. The
  orchestrator's read of `stop-request.md` and the dispatch or approval it
  guards are one step. TS-24.10 says a request is honoured "at its next
  boundary between dispatches" and a running dispatch is never interrupted, so
  a dispatch begun before the record is not a further dispatch.
- The operator's confirmation that a driver and its children stopped is
  truthful. The models check what follows from that confirmation, not whether
  the operator is right.
- Model (a) has one run, one task, at most two orchestrators, one crash and
  one second session. A request left open by an earlier run is a possible
  initial state, closed as stale before the first dispatch.
- Model (b) leaves out the `parallel` round and the task's plan, map and
  check steps beyond the three steps worker, checks and review.
- Model (c) reduces the spec set to a count of IDs. A report is genuine when
  its embedded output was produced by running the saved script, and not
  genuine otherwise; a re-run matches only a genuine report and only while
  `ids.md` and the ID count are as the checker saw them. TS-21.5's in-run
  answer adds no ID and runs no check, so it has no step of its own.

## Tooling

- Tool: `tla2tools.jar` of TLA+ tools v1.7.4 (TLC 2.19, 8 August 2024, revision
  `5a47802`), from the release `v1.7.4` of the `tlaplus/tlaplus` project.
- SHA-256 pin: `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`
- Java: a JDK on the path (`java -version`). The runs below used OpenJDK
  27.0.1.1.
- The jar is never committed. Keep it outside the working tree and set
  `TLA2TOOLS_JAR` to its path before running a command below.

Each command below is run from the root of the working tree. It first compares
the jar's SHA-256 with the pin and exits non-zero with a message when they
differ. It then runs TLC with its working files in a fresh temporary
directory outside the working tree, removes that directory and exits with
TLC's exit code. `-workers 1` makes the state counts and times repeatable.
TLC 2.19 writes a trace specification only when asked (`-generateSpecTE`), so
no flag is needed to keep a counterexample from writing one beside the
model. After a run, `git status --porcelain` shows nothing under
`docs/formal/` that was not there before.

## Run commands

```sh
export TLA2TOOLS_JAR=<path to tla2tools.jar>
```

(a) the current dedicated route:

```sh
( [ "$(shasum -a 256 "$TLA2TOOLS_JAR" | cut -d' ' -f1)" = 936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88 ] || { echo "tla2tools.jar differs from the pin" >&2; exit 1; }; tmp=$(mktemp -d); java -cp "$TLA2TOOLS_JAR" tlc2.TLC -workers 1 -config docs/formal/DedicatedRoute.cfg -metadir "$tmp" docs/formal/DedicatedRoute.tla; rc=$?; rm -rf "$tmp"; exit $rc )
```

(a) item 2, before its fix:

```sh
( [ "$(shasum -a 256 "$TLA2TOOLS_JAR" | cut -d' ' -f1)" = 936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88 ] || { echo "tla2tools.jar differs from the pin" >&2; exit 1; }; tmp=$(mktemp -d); java -cp "$TLA2TOOLS_JAR" tlc2.TLC -workers 1 -config docs/formal/DedicatedRoute_item2.cfg -metadir "$tmp" docs/formal/DedicatedRoute.tla; rc=$?; rm -rf "$tmp"; exit $rc )
```

(a) item 3, before its fix:

```sh
( [ "$(shasum -a 256 "$TLA2TOOLS_JAR" | cut -d' ' -f1)" = 936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88 ] || { echo "tla2tools.jar differs from the pin" >&2; exit 1; }; tmp=$(mktemp -d); java -cp "$TLA2TOOLS_JAR" tlc2.TLC -workers 1 -config docs/formal/DedicatedRoute_item3.cfg -metadir "$tmp" docs/formal/DedicatedRoute.tla; rc=$?; rm -rf "$tmp"; exit $rc )
```

(b) the current task lifecycle:

```sh
( [ "$(shasum -a 256 "$TLA2TOOLS_JAR" | cut -d' ' -f1)" = 936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88 ] || { echo "tla2tools.jar differs from the pin" >&2; exit 1; }; tmp=$(mktemp -d); java -cp "$TLA2TOOLS_JAR" tlc2.TLC -workers 1 -config docs/formal/TaskLifecycle.cfg -metadir "$tmp" docs/formal/TaskLifecycle.tla; rc=$?; rm -rf "$tmp"; exit $rc )
```

(c) the current amend, check, review and seal:

```sh
( [ "$(shasum -a 256 "$TLA2TOOLS_JAR" | cut -d' ' -f1)" = 936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88 ] || { echo "tla2tools.jar differs from the pin" >&2; exit 1; }; tmp=$(mktemp -d); java -cp "$TLA2TOOLS_JAR" tlc2.TLC -workers 1 -config docs/formal/SpecGate.cfg -metadir "$tmp" docs/formal/SpecGate.tla; rc=$?; rm -rf "$tmp"; exit $rc )
```

(c) item 1, before its fix:

```sh
( [ "$(shasum -a 256 "$TLA2TOOLS_JAR" | cut -d' ' -f1)" = 936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88 ] || { echo "tla2tools.jar differs from the pin" >&2; exit 1; }; tmp=$(mktemp -d); java -cp "$TLA2TOOLS_JAR" tlc2.TLC -workers 1 -config docs/formal/SpecGate_item1.cfg -metadir "$tmp" docs/formal/SpecGate.tla; rc=$?; rm -rf "$tmp"; exit $rc )
```

Exit codes: TLC exits 0 when no error is found, 12 when an invariant is
violated and 13 when a temporal property is violated.

## Results

The states are TLC's count of distinct reachable states at the bounds shown.
The time is TLC's own, measured on one Apple-silicon laptop with one worker,
and rounds to the second. A violated configuration stops at its first
counterexample, so its state count is that of the partial search.

| Configuration | Bounds | Distinct states | Time | Result |
| --- | --- | --- | --- | --- |
| `DedicatedRoute.cfg` | `MaxDisp = 2`, `MaxCrash = 1`; one run, two orchestrators, one second session | 5,826 | under 1 s | pass: exit 0, no error |
| `DedicatedRoute_item2.cfg` | as above | 43 (partial) | under 1 s | exit 12: `Invariant CrashedEntryClosable is violated` |
| `DedicatedRoute_item3.cfg` | as above | 25 (partial) | under 1 s | exit 12: `Invariant NoActAfterContradiction is violated` |
| `TaskLifecycle.cfg` | `MaxInv = 7`, `MaxCrash = 1`; one interruption, two drivers, two attempts of three steps | 2,528 | 1 s | pass: exit 0, no error |
| `SpecGate.cfg` | `MaxRep = 4`, `MaxUserAmend = 2`, `MaxDeciderAmend = 1`, `MaxFake = 1`, `MaxRounds = 2` | 5,738 | under 1 s | pass: exit 0, no error |
| `SpecGate_item1.cfg` | as above | 41 (partial) | under 1 s | exit 12: `Invariant NoGenuinePassRefused is violated` |

TLC does not name a violated temporal property: when `EntryClosedAfterStop`
is the only property checked, its output for item 2 is `Error: Temporal
properties were violated` (exit 13) followed by the counterexample. That
property stays configured under `PROPERTIES` in all three `.cfg` files of
model (a) and is unweakened. TLC checks invariants first and stops at the
first violation, so item 2's run now ends on `CrashedEntryClosable`, which
TLC names. See the resolution under the evidence table.

All `.cfg` files set `CHECK_DEADLOCK FALSE`, because a finished run, with
every entry closed and the task approved, has no further step by design.

## Evidence items

The items are those of `reviews/change-tla-spike-20261129.md` in the project
directory.

| Item | The bug | Model | Variant | Property its counterexample names | The counterexample |
| --- | --- | --- | --- | --- | --- |
| 1 | `ids.md` was updated before the `review` skill's re-run, so the re-run, against the updated baseline, refused a genuine pass that adds IDs | (c) | `SpecGate_item1.cfg` | `NoGenuinePassRefused` | five steps: an amendment adds one ID, the checker writes a genuine report, the `check` skill accepts it and updates `ids.md`, and the `review` skill's re-run no longer matches the report and refuses it |
| 2 | a crashed orchestrator's entry never closed: a last turn with no terminal event read as live | (a) | `DedicatedRoute_item2.cfg` | `CrashedEntryClosable` (invariant, named by TLC); `EntryClosedAfterStop` is its temporal form | the orchestrator is spawned and crashes, the operator confirms it stopped, and no step can close the entry: it stays open forever |
| 3 | a contradiction (a child `multi_agent_version` other than `v2`) stopped only the successor, not the running orchestrator | (a) | `DedicatedRoute_item3.cfg` | `NoActAfterContradiction` | three steps: the orchestrator is spawned, the parent records the version `other` and appends no stop request, and the orchestrator dispatches |
| 4 | the stop request's timing, and a second session closing another session's entry only in records, never in its reply | (a) | none of its own | `ForeignCloseReported` on the current model, and item 3's variant | no counterexample of its own |

Item 4 has no variant of its own, by the operator's answer of 2026-11-30:
`tech-spec.md` TS-16 (on TS-K7) and `testing-spec.md` TEST-9 (on TEST-I36)
record it. Its reply half is the property `ForeignCloseReported` of current
model (a), which TLC passes, and has no pre-fix variant, because the rule
that a session reports the actual state before its turn ends is older than
the item. Its timing half is folded into item 3: item 3's one variant undoes
both parts of that fix together, the orchestrator's read of the stop request
before an approval and the parent's append of a stop request on a non-`v2`
child. The body of TS-K7 and TEST-I36's model-free part still say "items 1 to
4"; the recorded answer governs them.

Each variant differs from its current model only in the rule `Design` selects:
`item1` in `CheckSkill` (accepts on the script comparison, with no re-run
before it updates `ids.md`) and `ReviewSkill` (always re-runs); `item2` in
`Reconcile` (no abandonment case); `item3` in `ParentRecord` (no append) and
`OrchApprove` (no read of the request). Read the counterexamples with that in
mind: each shows the item's bug and nothing else.

**Item 2's property name, resolved.** TEST-I36 asks that TLC's output name
the violated property, and TLC 2.19 names a violated invariant but not a
violated temporal property. The operator's answer of 2026-11-30 (recorded in
`tech-spec.md` TS-16 and `testing-spec.md` TEST-9) is that item 2's bug is
also stated as a safety invariant, which TLC names, beside the temporal
property. That invariant is `CrashedEntryClosable`; `EntryClosedAfterStop`
is kept, with its fairness, formula and bounds unchanged. Run alone, without
the invariant, item 2's variant still violates `EntryClosedAfterStop` and TLC
exits 13.

## Recommendation

Whether to adopt TLC as a standing check, a later TEST-I row that runs the six
commands and a check for tasks that change these protocols, is for a later
amendment. This spike adopts nothing. The recommendation, with its reasons:

- Adopt it narrowly, if at all: as a check run only by tasks whose `touches`
  include the passages these models follow (the dedicated route in `loop.md`
  and `hosts.md`, the task record, the check and review skills), never for
  every task. The six runs take a few seconds in all, so run time is not the
  cost.
- What it would have caught before review. Item 1: yes. The variant's
  counterexample is the bug, five steps long; a model written when the
  `ids.md` update was added would have shown it. Item 2: yes, as the violated invariant
  `CrashedEntryClosable`, three steps (spawn, crash, the operator's
  confirmation) from a state with no step that can close the entry. Item 3: yes, in three steps.
  Item 4: only partly. The reply half is a session not following an existing
  rule, which no model of the design finds; `ForeignCloseReported` states the
  rule and shows nothing else in the design breaks it. The timing half is
  item 3's, and its variant finds that.
- What it costs. A JDK on the machine (none was installed on 2026-11-29), a
  pinned jar of about 2 MB kept outside the repository with its SHA-256
  checked before every run, and a second description of each protocol in
  TLA+ that someone must keep in step with the prose. Nothing makes the model
  follow a later edit of `loop.md`, so a stale model passes while the plugin
  has changed; the check helps only while a task that changes a protocol also
  changes its model.
- Limits of what these results show. The pre-fix designs are reconstructed from
  the evidence, and each model is bounded: one run, one task, a few
  invocations. A pass means that no property fails in those bounds, not that
  the protocol is correct. The models found no new defect in the current
  designs; and four of the current invariants restate a guard of the action
  they constrain (`NoRoundOnUnsealedSet`, `NoSuccessorWhileStopOpen`,
  `NoAbandonWhileLive` and `ForeignCloseReported`), so no `Design` value can
  violate them and their pass shows only that the guard is present.
- A standing check also needs a rule for liveness results, because TLC does
  not name a violated temporal property. Item 2 shows the remedy used here:
  state the bug also as a safety invariant that TLC names, and keep the
  temporal property beside it. A liveness property with no invariant form
  would need its own `.cfg`, so that the property TLC reports is the only one
  configured.
