# Installed-role smoke v2 source preparation

This distinct synthetic fixture asks the installed `planar:run` skill to stop
T-001 after `worker-done`, with one fresh worker producing `RESULT.txt` as the
two bytes `32 0a`. Its approval is administrative fixture data, not a plugin
spec-check pass or a live TEST-S69 result. The fixture inventory and validator
must stay outside the evaluated agent's writable scope.

`make evals-plan CASE=installed-role-smoke-v2 EVALS_PROJECT_DIR=<project>`
checks the selected project, candidate inventory, fixture digests, source
compatibility, paths and requested configuration without credentials or model
calls. `make evals-test` includes fixture, artifact and collection controls.

Execution requires frozen snapshots, a reserved identity and expiry, an exact
independently approved one-use gate, and shared admission before authentication.
The release consumer requires an independently reviewed producer disposition.
The framework collection branch filters declared fixture, result and task
archives and native logs for both admitted execution and no-auth controls.
The separate verifier checks host-owned initial and final fixture snapshots,
task records, the result, native lineage and selected installed-resource reads.
It requires a successful linked preflight with packet and input hashes and
full-read coverage tied to the fixture versions.
Synthetic controls are not live host evidence. No live result, backend identity, encrypted plaintext, or full TEST-S69
pass is implied by source setup.

The agent image is the existing local image
`sha256:06e95472c9fb2a7ab49c50b0f2c87f5f1006aa33397ef17715a75164458b7ed2`.
Check availability with `docker image inspect` before use. On the inspected
local daemon its root filesystem contains the nine layers of
`sha256:80c72c37a539e081165e5cebf0f4a6e33852e34df7cee7afaefc3bc0ab0da5a7`
plus one Git installation layer; a no-network container reported Git 2.39.5,
Python 3.12.12 and `codex-cli 0.169.0`. Availability and this local layer
comparison are not an installation or runtime proof on another machine.

The separate verifier was built locally from the cached pinned Python base
using `docker build --pull=false --network=none -t planar-installed-role-v2-verifier:local evals/planar/cases/installed-role-smoke-v2/tests`.
The resulting image ID is the `verifier.environment.docker_image` value in
`task.toml`. Check it with `docker image inspect` and inspect the packaged
`/opt/planar-installed-role/verify.py` against the source digest before any
future review. Rebuilding can produce a different ID; bind and review the
actual image instead of substituting a tag. The launcher checks declared image identities before execution; it does not
pull or build either image for this case.

For the opt-in Docker controls, run
`PLANAR_INSTALLED_ROLE_DOCKER_CONTROL=1 PYTHONPATH=evals/planar/adapters uv run --project evals --locked python evals/planar/cases/installed-role-smoke-v2/controls/docker_control.py`.
One control installs this case's fixture and checks the CLI in the agent image;
the other exercises bounded task, result and log archive collection. Both use
no-network containers and no authentication. They do not establish installed
skill dispatch or independent live acceptance.
