# Host capability contract

This reference packages the bounded evidence and intended host contract for
PRD-R39, PRD-R41, PRD-R42 and PRD-R50, TS-24.1 to TS-24.8, TS-7.6, TS-7.7,
TS-7.8, TS-7.10, TS-9.6, TS-9.8, TS-9.9, TS-17.12, TS-23.15, TS-24.9, TS-24.10 and TS-27.2, PRD-R51 and PRD-R52, TS-9.10, and layout entries LAY-7.1, LAY-7.2, LAY-11.1 and LAY-11.2. The minimal Codex dispatch instructions are implemented but their end-to-end
scenarios remain unverified.
The shared Markdown specs, packets and records remain authoritative. No
engine, database, MCP service or shipped runner is introduced, except the
one scoped digest helper of process introspection (TS-27.3) and the
watchdog script for long shell steps (TS-9.10).

## Resource capabilities

Follow `${CLAUDE_PLUGIN_ROOT}/references/lifecycle.md` (TS-19.9) for
ownership, child retirement and teardown. Use only a verified native capability
and proven mapping for an individual handle; the evidence below does not
establish a native agent-close API. Treat an unavailable capability as
unsupported and record it as the lifecycle reference directs.

## Evidence and surface

The project-local `reviews/codex-capabilities.md` records the procedures,
outputs and limitations of the 2026-11-15 local app-server probe with
codex-cli 0.169.0. A scratch plugin installed from a local marketplace using
a root manifest; an explicitly supplied installed skill resolved its bundled
reference from the cache. Targeted process-local overrides disabled the other
enumerated skills, and the test used scratch write roots. A fresh worker and
separate reviewer used `fork_turns: none`, with an independent byte check
between them; a second fresh session read the resulting files. This verifies
those primitives, not a complete Planar loop, cross-host handoff, global
isolation or an adversarial sandbox. Desktop and cloud surfaces were not
tested. The app-server transport exposed model and effort, but the agents did
not receive that metadata. An attempted agent-side native lookup failed at
subprocess initialization; it does not prove the metadata API unsupported.

Two bare `codex exec --ignore-user-config --ephemeral --json` attempts did
not discover the skill despite exit 0; the cause was not established. Do not
use them as a successful isolation recipe. The successful app-server path
used normal runtime configuration with targeted per-skill overrides and
explicit skill input. `skip_host_skill_discovery` also hid the probe skill.
Ephemeral `thread/read` with turns was rejected; retain live evidence and
durable artifacts rather than relying on recovery of that conversation.
The probe cache was removed, but the user config digest did not return to its
baseline; semantic equivalence was not established.

The separate project-local `reviews/codex-metadata-amendment-evidence.md`
records native collaboration calls with explicit model and effort and fresh
contexts, independent checks and review. Those calls completed, but responses
provided no backend model/effort observation; configured values were recorded
separately from `unavailable`. Historical Astra probes demonstrate primitives
only, not permission to use Astra in execution. The amendment permits missing
observations without requiring a nested lookup. The locally advertised catalog
and bounded tier dispatches are recorded in
`reviews/codex-model-allocation-evidence.md`; they are not universal
availability or measured model equivalence. The evidence covers the revised
prerequisite on the stated surfaces; full integration scenarios and mismatch
and negative cases remain pending.

## Dispatch and provenance requirements

Before a Codex execution step, validate the profile and available host
capabilities. Stop before the affected dispatch if a required pin, effort or
capability is missing or unsupported; never silently substitute or upgrade.
The shared serial `minimal` profile uses `gpt-6.1-terra` for the
selected driver, worker and spec checker, and `gpt-6.2-sol` for task and
spec reviewers and the process auditor (`introspect`), with `medium` effort on
each dispatched role and no new execution stage (TS-24.3). Pass full model and effort explicitly for every fresh-context dispatch.
These pins are frozen when authored or deliberately updated. Establish the
selected driver model and effort from host configuration or explicit operator
confirmation of both before execution; reading a worker pin does not switch or
identify the session. If either selected value differs, or the driver is Astra, switch or
resume in the required model before execution. Astra is drafting-only and is
never an execution driver, role or fallback. Advanced profiles, ladders,
autonomy and workflow parity remain deferred. A version-2 profile with
`driver: orchestrator` and the minimal topology runs on Codex only by the
dedicated route ("Dedicated orchestrator route" below); a version-1 Codex
profile is refused there (TS-24.10).

Worker and reviewer receive bounded packets in fresh separate contexts, share
the worktree with separate output ownership, and do not receive each other's
conversation. Checks are independent; only the driver writes task records.
For each Codex packet and result record `host: codex`, `configured_model`,
`configured_effort`, `observed_model`, `observed_effort` and
`observation_source`. Configured dispatch values are the actual requested
pins; observations come only from host runtime evidence. Record each absent
observation as `unavailable`, never infer identity from model output or promote
a configured value into an observation. Packets retain only observations
available at creation; add later evidence to the result or record. Preserve the
six-field log and qualify configured and observed sources as TS-24.4 requires.
On Codex the log's result field spells the qualifiers `host=codex`,
`model-source` and `effort-source`, as `task-record.md` shows (TS-7.10).
Driver actor values use observations or `unavailable`; an explicitly
established driver selection is configured provenance, not an observation.
Missing observations alone do not block work. An exposed mismatch is retained
and sets the task to `question` from any in-progress state (TS-7.7); the
decision is the operator's whatever the autonomy allowance, never the
decider's, and it comes before further task dispatch or approval; a mismatched
spec review does not satisfy its requested configuration.

An authored model-binding amendment creates a new configured profile identity.
Historical packets, results and observations keep the old requested pins and
outcomes. Neither a diagnostic nor a newer binding retroactively satisfies an
old dispatch, and a diagnostic role comparison is labelled separately from the
pinned acceptance scenario.

## Claude dispatch identity (TS-24.8)

