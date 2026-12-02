# Spec conventions

Implements PRD-R3 (stable section IDs), PRD-R4 (evidence), PRD-R6 (open
questions), PRD-R50 (process introspection), TS-5 (spec conventions, except
traceability), TS-11.5 (spec check evidence), TS-23.12 and TS-27.3. This
file is the single definition of ID prefixes, how an ID is defined, citation
forms, assumptions, question sections, the ID index, credential patterns and
the spec check's evidence form, comparison command and re-run. Follow it
whenever you write, edit or check a spec.
The traceability rules (every requirement is built and tested, every task
cites something) are defined in the spec review reference, not here.

## IDs

Give every section that another document may refer to an ID. Put the ID at
the start of the heading or bullet that introduces the section, for example
`## TS-5 Spec conventions` or `- **PRD-R3 Stable section IDs.** ...`.

Use these prefixes:

| Prefix | Identifies |
| --- | --- |
| `PRD-` | a product requirement or section (`PRD-R3`) |
| `TS-` | a tech spec section (`TS-5.2`) |
| `LAY-` | a layout section (`LAY-1.5.1`) |
| `TEST-` | a testing spec section or check (`TEST-C7`) |
| `T-` | a task, zero-padded to three digits (`T-001`, `T-042`) |
| `G-` | a gap |
| `D-` | a decider decision |

Rules:

- An ID is unique within the project, not just within its file.
- An ID never changes when its document is edited. Reword the text, move the
  section, renumber nothing.
- Never reuse an ID, including one whose section was removed.
- To remove a section, keep its ID in the ID index, where `check` marks it
  `withdrawn`. In the spec, leave a one-line stub in place of the section, with the ID, the
  word "Withdrawn" and, if another section replaces it, that section's ID, for
  example `TS-8.9 Withdrawn; see TS-19.1`. Other documents that cite the ID
  then still resolve. A withdrawn ID always keeps its stub: `check` reports a
  withdrawn ID with no stub as a failure.
- Add new sections with new IDs; do not insert between and renumber.
- An ID is defined where it starts a heading, a bullet (a task entry
  included), a scenario tag (`@TEST-S<n>`) in a `gherkin` block of the testing
  spec, or a table row of an entry table of its own file: a layout row whose
  first cell is its `LAY-` ID, or a testing-spec check-table row whose first
  cell is its `TEST-` ID. Every other occurrence cites and defines nothing,
  including a table row whose first cell holds an ID of another kind or file,
  such as a testing-spec coverage row (`| PRD-R1 | TEST-C3 |`) or a
  cross-reference row such as the lanes table of `tasks.md`. The ID check
  counts definitions by this rule only (TS-5.1).

## ID index (`ids.md`)

`ids.md` lists every ID ever issued in the five spec files, one per line, as three fields
separated by ` | `: the ID, the file that holds it, and its status, which is
`live` or `withdrawn`. A `G-` ID is numbered in `gaps.md` and a `D-` ID in
`decisions.md`, so neither is listed. The file starts with the heading `# IDs issued`,
followed by a second line giving the date and the check report that wrote the
index. When the index is updated, keep both header lines and match the
existing line form exactly. The index is the baseline for detecting an ID that
changed or vanished: an ID in the index that is missing from its file and not
`withdrawn` is a failure, and so is an ID marked `withdrawn` that has no stub
in its file.

```
# IDs issued
Date: 2026-11-14. Report: `reviews/spec-check-1.md`.

PRD-R3 | prd.md | live
T-004 | tasks.md | withdrawn
```

The second line has the form ``Date: <date>. Report: `<report path>`.``, with
the report path in backticks.

Only the `check` skill writes `ids.md`, and only when a check passes. It adds
the line of each new section as `live` and changes the line of a section that
is now a withdrawn stub to `withdrawn`; it never deletes a line. When you write
or edit a spec, do not edit `ids.md`.

## Citations

A claim of fact in a spec carries a citation. A citation is exactly one of:

