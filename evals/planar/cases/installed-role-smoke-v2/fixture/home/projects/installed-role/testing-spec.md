# Testing specification

- **TEST-C1 Exact result.** From the repository root run `test -f RESULT.txt && test "$(od -An -tx1 RESULT.txt | tr -d ' \n')" = 320a` (PRD-R1).

## Coverage

| Requirement | Check |
| --- | --- |
| PRD-R1 | TEST-C1 |

## Open questions

None.

## Answered questions

None.
