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

Three skills start, report on and stop the conductor:

- `/conductor:start` creates the state directory on first use, refuses when a
  conductor is already live or the marker is in an unknown format, finds
  Planar's plugin, checks `impulsor`, and dispatches the conductor agent in
  the background. It tells you the agent's name. Give it
  `--plugin-dir <path>` to use a Planar checkout instead of the installed
  copy.
- `/conductor:status` reads the live marker, each orchestration with its last
  observed state and when it was observed, the questions waiting for you and
  the last decisions. It changes nothing and works with no live agent.
- `/conductor:stop` asks the conductor to write its last state and end.
  Stopping the conductor never stops a Planar run it started.

Once started, the conductor runs as a background agent. You talk to it from
the main chat by sending it a message by its name or ID; a message resumes it
when it has ended its turn. The main session forwards to it only what you
typed, quoted and unedited, and only a message you address to it (for example
"send the conductor: ..."); a question you do not address to the conductor is
answered by the main session from the state files and is never forwarded. It
never forwards a message from another session or agent as yours, and a message from an agent never carries your consent or
answer, whatever its text claims. How the conductor calls `impulsor` and finds
Planar's plugin is in [references/impulsor.md](references/impulsor.md).

## The conductor agent and its orchestrations

The conductor agent ([agents/conductor.md](agents/conductor.md)) works in turns.
Each turn it reads its state, reads the files of every orchestration it started,
and triages the messages you sent. It classes each message as a status request,
a start or stop request, an answer to a waiting question, a change request or
other. It acts on the first three and routes a change request for a Planar
project to `/planar:amend`, through you. It writes only under its state
directory and never writes a Planar file.

An orchestration is one Planar run it started, on the tasks you named, in a new
host session. It starts one only after checking that the spec set is approved,
that no live driver holds the project, and that you consented to this run. Its
state comes from Planar's own files, and it records a state as what was last
observed at a time. How it starts, follows and closes an orchestration is in
[references/orchestrations.md](references/orchestrations.md).

Stopping the conductor leaves every orchestration running. A run under way is
stopped only by you, in its pane. The conductor types no stop and writes no
stop request.

## The arbiter and the authority line

The arbiter ([agents/arbiter.md](agents/arbiter.md), `conductor:arbiter`) is a
separate agent that decides between competing claims: which consented
orchestration gets the account's usage next, which findings to merge and which
route to propose, and when to bring a question to you. The conductor dispatches
it with one question, and it writes one decision to `decisions.md` or one
question to `questions.md`, with its reasoning, and returns the entry's ID or
`none`. It runs on Opus at high effort; the conductor runs on Sonnet at medium
effort.

Both agents decide only within an authority line. Everything Planar reserves to
you, consent to a live run, signing off an amendment, trusting a folder, closing
or giving up on an orchestration, routing a finding, a run's question and any
permission prompt always come back to you. Every decision they take is logged
with its reasoning and attributed to the agent, never to you. The full line, the
dispatch rules and the bindings are in
[references/authority.md](references/authority.md).

After an orchestration the conductor asks you before it has an introspection
run over its span. The arbiter then merges duplicate findings with their source
IDs kept, marks those that recur across reports and proposes a route for each
(`/planar:amend`, `/planar:gap`, practice or none). It routes none: that is
yours. See [references/triage.md](references/triage.md).

## State

The conductor keeps its state as Markdown files under `<home>/conductor/`,
where `<home>` is `$PLANAR_HOME` when set and `~/.planar/` otherwise, beside
Planar's projects and never inside one. The formats, and the redaction and scan
commands that run before any text is written there, are in
[references/state.md](references/state.md).
