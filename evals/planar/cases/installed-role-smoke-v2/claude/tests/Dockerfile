FROM python:3.12.12-slim-bookworm@sha256:593bd06efe90efa80dc4eee3948be7c0fde4134606dd40d8dd8dbcade98e669c
COPY tests/links.py tests/literal_packet_write.py /opt/planar-installed-role-claude/
COPY claude/tests/*.py claude/tests/fixture-manifest.json /opt/planar-installed-role-claude/
COPY claude/tests/test.sh /tests/test.sh
