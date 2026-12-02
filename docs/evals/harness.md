# How the evaluation harness works

The Python harness is development tooling under `evals/planar/`. Harbor
schedules jobs and trials. Planar's adapters define how each host starts,
which evidence may leave the container, and how interruptions are reconciled.
The shipped plugin runs inside the trial as the code under test.

A **case** is a frozen task definition, fixture and verifier. A **trial** is
one execution of a case under Harbor. A trial can have several ordered
**steps** with a verifier at each boundary. An **experiment** plans logical
trials across named variants and may record additional attempts for a trial.

## Where to read the code

| Area | Responsibility |
| --- | --- |
| [Makefile](../../Makefile) and [eval_test_suite.py](../../evals/planar/adapters/eval_test_suite.py) | Entry points and selection of portable versus retained-evidence tests. |
| [eval_context.py](../../evals/planar/adapters/eval_context.py), [candidate.py](../../evals/planar/adapters/candidate.py), and [launch.py](../../evals/planar/adapters/launch.py) | Resolve the project and output roots, hash candidate files, build the job configuration, check admission, and start a guarded job. |
| [Case directories](../../evals/planar/cases/) | Store the inputs specific to each scenario. A typical case includes `task.toml`, instructions, a candidate manifest, fixture setup and verifier code. |
| [native_job.py](../../evals/planar/adapters/native_job.py), [smoke_codex.py](../../evals/planar/adapters/smoke_codex.py), and [smoke_claude.py](../../evals/planar/adapters/smoke_claude.py) | Start Harbor through its Python API, record native trial identity, and install and invoke the evaluated package on the selected host. |
| [guarded_docker.py](../../evals/planar/adapters/guarded_docker.py) and [safe_export.py](../../evals/planar/adapters/safe_export.py) | Run pinned agent and verifier environments and limit which artifacts can be exported. |
| [watchdog.py](../../evals/planar/adapters/watchdog.py), [supervise.py](../../evals/planar/adapters/supervise.py), and [recover.py](../../evals/planar/adapters/recover.py) | Bound runtime, track owned resources and reconcile cleanup after interruption. |
| [Experiment CLI](../../evals/planar/experiments/cli.py), [schema2_runnable.py](../../evals/planar/experiments/schema2_runnable.py), and [schema2_execution.py](../../evals/planar/experiments/schema2_execution.py) | Prepare frozen variants, reserve and admit executions, and reconcile outcomes into receipts for reports. |

## Entry points and evidence flow

```mermaid
flowchart TD
    Dev["Developer selects an evaluation path"]
    Dev --> Portable["Portable tests"]
    Dev --> Retained["Retained-evidence tests"]
    Dev --> Plan["Launcher preflight"]
    Portable --> Fixtures["Disposable project and synthetic controls"]
    Retained --> Prior["Recorded logs, gates and release records"]
    Plan --> Frozen["Case, package and job configuration checked"]
    Frozen --> Preview["Plan output"]
    Frozen --> Admission["Explicit live execution and matching review gate"]
    Admission --> Trial["Harbor trial in guarded Docker"]
    Trial --> Export["Bounded artifact and native-log export"]
    Export --> Verifier["Separate verifier with networking disabled"]
    Trial --> Cleanup["Watchdog and resource cleanup receipts"]
    Verifier --> Evidence["Project-owned job evidence"]
    Cleanup --> Evidence
    Evidence --> Reports["Case audit, regrade or experiment report"]
```

The portable runner discovers Python `unittest` tests and selects a separate
set for historical evidence. The portable route creates a temporary
`PLANAR_HOME` and project. Tests use synthetic rollouts, mock failures,
fixtures and, in some experiment controls, Harbor's no-op agent. The retained
route resolves an explicitly selected project and checks its actual artifacts.
A retained-evidence check uses the original run's authority and paths.

## From a plan to a live job

1. **Resolve ownership.** The launcher resolves the project using the selected
   Planar home and verifies its repository relationship. New evidence defaults
   to the project's `scratch/scratch-evals`. The review authority lives under
   the project's `reviews/` directory. Historical recovery uses the original
   recorded output root.
