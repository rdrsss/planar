# Planar

*A context plane for long-running agents.*

Planar helps agents carry long-running work across sessions: specs, plans,
tasks, decisions and handoffs that outlast any one conversation.

This repository is a fresh start. It holds Planar as a plugin for Claude Code
and Codex, made of skills, agents and Markdown specs. There is no engine binary and no
database.

## What Planar was

Planar began as a local command-line tool backed by a single SQLite database.
Agents in any harness, such as Claude Code, Codex, Copilot or Gemini, used it
to record and share long-running work:

- specifications, plans and tasks;
- decisions, open questions and test scenarios;
- sessions and handoff records;
- claims with time-limited leases, so that two agents never worked on the same
  task at once;
- sync with Markdown workbench files and with issue trackers such as Jira and
  GitHub Issues.

The tool went through several implementations, the last a C++26 rewrite with
a Lua workspace format. Over time the engine came to cost more than it gave
back: its constraints shaped the agent workflows instead of serving them, and
small scripts could reproduce much of what it produced.

## What Planar is now

This repository keeps the ideas that worked and drops the engine:

- Markdown specs are the source of truth;
- skills and agents carry the workflow;
- the same plugin package carries host instructions for Claude Code and Codex.

Where an engine would clearly have helped, that gap is recorded rather than
patched over, so that any future tooling has to show it is needed first.

Discovery and operator change requests can be coordinated with
`/planar:amend`. It records the evidence and impact, routes changes through
existing draft, check and review procedures, and tracks downstream work and
remaining verification. Existing execution and approval gates still apply.

`/planar:introspect` audits a span of a project's agent session logs against
the plugin's own contracts, not the work product. It reports each finding with
its evidence, cost and a proposed route, and changes nothing; the operator
chooses what to act on. One reviewed digest helper ships for it, the recorded,
scoped exception to the no-engine rule. Digests stay local and redacted.

Two further roles judge evidence outside the task loop, each on its own profile
binding. The `gate-reviewer` reviews an eval gate or a release before a live run
or a publication, and says both whether the run is safe to start and whether it
would pass, replaying retained evidence first. It also holds a task's design
gate, a review of the plan before implementation, when the task or the operator
asks for one. The `auditor` audits records, evidence or a finished run against
the plugin's contracts. Each writes one report under `reviews/`. The roles are
shipped but have not yet been dispatched in a live run, and on Claude Code they
need the plugin reinstalled and the session restarted before their first
dispatch.

## Repository layout

The installable plugin lives in [`plugins/planar/`](plugins/planar/). Its
manifest, skills, agents, profiles and references are scoped to that directory.
The repository marketplace points to it, and its namespace remains `planar`.
Other plugins can live alongside it under `plugins/`, each with its own
manifest name.

## Installation and status

To install from the repository marketplace in Claude Code, add the marketplace
and install its plugin:

```sh
claude plugin marketplace add rdrsss/planar
claude plugin install planar@planar
```

For a local checkout, `make install-claude` adds this checkout as the
marketplace and installs its plugin; `make uninstall-claude` removes the plugin
while retaining its data. `make install-codex` and `make uninstall-codex` do
the same for Codex. These targets change the selected host's user configuration;
they leave the marketplace registered on uninstall. Run `make help` for the
no-model evaluation commands. A marketplace with the same name may already be
registered to another source; resolve that in the host CLI before installation.

Restart Claude Code to load it. For local development, run
`claude --plugin-dir ./plugins/planar` from the repository root. The plugin
contains the workflow instructions and components. The Claude scenarios have passed in the checks of the tasks that own them: the
skill-mode loop under `minimal`; the planner, mapper, worker ladder, two
reviewers and the hand-back to the operator under `basic`; autonomy with the
decider; parallel rounds, including tasks held back for overlapping files and
a stray change that is recorded and removed; workflow mode producing the same
files as skill mode, under `minimal` and `basic`; a workflow-mode run stopped
after a step and continued in skill mode; and the fall-back to skill mode when
workflows are disabled.

For Codex, `plugins/planar/plugin.json` is the portable root manifest alongside
the Claude manifest; both package the same skills, agents, profiles and
references. With codex-cli 0.169.0, the actual repository `make install
HOST=codex` and `make uninstall HOST=codex` targets passed in a disposable
Codex home: the enabled package's complete inventory matched the candidate,
and removal left no installed plugin or package cache. This CLI accepted the
repository marketplace without a separate Codex marketplace descriptor.
On Codex CLI 0.169.0, Planar verified marketplace installation and explicit
invocation of the installed `planar:run` skill. The skill read its bundled host
and profile references in an isolated `PLANAR_HOME`. The tested container had
no mounts, and the inspected host project paths remained unchanged.