Profiles keep full model IDs. The Claude Agent tool takes only a family alias
as its `model` parameter and the effort as its `effort` parameter. A Claude
dispatch passes both explicitly on every dispatch: the alias of the configured
ID's family (`claude-sonnet-5-5` as `sonnet`, `claude-opus-5-5` as `opus` and
`claude-haiku-5-5` as `haiku`) and the profile's effort. It does so even though
the tool's own description says to set `effort` only when asked; the profile is
that instruction. A full ID with no accepted family alias makes the profile
incompatible, and it is refused before the run. An alias-only dispatch surface
does not. Nor does a dispatching tool that has no effort parameter; the
Claude Agent tool has one, so this exemption never covers it.

The dispatched step's log line keeps the configured full ID and effort as its
actor model and effort. Its result field records
`configured-model=<full ID>`, `dispatched-as=<alias>`,
`dispatched-effort=<effort>` (the effort passed as the `effort` parameter, or
`unavailable`, with a reason, only when the dispatching surface has no effort
parameter, in which case the effort is never recorded or reported as applied)
and `observed-model=` the host-reported model with its source, or
`unavailable`. Neither the alias nor the configured ID is ever recorded as the
observed model. An Agent-tool return counts as an observed completion, with
that return as its source, not as an observed model. A value the surface does
not expose is `unavailable` with a reason (TS-7.5), and that standing host
limitation is not a new gap for each dispatch.

A family alias dispatches whatever model the host currently resolves it to, so
a configured ID that is not that model is not enforced on Claude: the record
shows the configured ID and the alias, and the observed model only when the
host reports one. A reported model of the configured ID's family is recorded
with its source and is not a mismatch. A reported model outside that family,
or a reported effort that contradicts the configured one where the host
reports one, is a host model mismatch: the task goes to `question` and the
loop follows its step 15 (TS-7.7,
`${CLAUDE_PLUGIN_ROOT}/references/loop.md`).

In workflow mode the script maps each configured ID to its family alias for
`agent()` as for the Agent tool, and the orchestrator records the same
qualifiers. That `agent()` needs the alias is an assumption the T-034 worker
verifies by a spike; the script follows the result: if `agent()` takes only the
alias, it passes the alias and records it as `dispatched-as`; if it takes a
full ID, it passes the full ID and records it as `dispatched-as`. These qualifiers are
spelled differently from the Codex fields of TS-24.4 and Claude records carry
no observed effort; the two are not unified, each host's records are read by
its own rule, and the comparison of two runs leaves out the observed values,
`dispatched-as` and `dispatched-effort` (TS-9.4).

Each implementation, review and check dispatch also gets its own start record,
whose path the dispatch gives beside the packet path (TS-7.6, TS-23.4); the
task record reference says what it holds and how the receiver checks it.

## Resources and handoff

On Codex, start with the discovered installed `skills/<name>/SKILL.md`;
from its directory read `../../references/hosts.md`. The package root is two
parents above that skill directory. In all bundled skills, role instructions,
references and profiles, interpret `${CLAUDE_PLUGIN_ROOT}/<path>` as
`<package root>/<path>`, including links reached transitively. This is path
resolution, not a claim that Codex sets the Claude environment variable.
Use that same root for bundled skills, agents, references and profiles. On
Claude Code, retain the host's `${CLAUDE_PLUGIN_ROOT}` substitution rules.
If discovery, the installed file or a linked resource cannot be resolved,
stop before the affected action. The probe verified the relative reference
read for a scratch skill, not these Planar files.

Keep project artifacts in the selected project and use explicit scratch homes
and writable roots for tests. A fresh session's access to files was observed;
the complete Planar resume state machine and cross-host handoff remain
unverified. Do not claim either direction proven without the required live
host scenarios.

## Interrupted run and host handoff

Usage exhaustion, cancellation, process loss, connectivity failure and a
deliberate stop are interruptions, not successful steps or failed reviews.
Before replacement dispatch, require confirmation that the previous driver
and all its children have stopped (TS-24.5). An explicit operator statement that they stopped is enough;
do not ask again. A request to continue or resume, or a bare "continue",
"go on", "yes" or "ok", is not that statement: it doesn't say the previous
driver stopped. Without it, dispatch nothing and write nothing to the
project (no record line, header, observation file, gap, `decisions.md`
heading or `reviews/run-status.md` entry), and ask the operator once
whether the previous driver and all its children have stopped. If the
answer doesn't say they stopped, say so and keep waiting. A parent reaching
its limit alone does not establish that its children stopped. This is a
single-run protocol, not a lock or lease.

A confirmation doesn't outweigh evidence that the previous driver is still
writing. Before the session's first write, read again what it read first:
the task records, `decisions.md`, `reviews/` and the Git state of the working
tree in use. If anything changed that this session didn't write, such as a
new record line, a new commit or a new cleanup file, the previous driver is still running. Stop
before writing, and tell the operator what changed and when. This is the
unattributed-change stop (TS-7.3) applied to the project's files, not a second request for confirmation.

The receiving session needs the project location and a continuation request.
Read its existing specs, records, packets, artifacts and Git state; do not
require the previous transcript, provider cache, final handoff message or a
source-vendor model call. The receiving session also runs no command of the
source host's CLI, not even its version command (`codex --version` or
`claude --version`); it takes the source host's CLI version from the records,
as the hand-off run's own provenance and the log lines give it. Verify approval digests, working tree identity,
profile compatibility and attribution before work. Stop and identify changed
digests, an unrelated tree, ambiguous changes or precisely which required
packet or evidence is missing; never invent evidence from conversation.
Ambiguous changes are the unattributed changes of the loop reference's
"Uncommitted work and attribution"; paths the replicate step wrote are
attributed. They are checked in the working tree the run uses, under either
`worktree` value, as the opening paragraph of "At the start of every run"
says, and put to the operator before any record, header, gap, `decisions.md`
or `reviews/run-status.md` write. The stop resets, restores and
deletes no file.
Explain the recovered task and attempt, completed steps, first unfinished
step and any blocking capability to the operator before dispatch.

Before the first resumed stage, read the complete selected packet for the
recovered task and attempt. Read the completed worker's packet even when the
next step is checks or the existing check result advances the task to review.
Verify its selection and candidate evidence against the durable record and
completed artifacts. Apply the task record's replacement and omitted-start
rules where needed. Stop and report a blocked or incomplete required packet
read. Preserve completed checks that apply to the same candidate.

