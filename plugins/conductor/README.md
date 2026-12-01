# Conductor

The conductor is a Claude Code plugin that runs beside Planar. It starts
Planar runs in host sessions, follows each run by reading the files Planar
already writes, and answers for the operator within a stated authority line.
It is skills, agents and Markdown, with no engine binary, database or compiled
format of its own.

## How it relates to Planar

Planar knows nothing of the conductor. Planar never calls it and depends on
nothing in it, and Planar keeps working without it. The conductor learns a
run's state from Planar's project files and acts only through inputs Planar
already accepts.

```mermaid
flowchart TD
  Op[Operator] -->|/conductor:start, status, stop| C[conductor]
  C -->|impulsor commands| I[planar-impulsor]
  I -->|host session| R["/planar:run"]
  R -->|writes| P[(Planar project files)]
  C -->|reads| P
  C --> S[(conductor state)]
```

## What it needs

- Claude Code with this repository's marketplace catalog.
- Planar, installed as its own plugin.
- planar-impulsor (`impulsor`), a separate tool with its own store, outside this
  plugin. It launches the host sessions the conductor follows.
- herdr panes, where the host sessions run. The conductor assumes one trusted
  local user: any process of that user can type into the panes and run
  `impulsor`.

## Install

Add this repository's marketplace and install the plugin:

```text
/plugin marketplace add rdrsss/planar
/plugin install conductor@planar
```

Skills are invoked as `/conductor:<skill>` and agents are dispatched as
`conductor:<agent>`.

## Start and stop

Three skills start, report on and stop the conductor: `/conductor:start`,
`/conductor:status` and `/conductor:stop`. They arrive in later tasks of this
plugin; until then the plugin holds its manifest, this README and the state
formats.

## State

The conductor keeps its state as Markdown files under `<home>/conductor/`,
where `<home>` is `$PLANAR_HOME` when set and `~/.planar/` otherwise, beside
Planar's projects and never inside one. The formats, and the redaction and scan
commands that run before any text is written there, are in
[references/state.md](references/state.md).
