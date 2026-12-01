---
name: introspect
description: "Planar plugin: audit a chosen span of a project's agent session logs against the plugin's own contracts. Condenses the logs into redacted digests with the digest helper, dispatches process-auditor agents (one in quick mode, one per group in full mode), merges their reports into reviews/introspect-<n>.md with a proposed route for each finding, and asks the operator which routes to take. It changes nothing itself. Use only when the operator asks to introspect or audit a run's process, as /planar:introspect."
---

# Introspect a run

Before acting, select the host. On Claude Code, read
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md`. On Codex, use this discovered
installed skill file's directory and read `../../references/hosts.md` relative
to it. Follow that contract for all subsequent resource resolution and
dispatch. If the file or a required capability is unavailable, stop and report
it before the affected action.

Implements PRD-R50 (process introspection), with TS-27.1 to TS-27.6 (span,
session logs, digest helper, modes, findings and report, boundaries), TS-7.5
(the introspection exception), TS-9.10 (long shell steps), TS-7.8 (stray heartbeats), TS-10 and TS-17.9 (the `introspect` binding);
layout entries LAY-10.1, LAY-10.4 and LAY-10.5. The formats and rules are in
the references and the agent file named below, which you read and follow; they
are not restated here.

Use only file reads and writes, shell commands and subagent dispatch. The
operator runs this skill; nothing starts it automatically (TS-27.1).

## 1. Find the project

Resolve the project directory as `${CLAUDE_PLUGIN_ROOT}/references/settings.md`
and `${CLAUDE_PLUGIN_ROOT}/references/project.md` say. Read `project.yaml`. If
the project does not exist, tell the operator to create one first and stop.

## 2. Profile and host

Resolve the profile and the actual host as
`${CLAUDE_PLUGIN_ROOT}/references/profiles.md` says. Validate it as
"Validating a profile" in that file says and, if it refuses the profile,
report as that section says and stop.

- Take `introspect.execution.<host>`. If there is none, including in any
  version-1 profile, refuse before any digest or dispatch, naming the resolved
  profile path and the missing key (TS-27.6).
- Freeze the resolved configuration before any dispatch (TS-17.9): the
  profile source path and digest, the schema version, the host, and the
  `introspect` binding (model and effort) with its source path. Use it for
  every dispatch of this run.

## 3. Pick the number

`<n>` is one more than the highest `<n>` among `reviews/introspect-<n>.md` and
`scratch/scratch-introspect-<n>/`, or 1 if there are none.

**Stray heartbeats (TS-7.8).** An interrupted introspection can leave its
heartbeat file behind, and if it never made its scratch directory the next run
picks the same `<n>` and its watchdog refuses with 121 because the file exists.
Before step 6 writes this run's heartbeat:

- run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/watchdog.py status
  <project>/scratch/scratch-watchdog`;
- a file is stray when no task and no `reviews/run-status.md` entry accounts for
  it. That is a file named `introspect-<m>-<k>.json`, left by an earlier
  introspection. It is also any other file whose invocation ID, the name
  without its final `-<k>.json`, appears in no file under `tasks/` and not in
  `reviews/run-status.md` (read only, with `grep -rlF`);
- remove each stray file that `status` reports `ended`, `stale` or `unreadable`,
  after keeping its status line and, when it can be read, its fields for the
  scope of step 8;
- leave a stray file that is `live`, `flagged` or `unmeasured`, and report it:
  its watchdog still lives, so no interrupted run left it;
