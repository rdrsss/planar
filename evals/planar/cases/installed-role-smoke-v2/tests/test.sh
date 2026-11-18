#!/bin/sh
set -eu
python3 /opt/planar-installed-role/verify.py > /logs/verifier/test-stdout.txt 2>&1