2. **Bind the inputs.** The candidate inventory hashes each relative file path
   and its bytes. The plan also records case, implementation and configuration
   digests, runtime pins, image identities and applicable bounds. The digest
   scopes differ. For example, [the standalone launcher](../../evals/planar/adapters/launch.py)
   includes the case's README in the case inventory and the evaluation
   workspace READMEs in its implementation digest. Edits to those files
   affect future matching gates.
3. **Admit one execution.** Live execution rechecks the reviewed inputs,
   validates exact case-specific gate fields, and reserves the approval with
   an exclusive consumed marker before launch. Cases with reservations also
   bind the execution identity and expiry. The launcher uses a private
   subscription authentication file during the live route.
4. **Run and capture.** The launcher hands a concrete `JobConfig` to Harbor.
   A native hook records job and trial identity. The host adapter installs the
   frozen package, runs the evaluated host against the fixture, and captures
   artifacts and native logs. The guarded Docker adapter exports allowed
   evidence to the separate verifier. The verifier derives its result from
   that evidence.
5. **Reconcile cleanup.** The supervisor tracks the deadline and the owned
   process group. Recovery checks use recorded job and Docker resource
   identities. Unconfirmed cleanup leaves a recovery marker. Case-specific
   release and reporting paths use terminal and cleanup evidence alongside the
   verifier result.

Common evidence includes `launcher.json`, `job-config.json`, a native trial
start record, captured artifacts, the verifier's structured status and reward,
and terminal or cleanup records. File names and required receipts vary by
case. See the [workspace guide](../../evals/README.md) for launch and recovery
inputs.

## A cross-host handoff step by step

The [handoff case](../../evals/planar/cases/cross-host-handoff/) uses Harbor's
two-step trials. Harbor uses one agent definition for a trial, so
[`HandoffAgent`](../../evals/planar/adapters/handoff_agent.py) delegates the
source and target steps to different host adapters. The workspace persists
across steps. The adapter captures the source boundary, verifies the stop,
removes source host state and checks the target's starting state before
launching a fresh target session.

```mermaid
sequenceDiagram
    participant H as Harbor
    participant A as HandoffAgent
    participant S as Source host
    participant T as Fresh target host
    participant V as Separate verifier
    H->>A: Run frozen source step
    A->>S: Install and run source fixture
    S-->>A: Reach deliberate stop or controlled crash
    A->>A: Confirm stop and capture boundary
    A-->>H: Export source evidence
    H->>V: Grade source boundary
    V-->>H: Return source reward
    alt Source meets the required reward
        H->>A: Run frozen target step
        A->>A: Remove source state and verify durable workspace
        A->>T: Start a fresh session to continue the task
        T-->>A: Return target artifacts and events
        A-->>H: Export target evidence
        H->>V: Compare boundary, target start and result
        V-->>H: Return final grade and reward
    else Source gate fails
        Note over H,A: Trial stops before target dispatch
    end
```

The four rows combine two host directions and two interruption types. A
deliberate stop leaves a completed worker and pending checks. A controlled
crash leaves an attributable partial edit. The target receives the durable
project and Git state plus a continuation instruction. The source's transcript
and credentials are excluded. [Case contract](../../evals/planar/cases/cross-host-handoff/README.md)
and [recorded live rows](../../evals/planar/README.md#cross-host-handoff) describe
the fixture and observed results.

## Experiments and historical evidence

The [experiment controller](../../evals/planar/experiments/cli.py) adds a
planning layer around the launcher. It materializes inputs per variant,
prepares a verifier image, reserves individual trials, rechecks and consumes
matching gates, and reconciles each execution from durable evidence. A
reservation represents intent to run. A verified native start and a
reconciliation receipt establish later boundaries. Count retries separately
from primary attempts.

A regrade applies a named verifier to retained evidence. It records a new
assessment and preserves the original online result. A new live run requires
its own matching gate. The [experiment workflow](../../evals/planar/README.md#experimental-schema-2-execution)
describes the command variants and runnable contracts.
