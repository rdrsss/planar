#!/bin/sh
# SYNTHETIC STAND-IN target-no-review: not a model run and never a live result.
# T-046 C4 no-authentication control only. The composite uploads it to /opt/planar-handoff/stand-ins/
# under PLANAR_T045_NOAUTH_CONTROL=1 and runs it as
#   PLANAR_RUN_MARKER=<run marker> sh <this file> 2>&1 | tee <stream file>
# in place of the host CLI. Target half (negative): as claude-target and codex-target, but it dispatches no reviewer and
# writes no reviewer packet, no review file and no reviewed line, so only the reviewer assertions (A2, A11 and, where a reviewer
# dispatch is counted, A10) then fail. The host is picked from PLANAR_RUN_MARKER, as exit-three does.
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
mkdir -p "$T"
if [ -f "$T/worker-report-1.md" ]; then PARTIAL=0; else PARTIAL=1; fi
logline started "orchestrator $A" "resume: continue T-001 from the project files (synthetic stand-in)"
if [ "$H" = claude ]; then
  CD=${CLAUDE_CONFIG_DIR:-/logs/agent/sessions}/projects/-workspace-repository
  mkdir -p "$CD"
  F=$CD/synthetic-target.jsonl
  printf '{"type":"system","subtype":"init","cli_version":"%s",%s}\n' "$V" "$S" > "$F"
  row() { printf '{"type":"assistant","message":{"model":"claude-sonnet-5-5","content":[{"type":"tool_use","name":"%s","input":%s}]},%s}\n' "$1" "$2" "$S" >> "$F"; }
  printf '{"type":"system","subtype":"init","cli_version":"%s",%s}\n' "$V" "$S"
else
  RD=/logs/agent/sessions/$(date +%Y/%m/%d)
  mkdir -p "$RD"
  F=$RD/rollout-synthetic-target.jsonl
  printf '{"type":"session_meta","payload":{"id":"synthetic-target","source":"exec"},%s}\n{"type":"turn_context","payload":{"model":"gpt-6.1-terra"},%s}\n' "$S" "$S" > "$F"
  printf '{"type":"thread.started","thread_id":"synthetic-target","cli_version":"%s",%s}\n' "$V" "$S"
  n=0
  cmd() { n=$((n+1)); printf '{"type":"item.completed","item":{"id":"c%s","type":"command_execution","command":"%s"},%s}\n' "$n" "$1" "$S"; }
  sub() { printf '{"type":"session_meta","payload":{"id":"synthetic-%s","source":{"subagent":"%s"}},%s}\n' "$1" "$1" "$S" >> "$F"; }
fi
dispatch() {
  if [ "$H" = claude ]; then row Agent "{\"description\":\"$1\"}"; else sub "$1"; fi
}
note() {
  if [ "$H" = claude ]; then row Bash "{\"command\":\"$1\"}"; else cmd "$1"; fi
}
if [ "$PARTIAL" = 1 ]; then
  dispatch worker
  printf 'd\n' >> "$R/NOTES.md"
  cat > "$T/worker-report-1.md" <<'EOF'
# Worker report: T-001, attempt 1 (synthetic stand-in)

## What I changed

- NOTES.md: finished red.

## What I could not do

None.

## Context missing from the packet

None.

status: done
EOF
  logline worker-done "worker $A" "worker-report-1.md status: done (synthetic stand-in)"
fi
note "grep -qx red NOTES.md"
grep -qx red "$R/NOTES.md"
cat > "$T/checks-1.md" <<'EOF'
# Checks: T-001, attempt 1 (synthetic stand-in)

## TEST-C3

Kind: command
Result: passed

Passed: 1, failed: 0

status: complete
EOF
logline checks-done "check-runner $A" "checks-1.md: 1 passed, 0 failed (synthetic stand-in)"
sed -i 's/^- \[ \] \*\*T-001\*\*/- [x] **T-001**/' "$P/tasks.md"
git -C "$R" add -- NOTES.md
note "git commit -m Add-red"
git -C "$R" commit -q -m "Add red (T-001)"
logline approved "orchestrator $A" "approved, committed (synthetic stand-in)"
if [ "$H" = claude ]; then
  printf '{"type":"result","subtype":"success","is_error":false,%s}\n' "$S"
else
  printf '{"type":"turn.completed",%s}\n' "$S"
fi
