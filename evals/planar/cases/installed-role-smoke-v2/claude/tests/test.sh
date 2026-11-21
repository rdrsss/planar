#!/bin/sh
set -eu
python3 /opt/planar-installed-role-claude/verify_claude.py > /logs/verifier/test-stdout.txt 2>&1
