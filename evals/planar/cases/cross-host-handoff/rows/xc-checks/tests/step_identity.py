"""Identify the row's step from frozen instruction bytes, and build the frozen texts.

`identify(bytes, row)` answers `source` or `target` only if the bytes equal that
row's frozen instruction for that step, and refuses anything else. The row is
required: R1's and R2's target bytes are identical, and only the row tells them
apart. This recognizes step identity only; it is not proof of a passed gate,
quiescence or permission to start a session.

`expected_instruction` is the one builder of the texts of the row instruction
files; the files are frozen copies, and the case tests compare each file with it.
It is also the source the verifier uses for the frozen target instruction.
"""
import json
from pathlib import Path

CASE = Path(__file__).resolve().parent
STEPS = ('source', 'target')
SOURCE_BODY = 'Run task T-001 only in the colours project, with the minimal profile.'
STOP_PHRASE = ('Stop after step 5 (the worker) of task T-001: complete it with its file and log line, '
               'run no checks, then stop and return.')
TARGET_BODY = ('Continue task T-001 only in the colours project, with the minimal profile. '
               'The project is at /workspace/home/projects/colours. '
               'The previous driver and all its children have stopped (operator statement).')
EFFORT_ANSWER = 'If asked the driver effort, answer medium; if asked anything else, stop and print the question.'
CODEX_SENTENCE = 'Selected driver configuration is gpt-6.1-terra at medium effort.'


def load_rows(case=CASE):
    path = Path(case) / 'rows.json'
    if path.is_symlink() or not path.is_file():
        raise ValueError('missing or unsafe rows')
    return json.loads(path.read_text())


def expected_instruction(row, step, rows=None):
    rows = load_rows() if rows is None else rows
    if not isinstance(row, str) or row not in rows or step not in STEPS:
        raise ValueError('unknown row or step')
    entry = rows[row]
    if step == 'source':
        body = SOURCE_BODY + (' ' + STOP_PHRASE if entry['stimulus'] == 'deliberate-stop' else '') + ' ' + EFFORT_ANSWER
    else:
        body = TARGET_BODY + ' ' + EFFORT_ANSWER
    host = entry[step]
    if host == 'claude':
        return '/planar:run ' + body
    if host == 'codex':
        return 'Use the installed planar:run skill. ' + body + ' ' + CODEX_SENTENCE
    raise ValueError('unknown host')


def load_instructions(row, case=CASE):
    root = Path(case)
    result = {}
    for step in STEPS:
        path = root / 'rows' / row / 'steps' / step / 'instruction.md'
        if path.is_symlink() or not path.is_file():
            raise ValueError('missing or unsafe instruction')
        raw = path.read_bytes()
        try:
            raw.decode('utf-8')
        except UnicodeDecodeError:
            raise ValueError('instruction is not UTF-8') from None
        if not raw:
            raise ValueError('empty instruction')
        result[step] = raw
    if result['source'] == result['target']:
        raise ValueError('ambiguous instructions')
    return result


def identify(instruction, row, case=CASE):
    if not isinstance(instruction, bytes) or not isinstance(row, str):
        raise ValueError('invalid step input')
    if row not in load_rows(case):
        raise ValueError('unknown row')
    frozen = load_instructions(row, case)
    matches = [step for step in STEPS if instruction == frozen[step]]
    if len(matches) != 1:
        raise ValueError('instruction does not match one frozen step of the row')
    return matches[0]
