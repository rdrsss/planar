# What the evaluations measure

The main measurement is **case-level contract compliance**. A verifier asks
concrete questions about one execution. Did the worker produce the exact
file? Did the task stop where instructed? Did the receiving host keep the
same task attempt and obtain an independent review? Each case defines the
evidence required to answer its questions.

## Evidence behind a grade

| What we measure | Evidence | Example |
| --- | --- | --- |
| Installed package and role use | Frozen package inventory, installed skill inventory, reference reads, and linked native dispatch events where available. | The installed-role case ties a fresh worker dispatch to a selected packet and a stopped task record. |
| Work product and scope | Exact file bytes, hashes, Git status and HEAD, and the case's check results. | The installed-role fixture expects `RESULT.txt` to contain exactly `2` followed by a newline, with the expected single untracked file and unchanged HEAD. |
| Order and independence | Task records, packet and review artifacts, and native thread and tool events. | A handoff target runs the next required action, obtains a review verdict, and records approval at most once. |
| State continuity | Source boundary and target-start snapshots, numbered files, log prefixes, attempt and revision counters, and Git relationships. | A fresh target keeps the earlier worker result, runs the pending checks, and continues the same attempt. |
| Runtime and cleanup | Launcher and native job records, timestamps, typed exceptions, and process or container cleanup receipts. | The handoff report measures wall time from launcher start to launcher terminal finish. The row total includes time spent on an uncredited execution if timestamps are available. |
| Token usage and cost where emitted | Harbor's native trial totals for input, cache, output and estimated cost in the Codex experiment path that records them. | The estimated cost field is native telemetry. Subscription billing is outside its scope. |

The [installed-role verifier](../../evals/planar/cases/installed-role-smoke-v2/tests/verify.py),
[handoff verifier](../../evals/planar/cases/cross-host-handoff/rows/cx-checks/tests/verify.py),
[handoff report](../../evals/planar/experiments/handoff_report.py), and
[Codex experiment runner](../../evals/planar/experiments/codex_run.py) show
where these values come from. The raw evidence can support a narrower claim
than the trial prompt asks for. For example, a native dispatch can establish
thread identity and the requested model while the backend model and the
plaintext of an opaque role payload remain unavailable.

## How to read a grade

The [handoff verifier](../../evals/planar/cases/cross-host-handoff/rows/cx-checks/tests/verify.py)
writes `status.json` and `reward.txt`. In this case, a pass produces reward
`1`, and every other verifier outcome produces `0`. Use the structured
outcome and its reason to interpret the reward. Other cases have their own
status schemas. The [native experiment classifier](../../evals/planar/experiments/native_status.py)
also checks typed runtime exceptions and consistency between Harbor's reward
and the separate verifier's retained files.

```mermaid
flowchart TD
    Job["Trial evidence and runtime result"] --> Usable{"Requirements for grading met?"}
    Usable -->|Yes| Assertions{"Case behavior assertions pass?"}
    Assertions -->|Yes| Pass["Pass"]
    Assertions -->|No| Failure["Behavioral failure"]
    Usable -->|No| Unfinished{"What prevented grading?"}
    Unfinished -->|Interrupted or timed out| Incomplete["Incomplete"]
    Unfinished -->|Invalid required evidence or infrastructure fault| Error["Error or incomplete, per case contract"]
    Pass --> Report["Report outcome with its evidence and scope"]
    Failure --> Report
    Incomplete --> Report
    Error --> Report
```

Read the outcome at the layer that produced it. A case verifier can report a
behavioral failure when a supported assertion failed. Infrastructure or
evidence problems can leave the same binary reward with a different
structured outcome. An experiment report marks an unverified execution
`unknown` until reconciliation supports a classification. A reservation
without dispatch is `not_started`. A `not_credited` handoff release accounts
for an execution with no published reward or grade.

The three evidence paths answer different questions.

| Path | Supported conclusion |
| --- | --- |
| Portable regression test | The harness accepted a control and rejected the specific mutations or failures the test exercised. |
| Retained evidence or regrade | The named checker or verifier supports a claim about a specific old execution under its recorded inputs. The original online grade remains part of the record. |
| Live frozen trial | The recorded host, package, images and fixture produced the stated result under this case's verifier and admission rules. |

## Denominators and comparisons

In the [handoff report](../../evals/planar/experiments/handoff_report.py), each
row plans one credited evaluation. **Coverage** is the number of credited
evaluations with a behavioral grade divided by the planned count. **Pass
rate** is passes divided by passes plus behavioral failures. A row with no
behavioral grades has an undefined pass rate. Started executions include
uncredited runs, while a not-credited release contributes neither a grade nor
a completed coverage slot.

For example, the published handoff history has four planned rows, five
started executions, four credited passes, and one execution released as
not credited. The extra attempt accounts for an actual launch and its
elapsed time. The four credited results cover the four declared rows.
[Recorded handoff results](../../evals/planar/README.md#cross-host-handoff)

In [schema-2 experiment reports](../../evals/planar/experiments/schema2_reporting.py),
each package variant has planned logical trials and counts for primary
attempts and all attempts. Retried executions retain their predecessor links.
Only source-bound reconciliation receipts establish reportable outcomes for
the runnable contract. Compare variants with their package, case, host,
images, effort, and repetition counts visible. Two passing repetitions for
each package variant establish the observed outcomes of those runs. Estimating
a general success rate or attributing a difference to the model would require
a different experiment.
