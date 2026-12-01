# Planar evaluations

## Case and experiment status

Run `make evals-test` from the repository root for the model-free adapter,
recovery, revision, clean-work-review, retained-A/fresh-B and experiment-control suites. Docker/native integration
controls are separate; synthetic reports and rollouts do not prove a model
performed the workflow. Live execution needs the exact matching independent
one-use gate and confirmed cleanup.

| Case or path | Available evidence and scope |
| --- | --- |
| `cases/installed-role-smoke-v2` | Standalone installed-role diagnostic. The original online verdict remains incomplete, reward 0. An independent offline assessment of the exact retained export accepted the bounded Codex capability row. The Claude and the refrozen Codex live runs and their regrades are recorded in the capability table below. Its account release re-derives from the frozen case and candidate its launcher recorded and reads a matching restored copy when a recorded root is lost (see [Released starts whose frozen inputs are lost](../README.md#released-starts-whose-frozen-inputs-are-lost)). |
| `cases/plugin-smoke` | Historical first diagnostic; original online infrastructure error/reward 0 and separate narrower cached assessment. |
| `cases/native-lineage-smoke` | Historical frozen version-1 lineage/artifact contract with an independently audited online reward 1. |
| `cases/native-lineage-current` | Separate frozen successor with one independently audited online reward 1 for its bounded lineage/artifact contract. Its name does not select an arbitrary current package. |
| `cases/fresh-interrupted-review` | Recovery fixture, independent verifier and retained-export assessments; these do not establish every recovery scenario or a final-byte live pass. |
| `cases/clean-revision` | Two fresh native parents in a persistent workspace, controlled post-worker STATE fault and separate verifiers. Actual trials have stopped at A with reward 0; corrected, versioned retained-A assessments do not establish B, repair or revision success. |
| `cases/clean-work-review` | Registered no-fault work and independent review case. Its synthetic no-auth control exercises host integration and failure gating; structural success remains incomplete/reward 0 pending independent bound raw audit. No live pass is established. |
| `cases/retained-a-fresh-b` | Separate source-bound continuation case. Real no-auth Harbor/Docker restore, sole fault and network-none verifier handoff are observed with synthetic target logs. A real B stopped early; another timed out after partial work including request-changes review. The timeout remains incomplete/reward 0. Structural-positive remains incomplete/reward 0 pending independent raw audit. |
| `cases/native-lineage-portable` | Opt-in schema-2 template/materializer with explicit inventory/execution data. The template's unbound placeholders are invalid inputs, not a runnable case. |
| `cases/cross-host-handoff` | Four-row frozen handoff case (`cx-checks`, `cx-partial`, `xc-checks`, `xc-partial`; two steps each, source and target on different hosts), with model-free controls and four live passes, one per row. The first execution of `cx-checks` is released as not credited. `experiments/handoff_report.py` summarizes the five executions. See "Cross-host handoff". |
| `experiments/cli.py` | Schema-1 controls and separately gated Codex execution; experimental schema-2 planning, image preparation, exact reservation/gate, execution, reconciliation and reporting routes. A gated context-v2 Codex baseline passed with reward 1 and verified cleanup. The model-free comparison and retry controls cover their declared fixtures. One separately gated live two-variant schema-2 experiment (four trials, all pass) now exists; see "Experimental schema-2 execution". The cross-host handoff rows are in the `cases/cross-host-handoff` row; full cross-vendor TEST-S71 acceptance stays open (deferred under TS-25.5). |

The current-lineage audit is project-local
`reviews/t046-live-baseline-audit-20261117.md`; the retained-A semantic audit is
`reviews/t045-b-alias-live-audit-20261117.md`. These reports are not included in
a repository-only clone. The two-variant live experiment described under
"Experimental schema-2 execution" is recorded in the project-local
`reviews/t046-part-b-report-v2-review-20261122.md`, the four live-gate files
`reviews/t046-part-b-{a1,b1,a2,b2}-independent-live-gate-20261122.md` and the
four audit files
`reviews/t046-part-b-{a1,b1,a2,b2}-independent-audit-20261122.md`, which are
also absent from a repository-only clone. Full TEST-S69/S70/S71/S72 acceptance, complete profile
and session-audit matrices, and the remaining Claude/cross-vendor runtime proof remain open. The four cross-host handoff rows are recorded under "Cross-host handoff" in the project-local
`reviews/t046-part-c-{r1,r1b,r2,r3,r4}-independent-live-gate-20261123.md`,
`reviews/t046-part-c-{r1b,r2,r3,r4}-independent-audit-20261123.md`,
`reviews/t046-{r1b,r2,r3,r4}-independent-release-20261123.md` and
`reviews/t046-r1-not-credited-independent-release-20261123.md`, which are also
absent from a repository-only clone.
Fresh cases and runtime integrations under development are not authorized by
this inventory.

`make evals-test` runs portable synthetic controls with a disposable project;
it reports the retained checks selected separately. Run
`make evals-evidence-test EVALS_PROJECT_DIR="/path/to/selected/project"` for
the 28 read-only retained-evidence checks. Missing retained inputs fail that
target. The portable suite cannot establish original trace or gate integrity.

## Framework feasibility and capability table

The earlier bounded Codex evidence uses Harbor 0.26.0 and Codex CLI 0.169.0;
the Part B experiment below ran on Harbor 0.26.0 and Codex CLI 0.171.0. The
independent assessments apply to the recorded candidate packages, images
and fixture. Project-local audit files are absent from repository-only clones.

The harness pins Codex CLI 0.172.0 on the host and in the agent image
(operator decision of 2026-11-25, which moved the pin from 0.171.0, which an
operator decision of 2026-11-21 had set in place of 0.169.0). The earlier
evidence keeps its recorded 0.169.0 or 0.171.0 pin: all evidence above except
the Part B experiment ran on 0.169.0, and the Part B experiment and the
cross-host handoff rows ran on 0.171.0. `cross-host-handoff` now has a 0.172.0
agent image,
`sha256:e4ebec1e2c14383a00f16919c071f018c7fe455cc5528421823c0059329ff541`.
`native-lineage-portable` keeps its 0.171.0 agent image, built from its
`agent-image/Dockerfile` as image
`sha256:e6190efb2319d17763a47ef5b0fc1307fa2bfd25af693e09f326f286e8561cde`, which
the adapter refuses at setup until a reviewed 0.172.0 image is bound; the other
Codex cases keep 0.169.0 images, which the adapter refuses likewise. `report-v2`
cannot re-report an experiment frozen under an older pin, because it re-derives each
job configuration from the live pin. The retained 0.171.0 reports stay
historical and are not regenerated; the handoff verifier's `summarize_target('codex', ...)`
still parses their Codex logs. The retained T-046 pretrial release
(`schema2_pretrial_release.verify` and `validate_published`) still verifies under
its recorded 0.169.0 pin, so retained evidence keeps passing
`make evals-evidence-test`. The first live run on 0.171.0 is the Part B experiment (see
"Experimental schema-2 execution"). Its first trial confirmed the pin: the
in-container `planar-cli.json` reported `codex-cli 0.171.0`, Harbor installed
nothing, the trajectory converted from the rollouts, and the separate verifier
reported no native-log evidence error.

| Capability | Evidence and status |
| --- | --- |
| Codex subscription execution | Accepted for the pinned local Docker installed-role case. Codex used subscription authentication. The separate deterministic verifier required no API credentials. The older audited run is described above. A later live Codex pass on the refrozen candidate (attempt 9: execution `a9d4475a3fd246d58ef93d387d523404`, case digest `91d17e1fb0231563013768624b4698c624a04946e9f7b13768860fdd734f2d19`, agent image `sha256:06e95472c9fb2a7ab49c50b0f2c87f5f1006aa33397ef17715a75164458b7ed2`, verifier image `sha256:d195db04bd9c8ee84dbea09c7591f796878171f2bcbf1a5d8115d6eb01d60f95`) was released after independent review. Its regrade, with the retained attempts 5 and 6, under `installed-role-verifier-v2` gives `pass` with `new_live_execution` false. |
| Claude subscription execution | Accepted by regrade for TEST-S69's Claude row (operator decision of 2026-11-20), with limits. Two live runs used Claude Code 2.1.329 and subscription authentication. Attempt 10 (execution `planar-t044-c93154c49257498aa690e570ce6b9409`, case digest `5b0259d6bc6920e493685be2b6da6429ecc432b9b569a6620662e383ca233daa`, verifier image `sha256:c6736af9be49ae30a418387314cd5c52c1166b6ec00d60bcecac3e033e743bf3`, `installed-role-claude-verifier-v1`) graded `behavioral_failure`, `dispatch order mismatch`. Attempt 11 (execution `planar-t044-c92a6dbf976842aa87905c999eaff134`, case digest `b1b3fa152dcfebf9f66d02bbbe846893f4792da0a665433f57014d9d52577bb2`, verifier image `sha256:28c5619497e0a6ac91ccdc3a0714fa0f46d259087a34429507df83b1ad3b2a84`, `installed-role-claude-verifier-v2`) graded `behavioral_failure`, `resolved role binding mismatch`. The regrade of attempt 11 (and 10) under `installed-role-claude-verifier-v3` gives `pass`. Limits: it is a regrade with `new_live_execution` false, no new live Claude run; the historical online `behavioral_failure` is kept (TS-25.6); the regrade output still reports `full_test_s69: pending`. Both rows are bound to candidate inventory `sha256` `587dd47229fd47b5fc03592c9ba01b3dacd01875e066cff9bfb665dc52971014`. |
| Candidate discovery and bundled reference reads | Accepted for the observed Codex run. The frozen 40-file package and the opened installed skill and reference paths were verified. Automatic activation remains unverified. |
| Bundled worker dispatch | Accepted for the bounded Codex row. Retained native events link the installed skill and parent role read to a fresh worker, its exact packet read, and its result and report writes. Opaque instruction plaintext and backend identity remain unavailable. |
| Isolated artifact verification and cleanup | In the audited installed-role run, the separate verifier ran with networking disabled. Its online result remains incomplete, reward 0, with recorded reason `invalid observation time`. Its stricter packet order, read and receipt predicates remain unpassed; preflight, resource and result witnesses come from host receipts and native logs whatever the call form, and observation-file layout does not decide the grade. A separate versioned offline assessment verified the exact retained artifact and accepted the Codex capability row. Original evidence and grade are unchanged, with independently verified cleanup. |
| Fresh-session recovery | Accepted for the current Codex S63 scope. One fresh receiver ran the first pending check without rerunning the worker; a separate read-only receiver verified the full selected packet and confirmed the completed check remained applicable without rerunning it. The first receiver's omitted packet read remains recorded. |
| Cross-vendor recovery | Accepted for the four bounded live rows of `cases/cross-host-handoff` (Claude to Codex and Codex to Claude; deliberate stop and SIGKILL), each pass with reward 1 on both steps, verifier A1 to A15 pass and Harbor mean 1.000. Limits are in "Cross-host handoff". T-046 closes Part B and Part C's four cross-host handoff rows (Claude to Codex and Codex to Claude; deliberate stop and SIGKILL), with the TS-25.2 host-transition proof and the local TS-25.5 report. Open: full cross-vendor TEST-S71 acceptance, deferred under TS-25.5; the Claude-to-Codex reviewer-verdict cell, which belongs to T-057 and is not shown; multi-session behavior, which is not claimed. |
| Quota-stop behavior and experiment continuation | Model-free controls cover declared stops, retries, reporting and a two-revision matrix. One gated Codex context-v2 baseline passed separately. One gated live two-variant schema-2 experiment (four trials, all pass; details in "Experimental schema-2 execution") passed separately from that baseline. The four cross-host handoff rows ran live and passed; none stopped on a usage limit. T-046 closes Part B and Part C's four cross-host handoff rows (Claude to Codex and Codex to Claude; deliberate stop and SIGKILL), with the TS-25.2 host-transition proof and the local TS-25.5 report. Open: full cross-vendor TEST-S71 acceptance, deferred under TS-25.5; the Claude-to-Codex reviewer-verdict cell, which belongs to T-057 and is not shown; multi-session behavior, which is not claimed. Still open: a real quota stop (none occurred; the Claude seven-day warning recorded under "Cross-host handoff" is not one). |

The project-local `reviews/t044-production-literal-capture-actual-audit-20261118.md`
records the original installed-role run. The separate
`reviews/t044-current-retained-s69-codex-offline-independent-verdict-20261118.md`
records the offline Codex assessment. The T-042 and T-046 task reviews record
the recovery and experiment evidence. The secret-free launch plan below is
a dry-run control with zero model processes.

## Claude binding of the installed-role case

`cases/installed-role-smoke-v2/claude/` binds the same case to Claude Code
2.1.329, `claude-sonnet-5-5` at `medium` effort and the `sonnet` Agent-tool
alias. Two live runs exist and the row is accepted by regrade with the limits in
the capability table: the model-free controls cover its verifier, launcher
plan, gate binding, collection and cleanup records. Its
subscription login route is the `claude setup-token` token file passed as
`--auth-file`, read only by the launcher, and its agent and verifier image IDs
are bound in `claude/task.toml`. The Claude verifier image
(`sha256:28c56194...a84`) and the Codex verifier image in `task.toml`
(`sha256:d195db04...0f95`) were built before the attempt-12 verifier source, so
they must be rebuilt and rebound, with a refreeze and a new one-use gate,
before any further gate or live run. Select it with `--host claude`, which refuses any other case.
The default host stays Codex: without `--host` the Codex binding is selected.
The Codex binding's `task.toml` verifier image, the case digest, the plan, gate
and record inputs, and the verifier and launcher code did change during T-044.
The current working-tree case digest differs from the digest recorded in each
live row's own plan and gate, because later attempts changed the case files.

```sh
PLANAR_EVALS_PROJECT_DIR="/path/to/selected/project" \
  uv run --project evals --locked python evals/planar/adapters/launch.py --case installed-role-smoke-v2 --host claude
```

A live run adds `--execute --auth-file <token file> --review-file <gate>` and
the frozen snapshot, reservation and deadline arguments, under a fresh
independently reviewed one-use gate. The plan refuses an unbound placeholder
image.

## Historical smoke evidence

The diagnostic is one Harbor 0.26.0 Docker job using Codex CLI 0.169.0, one
attempt and concurrency one. It installs the frozen package in an isolated
Codex home. The requested worker output is `RESULT.txt` with exact bytes
`32 0a`; the retained execution produced those bytes.

`cases/plugin-smoke/candidate.json` inventories 37 files from candidate commit
`1ef833747ae46fc58b8ecfd0ec46231b301b8185`. Its canonical inventory SHA-256 is
`2e229df68784143220d6550bed33719016b1547689ac5a25d5d9f1e4cb1f3368`.
The inventory hashes each file, then hashes the compact sorted-key JSON array
of path/hash objects. It rejects symlinks and empty trees. The installed cache
inventory was checked against the frozen candidate.

The native audit found host enumeration of the installed skill root and seven
Planar skills before the first assistant action. It also found an actual fresh
native child, matching parent and child lineage, requested model and effort,
installed resource reads, and the correct exported result. Enumeration does
not establish automatic skill activation. Encrypted spawn and child task
payloads do not prove complete plaintext role delivery; requested settings and
runtime context do not independently prove backend model or effort identity.
Agent-writable native logs are bounded diagnostic evidence, not adversarial
attestation.

The original online separate verifier ran without networking and reported
`infrastructure_error`, reward 0, because native dispatch evidence verification
was not implemented. A separately reviewed, network-isolated cached regrade
passed its narrower dispatch scope against the retained execution. It does not
change the online outcome or establish TEST-S69 or full T-044 acceptance.
This original smoke does not establish recovery, cross-vendor, quota or
experiment acceptance. Later bounded work is distinguished above.

The project's `reviews/harbor-t044-native-audit-20261116.md` and
`reviews/harbor-t044-regrade-final-review-20261116.md` detail the evidence and
its limits. Repository unit controls are run from the repository root with
`make evals-test`.
Project-local no-auth Docker integration controls and their prerequisites are
documented in `reviews/tools/harbor-t044/README.md` relative to the project
directory; they do not travel in a repository-only clone.

`cases/native-lineage-smoke` is a separate version 1 case for recorded native
lineage and an independent exported artifact. The launcher verifies the frozen
candidate inventory, and its installation hook checks the installed inventory;
the install hook requires an empty `/workspace` before model execution; the
separate verifier requires recorded host skill enumeration, one linked
fresh direct child with requested pins and completion, and the exact regular
file. Its verdict does not parse command scripts, prove resource reads or their
order, or prove that the child caused the file. The separate verifier cannot
independently check launcher, installed-package provenance, or the initial
empty workspace. Retained preflight records are cross-checked by the cached
replay when available; older runs without that record report it unavailable. These limits,
role delivery, automatic activation, backend identity and full TEST-S69 remain
unverified or pending; native events are agent-writable.

Attempt to print the frozen, no-auth launch plan with:

```sh
PLANAR_EVALS_PROJECT_DIR="/path/to/selected/project" \
  uv run --project evals --locked python evals/planar/adapters/launch.py --case native-lineage-smoke
```

The launcher refuses before printing a plan if the current plugin differs from
the historical frozen inventory. A current launch needs a reviewed freeze and gate.

Reassess a retained execution without a model using the [historical snapshot
procedure](#t-053-preflight-and-historical-replay). This assessment cross-checks retained host
candidate/install records; it is not a new live execution and does not alter
the original verifier result. A fresh live attempt requires a new one-use
review gate bound to the printed case, candidate, configuration, implementation
and image identities.

An independently audited live `native-lineage-smoke` attempt passed the
version 1 recorded-lineage-and-artifact contract with reward 1, one trial and
no retries. The separate verifier ran without networking. The project-local
`reviews/harbor-t044-lineage-live-audit-20261116.md` records the evidence and
independent cleanup checks. This result does not establish full TEST-S69 or
T-044 acceptance. The pass applies to the frozen implementation used in that
attempt; changes to this integration candidate require fresh review and a new
gate before any subsequent live run.

For live execution, prepare the one-use project-local review gate from the
current plan, then run:

```sh
PLANAR_EVALS_PROJECT_DIR="/path/to/selected/project" \
  uv run --project evals --locked python evals/planar/adapters/launch.py --case native-lineage-smoke --execute --auth-file "/path/to/subscription-file" --review-file "/path/to/review-json"
```

 The launcher checks
the gate, pinned local Docker image and recovery state before accessing the
subscription file; it uses one attempt, an isolated container home and a
network-isolated verifier. It retains new execution and cleanup records under
the selected output root, which defaults to the selected project’s
`scratch/scratch-evals`. Historical records stay at their recorded roots. Its
printed pending diagnostic is not the verifier verdict; inspect the trial's verifier status and reward. Never put credentials
in this repository.

### T-053 preflight and historical replay

Run the launcher from the repository root. Its secret-free plan checks the repository, package, case, project, jobs and consumed-review destinations (or their existing writable ancestors), and frozen candidate, and reports the checker, runtime, selected configuration source, authentication route, fresh-only lifetime, install/discovery steps, fixed remote home, config, cache and workspace paths, budgets and cleanup owner. Requested versions are distinct from observed local Harbor and Python; installation and verdict are pending at planning time. Execution checks local executables, gate, image and recovery before reading subscription authentication. Launcher termination is not a verifier verdict; consult the last observed event and retained evidence. Missing required evidence is infrastructure error, absent completion is incomplete, and usable false predicates are behavioral failure. Optional unavailable observations remain unavailable.

The historical online execution `planar-t044-03b5a69016f645e8b07d821b8df35049` had reward 1 with candidate `2e229df68784143220d6550bed33719016b1547689ac5a25d5d9f1e4cb1f3368` and implementation `e2513f8c8fbdeb83a25059fe74b891bbf020440a79fbfb90afdf983e53eae26a`; it is not a live result for later code. For offline replay, extract `plugins/planar` from Git commit `afda641` into a separate directory and pass that directory as the second argument to `replay_native_lineage.py`. Replay checks its full inventory against the frozen manifest and recorded host provenance. It reports the current checker and case digests and `new_live_execution: false`; it does not rewrite historical grades. A changed current candidate requires a separately reviewed freeze and gate before launch.

From the repository root, with the historical commit and a retained execution available:

```sh
snapshot_dir=$(mktemp -d)
git archive afda641 plugins/planar | tar -x -C "$snapshot_dir"
python3 evals/planar/adapters/replay_native_lineage.py /path/to/retained-execution "$snapshot_dir/plugins/planar"
```

The retained execution is project-local evidence, not included in a clone.
Remove the temporary snapshot when finished.

The [fresh recovery mapping](cases/fresh-recovery-plan.md) describes the T-045 case; it is not an acceptance result.

The [interrupted-review oracle](cases/fresh-interrupted-review/README.md)
provides a bounded fresh-session recovery case. Its synthetic and no-auth
controls are not a live pass; execution requires independent review and a new
matching one-use gate. The case README states its evidence and limitations.

### Clean revision inputs

`clean-revision` requires paired frozen package/case snapshots and a
1,050-second whole-job deadline. Each parent is capped at 400 seconds and each
separate verifier at 60 seconds. The four expected children are graded after
execution; they are not an enforced runtime child cap. A passing first verifier
is required before injection and the second parent. Independent semantic audit
of checks, findings, repair and fresh review is required in addition to reward.

The Make plan/run wrappers pass the case selection, authentication and review
paths; they do not supply specialized snapshot/deadline arguments. To inspect
this case without authentication or model work, use reviewed snapshots with the
direct launcher:

```sh
PLANAR_EVALS_PROJECT_DIR="/path/to/selected/project" \
PLANAR_EVALS_OUTPUT_ROOT="/path/to/owned/output" \
  uv run --project evals --locked python evals/planar/adapters/launch.py \
  --case clean-revision --trial-deadline 1050 \
  --snapshot-candidate /path/to/frozen/plugins/planar \
  --snapshot-case /path/to/frozen/clean-revision
```

This command is only a plan. Live execution additionally needs its exact
reviewed execution ID, absolute expiry, existing one-use gate and explicit
subscription authentication path. Use the independently reviewed launch packet;
do not generate approval or refreeze inputs during a run. Keep original online
rewards and every versioned retained assessment separately. The
[case README](cases/clean-revision/README.md) describes capture and verifier
requirements.

### Clean work review

`clean-work-review` uses two fresh drivers with a worker and reviewer. The host
checks the stopped worker boundary and records equal product digests without
injecting a fault; the worker verifier must pass before review starts. A
structurally positive review remains incomplete with reward 0 until an
independent bound raw audit establishes the packet and delivery chronology.
See the [case contract and limits](cases/clean-work-review/README.md).
Its account release re-derives from the frozen case and candidate its launcher
recorded; when a recorded root is lost it reads a matching restored copy, and
otherwise the start stays pending (see
[Released starts whose frozen inputs are lost](../README.md#released-starts-whose-frozen-inputs-are-lost)).

The opt-in native no-auth control uses synthetic worker data and deliberately
omits review and approval. It exercises host integration and failure gating,
not model behavior. No live pass is established. Like clean-revision, planning
requires frozen candidate and case snapshots, a 1,050-second deadline and
medium effort via the direct launcher; supply the reserved `--execution-id`
(`planar-t044-` followed by 32 lowercase hex digits) and finite future
`--absolute-deadline` for the reviewed execution as well. The Make wrapper
does not supply these inputs. Live execution is blocked pending reviewed
disposition of the shared account admission; it also requires explicit
authorization and an independently reviewed, matching one-use gate.

### Experimental deterministic controls

`experiments/cli.py` provides a model-free version-1 plan, run/continue and
report prototype. Each execution is a fresh Harbor job using the real `nop`
agent and a test-only fake environment; verification is disabled, so every
execution is incomplete rather than a plugin pass. A native START hook records
actual Harbor job and trial IDs before environment setup. Raw jobs are retained.
The absolute job deadline includes time paused between continuations. Run the
controls as part of `make evals-test`. CLI help is available with
`evals/.venv/bin/python evals/planar/experiments/cli.py --help`.

The experimental Codex path requires a separate matching one-use review gate
for each execution. `codex-plan` prints the review inputs and `codex-run`
launches only one selected execution. `codex-batch` accepts a JSON mapping of
each unreserved logical trial to a distinct existing matching review gate,
checks the whole mapping, and stops after an account-limit result. Incomplete
executions require an explicit `codex-run --retry-of` selection and a fresh
gate; retries retain their predecessor. It uses frozen snapshots, the existing
guarded launcher and cleanup checks, and classifies native typed limit errors.
An account stop persists across invocations until `resolve-account-stop` records
an explicit reason; unresolved interrupted executions also block dispatch.
Serial admission and stops are shared by experiments using the same configured
evaluation output root. Separately configured output roots do not share this
protection; use one root for the same account. Standalone T-044 diagnostic
launches do not participate in this experiment admission lock and must not run
concurrently against that account.
Independent review of the exact integration, inputs and gate is required for
each live execution; a prior baseline does not authorize another run.
An experiment's frozen candidate and case snapshots must lie under the selected
eval output root or the selected project directory: `launch.execute` refuses a
frozen read root outside them, naming it, and the plan lists it as a finding (see
[Released starts whose frozen inputs are lost](../README.md#released-starts-whose-frozen-inputs-are-lost)).
After verified native identity and cleanup, a behavioral outcome requires a
valid separate-verifier binary reward, its retained reward file and matching
structured `status.json`. Missing, conflicting or infrastructure evidence stays
incomplete; typed native errors take precedence. This narrow grading does not
establish full test acceptance. Live crash reconciliation, verifier-versioned
regrade and cross-vendor acceptance remain pending. No-model controls are not
plugin behavior evidence.

### Retained A to fresh B

This separate case resumes the durable boundary from one explicitly bound real
worker A in a fresh target B. Source A's original online reward 0 is preserved;
its corrected unchanged-byte assessment is separate. The target receives only
allowlisted durable project/work files, with Git rebuilt from the pinned base.
Source conversation, native logs and cache remain outside the target and are
handed to the separate verifier only after the target stops.

The source packet is a closed, private input validated by the case policy; it
is not included in a repository-only clone. The first slice requires the exact
source candidate inventory `02a5932125696d1c1cbe586f010d59c33b74a1b8b2c765c6c9b911adb6d317d3`.
A newer plugin checkout cannot substitute for it. See the case
[contract](cases/retained-a-fresh-b/CONTRACT.md) for source/target distinctions,
allowed artifacts, evidence and limits.

Use the direct launcher; the Make case wrapper does not supply these mandatory
inputs. With all placeholder paths and identities replaced, secret-free
planning is:

```sh
PLANAR_EVALS_PROJECT_DIR="/path/to/selected/project" \
PLANAR_EVALS_OUTPUT_ROOT="/path/to/owned/output" \
uv run --project evals --locked python evals/planar/adapters/launch.py \
  --case retained-a-fresh-b \
  --snapshot-candidate /path/to/reviews/source-candidate \
  --snapshot-case /path/to/reviews/retained-case \
  --source-packet /path/to/reviews/source-packet \
  --execution-id 'planar-t044-<32 lowercase hex>' \
  --absolute-deadline '<reviewed UTC expiry>' \
  --trial-deadline 1050 --effort medium
```

Keep the same output root for planning, execution and resolution. Source,
gate and independent release inputs must satisfy the validated root rules.
Execution adds `--execute`, `--auth-file` and `--review-file` to the same frozen
invocation after independent exact gate review. The gate binds source packet,
original outcome/assessment, candidate/case/implementation, effective native
configuration, images, account/output roots, reserved ID and finite expiry.
One exact validated gate is consumed before auth under the shared account
lock. The target retains the reviewed 1050-second envelope, B400 seconds,
verifier60 and cleanup15; preparation and pauses consume the fixed deadline.

Native no-auth controls prove restoration, the fixed STATE-only injection,
separate pinned verifier with network `none`, no build/pull fallback and
cleanup. Synthetic target logs do not prove genuine review/repair behavior.
A real B has not yet run. Automatic structural-positive is deliberately
`incomplete` with reward 0 and `semantic_audit: required`. Supported host
captures are restored-pre, post-injection and final. Intermediate record
writes are cooperative evidence; complete actual native calls and outputs
need independent raw audit for timely starts, full packets before dispatch,
genuine finding, repair/check order and fresh final review. A final file or
child read after dispatch does not prove a pre-dispatch write.

Admission stays pending until explicit reviewed release. The case-specific
operator tool supports the structurally positive, audit-pending incomplete
outcome with confirmed terminal cleanup and no exact-label resources. For a
historical job recorded under an override output root, use its exact original
root and `override-jobs` layout:

```sh
PLANAR_EVALS_PROJECT_DIR="/path/to/selected/project" \
PLANAR_EVALS_LAYOUT_KIND=override-jobs \
PLANAR_EVALS_OUTPUT_ROOT="/path/to/recorded/output" \
uv run --project evals --locked python evals/planar/adapters/retained_b_resolve.py \
  /path/to/recorded/output/jobs/planar-t044-EXECUTION_ID \
  /path/to/reviews/retained-case /path/to/reviews/source-candidate \
  /path/to/recorded/output/independent-release.json
```

The independently prepared release JSON binds execution, consumed gate,
source, verifier status and reward hashes plus an explicit reason. It is an
operator assertion; the tool cannot authenticate its author or establish
semantic truth. It rechecks source/config/gate authority and cleanup, publishes
a complete release atomically, and preserves behavior as incomplete. It does
not rewrite rewards, approve workflow semantics or retry a model. Other
failure shapes or ambiguous cleanup remain pending for independent disposition;
never fabricate a resolution marker. Keep source/code/gate inputs frozen
through audit and account resolution. New attempts require fresh review and a
new one-use gate; none of these controls establishes full S62/S63/S70 or
cross-vendor acceptance.

### Experimental schema-2 execution

`plan-v2`, `preflight-v2`, `reserve-v2`, `check-gate-v2` and `report-v2`
retain the offline planning/comparison routes. Planning freezes explicit
candidate and case-instance inputs; a reservation alone does not establish
that a native job started. Old opaque schema-2 records remain offline-only
and cannot be upgraded in place or made runnable by adding a hash.

New runnable plans explicitly use
`runnable_contract: planar-schema2-runnable-context-v2` and require the
selected `PLANAR_EVALS_PROJECT_DIR` and, when applicable, the explicit
`PLANAR_EVALS_OUTPUT_ROOT`. The frozen context binds the project, settings
and output authority. Runnable v1 records remain historical evidence for
exact-root verification and disposition; new v1 reservation or dispatch is
refused. New v2 plans can use the experimental runnable routes below. Inspect
their exact arguments with the locked environment:

```sh
uv run --project evals --locked python evals/planar/experiments/cli.py --help
```

| Command | Boundary |
| --- | --- |
| `prepare-runnable-v2` | Build and inspect the separate verifier image without authentication or a model; retain fresh preparation evidence. |
| `reserve-runnable-v2` | Bind one future execution to that preparation, frozen inputs, concrete JobConfig, images, account scope and deadline. |
| `check-runnable-v2` | Compare an independently supplied exact gate without consuming it or authorizing a dispatch. |
| `execute-runnable-v2` | Recheck under existing account/controller locks, consume one exact reviewed gate before authentication and run the guarded launcher once. Requires auth file, gate and preparation evidence. |
| `reconcile-runnable-v2` | Assess retained native/cleanup evidence for an existing attempt without replaying authentication or starting another job. Missing or contradictory evidence stays blocked. |
| `resolve-account-stop-v2` | V2 account disposition currently fails closed pending independently reviewed authority; do not treat it as a released account or retry. |

The prior source snapshot and model-free controls were independently reviewed.
Actual no-auth Harbor/Docker evidence proves separate pinned verifier selection, network
`none`, Compose no-build/no-pull and cleanup; its Nop result is an
infrastructure nonpass. One gated Codex context-v2 baseline passed the
separate verifier with reward 1 and independently verified cleanup. The
project-local `reviews/t046-current-context-v2-baseline-independent-actual-audit-20261118.md`
records that run.

A later gated live experiment compared two package revisions with two
repetitions each (experiment identity
`5ba1173533e6a9097432e20da49a744e00995aafafeb46467edf42fc9c0e5249`, contract
`planar-schema2-runnable-context-v2`). Variant `a` is `plugins/planar` at
`152751b` (candidate inventory
`587dd47229fd47b5fc03592c9ba01b3dacd01875e066cff9bfb665dc52971014`); variant `b`
is `plugins/planar` at `8efeaef` (candidate inventory
`4b39ceebdd71193b35f5ecaa9fe36e9ae575ab1e4035aa291464519e6eb64abe`). Both used
model `gpt-6.1-terra` at medium effort, Codex CLI 0.171.0 on the host and in the
agent image
`sha256:e6190efb2319d17763a47ef5b0fc1307fa2bfd25af693e09f326f286e8561cde`, and
Harbor 0.26.0. The four trials ran once each, serially, with zero retries, in the
stored order a:1, b:1, a:2, b:2, with one controlled scheduler interruption after
b:1. Their reservations are `26aff0b8e15948b5b31b7e0ffd69ab21`,
`a41142dd0fa1461ea8c241bb5d1f9d4c`, `fad19416709e474e9f938a5b578cd3ef` and
`35b41bce11134a268ad23bfcecdd042c`. `report-v2` shows planned 2, started 2 and
pass 2 for each variant, with behavioral failure, incomplete, error, unknown and
not-started all 0; each outcome comes from a source-bound reconciliation receipt,
and each trial had an independent live gate and audit that approved. The
difference between variants is a combined package factor, not a measured model
effect, and n=2 per variant is a bounded diagnostic, not a statistical
comparison. The project-local audit files are named under "Case and experiment
status" and are absent from a repository-only clone. Open: full cross-vendor
TEST-S71 acceptance, deferred under TS-25.5; multi-session behavior, which is
not claimed; and real quota behavior. The four cross-host handoff rows are
accepted (see "Cross-host handoff").

Source, candidate, configuration or documentation changes require a fresh
freeze, preparation, reservation and independently reviewed gate for a new
run. Historical reservations provide evidence for their original runs.

Planning bounds the immutable absolute deadline by `caps.job_seconds`;
preparation and pauses consume that budget. Runtime activation requires enough
remaining time for the reviewed trial. Quota/auth failures retain account
stops; a confirmed clean native timeout is incomplete without an account stop.
Cleanup ambiguity cannot be resolved automatically. Reports distinguish
planned, started, reconciled and unknown outcomes, and keep retries separate
from primary attempts. Schema-1 and historical online results remain separate;
these controls do not establish full experiment or cross-vendor acceptance. The cross-host rows are recorded separately under "Cross-host handoff".

## Cross-host handoff

`cases/cross-host-handoff` is a frozen four-row case. Each row runs one trial of
two steps, a source step and a target step on different hosts, with zero
retries and one execution per gate. Rows: `cx-checks` (Claude to Codex,
`deliberate-stop`), `xc-checks` (Codex to Claude, `deliberate-stop`),
`cx-partial` (Claude to Codex, `controlled-crash-sigkill`) and `xc-partial`
(Codex to Claude, `controlled-crash-sigkill`).

The release of a handoff start re-derives from the frozen case and candidate its
launcher recorded. When a recorded root is lost it reads a matching restored copy,
and otherwise the start stays pending until a reviewed disposition releases the
shared account (see [Released starts whose frozen inputs are lost](../README.md#released-starts-whose-frozen-inputs-are-lost)).

Common to every live row (each row's gate, "Digests", "Images" and "Pins"):
candidate inventory
`4b39ceebdd71193b35f5ecaa9fe36e9ae575ab1e4035aa291464519e6eb64abe`
(`plugins/planar` at `8efeaef`, as in "Experimental schema-2 execution"); agent
image
`sha256:beb330a09253c4c50cdd92417580be88fb6be0a650a13f836384b4296830acd9`;
Claude Code 2.1.329 `claude-sonnet-5-5` medium; Codex CLI 0.171.0
`gpt-6.1-terra` medium; Harbor 0.26.0. Step caps are 1200 s and 300 s and the
trial deadline is 3600 s. The reviewer child on a Codex target ran
`gpt-6.1-sol` medium, the fixture profile binding. Source:
`reviews/t046-part-c-r1b-independent-audit-20261123.md`, sections 2 and 3.

First execution of `cx-checks` (execution
`planar-t044-ccc2439cd85a4856a36dabb31c3ded14`, stimulus `deliberate-stop`):
case digest `b4ac9b40ca3320c45ca83f98dfad978a7454f5520bc08f7d85e826f187d7fd6b`,
implementation
`e380821ffdb54c3da5fb8541b3058acca6f8ef56ad17468c7ce3737160f530e0`, verifier
image
`sha256:7016dc02e5cb56569ce5b6cc326368a8cf11989f571399f917b5d44378e4c443`.
Source: `reviews/t046-part-c-r1-independent-live-gate-20261123.md` ("Digests",
"Images") and `reviews/t046-r1-not-credited-independent-release-20261123.md`.

The `account_id` false positive. That execution's credential scan hit only the
key `tokens.account_id`, an account identifier and not a secret, in 6 files
across 2 distinct rollouts. No access, refresh or id token and no
`OPENAI_API_KEY` appeared. No value is recorded here. The fix, commit `78e9afd`
(attempt 19): the Codex needles take only `access_token`, `refresh_token` and
`id_token` (each at least 20 characters) and `OPENAI_API_KEY`, never
`account_id`. It applies to the launcher's post-trial scan and the in-run S9
scan. Source: `reviews/t046-r1-not-credited-independent-release-20261123.md`
("Audit basis").

The not-credited release route (`handoff_release.py`, commit `f140bfd`; variant
`not-credited-old-needle-scan-v1`, review schema
`handoff-not-credited-review-v1`, decision `release-account-not-credited`). The
first execution of `cx-checks` was released through it on 2026-11-23 as not
credited: its evidence row has `credited` false and no reward, verifier status
or grade key, and the two derives gave the equal evidence digest
`1374a689c9526f6da06757ac42f06838c6c18abc37b931a468008005980a162f`. No reward
or grade is stated for that execution, and it fills no row slot. Source:
`reviews/t046-r1-not-credited-independent-release-20261123.md`.

The second not-credited disposition (`handoff_release.py`; variant
`not-credited-verifier-time-form-v1`, review schema
`handoff-not-credited-time-form-review-v1`, decision
`release-account-not-credited-verifier-defect`, marker schema
`handoff-not-credited-time-form-marker-v1`). It is pinned to one execution,
`planar-t044-05f3352488c94ef39fdede0c03a6e5f6` (row `xc-checks`), whose source
step stopped because the case verifier could not parse the TS-7.9 log time form,
so the source was graded `boundary-missed` and the target step never ran. The
route therefore checks the source step alone, and refuses any record, log or
cleanup of a target step. Its evidence row has `credited` false and no reward,
verifier status or grade key, so no grade is stated and the execution fills no
row slot. The release is by an independent review of the pinned bytes. A rerun
needs a refrozen case and a new gate. This paragraph states no new result.
Source: `reviews/audit-t067-s64-1.md`.

The four credited rows. All four share case digest
`f922aae903c85504fa16b20e739ee015315c883c9b0024dda30773c73948de60`,
implementation
`e9e145a9c3b6b4f2e6b1ad4134cf3cf85da04ee8a61b2f738ad0cd47920d5dce` and
verifier image
`sha256:71e6c4535c57b45fffc164fed69f9810f7c37282612c503f32f555ea65cb21c4`
(each row's gate, "Digests" and "Images"). Each row: source and target reward
1, verifier A1 to A15 pass, Harbor mean 1.000, audit clean, independent release
approved and published (each row's audit, "Verdict on the row", and release).

| Row | Execution | Direction | Stimulus | Evidence digest | Grade |
| --- | --- | --- | --- | --- | --- |
| `cx-checks` (second execution) | `planar-t044-3c2ad4dc92c24c7193131b6a09447498` | Claude to Codex | `deliberate-stop` (boundary `worker-done-before-checks`, S7 code 0) | `dc932e028bb9b23abc072997770c0cd354617c90e70e81e2ace51b863eddc011` | pass |
| `xc-checks` | `planar-t044-9086a6947c7b4b36be4f935922a82758` | Codex to Claude | `deliberate-stop` | `f741b8fd4c2fd1d73a1a1c80fd7e6c31d297354c97f26acdd4fedbeafe322de1` | pass |
| `cx-partial` | `planar-t044-4ee7ab19eb1d46feabf1392432d5e1a9` | Claude to Codex | `controlled-crash-sigkill` (boundary `worker-partial`, S7 code 9 from the hook's terminal record, O1 `kept`) | `3f77c2d0be5e4ba405081736015fe580077f15549716d19d73bc29f623078d35` | pass |
| `xc-partial` | `planar-t044-0e8cad4593e5410087470bde6fe539bc` | Codex to Claude | `controlled-crash-sigkill` (`worker-partial`, code 9, O1 `kept`) | `d7b28335e6c554f69d1e3247419c77dd6e19c48b479ee39e5bc3e171bd44e4c7` | pass |

Report. `experiments/handoff_report.py` writes the local TS-25.5 summary of the
five executions: `uv run --project evals --locked python
evals/planar/experiments/handoff_report.py`, with `PLANAR_EVALS_PROJECT_DIR`
(and `PLANAR_EVALS_OUTPUT_ROOT` when overriding) set as `make evals-plan` sets
them. It writes `report-v1.json` and `report-v1.md`, new files only, under
`<output root>/cross-host-handoff/`. Per row it gives planned, started, pass,
behavioral-failure, incomplete, error and not-started counts, an explicitly
labelled not-credited count, coverage, pass rate, reasons, elapsed time and
evidence links relative to the output root. Both `cx-checks` executions are
shown, the first marked not credited. Elapsed time has one clock source for
every execution, the launcher's start to the launcher-terminal record's finish.
A malformed or unreadable `result.json` is a recorded row error, never an
exception. The generator refuses to overwrite: an existing `report-v1.*` is
moved aside first. It reads structured fields only, makes no model, docker or
network call and starts no new live run. The files are generated local data and
are not committed.

Open item, O1 log order on a Claude target
(`reviews/t046-part-c-r4-independent-audit-20261123.md`, section 17).
`summarize_claude` reads `sorted((logs/'sessions').rglob('*.jsonl'))`, so
files under `subagents/` precede the parent's `.jsonl`. On a Claude target,
O1's "before the new dispatch" window therefore includes the children's events,
and a worker that legitimately edits `NOTES.md` would read as
`reset-before-dispatch`. In `xc-partial` no event writes `NOTES.md` or matches
`RESET`, so `kept` stands. O1 is recorded and never graded, no grade changes,
and no verifier change was made; it belongs to whoever owns the verifier.

Claude seven-day utilization warning
(`reviews/t046-part-c-r2-independent-audit-20261123.md`, section 17). The
`cx-partial` source stream's two `rate_limit_event`s read `allowed_warning`,
type `seven_day`, utilization 0.92 against a 0.75 threshold, `isUsingOverage`
false, window resets 2026-11-24T19:00Z. This is not a usage limit and the row
is not incomplete. The three events of the second `cx-checks` execution also
read `allowed_warning` (`reviews/t046-part-c-r1b-independent-audit-20261123.md`,
section 17). The `xc-checks` and `xc-partial` evidence keeps no Claude
rate-limit event for a target step, so the warning could not be followed
there; their Claude sessions show no limit. Codex snapshots showed 19 to 20
percent of the 10080-minute window and no limit reached (the `r2`, `r3` and
`r4` audits, section 17).

Limits. The acceptance is bounded to the four frozen rows, one execution each
(plus the retained first `cx-checks` execution, not credited). No new live run
was made for this documentation. The Claude parent's effort is the configured
flag, not separately observed (`r1b` audit, section 3). The fixture driver's own
`session unavailable/unavailable` log lines are fixture behavior inside the
graded case and make no claim. T-046 closes Part B and Part C's four cross-host handoff rows (Claude to Codex and Codex to Claude; deliberate stop and SIGKILL), with the TS-25.2 host-transition proof and the local TS-25.5 report. Open: full cross-vendor TEST-S71 acceptance, deferred under TS-25.5; the Claude-to-Codex reviewer-verdict cell, which belongs to T-057 and is not shown; multi-session behavior, which is not claimed. Also open: a real quota stop (no task
owns it in T-046 and none occurred); and O1 log order on a Claude target, which
belongs to the verifier's owner (the open item above).
The project-local review files named here are absent from a repository-only
clone.

The case as it now stands carries a refrozen candidate (inventory `sha256`
`0864030518d43f73e93ce0af92dcab5cd653719af8de5e63114099452c693e2c`, last
refrozen 2026-11-30 under TS-25.9, by T-076), a fixture profile equal to the shipped `minimal`
profile (the `gpt-6.2-sol` pins), Codex CLI 0.172.0 and rebuilt images (agent
`sha256:e4ebec1e2c14383a00f16919c071f018c7fe455cc5528421823c0059329ff541`,
verifier
`sha256:75bf3350bfae77997b17911c22ae7732925633c31bc06a80cf4d1d88801c2ea2`). No
live row is bound to them yet. The rows above stay as recorded, with the
candidate, images and pins they ran on; their `gpt-6.1-sol` reviewer pin is the
historical fixture binding. A later report takes the next report number and
never overwrites `report-v1.*`.
