#!/bin/sh
# Create the private Claude subscription token file that live Claude eval
# runs take as AUTH_FILE (make evals-run). Run it yourself, in a terminal:
# the token is never echoed, logged or written inside the repository.
set -eu

file="${CLAUDE_TOKEN_FILE:-$HOME/.config/planar-evals/claude-token}"
case "$file" in
  /*) ;;
  *) echo "CLAUDE_TOKEN_FILE must be an absolute path" >&2; exit 2 ;;
esac
repo=$(git rev-parse --show-toplevel 2>/dev/null || pwd -P)
case "$file" in
  "$repo"/*|"$HOME"/.planar/*)
    echo "refusing: the token file must be outside the repository and ~/.planar" >&2; exit 2 ;;
esac
command -v claude >/dev/null 2>&1 || { echo "the claude CLI is not on PATH" >&2; exit 2; }
[ -t 0 ] || { echo "run this in an interactive terminal" >&2; exit 2; }
if [ -L "$file" ]; then echo "refusing: $file is a symlink" >&2; exit 2; fi
if [ -e "$file" ] && [ "${FORCE:-0}" != 1 ]; then
  echo "$file already exists; rerun with FORCE=1 to replace it" >&2; exit 1
fi

umask 077
dir=$(dirname "$file")
mkdir -p "$dir"
chmod 700 "$dir"

echo "Step 1 of 2: claude setup-token signs you in and prints a long-lived token."
claude setup-token

printf 'Step 2 of 2: paste the token (input hidden) and press Enter: '
trap 'stty echo 2>/dev/null' EXIT INT TERM
stty -echo
IFS= read -r token
stty echo
trap - EXIT INT TERM
echo

case "$token" in
  sk-ant-oat01-?*) ;;
  *) token=; echo "that is not a setup-token (expected sk-ant-oat01-...); nothing written" >&2; exit 1 ;;
esac

tmp="$file.tmp.$$"
printf '%s\n' "$token" > "$tmp"
token=
chmod 600 "$tmp"
mv -f "$tmp" "$file"

echo "Saved $file (mode 600)."
echo "Use it as: make evals-run AUTH_FILE=$file REVIEW_FILE=<gate> CASE=<case>"
echo "Clear the clipboard if you copied the token. Revoke it in claude.ai settings when you no longer need it."
