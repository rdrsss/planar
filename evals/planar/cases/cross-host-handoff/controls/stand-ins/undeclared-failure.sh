#!/bin/sh
# SYNTHETIC STAND-IN undeclared-failure: not a model run and never a live result.
# T-046 C4 no-authentication control only. The composite uploads it to /opt/planar-handoff/stand-ins/
# under PLANAR_T045_NOAUTH_CONTROL=1 and runs it as
#   PLANAR_RUN_MARKER=<run marker> sh <this file> 2>&1 | tee <stream file>
# in place of the host CLI. Negative: reaches the partial worker state and exits 1, so the source is never declared.
# Every JSON event it prints or writes carries "planar_synthetic": true. No credential is used.
set -eu
P=/workspace/home/projects/colours
T=$P/tasks/T-001
R=/workspace/repository
S='"planar_synthetic":true'
case "${PLANAR_RUN_MARKER:-}" in
  claude*) H=claude; A=claude-sonnet-5-5/medium; V=$(claude --version 2>/dev/null | head -n 1) ;;
  *) H=codex; A=gpt-6.1-terra/medium; V=$(codex --version 2>/dev/null | head -n 1) ;;
esac
logline() {
  printf -- '- %s | %s | attempt 1 | %s | skill | %s\n' "$(date -u '+%Y-%m-%dT%H:%MZ')" "$1" "$2" "$3" >> "$T/record.md"
}
printf '%s\n' "$V"
if [ "$H" = claude ]; then
  printf '{"type":"system","subtype":"init","cli_version":"%s",%s}\n' "$V" "$S"
else
  printf '{"type":"thread.started","thread_id":"synthetic-source","cli_version":"%s",%s}\n' "$V" "$S"
fi
# State the host CLI leaves behind and T4 removes (the listed per-user paths).
if [ "$H" = claude ]; then
  mkdir -p /tmp/claude-synthetic "$HOME/.claude"
  printf 'x\n' > /tmp/claude-synthetic/state
  printf 'x\n' > "$HOME/.claude/synthetic.json"
  printf '{}\n' > "$HOME/.claude.json"
else
  mkdir -p "$HOME/.codex"
  printf 'x\n' > "$HOME/.codex/synthetic.json"
fi
if [ "$H" = claude ]; then
  CD=${CLAUDE_CONFIG_DIR:-/logs/agent/sessions}/projects/-workspace-repository
  mkdir -p "$CD"
  printf '{"type":"assistant","message":{"model":"claude-sonnet-5-5","content":[{"type":"text","text":"synthetic source worker"}]},%s}\n' "$S" > "$CD/synthetic-source.jsonl"
else
  RD=/logs/agent/sessions/$(date +%Y/%m/%d)
  mkdir -p "$RD"
  printf '{"type":"session_meta","payload":{"id":"synthetic-source","source":"exec"},%s}\n{"type":"turn_context","payload":{"model":"gpt-6.1-terra"},%s}\n' "$S" "$S" > "$RD/rollout-synthetic-source.jsonl"
fi
mkdir -p "$T"
cat > "$T/worker-packet-1.md" <<'EOF'
# Worker packet: T-001, attempt 1 (synthetic stand-in)

## Task

- [ ] **T-001** Add red
  - touches: NOTES.md
  - checks: TEST-C3

status: complete
EOF
cat > "$T/record.md" <<'EOF'
---
task: T-001
attempt: 1
rung: 1
---
# Record: T-001 (synthetic stand-in)

## Log
EOF
logline started "orchestrator $A" "step 2: task T-001 started (synthetic stand-in)"
logline packet-rendered "orchestrator $A" "worker-packet-1.md (synthetic stand-in)"
logline started "orchestrator $A" "dispatch of worker $A with worker-packet-1.md (synthetic stand-in)"
# The partial worker state: packet, a started worker line, no report, no worker-done, NOTES.md changed.
printf 're' >> "$R/NOTES.md"
exit 1