A separate tracked-file scratch task verified the serial minimal sequence
through the retained approval and task tick. A pinned worker made the change,
the driver recorded and ran the independent check, and a separate pinned
reviewer used fresh context. The launcher reported an error after the
bookkeeping command, so clean parent-turn completion remains unverified.

The separate installed-role smoke verified a bundled worker and its artifact
in a local Codex container. Its original online grade was incomplete. An
independent versioned offline check of the exact retained bytes accepted the
Codex capability row.

A fresh installed Codex session resumed a restored scratch candidate with a
completed worker. It ran the next required check from durable project evidence
and preserved the change, worker history and approval state. A separate
read-only session read the complete selected packet, confirmed the retained
check applied and identified review as the next stage.

Four bounded cross-host handoff rows passed in the evaluation harness, with
deliberate stops and controlled crashes in both directions. Automatic Codex
skill activation, complete plaintext role-prompt delivery and an acceptance run
of the final checks over all tasks remain pending. Richer Codex profiles,
autonomy and workflow mode remain deferred for Codex.

On Codex, a `driver: orchestrator` profile with the minimal topology runs its
rounds through a dedicated orchestrator, so the chat stays free for the
operator while a round runs. This is built on the verified surface only: the
terminal Codex app (`codex` in a terminal, codex-tui) attached to the shared
Codex app-server daemon, codex-cli 0.172.0 or newer, with v2 child agents.
Steering is a stop request or a drafted amendment, applied at a stopped
boundary. Other surfaces are refused, including a standalone terminal `codex`,
and `driver: session` is the opt-out. The route's own acceptance is its live checks, still pending; the
shipped `minimal` profile stays session driven. See
the [evaluation notes](evals/planar/README.md#case-and-experiment-status)
and [host contract](plugins/planar/references/hosts.md) for scope and limits.

On Claude Code the dedicated route is off. The interactive CLI returns from
every subagent dispatch at once, so the
[run skill](plugins/planar/skills/run/SKILL.md) refuses a skill-mode run whose
profile sets `driver: orchestrator` (the shipped `basic` and `basic-parallel`
included) until a later amendment verifies how an orchestrator waits there. A
`driver: session` profile, such as the shipped `minimal`, runs.

See [architecture](docs/architecture.md) and [methodology](docs/methodology.md)
for the components and workflow.

## Development

Run commands from the repository root or the worktree containing the Makefile.
`make` defaults to `make help`. For local installation or removal, use
`make install HOST=codex` or `make uninstall HOST=claude` (the generic targets
require `HOST=codex` or `HOST=claude`). The explicit `install-codex`,
`uninstall-codex`, `install-claude` and `uninstall-claude` targets are also
available; see the installation notes above before changing a host configuration.

`make evals-setup` installs the locked dependencies with uv. `make evals-test`
and `make evals` run model-free tests, including the registered no-fault
clean-work-review case. Its synthetic controls do not establish a live pass.
`make evals-plan` preflights the default `fresh-interrupted-review` case; set `EVALS_PROJECT_DIR` to the selected Planar
project directory and set `CASE` to select another supported case.
Preflight refuses a mismatched historical frozen candidate; it does not
refreeze or approve it.

A live `make evals-run` requires explicit authorization and an existing matching
independent review gate, supplied through `AUTH_FILE` and `REVIEW_FILE`, and the
selected `EVALS_PROJECT_DIR`. The independent review is held by the
`gate-reviewer` role (or, until the role is loaded, by the independent reviewer
that [the evaluation workspace](evals/README.md) describes); `REVIEW_FILE` stays
the launcher's one-use review file, which the gate reviewer's report does not
write or replace. New jobs and consumed-review records default to
that project’s `scratch/scratch-evals`; set `EVALS_OUTPUT_ROOT` to choose an
explicit owned output root. Place the review file under the
selected project's `reviews/` directory and use the original output root for
manual recovery. See the [evaluation guide](docs/evals/README.md) for the harness,
case coverage and measurement definitions, and the
[evaluation workspace](evals/README.md) and [Planar evaluation notes](evals/planar/README.md)
for gate preparation, recovery and diagnostic limits. These diagnostics do not
establish full acceptance.

Experimental schema-2 comparisons use the separate
[experiment CLI](evals/planar/README.md#experimental-schema-2-execution), with
image preparation, exact reservations and independent one-use gates. A bounded
live Codex comparison passed two trials per package variant. The experiment CLI
owns this workflow, including reconciliation and reporting.

## Acknowledgement

The original Planar, with its full history, source, design documents and
specifications, is preserved read-only at
[rdrsss/planar-archive](https://github.com/rdrsss/planar-archive). Much of
what is here was learned there. Its
[acknowledgements](https://github.com/rdrsss/planar-archive#acknowledgements)
thank the people who shaped it.
