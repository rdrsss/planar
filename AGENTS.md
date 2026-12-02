# AGENTS.md

Guidance for coding agents working in this repository.

## What this repository is

Planar is a Claude Code plugin for long-running, spec-driven agent work. It is
made of skills, agents and Markdown specs. It has no engine binary, no
database and no compiled workspace format.

The earlier Planar, a command-line tool backed by SQLite, is archived
read-only at [rdrsss/planar-archive](https://github.com/rdrsss/planar-archive).
Use it as a reference for ideas and past decisions. Do not copy its engine,
binaries, migrations or Lua compile step into this repository.

## Repository layout

- `plugins/planar/` is the installable Planar plugin root. Keep its manifests,
  skills, agents, references, profiles, workflows and examples inside it.
- `.claude-plugin/marketplace.json` at the repository root is the marketplace
  catalog; its Planar entry points to `./plugins/planar`.
- Repository guidance, the README, licence and `docs/` stay at the repository
  root. Give additional plugins their own directories under `plugins/` and
  manifest namespaces.

## Working rules

- Keep it engine-free. If a task seems to need an engine, a database or a
  compiled format, record the gap and the evidence for it instead of building
  one.
- Markdown specs are the source of truth. Skills and agents should cite the
  spec sections they implement.
- The plugin keeps each project's specs and task records under
  `~/.planar/projects/<project>/`. This repository's own specs are at
  `~/.planar/projects/planar/`. Work only inside the project directory you
  were given, and never delete another project's directory.
- Keep this repository free of machine-specific paths, credentials and
  personal details.

## Documentation

- Update affected documentation in the same change as behavior, interfaces,
  commands, configuration, or test coverage. For eval changes, check
  [docs/evals/](docs/evals/README.md) when a case, launch path, verifier,
  evidence format, or reported metric changes.
- Write for someone new to the area. Lead with the purpose, define unfamiliar
  terms, and use concrete examples. Use Mermaid when a workflow or ownership
  boundary is easier to follow as a diagram. Link to the relevant source and
  keep examples and diagrams aligned with it.
- Distinguish current behavior, planned work, and historical results. For
  eval claims, name the evidence and the scope it supports. Preserve frozen
  case inputs and historical results through the existing evidence workflow.
- Before finishing, check changed links, commands, diagrams, and claims
  against the files they describe. Keep one detailed explanation in `docs/`
  and link to it from the relevant entry points.

## Development commands

Run `make` or `make help` from the repository root or worktree holding the
Makefile. Generic `make install` and `make uninstall` require `HOST=codex` or
`HOST=claude`; explicit host targets are listed in help. Do not mutate user
installations or configuration just to test wrappers. An existing explicit or
standing user authorization for the same scope applies; do not request it again.
The user instruction prevails.

The `evals/` workspace is outside the installed plugin. Use `make evals-setup`
for locked dependencies, `make evals-test` or `make evals` for model-free tests,
and `make evals-plan` for preflight (set `EVALS_PROJECT_DIR` to the selected
project and override `CASE` when needed). Live `make evals-run` requires the
same project selection, explicit authorization and a matching existing review
gate; preserve the gate and recovery checks. See the [evaluation guide](docs/evals/README.md)
for the harness and measurements, and the [evaluation workspace](evals/README.md)
for output roots, gate preparation and recovery. Keep secrets and ignored
outputs out of commits and preserve the engine-free design.

## Commits

- Sign off every commit (`git commit -s`).
- Stage explicit paths. Do not use `git add -A` or `git add .`.
- Do not add AI co-author trailers to commit messages.