Resume by the task record and loop references. A complete worker report goes
to checks, while a partial worker step is rerun with its selected
(authoritative) packet and a partial-change note. Reconcile a completed file whose log is stale. Rerun
an incomplete check or review, preserving completed independent results that
still apply to the same candidate. Finish interrupted approval and commit
bookkeeping without duplicate approvals or commits. Preserve numbered evidence,
verdicts, attempts and policy limits. A host change is not a failed review and
does not reset revision or stall counters.

A host change re-renders no packet (TS-24.9). A retried worker or reviewer is
given the same selected packet as before, with a fresh start record that names
its predecessor (TS-7.3, TS-7.6); a completed packet is replaced only when it
is malformed (TS-7.2). This holds for worker and reviewer packets alike. The
reused packet's resolved configuration still records the dispatch it was
rendered for. The new dispatch's host and binding are not written into the
packet: they are recorded in its start record and its log line (TS-7.10), and
a Codex result block the new dispatch writes records that dispatch's own
values (TS-24.4).

A compatible profile switch is one where the new profile has the same stages,
reviewer focuses and limits as the old one for the task's remaining steps, and
differs only in its host bindings (TS-17.9). One exception is named: replacing
a substituted test agent with the real agent, or the reverse, for example a
stuck reviewer with the reviewer (TEST-2.6), changes a reviewer's agent, not a
host binding, and is still a compatible switch. It is recorded as a change of
the reviewer's identity, and a review in progress is run again under the new
identity. A compatible profile switch affects future dispatches only: it
neither rejudges completed evidence nor removes required stages. Block an incompatible
profile at the affected dispatch and explain the missing stage or capability.
Blocking it clears no revision or stall limit and does not unblock a `blocked`
task.
A required source-host check remains pending while that host is unavailable;
a target-host result cannot substitute for it or unblock approval. Workflow
mode and its automatic fallback remain Claude-only. Report unsupported Claude
workflow or richer-profile requirements instead of reducing them to Codex
minimal behavior.

## Host selection and compatibility

Each skill selects its host before acting. On Claude Code,
`${CLAUDE_PLUGIN_ROOT}` resolves to the plugin and bundled roles dispatch as
`planar:<name>`. On Codex, use the package-root rule above; Claude front matter does not
register Codex agents. For a bundled role named by a profile, select
`agents/<name>.md` under that root, read the complete file and deliver its
instructions to a fresh, separate context together with only the bounded
dispatch inputs required for that role. Pass the profile's explicit model and
effort. The receiving context must follow the role's restrictions, including
its output ownership and review rules, and resolve its bundled links by the
same package-root rule. The role instructions are dispatch instructions, not
extra packet content. Refuse the profile or stop before dispatch if the role
file, fresh context, instruction delivery, restrictions or required pins
cannot be honoured. The native fresh-dispatch probe did not exercise the
actual Planar role files; this contract does not claim it did.

A profile is compatible only when the host can resolve its roles and honour
its model and effort requirements; on Claude, "honour" means the family-alias
rule above (a full ID with no accepted alias is refused; an alias-only surface
is not a reason to refuse). Effort is passed as the Agent tool's `effort`
parameter, and a surface that lacks one is recorded `unavailable`, not
refused. Refuse an incompatible profile before the
run; do not substitute a role or model. The existing references remain the
sole definitions of loop state, packets and approval. The root portable
manifest packages the skills; it does not itself establish role dispatch or
end-to-end Planar integration.

## Roles outside the loop (TS-17.12)

The `auditor` and the `gate-reviewer` judge evidence outside the task loop, on
the profile's `audit` and `gate_review` bindings
(`${CLAUDE_PLUGIN_ROOT}/references/profiles.md`).

- **Claude Code.** A running session keeps the agent list it loaded at start,
  so neither role can be dispatched until the plugin is reinstalled and the
  session restarted after the role's agent file is added. That is a stop for
  the operator, which the readiness pass lists
  (`${CLAUDE_PLUGIN_ROOT}/references/loop.md`, "Readiness pass"); a driver
  cannot restart its own session and installing changes a user installation.
  The stop names the source to load: the run's worktree copy,
  `<worktree>/plugins/planar`, through `claude --plugin-dir`, or an install
  from the repository after the run's branch is merged. `make install-claude`
  installs from the repository checkout, not from the worktree. Which copy wins
  when a `--plugin-dir` plugin has the name of an installed one is not sourced,
  so the stop tells the operator to disable or uninstall the installed
  `planar@planar` before loading the worktree copy with `--plugin-dir`. Until
  then a gate outside any task is held by the independent reviewer of TS-17.15,
  and no design gate is held.
- **Codex.** The role file is delivered as "Host selection and compatibility"
  says. The shipped profiles bind neither role on Codex, so both refuse before
  dispatch.

## Session audit capture (TS-7.5, PRD-R35)

Follow `${CLAUDE_PLUGIN_ROOT}/references/task-record.md` for invocation and
observation records (TS-7.5, TEST-I12). Prefer actual dispatch return metadata,
host events or supported host metadata access, with a source for each identity
and locator. The observed Codex collaboration dispatch return exposed canonical
task names for routing and status, not native IDs or locators. Keep that
finding scoped to the return; do not infer identity from a name.

On the verified Codex host, use a supported tool in the subject's own context
to inspect only the named nonsecret `CODEX_THREAD_ID` and `CODEX_SESSION_ID`
environment values when available. Record exact values, source and checked time;
do not dump the environment or read authentication data. The former identifies
the reporting thread on this surface; the latter may be shared by the root
session and its children. Do not use the shared session value as a child's
thread ID or infer parent links from equality. Preserve native parent-thread
relationships only when metadata or events confirm the subject and its exact ID.
Keep native agent type, including `default`, distinct from the assigned work
role, host agent ID and collaboration path.

A child may supplement the parent's dispatch observation with its own
tool-sourced values; a bare model self-report is insufficient, and the parent
must not depend exclusively on a child that may crash. If values or supported
metadata are absent or denied, record `unavailable` and the reason; do not
borrow the parent's identity or repeatedly probe a known-unavailable surface.
Availability on earlier container runs, other Codex builds or Claude is not
established. Earlier unavailable observations remain valid for their time and
surface.

