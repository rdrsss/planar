---
name: amend
description: "Planar plugin: capture a discovery or operator change request, trace its impact and coordinate propagation through existing authorization, drafting, checking, review and execution routes, as /planar:amend."
---

# Coordinate a discovery or amendment

Before acting, select the host. On Claude Code, read
`${CLAUDE_PLUGIN_ROOT}/references/hosts.md`. On Codex, use this discovered
installed skill file's directory and read `../../references/hosts.md` relative
to it. Follow that contract for resource resolution and dispatch. If a required
capability is unavailable, stop and report it before the affected action.

Implements PRD-R14, PRD-R35, PRD-R49, TS-7.9, TS-21.7 and TS-26; layout entries LAY-9.1 to LAY-9.3.
Read `${CLAUDE_PLUGIN_ROOT}/references/amendments.md` in full and follow it.
Resolve the named project through `${CLAUDE_PLUGIN_ROOT}/references/settings.md`
and `${CLAUDE_PLUGIN_ROOT}/references/project.md`; if the project is unclear,
ask, and if it does not exist, stop. Use only that project. Capture the
request or discovery, evidence and any existing authorization; do not invent
missing facts or decisions. Resume an existing change record when one applies.

Trace actual references and consumers, classify and route the finding, and
maintain the record and impact table as the amendment reference specifies.
Use the existing draft, check and review skills and the existing in-run
amendment routes when applicable. This coordinator does not seal approvals,
update the ID index or write task records owned by the driver. Report the
separate stages and remaining work from the record, including deferred vendor
checks. Never claim propagation is complete while required work is unresolved.

Two rules of the amendment reference apply to every record: a change to a
task's `cites` or `checks`, or a decision on the order of work, re-derives that
task's `touches` and `after` and both graphs through `planar:draft` (TS-21.7),
and every date or time in a change record is read with `date -u` in the shell
command that writes it, never typed (TS-7.9).
