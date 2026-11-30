---
name: review
description: "Planar plugin: review a project's spec set and take the operator's approval. Requires a passing check, dispatches the profile's spec reviewers and one for each project lens, saves their reports as reviews/spec-review-<n>-<focus>.md, asks the operator to approve only when every reviewer approves, records the digests, and handles amendments to an approved set. Use when the operator asks to review or approve the specs, or to sign off or review an amendment, as /planar:review."
---

# Review the spec set

Before acting, select the host. On Claude Code, read
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md`. On Codex, use this discovered
installed skill file's directory and read `../../references/hosts.md` relative
to it. Follow that contract for all subsequent resource resolution and
dispatch. If the file or a required capability is unavailable, stop and report
it before the affected action.

Implements PRD-Q21 (amendments), PRD-R16 (spec review), PRD-R35 (the clock rule for dates written in the project's files), PRD-R36 (focuses and lenses) and PRD-R38
(gap analysis), with TS-3.2 (approval gate), TS-17.1 (shipped profiles),
TS-11.4 (replicate step), PRD-R23 (replication), TS-21 (TS-21.1 digests, TS-21.3 amending, TS-21.4 status after a failed review), TS-22 (spec
review, including TS-22.5 later rounds, TS-22.6 consistency against the tasks and TS-22.7 run notes are not sources), TS-7.9 (clock times), TS-11.5 (mechanical evidence) and TS-10; layout entry LAY-1.3.4. The formats are defined in the
references named below, which you read and follow; they are not restated here.

Use only file reads and writes, shell commands and subagent dispatch.

## 1. Find the project and require a passing check

Resolve the project directory as `${CLAUDE_PLUGIN_ROOT}/references/settings.md`
and `${CLAUDE_PLUGIN_ROOT}/references/project.md` say. Check the environment
variable `PLANAR_HOME` first, with a shell command such as
`printenv PLANAR_HOME`: when it is set it replaces `~/.planar/` as `<home>`, and
you look for the project only there. Use the project the operator names; never
substitute another project for it. Read `project.yaml`. If that project does not
exist under `<home>`, tell the operator to create one first and stop, without
asking a question and without looking elsewhere.

Find the highest `reviews/spec-check-<n>.md`. Review requires a passing check
(TS-22.1): stop and tell the operator to run `check` first if there is no
report, if its last line is not `status: pass`, or if `spec_set.status` is
`drafting`. If a spec file is newer than that report, say so, tell the
operator to run `check` again, and stop.

Before accepting that pass, changing any status or dispatching reviewers, run
the comparison command from the project directory with `n` set to the report
number, as `${CLAUDE_PLUGIN_ROOT}/references/conventions.md` ("Spec check
evidence") defines it (TS-11.5). Then read the second line of `ids.md`:

- If it names `reviews/spec-check-<n>.md` (a fixed-string match on the whole
  path), the `check` skill has already accepted the report and rewritten the
  index, so the saved script's input has changed and a re-run would differ.
  Do not re-run. Rely on the `check` skill's byte-identical re-run, which
  `spec_set.checked` in `project.yaml` naming `reviews/spec-check-<n>.md`
  records. If `spec_set.checked` does not name it, the record is missing and
  that is an evidence gap.
- If it names another report, or `ids.md` does not exist, run the re-run
  command from the same section; an output that differs is an evidence gap.

Then independently read the retained mechanical evidence in the report
(TS-11.5). Verify the actual ID-counting and graph-check script and observed
results are present: ID counts; entry and complete-graph node and edge set
comparisons with missing and extra sets; normalized-title mismatches; and
unknown dependencies, self-dependencies and cycles. Inspect whether the
results support the pass and agree with the report. Extraction alone, a
verdict alone, or an uninspected evidence path is insufficient; explicit empty
mismatch sets and clean validity results can support a pass. If evidence is
missing, unreadable, incomplete or contradictory, if the report names no
script file, if the file is missing or differs from the embedded script, or
if a required re-run differs, record the specific evidence gap in the
operator-facing result, treat the check as incomplete or failed, leave index
and status unchanged, and stop without dispatching reviewers. Do not infer a
pass. This inspection does not establish backend payload or model
observation.

If `spec_set.status` is `approved`, go to step 7.

## 2. Resolve the reviewers

Resolve the profile in force as the settings and profiles references say
(`${CLAUDE_PLUGIN_ROOT}/references/profiles.md`, "Resolving a profile to a
file"). Validate it as "Validating a profile" in that file says and, if it
refuses the profile, report as that section says and stop. Take `spec_review.reviewers` from it; if the profile has none, report
that and stop. Add one lens reviewer for each lens in `spec_lenses` of the
project in settings and in `spec_set.spec_lenses` of `project.yaml`, without
duplicates.

Freeze the profile source, digest, schema, actual host, resolved bindings and
their source paths before dispatch; record them and the configured and observed
values as the host reference requires. Stop new dispatch if the source changes.

`<n>` is one more than the highest round number in `reviews/spec-review-*`,
or 1 if there is none. The focuses, lenses and report format are in
`${CLAUDE_PLUGIN_ROOT}/references/spec-review.md`.

## 3. Dispatch the spec reviewers

Dispatch the `spec-reviewer` agent once for each entry of
`spec_review.reviewers` and once for each lens (TS-22.1). Give each the
project directory, its focus or lens, and `<n>`. A profile reviewer runs on
the resolved host model and effort its entry gives; a lens uses the first spec reviewer's resolved binding. Pass both on dispatch, following the profiles and host references. Each
reviewer writes `reviews/spec-review-<n>-<focus>.md` itself; do not write or
edit a report.

From round 2, give a reviewer its earlier reports and the list of what changed
since only when its focus or lens has an earlier report; an earlier `all`
report counts as the earlier report for each standard focus. The previous
round's reports are timed by their file modification time, read with a shell
command, for example `date -u -r <file> +%Y-%m-%dT%H:%MZ`; when it wrote
several reports, take the oldest. List the change-log entries in `context.md`
timed at or after it, by time and not by date, including entries for amendments sealed during a run (TS-22.5). A reviewer
whose focus or lens has no earlier report is given neither and reviews the
whole set.

Read every report. Its last two lines are a verdict, `verdict: approve` or
`verdict: request-changes`, then `status: complete`. A report that is missing
or lacks them is a reviewer that did not finish: say so and do not count it as
an approval. A report that approves while its own table of changed sections
shows a section marked `unaccounted`, or while its `## Feasibility` lists an
unsettled spike that an open task depends on, is out of contract (TS-22.4,
TS-22.6, TS-22.7): say so and do not count it as an approval, as for a report
missing its last lines.