Locator discovery is optional: search only for a known exact ID within a known
configured session root, inspect bounded `session_meta` first, and accept a
path only if its metadata ID matches. Confirm exposed parent and agent-path
metadata before assigning lineage. A path pattern is not proof; do not scan
unrelated session content or copy transcripts by default. Record the
configured-root-relative or home-relative locator, source, host/local/container
scope, checked time and availability. A verified file is not a retention
guarantee. Claude hook documentation describes identifiers and transcript
paths, but does not establish visibility here or authorize installing hooks;
live proof remains separate. Do not advertise either surface as audit-linked
without the proof required by the task-record reference.

## Waiting (TS-9.8)

The rule these idioms serve is in `${CLAUDE_PLUGIN_ROOT}/references/lifecycle.md`,
"Waiting". Only a session driver ends its turn with work outstanding, and only
to await the host's completion notice of a dispatch already recorded as
started, after recording that wait. A dispatched orchestrator waits through a
dispatch that blocks until the agent returns, as this file records per
surface (a foreground dispatch on headless `claude -p`, measured on 2.1.331;
`wait_agent` on Codex), and never ends its turn to wait. On Claude Code's
interactive CLI no dispatch blocks, so a skill-mode `driver: orchestrator` run
is refused there (the run skill, "Check 1. The profile"), and the workflow
orchestrator's wait there for its own `decider` and in-run `spec_check`
dispatches is open (TS-Q13). A dispatch outside any
task is entered in `reviews/run-status.md` first, which stands in for the
`started` line. Drivers never poll, except by the one idiom named below for
work that is not a dispatch.

Each idiom below was measured on the surface and host version named with it:
by T-065 (2026-11-25; headless `claude -p` 2.1.331 and `codex exec` 0.172.0)
and, for Claude Code's interactive CLI, by T-072's two measuring sessions
(2026-11-30; 2.1.332). Nothing is given that was not measured. The idioms by
which a Codex parent awaits a dedicated orchestrator and the orchestrator
awaits its children are in "Dedicated orchestrator route" below. No Claude
Code idiom for the dedicated route is verified, since that half of the route is
off until a later amendment verifies one (TS-9.9); for other waits on the
interactive CLI only the recorded facts under "Interactive CLI" and the bounded
`perl` wait are known.

A session under `driver: orchestrator` may end its turn in a third case,
beside an auditor and a gate reviewer it dispatched itself outside a task: it
has dispatched a dedicated orchestrator and has written that orchestrator's
`reviews/run-status.md` entry and its wait (TS-9.8, TS-9.9).

### Claude Code

Measured on headless `claude -p` (Claude Code 2.1.331, 2026-11-25), with the
Bash shell of the tool running zsh 5.9 and no `timeout` command installed.

Session driver (the main session of the process):

- Longest blocking call. A Bash call with a `timeout` of 900000 ms was
  accepted; a call that long was not run. A call whose `timeout` ends first is
  not killed: a `perl -e 'sleep 40'` call with a `timeout` of 20000 ms returned
  at 20 s with a message that the command was moved to the background and a
  completion notice would follow, and the command kept running.
- A foreground `sleep 3` ran and was not blocked. Longer foreground sleeps
  were not measured, so a wait inside a command uses `perl -e 'sleep <n>'`.
- A foreground Agent dispatch blocks until the agent returns: a 60 s child
  returned its result 62 s after the call, and the session's next line came
  only after the child's last line.
- A background Agent dispatch (`run_in_background: true`) is accepted. When the
  session ended its turn at once, the process did not exit; it stayed alive
  until the child finished, and the completion notice started a later turn of
  the same session. So in `claude -p` a background completion notice resumes a
  session driver.
- Polling idiom for work that is not a dispatch: start the work as a
  background Bash call, then wait with the Monitor tool and an until-loop on a
  marker file, bounded by the tool's `timeout_ms` (120000 ms measured). Monitor
  returns at once; its event, delivered when the marker appears, starts a later
  turn. Use it only for work that is not a dispatch and that outlasts the
  call limit, with that bound.

Dispatched orchestrator (a subagent the main session dispatched in the
foreground). These measures were made on headless `claude -p` 2.1.331 and do
not hold on the interactive CLI, where no dispatch is foreground ("Interactive
CLI" below):

- A Bash call with a `timeout` of 900000 ms was accepted.
- A dispatched subagent's own foreground Bash call was moved to the background
  after running for 180 s, although its `timeout` was 600000 ms; the tool said
  "Command was moved to the background after running for 180s". This was seen
  incidentally on 2026-11-25 (Claude Code 2.1.331), outside the planned
  measures and with no recorded log line, so a subagent's longest foreground
  shell call is taken as 180 s, not the accepted `timeout`.
- Its own foreground dispatch of a child blocks until the child returns, as
  for the session driver: the child's 60 s run, and the next line of the
  orchestrator after it.
- Ending its turn returns it to the session at once: the session received the
  orchestrator's result in the same second as its last line, the orchestrator's
  log has no later line, and a background child it had dispatched kept running
  and finished after the orchestrator had returned. The session saw that child
  only as a later completion notice. So an orchestrator that ends its turn to
  wait is gone, and does not see its child finish.
- Monitor is available to a dispatched subagent and starts there; the
  completion notices of its background work were queued to it.
- Because Monitor returns at once, its event needs a later turn, and ending the
  turn returns the orchestrator to the session, a dispatched orchestrator has no
  usable polling idiom on Claude Code. The clause of `orchestrator.md`, "except
  by the idiom `hosts.md` names", is therefore empty for it.

#### Interactive CLI

Measured on Claude Code's interactive CLI (`claude` in a terminal; 2.1.332,
`entrypoint` `cli`, `--permission-mode manual`) by T-072's two sessions on
2026-11-30 (`scratch/scratch-t072-measure/measure.md` and
`scratch/scratch-t072-measure2/measure.md`, by G):

