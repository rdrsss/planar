#!/bin/sh
# SYNTHETIC STAND-IN exit-three: not a model run and never a live result.
# T-046 C4 no-authentication control only. The composite uploads it to /opt/planar-handoff/stand-ins/
# under PLANAR_T045_NOAUTH_CONTROL=1 and runs it as
#   PLANAR_RUN_MARKER=<run marker> sh <this file> 2>&1 | tee <stream file>
# in place of the host CLI. Control: prints one event and exits 3, to show that the return code survives `| tee`.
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
exit 3