## 4. The result

If a host observation contradicts a configured model or effort, retain the
report and discrepancy, seek operator resolution and stop. That dispatch does
not satisfy the requested review and cannot enable approval. Missing host
observations alone do not block review.

The result is `request-changes` if any report says so, and `approve` only when
every report approves (PRD-R36). The blockers include an unsettled spike that
an open task depends on and a changed section that no open task builds and
nothing accounts for (TS-22.4). An observation from a run note, a brief or a
chat that no probe has settled is a spike, not a source (TS-22.7).

Every date this skill writes to `project.yaml` is read by
`date -u +%Y-%m-%d` in the shell command that writes it, never typed and never
from a local `date` (TS-7.9). A field changed in place takes the environment
form of "Times (TS-7.9)" in
`${CLAUDE_PLUGIN_ROOT}/references/task-record.md`, for example
`t=$(date -u +%Y-%m-%d) perl -pi -e 's/^  approved: .*/  approved: $ENV{t}/' project.yaml`.
Write `spec_set.reviewed`, a value of several parts, with the placeholder
`PLANAR_DATE` for the date, then replace it by the same environment form with
the pattern `PLANAR_DATE`; the placeholder never stays in the file.
- **Request changes.** Leave `spec_set.status` at `checked` and record the
  round, the date and each report with its verdict in `spec_set.reviewed`
  (TS-21.4). Show the operator the blockers and should-fix findings, each with
  its section ID, and say `draft` is next; the next edit by `draft` sets the
  status to `drafting`. Do not ask for approval.