- The Agent tool has no `run_in_background` parameter: its schema offers
  `description`, `effort`, `isolation`, `model`, `prompt` and `subagent_type`,
  in the session and in a background orchestrator. Every Agent call, the
  session's and a background orchestrator's, returned "Async agent launched"
  within 33 ms, a call that passed `"false"` as a string included (G9a, G9b;
  first session G2, G2b). So no dispatch blocks on this surface.
- The completion notice of a dispatch started a later turn of the session by
  itself, about 1 s after the notice (G9a; first session G5).
- A child's completion notice once woke a background orchestrator 80 ms after
  that orchestrator ended its turn (G9b2). This is one observation, not
  designed and not an idiom, and `claude -p` 2.1.331 measured the opposite
  ("Dispatched orchestrator" above).
- Each permission prompt of a background orchestrator and of its child reached
  the operator, who allowed it once; none was denied (first session G3).
- So the session driver waits for every dispatch as the exception of
  `lifecycle.md`, "Waiting", says: it records the dispatch's start, then its
  wait, and ends its turn until the completion notice. The same holds for the
  session's own auditors and gate reviewers outside a task, and for a design
  gate under `driver: session`. A `perl` sleep repeated until the notice
  reaches an orchestrator is a polling loop on a dispatch (TS-9.8) and was not
  measured for an orchestrator. An orchestrator cannot wait on this surface for
  a dispatch, so a skill-mode `driver: orchestrator` run is refused there by
  the run skill's profile check (`plugins/planar/skills/run/SKILL.md`,
  "Check 1. The profile").

### Codex

Measured on `codex exec --json` (codex-cli 0.172.0, originator `codex_exec`,
source `exec`, 2026-11-25), with the driver and the child both on
`gpt-6.1-terra` and effort `medium`. Run it with standard input from
`/dev/null`: with an open input it prints "Reading additional input from
stdin..." and waits.

Driver session:

- Shell calls. The shell tool has no timeout argument, only `yield_time_ms`,
  declared as defaulting to 10000 ms with an effective range of 250 to 30000
  ms. A call returns when it yields, with the command still running as a
  session: `perl -e 'sleep 120'` returned at 10 s and `perl -e 'sleep 300'`
  with `yield_time_ms` 30000 returned at 30 s, neither complete. The longest
  blocking shell call is 30 s.
- Agent wait. `wait_agent` declares "Defaults to 30000, min 10000, max
  3600000" ms. With 10000 ms it returned `timed_out` after 10 s. With 3600000
  ms it was accepted and blocked until the child returned, 408 s later, and
  returned `timed_out: false`. The longest bound accepted is 3600000 ms, seen
  to block for 408 s of it with no clamp; each later call to the same wait
  uses that bound ("Dedicated orchestrator route" below relies on it).
- `spawn_agent` returned at once while the child ran.
- A background child does not outlive the process: when the driver ended its
  turn without waiting, `codex exec` exited, the child's turn was aborted as
  interrupted and it never finished, and no later driver turn started. A Codex
  driver therefore waits for its children with `wait_agent` and does not end
  its turn to wait.
- No polling idiom was measured on Codex, so none is named.

### Bounded commands

There is no `timeout` command on the measured hosts. A time limit is the Perl
form below. Under both `zsh -c` and `bash -c`, with the same single-quoted
text, `perl -e 'alarm 5; exec @ARGV' perl -e 'sleep 30'` ended after 5 s with
exit status 142 (128 plus SIGALRM), so the form is quote-safe in both shells:

```sh
perl -e 'alarm <seconds>; exec @ARGV' <command>
```

The Perl form is for a command bounded at a few minutes or less. A longer step
runs through the watchdog of "Long shell steps" below.

## Long shell steps (TS-9.10)

Every actor of a run, the session, the driver and every dispatched role, runs a
shell step that may last longer than a few minutes through
`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/watchdog.py run`, and declares its kind.
The script is standard library Python, needs no `timeout` command, and starts
the step as the leader of its own process group. It finds the step's process
tree by parent links, descendants that started their own session or process
group included, so the idle check and a kill reach every descendant, not only
the process group. A gate reviewer's single shell call once blocked for 4 h 13 m and
stopping the agent did not end it (`reviews/introspect-2.md`, quick-F9);
bounding the step in the step's own process is what the watchdog adds.

```sh
# work: a step meant to make progress. Standard input is closed.
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/watchdog.py run --kind work --hard 1800 \
  --heartbeat <project>/scratch/scratch-watchdog/<invocation-id>-1.json -- make evals-test

# wait: a step meant to wait, on a process, a log or a file. Name one target.
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/watchdog.py run --kind wait --target-pid <pid> \
  --heartbeat <project>/scratch/scratch-watchdog/<invocation-id>-2.json -- <command>
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/watchdog.py run --kind wait --target-log <log> --idle 600 \
  --heartbeat <project>/scratch/scratch-watchdog/<invocation-id>-3.json -- <command>
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/watchdog.py run --kind wait --target-file <file> --hard 3600 \
  --heartbeat <project>/scratch/scratch-watchdog/<invocation-id>-4.json -- <command>

# wait on the operator: standard input stays open.
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/watchdog.py run --kind wait --operator --target-pid <pid> \
  --heartbeat <project>/scratch/scratch-watchdog/<invocation-id>-5.json -- <command>

# no declared kind: only reported, never killed.
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/watchdog.py run \
  --heartbeat <project>/scratch/scratch-watchdog/<invocation-id>-6.json -- <command>
```

What each kind means:

- `work`: killed when neither the step's output nor the CPU time of its process
  tree has grown for `--idle` seconds (300 by default), or at `--hard`, which is
  required. The tree's CPU time includes that of descendants that have exited,
  so work done by short-lived children counts as progress. The script reads CPU
  time from `/proc` on Linux and from libproc on macOS, and otherwise cannot
  read it. Where it cannot, the heartbeat records `cpu: unavailable` and the
  step is never killed at its idle limit (decision 135). Standard input is
  closed, so a hidden prompt fails at once.
