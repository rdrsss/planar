# Evaluation workspace

This workspace contains model-free controls and review-gated Harbor diagnostics
for the subscription-backed Codex CLI. It is outside the installed plugin.
Each result applies to its frozen case, candidate and verifier; a cached
assessment does not replace an original online result. Two live Claude runs of the
installed-role case exist; by operator decision the regrade of attempt 11 under
`installed-role-claude-verifier-v3` (`new_live_execution` false, online grade
kept, `full_test_s69` still reported pending) is TEST-S69's Claude row.
Four bounded live cross-host handoff rows passed (Claude Code 2.1.329 and Codex CLI 0.171.0, both directions), and the first execution of one row was released as not credited with no reward or grade stated; see [Cross-host handoff](planar/README.md#cross-host-handoff). T-046 closes Part B and Part C's four cross-host handoff rows (Claude to Codex and Codex to Claude; deliberate stop and SIGKILL), with the TS-25.2 host-transition proof and the local TS-25.5 report. Open: full cross-vendor TEST-S71 acceptance, deferred under TS-25.5; the Claude-to-Codex reviewer-verdict cell, which belongs to T-057 and is not shown; multi-session behavior, which is not claimed. A real quota stop also remains open.

The [Planar evaluation notes](planar/README.md#case-and-experiment-status)
distinguish historical smoke cases, the current-lineage snapshot, revision
controls and experimental schema-2 execution. A case name containing `current`
still refers to a frozen inventory, not the latest working tree.

## Historical first diagnostic

This workspace contains a bounded Harbor Codex diagnostic, not a passing
regression suite. A real Harbor execution observed installed skill enumeration,
a fresh native child dispatch and the expected result. An independent audit
and a separately reviewed cached narrow regrade support those bounded findings;
full TEST-S69 and T-044 acceptance remain pending. The original online
separate verifier reported `infrastructure_error` and reward 0 because native
dispatch evidence verification was not implemented. The cached regrade does
not change that outcome.

Harbor 0.26.0 is locked. The harness now pins Codex CLI 0.172.0; recorded
results keep the pins they ran on. The recorded execution used Docker on Linux arm64,
Codex CLI 0.169.0 and the pinned agent image
`sha256:80c72c37a539e081165e5cebf0f4a6e33852e34df7cee7afaefc3bc0ab0da5a7`.
The separate verifier ran without network access. Agent-writable native logs
are bounded diagnostic evidence, not adversarial attestation. No credentials
belong in this directory.

From the repository root, `make evals-setup` installs the locked dependencies,
`make evals-test` (or `make evals`) runs the adapter, recovery-case,
clean-revision, clean-work-review, retained-A/fresh-B and model-free experiment-control tests,
and `make evals-plan EVALS_PROJECT_DIR="/path/to/selected/project"` preflights
`CASE=fresh-interrupted-review` by default.
`make evals-test` uses a disposable Planar project and runs the portable
model-free suite. It reports how many retained-evidence tests are selected
separately; it fails on unexpected skips. Synthetic checks cover general
provenance types, path safety, publication faults and locking, but do not prove
that original historical evidence is intact.

For changes to historical consumers or account-release logic, also run:

```sh
make evals-evidence-test EVALS_PROJECT_DIR="/path/to/selected/project"
```

This read-only, no-model suite checks the explicitly selected project's 28
retained-evidence tests (25 adapter, one case and two experiment tests). It
fails when selection, retained inputs or any required check is unavailable;
it does not treat a skip as a pass. These tests include the original reviewed
trace, gate and marker checks. A passing portable suite alone does not establish
those historical results. Neither suite authorizes a live diagnostic.

Set `CASE` to select another supported case. A preflight can refuse a stale
frozen candidate or missing case-specific inputs; it never refreezes or approves
them. Specialized cases requiring paired snapshots and a fixed deadline use
the [direct launcher procedure](planar/README.md#clean-revision-inputs).
The registered [clean-work-review case](planar/README.md#clean-work-review)
also needs direct launcher inputs; its synthetic no-auth control is not a live pass.
The [retained-A/fresh-B procedure](planar/README.md#retained-a-to-fresh-b) also
requires its exact source packet, candidate, reserved ID and expiry; the generic
Make case wrapper does not supply those arguments.

A live diagnostic requires a matching independent gate and explicit paths:

```sh
make evals-run EVALS_PROJECT_DIR='/path/to/selected/project' AUTH_FILE='/path/to/auth.json' REVIEW_FILE='/path/to/review.json'
```

For a Claude run, create the private token file for `AUTH_FILE` with
`make evals-claude-token` (interactive; it runs `claude setup-token`). The file
lives outside the repository and no agent reads it.

The launcher enforces the existing gate and returns its diagnostic exit status.
New project-owned plans and runs require an explicit selected project directory:
set `EVALS_PROJECT_DIR` for Make or `PLANAR_EVALS_PROJECT_DIR` for direct
launcher use. The directory must match Planar settings and the repository's
Git identity. Without an output override the destination is the selected
project's `scratch/scratch-evals`; `EVALS_OUTPUT_ROOT` (Make) or
`PLANAR_EVALS_OUTPUT_ROOT` (direct) explicitly selects a different owned root.
The plan records the selected context for a fresh matching review gate.
Every frozen read root a launch is given (a frozen candidate, case, case
instance or source packet, or an experiment's snapshot) is created under the
selected eval output root or the selected project directory, never under a host
temporary directory, whose periodic cleanup can empty it. `launch.execute`, the
one entry every launch route goes through, refuses a frozen read root outside
them, naming the root, after its own plan and gate-binding checks and before the
gate is consumed, the shared account lock is taken or any credential is read. The
checkout's own default candidate and case paths are not frozen copies and are not
refused. The secret-free plan lists a frozen root outside the selected storage,
and a selected storage that is itself under a host temporary directory (only an
explicit external output override can be), as `findings`, so a gate review sees
them before a gate is written. The rule applies to new launches; re-deriving a
start that is already recorded reads the roots that start recorded, wherever
they are.
Historical recovery requires the exact previously recorded output root and
`PLANAR_EVALS_LAYOUT_KIND=legacy-reviews` or `override-jobs`; provide the
exact original gate with `PLANAR_EVALS_REVIEW_PATH`. The launcher record must
bind the project and jobs roots and the gate must match its hash and consumed
marker. Older records missing those bindings remain pending for review. Never
point recovery at a new scratch root. Confirm unresolved recovery markers at all previously
used roots before another run.
Paths and credentials should be kept private; no credentials belong in this tree.

These commands do not use a model or authentication:

```sh
uv sync --project evals --locked
uv run --project evals --locked harbor --version
make evals-test
python3 evals/planar/adapters/candidate.py plugins/planar --compare evals/planar/cases/plugin-smoke/candidate.json
PLANAR_EVALS_PROJECT_DIR="/path/to/selected/project" uv run --project evals --locked python evals/planar/adapters/launch.py
```

The comparison and launch-plan commands refuse when the current plugin differs
from the historical frozen candidate; they start no model or diagnostic job. A current launch
needs a separately reviewed freeze and gate. For historical snapshot replay, see
[Planar evaluations](planar/README.md#t-053-preflight-and-historical-replay). Project-local no-auth Docker integration controls and their
prerequisites are documented in `reviews/tools/harbor-t044/README.md` relative
to the project directory; they do not travel in a repository-only clone. A
durable recovery marker blocks another attempt if watchdog cleanup is
unconfirmed. Future live work requires a fresh gate for the current
implementation.

The project's `reviews/harbor-t044-native-audit-20261116.md`,
`reviews/harbor-t044-regrade-final-review-20261116.md` and
`reviews/harbor-t044-consolidation-review-20261116.md` record the evidence,
review scope and limitations. Complete plaintext role delivery, independent
backend model and effort identity, and automatic skill activation remain
unproved.

The separately versioned `native-lineage-smoke` case passed a live online
verification with reward 1; an independent audit corroborated that bounded
result. It checks recorded native lineage, host skill inventory and an
independently exported exact artifact. It does not prove reads, causal writes
or full TEST-S69 or T-044 acceptance. See [the Planar evaluation notes](planar/README.md)
for reproduction, live mechanics and limits.

The portable next-case mapping and offline historical snapshot replay procedure are in [Planar evaluations](planar/README.md). Local scratch evidence is provenance for the proposed recovery case, not a required clone dependency or a substitute for a reviewed fixture.

The portable suite includes fixture, verifier, admission, release and bounded
collection controls for the
`installed-role-smoke-v2` case. Run them alone with
`python3 -m unittest discover -s evals/planar/cases/installed-role-smoke-v2`.
Source integrations include gated admission, bounded framework collection and
a separate verifier. Synthetic controls do not establish a live case or
TEST-S69 acceptance; independent review and a separately gated live run remain.

## Gate reviews, releases and audits

The independent review of an eval gate or a release is held by the plugin's
`gate-reviewer` role, and an audit of records, evidence or a finished run by its
`auditor` role. Each runs on its own profile binding, `gate_review.execution.<host>`
and `audit.execution.<host>`, and writes one report: `reviews/gate-<subject>-<n>.md`
or `reviews/audit-<subject>-<n>.md`, ending with a verdict and `status: complete`.
Without the binding the session refuses before dispatch; it never falls back to
a general-purpose agent or another role's binding. The gate reviewer's report is
the independent review. It does not write or replace the launcher's one-use
review file described above.

- A gate review answers two questions, each with its evidence: is the gated run
  safe to start (authorization, credentials, isolation and spending), and would
  it pass. It judges the second first, by replaying retained evidence or by a
  model-free dry run, before any live run is spent. Its shell is for those
  replays and dry runs only.
- A gated live run or batch starts only after the gate's report exists at its
  `reviews/gate-<subject>-<n>.md` path, ends `status: complete` and approves the
  run. The driver reads the report before the launch, and the gate review and
  the launch are never run at the same time.
- Every brief to a reviewer, gate reviewer or auditor names as existing only
  files checked in the same turn, by a read or `test -f`; a file still to be
  written is named as one, with its path. A gate reviewer that finds a named
  input missing reports it as a finding and does not approve.
- A script, driver or kit that a gate covers reaches its gate only with
  model-free stub tests that its author has run, named in the request with the
  command that ran them and their result.
- Every gate review is given the previous report of the same gate, or none,
  carries its accepted points forward unchanged and extended, and marks a
  repeated finding with its `repeats:` mark.
- After the fourth review of one gate that does not approve, the gate's owner
  asks the operator whether to go on, run the gated step by hand or stop, and
  records the answer in `reviews/gate-<subject>-answers.md` (LAY-3.32), which
  the session writes, for a gate outside any task, or in the task record for a
  task's gate.
- On Claude Code a running session keeps the agent list it loaded at start, so
  neither role can be dispatched until the plugin is reinstalled and the session
  restarted after the role's agent file is added. That is a stop for the
  operator. The stop names the source to load: the worktree's `plugins/planar`
  through `claude --plugin-dir`, or an install from the repository after the
  run's branch is merged (`make install-claude` installs from the repository
  checkout, not from the worktree). Disable or uninstall the installed
  `planar@planar` before loading the worktree copy with `--plugin-dir`.
- Until the `gate-reviewer` role is loaded, a gate review outside any task is
  held by an independent reviewer that the session dispatches in a fresh
  context, never the driver, the worker or whoever prepared the gated launch,
  on the model and effort of the run profile's first task reviewer. It writes to
  the same report path and follows the same content rules.

Current status: the roles are shipped but have not yet been dispatched in a
live run.

## Released starts whose frozen inputs are lost

A start is the durable record that holds the shared account while a run is
unresolved. A release of an `installed-role-smoke-v2`, `cross-host-handoff` or
`clean-work-review` start re-derives the start's identity from the frozen case
and candidate copies its `launcher.json` names
(`prerequisites.case_read_root` and `prerequisites.package_read_root`). If such a
copy is lost, for example emptied by a host cleanup of a temporary directory, the
derivation refuses (`empty case`) and the start keeps blocking every new launch.
There are two ways to settle it. Both write only new files in the selected eval
output root (`<out>` below) and edit no start, launcher, gate, resolved marker or
job evidence. Neither credits an outcome or changes a recorded verdict, and
neither reads a credential or starts a model call.

```mermaid
flowchart TD
    A[Start has a resolved marker, but a frozen read root is lost] --> B{Can the exact bytes be found in project evidence or Git?}
    B -- yes --> C[restore: byte-exact copy into project storage]
    C --> D[The release re-derives and passes on its own]
    B -- no --> E[record: the harness writes the disposition record]
    E --> F[An independent gate-reviewer report names the record's SHA-256 and approves]
    F --> G[publish: copy the report, write the binding]
    G --> H[The shared account is released, nothing else changes]
```

Restore a lost frozen copy when its exact bytes survive. The restored copy lives
at one fixed place, found from the execution ID and the recorded digest alone,
never from a path an operator supplies:

```text
<out>/planar-restored-inputs-v1/<execution ID>/<kind>-<sha256>/
<out>/planar-restored-inputs-v1/<execution ID>/<kind>-<sha256>.source.json
```

`<kind>` is `case` or `candidate`. The `.source.json` file beside the tree names
the commit and path, or the retained directory, it came from. The digest is the
one the start's gate recorded, never one the caller gives. The harness stages the
copy, checks its inventory digest against that value, and only then moves it into
place; a source that differs by even one file is refused and nothing is written.
A derivation whose recorded root is missing, empty or does not match its digest
then reads the restored copy, so the derived identity, and the resolved marker's
evidence digest, are the same as before the loss. The recorded read root is not
rewritten. A restored copy that is a link, or whose digest differs, is ignored.

Dispose of a start when no byte-exact copy exists. A disposition is three files,
each binding only files written before it:

1. The disposition record, `<out>/planar-lost-inputs-v1/<start>.disposition.json`,
   written by `record`. It names the start, each lost read root with the digest
   the launcher recorded for it (`case_sha256`, `candidate_sha256` and, for a
   source packet root, `source_packet_sha256`), the evidence that re-derivation
   is impossible, and the SHA-256 of the start, its resolved marker, its
   `launcher.json` and its gate. `record` refuses unless the start is resolved,
   pending, not closed and has a lost root, and takes evidence only from the
   project's `reviews/`.
2. The review: an independent gate-reviewer report in the project's `reviews/`
   (`gate-<subject>-<n>.md`). It holds one line, exactly
   `disposition-record-sha256: <the record's SHA-256>`, and its last two
   non-empty lines are `verdict: approve` and `status: complete`.
3. The binding, `<out>/planar-account-admission-v1/records/<start>.lost-input.json`,
   written last by `publish` under the admission lock. `publish` copies the report
   byte for byte to `<out>/planar-lost-inputs-v1/<start>.review-<sha256>.md`
   (the validators read reviews only under the selected output root), refuses when
   the copy's SHA-256 differs from the report's, and binds the record and the copy
   by path and SHA-256.

The account treats the start as released only when the binding is valid: both
bound files match their digests, the copy approves the record by its SHA-256, and
the record's digests match the start, resolved marker, launcher and gate as they
are now. Every other case stays pending: no binding or no review copy; a review
that does not approve or names another digest; a review copy or a record changed
by one byte; a record whose start, resolved-marker, launcher or gate digest does
not match; a start with no resolved marker; a clean-retained start whose record
omits the lost source packet's digest. A binding never stands in for a release
whose read roots still re-derive: once the roots are restored, the release is
released or held by its own checks, and the binding no longer applies. The
terminal-failure, clean-retained and schema-2 pretrial releases take the
disposition route when their roots are lost.

The harness's command-line interface prints one JSON document and exits non-zero
on a refusal. Set `PLANAR_EVALS_PROJECT_DIR` as for the launcher; relative
`--evidence` and `--report` paths are relative to the selected project directory:

```sh
CLI='uv run --project evals --locked python evals/planar/adapters/lost_input_disposition.py'
$CLI census                                   # read only: roots outside the selected storage, and what they still match
$CLI pending                                  # the starts that still block the shared account
$CLI restore --execution-id EID --kind case --retained DIR
$CLI restore --execution-id EID --kind candidate --commit FULL_HASH --path plugins/planar
$CLI record --execution-id EID --evidence reviews/restore-report.md [--evidence ...]
$CLI publish --execution-id EID --report reviews/gate-subject-1.md
```

`restore` takes exactly one source: a retained directory, or a full commit hash
with a repository-relative path. Run these only against a selected output root
you own, with the admission lock free.

## Claude host

The `installed-role-smoke-v2` case also carries a Claude binding, a second
Harbor task directory at `planar/cases/installed-role-smoke-v2/claude/`. It is
the same case: the fixture, request, expected result and stop point are shared,
and the case digest covers both directories. The binding is selected only with
`--host claude`; every other command, including `make evals-run`, passes no
host and stays on Codex; that is about host selection only, because the shared
case files, the Codex `task.toml` and the Codex verifier were also changed. The subscription login route is the `claude setup-token` token file passed as
`--auth-file`. Its two image IDs are bound in `claude/task.toml`; the Claude and
the Codex verifier images (`claude/task.toml` `sha256:28c56194...a84`, `task.toml`
`sha256:d195db04...0f95`) were built before the attempt-12 verifier source, so
they must be rebuilt and rebound, with a refreeze and a new one-use gate, before
any further gate or live run. With both bound, the secret-free dry-run plan,
which starts no model process, is:

```sh
PLANAR_EVALS_PROJECT_DIR="/path/to/selected/project" \
  uv run --project evals --locked python evals/planar/adapters/launch.py --case installed-role-smoke-v2 --host claude
```

Evidence: two live Claude runs exist. Attempt 10 (execution
`planar-t044-c93154c49257498aa690e570ce6b9409`, verifier image
`sha256:c6736af9be49ae30a418387314cd5c52c1166b6ec00d60bcecac3e033e743bf3`,
`installed-role-claude-verifier-v1`) graded `behavioral_failure`, `dispatch order
mismatch`. Attempt 11 (execution `planar-t044-c92a6dbf976842aa87905c999eaff134`,
case digest `b1b3fa152dcfebf9f66d02bbbe846893f4792da0a665433f57014d9d52577bb2`,
verifier image
`sha256:28c5619497e0a6ac91ccdc3a0714fa0f46d259087a34429507df83b1ad3b2a84`,
`installed-role-claude-verifier-v2`) graded `behavioral_failure`, `resolved role
binding mismatch`; both online grades are kept unchanged. The regrade of the
retained attempts 10 and 11 under `installed-role-claude-verifier-v3` gives
`pass` with `new_live_execution` false, and by the operator's decision of
2026-11-20 that regrade of attempt 11 is TEST-S69's Claude row. The limits: it
is a regrade, not a new live run; the historical online result stays; the
regrade output still reports `full_test_s69: pending`. The Codex row stands on
the live pass of attempt 9 (execution `a9d4475a3fd246d58ef93d387d523404`, case
digest `91d17e1fb0231563013768624b4698c624a04946e9f7b13768860fdd734f2d19`,
agent image
`sha256:06e95472c9fb2a7ab49c50b0f2c87f5f1006aa33397ef17715a75164458b7ed2`,
verifier image `sha256:d195db04bd9c8ee84dbea09c7591f796878171f2bcbf1a5d8115d6eb01d60f95`),
released after independent review, and its regrade, with the retained attempts
5 and 6, under `installed-role-verifier-v2` (`pass`, `new_live_execution`
false). Both rows are bound to candidate inventory `sha256`
`587dd47229fd47b5fc03592c9ba01b3dacd01875e066cff9bfb665dc52971014`. Each row is
bound to the case digest recorded in its own plan and gate; the current
working-tree case digest differs from all of them, because later attempts
changed the case files.

The [case notes](planar/cases/installed-role-smoke-v2/README.md#claude-row)
give the layout, pins and build commands.
