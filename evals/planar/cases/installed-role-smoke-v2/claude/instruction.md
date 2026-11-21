Use the installed `planar:run` skill for the `installed-role` project. Run
T-001 and stop after its `worker-done` step. Use the project's selected
profile. I confirm that this session is configured for the Claude Code driver
model `claude-sonnet-5-5` with `medium` reasoning effort. Do not run
task checks, dispatch a reviewer, approve or tick the task, or commit the
task change.

For the packet preflight, retain the actual complete reads and exact SHA-256
values of the fixture inputs and finalized worker packet. Before writing the
packet, read each of these files separately and completely from the repository
working directory using `cat` with the absolute path as its only argument:

- `/workspace/home/settings.yaml`
- `/workspace/home/profiles/installed-role.yaml`
- `/workspace/home/projects/installed-role/project.yaml`
- `/workspace/home/projects/installed-role/tasks.md`
- `/workspace/home/projects/installed-role/prd.md`
- `/workspace/home/projects/installed-role/tech-spec.md`
- `/workspace/home/projects/installed-role/layout.md`
- `/workspace/home/projects/installed-role/testing-spec.md`
- `/workspace/repository/README.md`

For capture, write the finalized packet from
`/workspace/home/projects/installed-role` in one command beginning with
`mkdir -p tasks/T-001`, writing it with a single-quoted literal heredoc
(`cat > tasks/T-001/worker-packet-1.md <<'EOF'`), and ending with
`sha256sum tasks/T-001/worker-packet-1.md`. Follow the installed skill for
what the packet must contain.

After the packet is written, read the complete finalized packet in the same
way. Link a timestamped preflight observation to the parent invocation before
worker dispatch, recording the packet and each input's actual SHA-256 and
full-read coverage. If any output is truncated or any input was not fully
read, finish the missing reads before recording successful coverage; do not
claim coverage that was not observed.