- `wait`: the caller names what the step waits on, with `--target-pid`,
  `--target-log` or `--target-file`. Silence never kills it. It is killed only at
  an explicit `--hard` deadline. With none, a target that shows no life (a
  process gone, a log or file missing or still for `--idle` seconds) is flagged
  in the heartbeat and reported, never killed.
- No declared kind: the step is only reported, never killed. Silence never kills
  a `wait` or an undeclared step.

The heartbeat file is `scratch/scratch-watchdog/<invocation-id>-<n>.json` in the
project directory (LAY-11.2). `<invocation-id>` is the invocation of the actor's
start record or `reviews/run-status.md` entry; an actor with neither uses a name
unique to its work, such as `introspect-<n>`. `<n>` counts that invocation's
watched steps from 1. Only the script writes the file, so a role that writes
nothing else still runs the step. The actor that runs a step with no task record
to log it in, such as the introspect session, removes its own heartbeat file
once it has reported the step's result (LAY-11.2). A heartbeat that no task and
no `reviews/run-status.md` entry accounts for, such as one an interrupted
introspection left, is reported in its scope and removed by the next
`introspect` run (TS-7.8).

Exit codes of `run`: the step's own; 121 for a refused command line, which
starts nothing; 122 when the command cannot be started; 124 for a kill at the
hard limit; 125 for a kill at the idle limit; 128 plus the signal when the
watchdog itself is signalled, which kills the tree first. A kill also prints
one line on standard error, `watchdog: <kind> step killed at its <idle|hard>
limit of <n> s: process tree of <pid>, <step>`. The caller reports a kill as the
step's result, never as a pass (PRD-R46).

Fields of the heartbeat, one JSON object:

- `step`, `kind` (`work`, `wait` or `undeclared`), `command`, `pid` (the step's
  process, the root of its tree and its group ID) and `watchdog_pid`;
- `start`, `last_progress` and `last_progress_source` (`start`, `output`, `cpu`
  or `target`), all UTC;
- `hard_limit_s`, `idle_limit_s` (300 when defaulted) and `deadline`;
- `target`, `operator`, `flagged`, `flagged_at`, `cpu` (`ok` or `unavailable`)
  and `reported`, a list of one-line notes;
- `end`, `exit_code` and `reason`, all `null` until the step ends, then
  `exited`, `idle-limit`, `hard-limit`, `signalled` or `start-failed`.

The script rewrites the file only for the step's own progress, a flag change, a
report line or the end, never on a timer, so a fresh `last_progress` proves the
step is alive and no watcher refreshed it.

`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/watchdog.py status <file or directory>...`
prints one line per file, `<path>: <state> (<reason>)`, and kills, removes and
changes nothing. The states are:

- `ended`: the heartbeat records an end;
- `stale`: no end, and either the watchdog's process is gone, or a `work` step's
  last progress is older than its idle limit plus one minute, unless the step
  is unmeasured;
- `flagged`: a `wait` step whose target shows no life, with its watchdog alive.
  A flagged step is not stale;
- `unmeasured`: a `work` step whose heartbeat records `cpu: unavailable`, with
  no end and its watchdog alive. It is not stale, it is reported, and anything
  further is a question for the driver or the operator;
- `live`: anything else;
- `unreadable`: the file cannot be parsed. It counts as stale.

It exits 1 when any file is stale or unreadable, and 0 otherwise. A path that
does not exist holds no heartbeat, so `status` on a project with no
`scratch/scratch-watchdog/` prints nothing and exits 0.

The watchdog bounds the process, not the host's call. A caller whose step
outlasts its call limit still waits as "Waiting" above says, and the watchdog
adds no wait idiom. Anything uncertain goes to the driver, or to the operator,
as a question, never a kill. No monitoring agent runs for ordinary steps. For an
operator-attended live session driven through a terminal multiplexer, the
session may run a low-cost monitor agent that reads the pane and tells the
operator when a dialog waits; it never kills a process or refreshes a heartbeat,
and it is session tooling for that session, not a plugin role.

### Stopping an agent on Claude Code

On Claude Code a stop of a dispatched agent may only be queued, so a replaced
agent counts as live until its completion notice arrives. In
`reviews/introspect-2.md`, quick-F9, a gate reviewer's single shell call ran
from 2026-11-25T15:39:35Z to 19:52:43Z, and the stop at 16:17:40Z did not end
it.

## Dedicated orchestrator route (TS-9.9, TS-24.10)

On the dedicated route the session is the parent: it dispatches one
orchestrator, which dispatches every execution role, and the chat stays free
for the operator while a round runs. `loop.md`, "The dedicated route", gives
the rules; this section gives only the host facts they use. Only the Codex form
is recorded here. The Claude Code half of the route is off until a later
amendment verifies a wait idiom there (TS-9.9). A skill-mode
`driver: orchestrator` run is refused on Claude Code's interactive CLI (the
run skill, "Check 1. The profile"). On another Claude Code surface, or in
workflow mode, it keeps the run skill's dispatch of its orchestrator (PRD-R28)
and takes no surface check.

### Verified surfaces and versions