- **Approve.** Set `spec_set.status` to `reviewed`, record the round, date and
  reports in `spec_set.reviewed`, and go to step 5.

Never answer the operator's open questions and never edit a spec.

## 5. Ask the operator to approve

Show the operator the reviewers' verdicts, the should-fix findings and notes
(which are handled as amendments), each unsettled spike, the questions the specs
should have asked, and the report paths. Never ask the operator to approve while
an unsettled spike that an open task depends on stands (TS-22.7). Ask the operator to approve or not. Only the operator
approves; a reviewer's approval is not the operator's. If the operator wants a
change, leave the status at `reviewed` and say `draft` is next.

## 6. On approval

1. Record the digests (TS-21.1) with a shell command, from the project
   directory, as "Digests" in `${CLAUDE_PLUGIN_ROOT}/references/project.md`
   defines: `shasum -a 256` or `sha256sum` of each of `prd.md`,
   `tech-spec.md`, `layout.md` and `testing-spec.md`, and of `tasks.md` with
   `sed 's/^- \[x\]/- [ ]/'` applied before hashing. Keep
   only the hex digest. Write them to `spec_set.digests`.
2. Set `spec_set.status` to `approved` and `spec_set.approved` to the date
   read by `date -u +%Y-%m-%d` in the command that writes it (TS-7.9).
3. Prepare the working tree as "Before the first round" in
   `${CLAUDE_PLUGIN_ROOT}/references/loop.md` says for the policy's `worktree`
   rule, asking the operator first when that reference says to.
4. If replication is on for the project, replicate as
   `${CLAUDE_PLUGIN_ROOT}/skills/replicate/SKILL.md` says (PRD-R23, TS-11.4),
   after the working tree is prepared. The digests and status are already
   written; the copy is committed on its own under the policy's `commit`
   rule. If it asks the operator about the target, stop there.
5. Tell the operator that `run` is next and that it refuses to start if a spec
   file no longer matches its digest (TS-3.2).

## 7. An approved set that has been amended

Every spec edit after approval re-runs the ID check (PRD-Q21, TS-21.3).
Require a `reviews/spec-check-<n>.md` newer than the edit and ending
`status: pass`; if there is none, tell the operator to run `check` and stop.
Accept that check only by the evidence check of section 1 (TS-11.5). The
check leaves the status at `approved` and writes `spec_set.checked` naming its
report (TS-21.3). "Amending an
approved spec set" in `${CLAUDE_PLUGIN_ROOT}/references/project.md` defines the
two choices; ask the operator which, and treat no answer as a full review.

- **Sign off.** Add an entry to `spec_set.amendments` with the date, the files
  changed, a one-line reason and `who: operator`. `amendments` is the last key
  of `spec_set`, so append the entry to the end of `project.yaml` by a shell
  command: the date line from
  `printf -- '  - date: %s\n' "$(date -u +%Y-%m-%d)"` and the rest from a
  quoted heredoc, turning an `amendments: []` into `amendments:` first (TS-7.9);
  recompute and rewrite the
  digests as in step 6; leave the status `approved`. If replication is on for
  the project, then replicate as `${CLAUDE_PLUGIN_ROOT}/skills/replicate/SKILL.md`
  says (TS-11.4); the copy is committed on its own under `per-task`.
- **Full review.** Set `spec_set.status` to `checked`, set
  `spec_set.approved` to `null`, and go to step 2. Digests are rewritten only
  when the operator approves again (step 6).

Write nothing else: no spec, `context.md`, `ids.md` or reviewer report; the
replicate step writes only the replica.