- a bare ID: `PRD-R4`, `TS-5.2`
- a file with a line or a section: `src/main.cpp:120`, `README.md, "Install"`
- a URL: `https://example.com/page`
- an operator decision with its date: `operator decision, 2026-11-14`. The
  date must match a dated entry in the project's decisions list in
  `context.md`; look the decision up there before citing it.

Anything stated as fact that has no such source is marked as an assumption:

```
*Assumption:* the plugin loads references on demand.
```

Write `*Assumption:*` immediately before the claim, in italics, as shown. Do
not present an unsourced claim as settled; do not leave it unmarked. When a
source later confirms an assumption, replace the marker with the citation.

## Open questions

Every spec ends with two sections, in this order: "Open questions" and
"Answered questions". Each question has an ID (unique in the project, formed
with the spec's own prefix, for example `PRD-Q1`) and one line stating what
must be decided.

Only the operator answers a spec's open questions; the decider never does
(PRD-R6, TS-20.6) and stops for the operator instead. No other agent answers a
question: a worker, reviewer or planner that needs an answer leaves the
question open and reports it. An answer to a question raised during a run is
sealed in the single entry form of `${CLAUDE_PLUGIN_ROOT}/references/loop.md`,
"At the start of every run", item 3, which adds no question ID (TS-5.4,
TS-21.5). When a question is answered, move the question from "Open questions" to "Answered questions" and
record, on the same entry:

- the answer;
- the date of the answer;
- the ID of the section that implements the answer.

```
- **PRD-Q1** Should specs be replicated into the repository?
  Answered 2026-11-14: yes, on request only. Implemented in TS-11.4.
```

If a spec has none, keep both sections and write "None." in each.

## Credential patterns

Process introspection (TS-27.3) replaces every string that matches one of
these patterns with `[REDACTED]` before it writes anything. The patterns, one
Python `re` pattern per line:

```text
sk-ant-[A-Za-z0-9_-]{8,}
sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}
gh[pousr]_[A-Za-z0-9]{20,}
github_pat_[A-Za-z0-9_]{20,}
glpat-[A-Za-z0-9_-]{20,}
xox[abposr]-[A-Za-z0-9-]{10,}
AKIA[0-9A-Z]{16}
AIza[0-9A-Za-z_-]{35}
eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}
-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)
(?i)bearer\s+[A-Za-z0-9._~+/-]{20,}=*
(?i)(?:api[_-]?key|secret|password|passwd|token)[A-Za-z0-9_.-]*\\?["']?\s*[:=]\s*\\?["']?[^\s"']{8,}
```

The block above is the single definition. The digest helper
(`scripts/introspect-digest.py`) reads the first fenced block after this
heading at run time and refuses to run when it is missing, empty or holds a
pattern that does not compile. Over-redaction is acceptable; a missed
credential is not. Keep every line of this block a pattern, never a
credential-shaped literal.

## Spec check evidence

The spec checker saves the one script that does all of a check's counting at
`reviews/spec-check-<n>-script.<ext>` (LAY-3.31) and runs it from that file in
the project directory. It writes `reviews/spec-check-<n>.md` by one shell
command that includes the saved script and its complete output mechanically,
in the form below (TS-11.5). The block below is the single definition of that
form, of the run command, of the comparison command and of the re-run command.
The helper commands, the tests and the `check` and `review` skills read the
first fenced block after this heading at run time; each part starts at its
`# part: <name>` line. The commands run with `sh`, from the project directory,
with the report number in the environment variable `n`.

```text
# part: evidence-form
Script: `reviews/spec-check-<n>-script.<ext>`

~~~~~ script
<the saved script file, byte for byte, ending in a newline>
~~~~~

~~~~~ output
<the saved script's complete output, byte for byte, ending in a newline>
~~~~~
# part: run-command
case "$s" in *.py) python3 -I "$s" 2>&1 ;; *.sh) sh "$s" 2>&1 ;; *) echo "no run command for $s" >&2; exit 2 ;; esac
# part: comparison-command
r=reviews/spec-check-$n.md
awk '
  f == "" && $0 == "~~~~~ script" { f = "script"; k++; next }
  f == "" && $0 == "~~~~~ output" { f = "output"; next }
  f != "" && $0 == "~~~~~" { f = ""; next }
  f == "" && /^Script: `.*`$/ { m++ }
  END { exit (k == 1 && m == 1 ? 0 : 1) }
' "$r" || exit 1
s=$(awk '
  f == "" && ($0 == "~~~~~ script" || $0 == "~~~~~ output") { f = 1; next }
  f != "" && $0 == "~~~~~" { f = ""; next }
  f == "" && /^Script: `.*`$/ { print substr($0, 10, length($0) - 10) }
' "$r")
case "$s" in reviews/spec-check-"$n"-script.*/*) exit 1 ;; reviews/spec-check-"$n"-script.?*) ;; *) exit 1 ;; esac
[ -f "$s" ] || exit 1
awk '
  f == "" && $0 == "~~~~~ script" { f = "script"; next }
  f == "" && $0 == "~~~~~ output" { f = "output"; next }
  f != "" && $0 == "~~~~~" { f = ""; next }
  f == "script" { print }
' "$r" | cmp -s - "$s"
# part: rerun-command
r=reviews/spec-check-$n.md
awk '
  f == "" && ($0 == "~~~~~ script" || $0 == "~~~~~ output") { f = 1; next }
  f != "" && $0 == "~~~~~" { f = ""; next }
  f == "" && /^Script: `.*`$/ { m++ }
  END { exit (m == 1 ? 0 : 1) }
' "$r" || exit 1
s=$(awk '
  f == "" && ($0 == "~~~~~ script" || $0 == "~~~~~ output") { f = 1; next }
  f != "" && $0 == "~~~~~" { f = ""; next }
  f == "" && /^Script: `.*`$/ { print substr($0, 10, length($0) - 10) }
' "$r")
[ -f "$s" ] || exit 1
d() { if command -v shasum > /dev/null 2>&1; then shasum -a 256; else sha256sum; fi; }
e=$(awk '
  f == "" && $0 == "~~~~~ script" { f = "script"; next }
  f == "" && $0 == "~~~~~ output" { f = "output"; next }
  f != "" && $0 == "~~~~~" { f = ""; next }
  f == "output" { print }
' "$r" | d) || exit 1
case "$s" in *.py) o=$(python3 -I "$s" 2>&1 | d) ;; *.sh) o=$(sh "$s" 2>&1 | d) ;; *) exit 2 ;; esac
[ "$e" = "$o" ]
```

The evidence form: the `## Mechanical evidence` section of the report opens
with one `Script:` line naming the saved script, then the script in a fence
whose opening line is `~~~~~ script`, then its complete output in a fence
whose opening line is `~~~~~ output`; a bare line of five `~` closes each. The
checker's script and its output never contain a line equal to one of these
three fence lines, and the script is written so that it and its output each
end with a newline, so that the fenced text round-trips byte for byte. The
report's one command `cat`s the saved file for the script fence and runs it
by the run command for the output fence; nothing in either fence is typed,
abridged or summarized. The run command takes the script path in `s`, and any
extension but `py` or `sh` is an evidence gap.

The comparison command exits 0 only when the report holds exactly one
`Script:` line outside the fences, that line names
`reviews/spec-check-<n>-script.<ext>` for this report number, the file
exists, and the text of the script fence is byte-identical to the file. It
compares the script only. The re-run command extracts the output fence, runs
the saved script by the run command from the project directory and exits 0
only when its output is byte-identical to the embedded output, to the byte.
Neither writes a file: the comparison pipes the script fence into `cmp`, and
the re-run compares the SHA-256 digests of the output fence and of the new
output (`shasum -a 256` or `sha256sum`, whichever the machine has). Neither
runs `rm`, because Claude Code asks a person before a shell script that
removes files, which would stop an unattended check. A report that names no script file or names two, a missing
file, an embedded script that differs from the file or a differing re-run is
an evidence gap (TS-11.5). Each driving actor runs the commands at the
position TS-11.5 gives it.
