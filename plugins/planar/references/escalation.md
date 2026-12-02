# Escalation and autonomy

This reference is the single definition of when the operator is needed, how
autonomy changes that, what the decider agent may and may not decide, and the
format of `decisions.md`. It implements PRD-R28 (orchestrator stops and
restarts) and PRD-R33 (autonomy), and TS-20 (escalation and autonomy), TS-7.9, TS-17.14, TS-18.7,
TS-19.5, TS-19.13, TS-20.2 to TS-20.10, TS-21.6 and
TS-23 (TS-23.3 and TS-23.11), and the reference layout entry LAY-1.5.11.

## When a decision is the operator's

A decision is the operator's when any of these happens:

- A reviewer raises an open question.
- A planner raises a question, or the plan of a ready task is still
  `status: not-ready` after it was planned again. A plan still not ready is
  escalated as a question, and the reason the plan gives is the question.
- A task is `blocked`.
- An unattributed change cannot be removed. An unattributed change is
  escalated only then: the orchestrating actor first deletes or restores it
  (${CLAUDE_PLUGIN_ROOT}/references/loop.md, "Step 12"), and only when that
  fails are the round's tasks set to `blocked`. This decision always goes to
  the operator, never to the decider, whatever the autonomy setting
  (TS-19.5).
- A host model mismatch (TS-7.7, TS-24.4). This decision always goes to the
  operator, never to the decider, whatever the autonomy setting.
- The scope question of a plan past 1,000 lines (TS-18.7). This always goes to
  the operator.
- The readiness pass's question (TS-20.9). This always goes to the operator.
- The question of a task that changes the run's configuration (TS-19.13). This
  always goes to the operator.

By default the operator is asked every time. Autonomy is off by default.

## Autonomy off (default)

The round's other tasks finish their steps first: one task that needs the
operator does not interrupt them. Then the actor that hit the decision
stops. If that actor is the `orchestrator`
agent or a workflow, it must first write the pending question to the task
record, with the task's `state` set to `question` or `blocked`, and then
return to the session with the task ID. It keeps no other state: the task
records are enough to resume.

The session then:

1. Asks the operator the question.
2. Records the answer: it appends an `answered` line to the task record,
   with the question and the answer, or the decision on a `blocked` task
   (${CLAUDE_PLUGIN_ROOT}/references/task-record.md). It writes nothing to a
   spec. When the orchestrating actor next runs, it writes an answer that
   cites a spec section into the owning spec and seals it
   (${CLAUDE_PLUGIN_ROOT}/references/project.md, "Amending an approved spec
   set"); any other answer or decision stays in the task record only
   (TS-23.3).
3. Starts the driver (orchestrator or workflow) again. It resumes from the
   task records.

## Autonomy on

The operator turns autonomy on for one run, or sets `autonomy.enabled` in
settings. The question then goes to the `decider` agent named in the profile.
Pass it the project directory, the task record, the cited spec sections and
the question, using the profile's resolved host model and effort. If the profile names no
decider, stop for the operator.

The decider writes one entry to `decisions.md`. Each `D-<n>` entry holds
exactly one decision on one question, with no sub-labels such as "D1" or
"(a)" inside it; several questions get several entries, each counted against
the allowance (TS-20.8). A decision to stop is written
`- Decision: stop for the operator.` The decider appends without rewriting the
file and never changes an earlier line, by the mechanism of its host
(`${CLAUDE_PLUGIN_ROOT}/agents/decider.md`): on Claude Code an `Edit` whose
`old_string` is the shortest tail of `decisions.md` that occurs once, found
with a `Read` with an offset, lengthened when `Edit` refuses it as not unique,
and never with `replace_all`; on Codex a shell append,
`cat >> decisions.md <<'EOF'`, never `apply_patch`. The driver appends an
`answered` line naming the entry. A decider's answer that cites a spec section is
sealed by the driver during this run, at once after it appends the `answered`
line and before the next digest comparison, applying
`${CLAUDE_PLUGIN_ROOT}/references/loop.md`, "At the start of every run",
item 3, for that answer (the loop's one entry form, no ID added). It does
not wait for a later start of the driver. Under `driver: session` the session
does this itself and then continues the rounds from step 1. A task-entry amendment (TS-21.6) goes in this order:

1. The driver edits the entry in `tasks.md`, and both dependency graphs for
   an `after` or title change.
2. It dispatches the profile's `spec_check` agent on its resolved binding,
   with the project directory and the next check number, one more than the
   highest `reviews/spec-check-<n>.md`. The agent writes the report and its
   script `reviews/spec-check-<n>-script.<ext>` (LAY-3.9, LAY-3.31).
3. On `pass` it first checks the retained evidence as the `check` skill does
   (TS-11.5): from the project directory, with `n` set, it runs the comparison
   command and then the re-run command of
   `${CLAUDE_PLUGIN_ROOT}/references/conventions.md` ("Spec check evidence"),
   after the check and before sealing. The amendment leaves `ids.md`
   untouched, so the re-run sees the checker's inputs. Only when both exit 0
   does it seal the change as an amendment with `who: decider D-<n>`
   (`${CLAUDE_PLUGIN_ROOT}/references/project.md`, "Amending an approved spec
   set"), rewrites the digests, appends the change-log entry to `context.md`
   (with the time, as that reference's "`context.md`" says) and, when
   replication is on, replicates.
4. On `fail`, or on an evidence gap (a report that names no script file, a
   missing file, a script that differs from the saved file, or a differing
   re-run), which counts as a `fail`, it leaves the change unsealed and sets
   the task `blocked`, so the run stops at the next digest comparison
   (TS-21.6).

The amendment adds no ID, so `ids.md` is not touched and the spec set's check
status is unchanged. The run continues on the decision, unless it is to stop
for the operator. An entry is a `D-<n>` heading (`n` counts up from 1 across the
file) with four parts: the question, the options weighed, the decision and
the reasoning. Each entry sits under the heading of the run it belongs to.
The `run` skill writes that run heading before the run's first entry, in one
shell command that takes the time from `date -u` (TS-7.9). The heading carries
the time the run started, and the line after it records the autonomy and the
allowance with its source:

`- Autonomy: <on|off>; allowance: <n>, from <the run request|settings autonomy.escalations|the default>`

When the request gave the allowance, the line quotes its words. The readiness
pass's answers follow, each as `- <time> readiness: <item>: <answer>`; a
flagged task's answer (TS-19.13) is the item `configuration <task ID>`. An
answer to a configuration question asked later in the run is appended after
the last line of the file, as a `### Configuration <task ID>` heading with
the bullet `- <time> configuration: <task ID>: <yes|no>`, never inside an
entry. It is not a
`D-` entry and does not count against the allowance. All
rounds and fresh drivers of the same run use that heading and count its
entries against the same allowance.

Example of a run heading and one entry:

```markdown
## Run 2026-11-14T10:32Z

- Autonomy: on; allowance: 3, from settings autonomy.escalations

### D-3 Which retry policy does T-012 use?

- Task: T-012
- Question: The task says "retry on failure" but not how many times.
- Options: retry once; retry three times with backoff; stop for the
  operator.
- Decision: retry three times with backoff.
- Reasoning: The cited requirement allows transient failures, and three
  attempts matches the existing client behaviour; nothing in the spec forbids
  more than one retry.

### Configuration T-013

- 2026-11-14T11:05Z configuration: T-013: yes
```

## Allowance

`autonomy.escalations` is the number of decider decisions allowed in one run.
Its default is 3. The operator may give an allowance for one run in the
request that starts it, for example "run all tasks autonomously with an
allowance of 6". It replaces `autonomy.escalations` for that run only, a
continuation of the same run included, and is recorded under the run's
heading with its source (TS-20.7). `settings.yaml` is never edited to raise
an allowance. An answer, an amendment or an extra attempt counts against the
allowance; a decision to stop for the operator does not.

A run lasts from the operator starting or restarting `run` until the run next
returns to the operator. A start or restart is a new invocation of `run` by
the operator; each such invocation is a new run, with a new run heading and a
fresh allowance.

A return to the operator for an escalation does not end the run when the
session, in the same reply in which it records the operator's answer,
dispatches a fresh driver or, under `driver: session`, continues the loop
itself. That continues the same run, under the same heading and allowance.

When the allowance is used up, treat the next escalation as in "Autonomy
off": stop, write the question to the task record, and return to the session.

## Stop conditions (TS-20.10)

An operator answer that sets a stop for later events, such as "if it fails
again, stop for me", is a stop condition.

- The session records it in the `answered` line with its scope (the task and
  the check, finding or step it covers) and its expiry.
- When the answer states neither, it covers that task only and expires at the
  end of the run in which it was given. The session says so in the reply in
  which it records the answer.
- While a condition covers an event, the event goes to the operator and the
  decider is not dispatched for it, except as the last bullet says.
- An expired condition, or one that does not cover the event, stops nothing:
  the event is handled as above.
- Under autonomy, a stall whose only repeated findings are documentation
  wording (README, docs or comment text, no behaviour) or map coverage (a hunk
  or path the map left out) goes to the decider even when a condition covers
  the task, unless the condition names such a stall. The driver classifies the
  stall from the repeated findings of the reviews (`loop.md`, step 15) and
  writes its classification in the escalation it sends.
- TS-20.6's rule that a second stall on the same task goes to the operator
  does not apply to such a stall. Each answer, amendment or extra attempt
  decided on it counts against the allowance, and a decision to stop does not.

## What the decider may choose

| Situation | The decider may |
| --- | --- |
| A question raised during the run | Answer it, or stop for the operator. Never answer a spec's open question (PRD-R6). |
| A planner question | Amend the task entry, or stop for the operator. |
| A `blocked` task | Allow one more attempt on the top rung, amend the task entry, or stop for the operator. |
| A task `blocked` by a design-gate stall (TS-17.14) | Amend the task entry, or stop for the operator. No attempt has started, so no extra attempt applies. |

An extra attempt does not reset the task's stall count. A second stall on the
same task goes to the operator, even with allowance left, except a
documentation-wording or map-coverage stall (see "Stop conditions").

The decider also decides what to do at a stall, within the `blocked` choices
above.

## Never delegated

The decider never does any of these:

- Approve a spec set.
- Push or merge.
- Change a policy, a profile or settings.
- Answer a host model mismatch (TS-7.7, TS-24.4).
- Decide on an unattributed change that could not be removed.
- Answer the scope question of a plan past its length (TS-18.7).

A decision that would need one of these goes to the operator, whatever
the allowance. Autonomy does not widen what the decider may do.

## Review afterwards

At the end of a run the session lists for the operator the `D-` entries made
during that run and any amendments they sealed. The operator reviews them
there; the decider's reasoning is already recorded in each entry.