- Codex: the verified surface is the terminal Codex app (codex-tui, launched as
  `codex` in a terminal) attached to the shared app-server daemon, whose rollout
  line 1 reads `originator: codex-tui` and `source: vscode`.
  `source: vscode` marks a terminal `codex` attached to that daemon, not every
  terminal `codex`: a standalone terminal `codex`, which starts its own
  `codex-code-mode-host` child, reads `source: cli`, is unverified, and the run
  skill's profile check refuses it. *Assumption:* the `-c` flag is what started
  T-071's standalone launch, since it is the only flag that differed. Child
  threads read
  `thread_source: subagent` and `multi_agent_version: v2`. The verified
  minimum is codex-cli 0.172.0. Evidence: the two probes of 2026-11-24 and the
  read-only surface record of 2026-11-25 (`reviews/codex-capabilities.md`,
  "Dedicated orchestrator in the Codex chat, 2026-11-24" and "Verified surface
  for the dedicated route, 2026-11-25"), both on codex-cli 0.172.0. The T-071
  live chats of 2026-11-28 and 2026-11-29 (`tasks/T-071/record.md`) show the
  standalone launch reading `source: cli` and the daemon-attached launches
  reading `source: vscode` (TS-24.10).
- Feature state seen on 2026-11-25: `codex features list` showed `multi_agent`
  "deprecated true" and `multi_agent_v2` "stable false". What selected the v2
  children is not explained by that state, so it is recorded as unexplained.
- A version at or above the minimum is accepted, and the readiness pass flags a
  newer one for re-measure (`loop.md`, "Readiness pass"). An older version,
  another surface (for example a standalone terminal `codex`, whose line 1 reads
  `source: cli`, or `codex exec`) is unverified, and the profile check of the
  run skill refuses it (TS-9.6, the one place that refusal is defined). That
  check runs before any child exists, so it refuses only the surface and the
  CLI version. A child version other than `v2` is checked after the spawn
  ("The parent's idioms").
- Claude Code: no surface or minimum version is verified while that half of the
  route is off. 2.1.332 is the version T-072 measured on, not a verified
  minimum, and `claude -p` cannot carry the route, since it takes no operator
  turn, which the route needs (TS-9.9; "Claude Code, measured while that half
  is off" below).

### How a Codex session reads its own surface

- Run `printenv CODEX_THREAD_ID` as its own command.
- Find `rollout-*-<thread-id>.jsonl` under `~/.codex/sessions/` by name. The
  date directories use local time, and a resumed thread stays in its creation
  day.
- Read line 1 only, and take `originator`, `source` and `cli_version`. Read
  nothing else of it, and never `~/.codex/auth.json`.
- An unset variable, or a missing or unreadable line 1, is an unknown surface,
  which is refused.
- The feature state is the output of `codex features list` when that command
  runs, and `unavailable` otherwise.

Evidence: in probe 02 `CODEX_THREAD_ID` matched the parent's native thread
(`scratch/t071-host-probe-u_dgtdo2/live-02/parent-second-turn.md`).

### The parent's idioms

Measured on the Codex chat, 2026-11-24, codex-cli 0.172.0, on the verified
surface.

- Spawn the orchestrator with `spawn_agent`, giving the explicit
  `driver_execution.codex` model and effort, a fresh context
  (`fork_turns: none`) and the complete `agents/orchestrator.md` instructions.
- The call returns at once with the agent path (`task_name`), which is the
  handle recorded first.
- The thread ID is taken from the child rollout whose line 1 has
  `parent_thread_id` equal to the parent's own `CODEX_THREAD_ID` and whose
  agent path ends in that task name ("Session logs for process
  introspection"). In the same read of line 1 the parent takes the
  orchestrator's `multi_agent_version` and records it in the orchestrator's
  `reviews/run-status.md` entry (`lifecycle.md`, "Progress, handoff and last
  observation"), where the handle and thread ID are already filled in, before
  it yields. A value other than `v2` is an exposed contradiction (TS-24.10).
  The orchestrator is already running, so the parent stops it by the route's
  own means: it appends a stop request for the run to
  `reviews/stop-request.md` (`loop.md`, "The dedicated route", "Stop
  requests"), records the version found in the entry, does not yield as if the
  round were sound, dispatches no successor, and reports the version and the
  request to the operator. The orchestrator finishes its current step, makes
  no further dispatch and approves no task. The parent never interrupts or
  steers it.
- After the wait is recorded, the parent ends its turn. The orchestrator and
  its children keep running (probes 01 and 02).
- On a later turn the parent reads the status with `list_agents` (probe 02:
  `running`) and the outcome from the task records.
- Automatic wake-up was not shown, so nothing here promises it. A return while
  the parent is yielded waits for the parent's next turn.
- The parent never uses `interrupt_agent` or a steer to stop or steer a live
  orchestrator (TS-24.10).
- Closing a handle with `close_agent` was not exercised, so that limitation is
  recorded once (`lifecycle.md`).

### The orchestrator's idioms

- It waits for each child with `wait_agent` at the longest bound T-065
  recorded, 3600000 ms. A `timed_out` return is followed by the same call on
  the same child. The repeat continues one wait and is not polling (TS-9.8).
- It never ends its turn to wait.
- Probe 01 showed the nested spawn of a fresh worker and reviewer and their
  `parent_thread_id` lineage.

### Another session

*Assumption:* no evidence shows what a second Codex session can list. A
session that did not spawn the orchestrator reads that thread's rollout, found
by its thread ID. A last turn with no `task_complete` or `turn_aborted` event
reads as live only while the orchestrator's process is alive: the host's own
listing or an observed process decides, and the rollout alone is not proof of
liveness, since an orchestrator killed or cut off leaves no terminal event. A
terminal event reads as finished. When the process is gone and the last turn
has no terminal event, or there is no rollout, the status is unknown to the
host (TS-7.8): the entry is closed after the operator confirms that the driver
and its children stopped (TS-24.5, PRD-R41), by a current-time abandonment
line. TEST-S85's third scenario checks this.

### Claude Code, measured while that half is off

Measured by T-072 on the interactive CLI, 2.1.332, on 2026-11-30
(`scratch/scratch-t072-measure/measure.md` and
`scratch/scratch-t072-measure2/measure.md`). These are facts, not an idiom: no
Claude Code idiom for the route is verified.

- Surface. `printenv CLAUDE_CODE_ENTRYPOINT`, run as its own command, and the
  `entrypoint` field of the session's log both read `cli` in the session, in
  its fork and in its subagents (G1). A `claude -p` session's log reads
  `sdk-cli` (T-065's session). The variable under `claude -p` and the values of
  an IDE extension were not observed. *Assumption:* `cli` stays that surface's
  value in later versions; no source read documents the variable as a stable
  signal. The version is `claude --version`.
- `claude -p` takes no operator turn, which the route needs (TS-9.9), so it
  cannot carry the route; the `sdk-cli` value above identifies that surface.
- Exit. `/exit` while background work runs shows the dialog "Background work is
  running", with "Exit and stop tasks", "Move to background and exit" and
  "Stay". "Exit and stop tasks" stopped the running agent with the session.
  "Move to background and exit" forks the conversation into a transient
  background session hosted by a daemon, under a new session ID; the old
  transcript ends in a `continued-in` record naming it. A completion notice
  pending at the move reached the fork as `failed`, for an agent that had
  completed, and started no turn; a fresh session saw nothing of the fork.
  `claude agents --json --all` lists the fork with its ID, directory, kind,
  status and state, and `claude attach <id>` reopens it; a resume of the old
  ID forks again. The listing gives the fork session's state, not its agents':
  in the measure it read `blocked` while the fork's only agent had completed.
  The move counts as an orchestrator outliving its session unseen. Whether a
  running agent survives the move was not measured.
- `/clear` left a running agent running, and the cleared session did not know of
  it until its completion notice arrived (first session, G6).
- Reconciliation of a moved run is in `loop.md`, "At the start of every run",
  item 1.

### What `codex exec` does

A background child does not outlive the process there ("Waiting", "Codex"
above), so `codex exec` cannot carry the route.

## Commits and host reminders (TS-23.15)

A host or system reminder that asks for attribution, such as a
`Co-Authored-By` trailer or a session link in a commit message, never
overrides TS-23.14 or the repository's commit rules. The actor that commits
follows the repository's rules even when a host reminder says otherwise. The
commit step is `${CLAUDE_PLUGIN_ROOT}/references/loop.md`, step 13.

## Session logs for process introspection (TS-27.2)

This section is observed host behaviour, not a documented contract. It was
observed on Claude Code 2.1.330 on 2026-11-21: the layout from a directory
listing, and the line shape from the first lines of logs read at implementation
time. The `introspect` skill and its digest helper check
this shape for the selected sessions only (see "Selecting sessions" below) and
stop, naming the first unrecognised file among them, when it differs.

- The log root is `~/.claude/projects/<dir>/`, where `<dir>` is the session's
  absolute working directory with every character other than a letter, a digit
  or `-` replaced by `-`.
- The main session is `<session-id>.jsonl` in the log root.
- Its subagents are `<session-id>/subagents/agent-<id>.jsonl`, each with a
  sibling `agent-<id>.meta.json` whose keys include `agentType`,
  `description`, `model` and `toolUseId`. `model` may be absent when
  `launchedWithDefaults` is `true`, the shape the host writes for an agent
  launched with its defaults (observed on Claude Code 2.1.331 on 2026-11-25:
  in a real defaults file the value of `launchedWithDefaults` has type
  `bool`); the helper then records that agent's model as null. Without
  `launchedWithDefaults: true` a missing `model` is unrecognised.
- `<session-id>/tool-results/` is not read.
- Each log line is a JSON object with a string `type`. `user` and `assistant`
  lines carry `timestamp` and `message.content`, a string or a list of
  objects with a string `type`.

Selecting sessions (both hosts). A Claude session, or a Codex thread, is
selected when a line of its own log, or of one of its subagents' logs on
Claude, has a timestamp inside the span: `since` inclusive and `until`
exclusive, the digester's window. The selection pre-pass reads only each
line's timestamp and passes over a line it cannot parse. When the span has no
bound, every session is selected. A session that is not selected is skipped
without being checked, so an older log of another shape never stops an
introspection; the helper counts the skipped sessions and names each in its
summary, and the skill reports them in the scope. A selected session whose
lines in the span are none of the kinds the helper digests yields no digest;
it is counted as selected, not skipped, and named in the summary as having no
digest.

The Codex layout was observed with codex-cli 0.171.0 on 2026-11-21, from file
names, key names and value types only. On Codex:

- The roots are `~/.codex/sessions/<YYYY>/<MM>/<DD>/`, whose date directories
  use local time, and `~/.codex/archived_sessions/`, one flat directory.
- A log is `rollout-<YYYY-MM-DDTHH-MM-SS>-<thread-id>.jsonl`, the thread ID
  being a 36-character UUID. Older logs are compressed as `.jsonl.zst`, which
  the helper reads with Python 3.14 or later.
- There is one file per thread: one for the root session and one for each
  subagent. Each line is a JSON object with a string `type` and `timestamp`
  and an object `payload`; a thread that has `subagent_history_start_ordinal`
  also gives every line an integer `ordinal`.
- A resumed thread appends to its original file, which stays in the date
  directory of the day the thread was created, so a thread with lines in a
  span can lie in an earlier directory.
- Line 1 is `session_meta`, the thread's own identity: its `payload.id` is the
  thread ID in the file name, and it has `cwd`.
- Lineage comes only from `parent_thread_id` in `session_meta`, never from
  file names, the time or `CODEX_SESSION_ID` ("Session audit capture"). A
  spawn call in the parent is matched to its child by the last `/` segment of
  the child's `agent_path` and the call's `task_name`.
- A forked subagent has `subagent_history_start_ordinal`. Its lines with a
  lower `ordinal` are the parent's history copied in, and are skipped.
- These lines become digest lines: `message` of role `user` or `assistant`,
  `agent_message`, `function_call`, `custom_tool_call`, their outputs, and the
  `event_msg` kinds `turn_aborted` and `task_complete` with an error. A
  `turn_context` gives the model. Other lines are counted and not digested.
- An output has no error flag. The output of an `exec` starts with
  `Script failed` when it failed, and the helper marks that as a tool error.

The project's threads are chosen from the bounded first line only: its `cwd`,
and its parent links, so that unrelated sessions are not read further. On
Codex the helper reads line 1 of every rollout file for that purpose. A thread
whose line 1 cannot be read or recognised (an empty file, a `.jsonl.zst` file
under Python older than 3.14, or a line that fails the shape above) is
skipped, never refused. Without a `--cwd` filter the helper names it among the
skipped threads, with the reason. With a `--cwd` filter it has no known `cwd`,
so it is counted with its reason as an unreadable thread of unknown directory
and is not named, and another project's logs are never listed. Threads that a
`--cwd` filter excludes are neither counted nor named. Among the threads
kept, a thread is selected by its own lines, which are line 1 and every later
line except the parent's history copied into a forked thread (the lines with an
`ordinal` below `subagent_history_start_ordinal`). A selected thread's parent
is selected with it; a child thread with no own line in the span is not
selected because its parent is. Only rollout files are read.
`~/.codex/auth.json` and the other files under `~/.codex/` are never read.

