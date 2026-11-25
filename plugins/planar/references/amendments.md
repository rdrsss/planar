# Discovery and amendment coordination

Implements PRD-R49, TS-7.9, TS-21.7 and TS-26 (TS-26.1 to TS-26.5), layout
entries LAY-9.1 to LAY-9.3. This is a manual, engine-free workflow; there is no watcher or
semantic rewriting. Follow the host contract in
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md` and project resolution in
`${CLAUDE_PLUGIN_ROOT}/references/project.md` and
`${CLAUDE_PLUGIN_ROOT}/references/settings.md`.

## Capture and classify

A driver never invokes this coordinator during a run: it records a mid-run
discovery or change request in the task record and in its final report, and
the operator runs `/planar:amend` afterwards (TS-26.5, LAY-9.3). `amend` is the
only writer of `reviews/change-<local-id>.md`.

Create `reviews/change-<local-id>.md` in the selected project. Choose a stable
local ID unique among change records, and retain it across resumes. Before
creating one, search existing records for the same request or discovery and
resume the matching record; do not duplicate it or its downstream tasks. The
coordinator owns this record, not operator settings, `ids.md`, approval digests,
or canonical task records. Preserve earlier evidence and decisions; append
updates with dates and sources rather than erasing history. Every date or time
the record holds, its date and each appended update's, is read with `date -u`
in the shell command that writes it, by the forms in
`${CLAUDE_PLUGIN_ROOT}/references/task-record.md` ("Times (TS-7.9)"), and is
never typed (TS-7.9).

Record a title, local ID, status, owner, date, originating task/run or operator
request, evidence with locations, requested behavior, affected IDs, and the
existing authorization and its source. Mark unknown fields unknown; never
invent authorization. Classify with reasons as contract defect, clarification,
requirement/architecture/configuration change, or deferred finding. Record
uncertain requirements as open questions for the operator. A defect against an
existing contract routes to a bounded fix and checks and review without spec
churn. A deferral records its rationale and follow-up owner or task; it is not
implementation.

## Impact and routing

Trace actual inbound and outbound references, including consumers and their
references, rather than assuming that a file name implies coverage. Maintain
an impact table with columns: area, affected IDs/files, evidence, disposition,
owner/task, and remaining action. Cover each of these areas explicitly:

- PRD and acceptance; tech, configuration and host; layout;
- tests and requirement coverage, including each affected requirement's row;
- tasks and both dependency graphs, checked against current task dependencies.
  A change to a task's `cites` or `checks`, or a decision on the order of work,
  re-derives that task's `touches` and `after`, and updates both graphs. The
  re-derivation is made by `planar:draft` in the same edit as the change.
  `touches` gains every path the changed sections and checks need, including
  the project's documentation wherever a check common to all tasks requires it
  to agree with the change (in Planar's own project, `docs/architecture.md` and
  `docs/methodology.md` under TEST-I3), and an ordering decision becomes an
  `after` edge in the entry and in both graphs. A task whose `cites` or `checks`
  changed without that re-derivation is unresolved and blocks a
  propagation-complete claim (TS-21.7);
- references, skills and agents; README, AGENTS and examples;
- packaging and replication; migration of existing projects and data;
- active plans, unfinished packets and maps, and consumed and unconsumed gates.

For every applicable row record update, unaffected with reason, or deferred
with owner/task, plus evidence or an unresolved disposition. Identify missing
coverage and stale graphs as unresolved; neither permits a propagation-complete
claim. Keep unaffected documents unchanged. Track scoped implementation,
verification, migration and documentation work, dependencies and shared-path
ownership, with links to the canonical tasks and their owners. Request the
actor owning those records to create or update them through the existing task
and execution routes; do not mutate another actor's records. On resume reconcile
existing tasks and evidence before proposing new work.

For ordinary spec changes use `planar:draft` in spec order, then `planar:check`
and `planar:review` under the existing approval route. The draft skill does
not update `ids.md` or approval digests: check alone updates the index after a
supported pass, and review seals digests. The in-run operator-answer and decider
amendment exceptions retain their existing orchestrating actor, evidence and
sealing rules in `${CLAUDE_PLUGIN_ROOT}/references/loop.md` and
`${CLAUDE_PLUGIN_ROOT}/references/escalation.md`. Record and route those cases;
this coordinator never seals them. Do not invent authorization or impose a
new blanket approval gate.

## Propagate, recover and report

Identify affected unfinished packets and maps and unconsumed gates as stale;
ask their owning actor to refresh them before reuse under the existing packet,
plan and gate procedures in `${CLAUDE_PLUGIN_ROOT}/references/packets.md`,
`${CLAUDE_PLUGIN_ROOT}/references/plans.md` and
`${CLAUDE_PLUGIN_ROOT}/references/project.md`. Preserve consumed gates, historical starts, results
and authorization. Pause affected lanes while prerequisites are unsettled.
An unrelated ready lane can continue only if its existing execution and
approval gates pass. In this project's run the approval gate requires approved
status and matching approved digests for all five spec files before start and
each round. An unsealed spec edit prevents the next round for every lane.
Record otherwise-ready gate-blocked work, its owner and next action, taking it
from the driver's final report and the task records. Once the
existing amendment route restores that gate, an unaffected ready lane may
proceed while affected prerequisites remain unresolved. A defect that makes
no spec edit does not itself block an unrelated lane whose gate still passes.
There is no bypass, separate approved snapshot or new sealing authority.

On interruption resume from this record and reconcile the durable task,
packet, gate and review evidence; do not duplicate tasks, fabricate approvals
or rewrite starts. Report separately captured/triaged, checked and approved
where applicable, implemented, verified, and remaining work. Identify deferred
vendor-specific checks separately from completed source or host scope, without
blocking unrelated authorized scope. Only report propagation complete when all
applicable impact rows, downstream work, migration and verification have
resolved dispositions and required evidence, including current coverage and
both graphs. A deferred or unresolved downstream item remains work, not a
completed propagation. The specialized `planar:gap` skill retains its engine
gap scope. No merge or push authority is added.
