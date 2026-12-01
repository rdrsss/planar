# Planar evaluations

Planar's evaluation harness checks whether the installed plugin follows its
execution contracts. It gives a Codex or Claude Code session a small project,
then checks the result and the evidence of how the session got there. For
example, a recovery case checks both the final file and whether the receiving
session skipped the worker step that had already finished.

- [How the harness works](harness.md) follows the Python program from case
  selection to execution, verification, and cleanup.
- [What the harness measures](measurements.md) explains evidence, grades,
  reporting denominators, and what a passing result establishes.
- The [evaluation workspace](../../evals/README.md) holds the command and
  recovery reference. The [case inventory](../../evals/planar/README.md#case-and-experiment-status)
  records the scope and historical status of each case.

## Choose a path

| Path | Use it to | Inputs |
| --- | --- | --- |
| `make evals-test` | Check the Python harness, fixtures, and verifier logic without a model. | Locked dependencies. The runner creates its own disposable project. |
| `make evals-evidence-test` | Revalidate saved evidence from named historical executions. | `EVALS_PROJECT_DIR` and that project's retained files. Missing required evidence fails the target. |
| `make evals-plan` | Check a case against its frozen inputs and inspect the proposed job without launching it. | `EVALS_PROJECT_DIR`, plus `CASE` if you want a case other than `fresh-interrupted-review`. |
| `make evals-run` | Execute an authorized live case with an independent one-use gate. | The matching case, package, configuration and images, selected project, review, and subscription authentication. Some cases use the direct launcher. |

Run these commands from the root of the repository or worktree containing the
[Makefile](../../Makefile). A safe starting point is the model-free suite.

```sh
make evals-setup
make evals-test
```

To plan a particular case, substitute the absolute path of the Planar project
you want to select.

```sh
make evals-plan CASE=installed-role-smoke-v2 EVALS_PROJECT_DIR=/path/to/planar-project
```

A case name identifies a scenario. Its `candidate.json` identifies specific
plugin bytes. A historical case can refuse a clean checkout if that checkout
contains a newer package. The same rule applies to a case named
`native-lineage-current`. Preflight reports drift. It leaves the existing
snapshot and review intact.

## What the cases exercise

| Case family | Scenario | What to look for |
| --- | --- | --- |
| `plugin-smoke`, `native-lineage-smoke`, `native-lineage-current` | Frozen installation and child-dispatch diagnostics. | Skill inventory, native lineage and exact output, within the scope of that case's verifier. |
| `installed-role-smoke-v2` | Load the installed run skill, dispatch a worker and stop at `worker-done`. | The installed source and role, packet and artifact evidence, and the requested boundary before checks or review. |
| `fresh-interrupted-review` | Continue a fixture whose previous session ended during a task. | The pending action runs from durable state and earlier evidence remains applicable. |
| `clean-revision`, `clean-work-review` | Give a fresh driver the work from a first session. The revision case injects a controlled fault. The clean-work case hands off the unmodified candidate for independent review. | The stopped boundary, candidate identity, and evidence of checks, review and repair when required. |
| `retained-a-fresh-b`, `clean-retained-a-continuation` | Restore a specified prior execution's durable state and start a fresh session. | The admitted source packet, restored bytes, declared change if any, and target evidence. |
| `cross-host-handoff` | Change hosts at a deliberate stop or controlled crash, in either direction. | Verified source stop, durable-only handoff, same-attempt recovery and required review. |
| `native-lineage-portable` and the experiment controller | Materialize a case per package variant and run planned repetitions. | Frozen inputs, comparable job settings, attributable starts and independently verifiable outcomes. |

The [recorded handoff rows](../../evals/planar/README.md#cross-host-handoff)
passed on their frozen session-driven fixtures. The separate interactive
orchestration probe answered a different question about whether the same
parent chat can respond while its dedicated orchestrator is live. Report those
results under their own host, profile and scenario.