- leave every file a task or a `run-status.md` entry accounts for. The driver
  owns it (`${CLAUDE_PLUGIN_ROOT}/references/loop.md`, "At the start of every
  run").

## 4. Choose the span and the mode

Take every time from `date -u`, not from memory (TS-27.1). The span is one of:

- a run heading: from its `## Run <time>` in `decisions.md` to the next run
  heading, or to now;
- a date range the operator gives;
- "since the last introspection": from the end of the span line of the newest
  `reviews/introspect-<n>.md` to now. If there is no earlier report, ask the
  operator for a span.

The mode is `quick` unless the operator asks for `full` (TS-27.4).

## 5. Find the logs

Locate the session logs as the "Session logs for process introspection"
section of `${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says.

- If the operator names a session file or a log directory, use it as given.
- Otherwise, on Claude, use the host's log directories for the project
  repository's path (`repository.path` in `project.yaml`), for the resolved
  working tree and for this session's working directory, those that exist.
- Otherwise, on Codex, use these as inputs (TS-27.2): every date directory
  under `~/.codex/sessions/` from the earliest to one local day after the
  span's end, those that exist, because a thread's file stays in the directory
  of the day it was created and keeps receiving lines when the thread is
  resumed, and the directories use local dates while the line times are UTC;
  and `~/.codex/archived_sessions/`, if it exists (the helper accepts a root
  with no rollout file). Pass one `--cwd` for each of `repository.path`, the
  resolved working tree and this session's working directory. The helper reads
  only the first line of the other projects' logs, and a thread whose first
  line cannot be read or recognised is skipped and reported in the scope, not a
  stop. Under `~/.codex/` only rollout files are read, never `auth.json`. If
  the directories cannot be listed, say what could not be covered and stop; do
  not present a partial span as complete.
- If none is found, say where you looked and stop.
- Never read a credential file (TS-27.6).

## 6. Make the digests

Run the helper as a `work` step under the watchdog, as
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md`, "Long shell steps", says (TS-9.10);
give `--hard` a bound in seconds that fits the span:

```sh
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/watchdog.py run --kind work --hard <seconds> --heartbeat <project>/scratch/scratch-watchdog/introspect-<n>-1.json -- python3 ${CLAUDE_PLUGIN_ROOT}/scripts/introspect-digest.py digest --host <host> --out <project>/scratch/scratch-introspect-<n> --since <start> --until <end> [--cwd <path> ...] <inputs>
```

`--cwd` is for Codex only: one for each directory of step 5.

The helper selects the sessions that have a line in the span before it checks
any log's shape, and checks and digests only those (TS-27.2, TS-27.3).

- On exit 124 or 125, the watchdog killed the step: report its one-line message
  and stop. The helper's own exit 2 comes through unchanged.
- On exit 2, report its message, which names the first unrecognised file of a
  selected session or the refusal, and stop. Do not guess at a log shape
  (TS-27.2).
- Once the step's result is reported, whether it succeeded, was killed or exited
  2, remove `scratch/scratch-watchdog/introspect-<n>-1.json` yourself, after
  copying its fields into the report or message when the step was killed. No
  task record logs this step (LAY-11.2).
- Keep its summary for the scope of step 8: the first line's counts and the
  `skipped:`, `no digest:` and `unreadable, directory unknown:` lines that
  follow.
- If its first line says `agents: 0`, say that no agent falls in the span, give
  those lines, and stop.

The helper writes `<agent>.txt` digests, `INDEX.jsonl`, `MARKED.txt` and the
`group-<name>.jsonl` files, all redacted, and nothing outside that directory.

## 7. Dispatch the auditors

Dispatch the `process-auditor` agent (TS-27.4) on the model and effort of the
`introspect` binding from step 2, passed as the host reference says; on Claude
that is `planar:process-auditor` with the family alias and the `effort`
parameter (TS-24.8). On Codex, read `agents/process-auditor.md` under the
package root and deliver it to a fresh, separate context with the binding's
model and effort, as "Host selection and compatibility" in
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md` says; refuse before dispatch if
that cannot be honoured. Record nothing in any task record.

- `quick`: one auditor, group `quick`, given `INDEX.jsonl` and `MARKED.txt`.
- `full`: one auditor for each `group-<name>.jsonl`, all dispatched in one
  message, each given its group file.

Every auditor gets the same brief, which is the contracts to audit against
(the role's agent file and `${CLAUDE_PLUGIN_ROOT}/references/loop.md` with the
references it links) and the categories of TS-27.5, plus the project
directory, the scratch directory, the mode, its group, its report path
`scratch/scratch-introspect-<n>/report-<group>.md`, the previous introspection
report or none, the frozen `introspect` binding from step 2, and where the
raw logs are. The agent file
`${CLAUDE_PLUGIN_ROOT}/agents/process-auditor.md` defines what it reads and the
report it writes.

Read each report. Its last line is `status: complete`. If an auditor returned
its report as text because the write was refused, save it unchanged at its
report path and say so in the scope. A report that is missing or incomplete is
an auditor that did not finish: say so, and do not treat its group as audited.

## 8. Merge the reports

Write `reviews/introspect-<n>.md`, created if `reviews/` is missing:

1. `# Introspection <n>`.
2. Scope bullets:
   - `span: <start> to <end>`, and how it was chosen;
   - `mode: <mode>`, `host: <host>`, the sessions, and the count of agents;
   - the sessions selected, then each session or thread the helper skipped, named
     as skipped and not audited with its reason (a Codex thread whose first
     line could not be read as not read), the unreadable threads of unknown
     directory as counts with their reasons, and each selected session that
     yielded no digest named as such;
   - the frozen configuration from step 2: profile source path and digest,
     schema version, host, and the `introspect` binding with its source path;
   - the auditors' report paths;
   - `approved tasks: <the count of ticked tasks in tasks.md>`;
   - `previous: <report or none>`;
   - `stray heartbeats:` each file removed at step 3 with its status line and
     fields, each file left because its watchdog lives, or `none`;
   - the scratch directory and its owner: it is owned by this skill and kept
     until the operator removes it.
3. `## Findings`, costliest first, with duplicates merged and every source
   finding ID kept. Each finding has the fields of the report in
   `${CLAUDE_PLUGIN_ROOT}/agents/process-auditor.md`, plus `route:`, one of
   `/planar:amend`, `/planar:gap`, practice or none.
4. `## Recurring patterns`.
5. `## Recurred from introspection <n-1>`, listing the findings of the
   previous report that recurred, or "No previous introspection."
6. The last line, `status: complete`.

Name files relative to the project directory (TS-19.7).

## 9. Scan for credentials

Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/introspect-digest.py scan
<project>/scratch/scratch-introspect-<n> <project>/reviews/introspect-<n>.md`.
It prints `<path>:<line>` for each match and never the match. Replace each
reported match with `[REDACTED]`, finding it with a pattern and never printing
it, then scan again until the exit code is 0.

## 10. Ask the operator

List each finding's ID, title and proposed route, and ask the operator which
to take. Take none yourself. The operator runs `/planar:amend` and
`/planar:gap`; a practice item is the operator's to adopt.

## Boundaries (TS-27.6)

- Write only `scratch/scratch-introspect-<n>/`, through the helper and the
  auditors, and `reviews/introspect-<n>.md`. The heartbeat file
  `scratch/scratch-watchdog/introspect-<n>-1.json` is written only by the
  watchdog, and you remove it once the step's result is reported. You also
  remove the stray heartbeat files of step 3, and no other heartbeat.
- Change no spec, `tasks.md`, task record, `gaps.md`, `decisions.md`,
  `context.md`, setting, profile or memory.
- Never read a credential file, and never print a string that matches a
  credential pattern.
- The digests and reports derived from logs are the TS-7.5 exception for
  introspection. They stay under scratch and are never replicated (TS-11.4).
