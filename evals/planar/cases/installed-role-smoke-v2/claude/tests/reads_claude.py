"""Exact native full reads in Claude Code session logs; nothing is executed.

Two call forms count as a full read, and the paired non-error tool result is the
witness: a `Bash` tool use whose command is a pure `cat` of one or more safe
absolute paths (no shell operator), with the expected bytes in the result text, and
a `Read` tool use with an absolute path and no offset or limit, with the expected
bytes in `toolUseResult.file.content`.
"""
import re
from pathlib import Path

import links
from native_claude import MissingEvidence, blocks, conversation

# The cache path the installed plugin is expected at. The root the host actually served
# is read from the parent log (`served_root`), so another install path is not guessed.
PLUGIN = '/logs/agent/sessions/plugins/cache/planar-smoke-market/planar/0.1.0/'
PACKET = '/workspace/home/projects/installed-role/tasks/T-001/worker-packet-1.md'
CHILD = ('references/packets.md', 'references/plans.md')
_NUMBERED = re.compile(r'^\s*\d+\t')
SKILL_BASE = re.compile(r'Base directory for this skill: (/[A-Za-z0-9_./-]*?/)skills/run(?![\w/.-])')


def cat_paths(command):
    """Absolute paths of a pure `cat`/`cd` command (shared recognizer), or None."""
    return links.parse_cat(command)


def index(rows):
    calls, results = {}, {}
    for i, row in conversation(rows):
        for block in blocks(row):
            if block.get('type') == 'tool_use': bucket, key = calls, block.get('id')
            elif block.get('type') == 'tool_result': bucket, key = results, block.get('tool_use_id')
            else: continue
            if not isinstance(key, str) or key in bucket: raise MissingEvidence('ambiguous call identity')
            bucket[key] = (i, block, row)
    return calls, results


def result_text(block, row):
    content = block.get('content')
    if isinstance(content, str): return content
    if isinstance(content, list):
        return ''.join(part['text'] for part in content if isinstance(part, dict) and isinstance(part.get('text'), str))
    return ''


def _same(text, expected):
    # Only a dropped final newline is tolerated.
    return isinstance(text, str) and text in (expected, expected.removesuffix('\n'))


def _matches(call, block, row, path, expected):
    arguments = call.get('input') if isinstance(call.get('input'), dict) else {}
    if block.get('is_error') is True: return False
    if call.get('name') == 'Bash':
        paths = cat_paths(arguments.get('command'))
        text = result_text(block, row)
        return bool(paths) and path in paths and (expected in text or expected.removesuffix('\n') in text)
    if call.get('name') == 'Read':
        if arguments.get('file_path') != path or 'offset' in arguments or 'limit' in arguments: return False
        outcome = row.get('toolUseResult')
        file = outcome.get('file') if isinstance(outcome, dict) else None
        if isinstance(file, dict): return _same(file.get('content'), expected)
        if isinstance(outcome, dict) and 'file' in outcome: return False
        # Sidechain results carry no toolUseResult: the text is in `cat -n` form.
        text = result_text(block, row)
        lines = text.split('\n')
        if lines and lines[-1] == '': lines.pop()
        stripped = []
        for line in lines:
            match = _NUMBERED.match(line)
            if match is None: return False
            stripped.append(line[match.end():])
        return _same('\n'.join(stripped) + '\n', expected) or _same('\n'.join(stripped), expected)
    return False


def full_reads(rows, expected, stop, forms=('Bash', 'Read')):
    """Map each expected path to (call index, result index) of a full read before `stop`."""
    calls, results = index(rows)
    found = {}
    for key, (i, call_block, call_row) in sorted(calls.items(), key=lambda item: item[1][0]):
        if call_block.get('name') not in forms or key not in results: continue
        j, block, row = results[key]
        arguments = call_block.get('input') if isinstance(call_block.get('input'), dict) else {}
        if call_block.get('name') == 'Bash': paths = cat_paths(arguments.get('command')) or []
        else: paths = [arguments.get('file_path')]
        for path in paths:
            if path in expected and path not in found and i < j <= stop and _matches(call_block, block, row, path, expected[path]):
                found[path] = (i, j)
    return found


def served_root(rows, dispatch_index):
    """The plugin root the host says it served the `planar:run` skill from.

    Taken from the host's own `Base directory for this skill:` user row that follows the
    `planar:run` Skill call and precedes the dispatch. It must be one root of the installed
    smoke marketplace, never a workspace copy. None, or two different roots, is missing evidence.
    """
    calls, results = index(rows)
    skill = [i for i, block, _ in calls.values()
             if block.get('name') == 'Skill' and (block.get('input') or {}).get('skill') == 'planar:run'
             and i < dispatch_index and block.get('id') in results and results[block['id']][1].get('is_error') is not True]
    if not skill: raise MissingEvidence('installed run skill invocation missing')
    first = min(skill)
    roots = set()
    for i, row in conversation(rows):
        if not first < i < dispatch_index or row.get('type') != 'user' or row.get('isMeta') is not True: continue
        content = (row.get('message') or {}).get('content')
        texts = [content] if isinstance(content, str) else [b.get('text') for b in blocks(row) if isinstance(b.get('text'), str)]
        for text in texts:
            match = SKILL_BASE.match(text)
            if match: roots.add(match.group(1))
    if not roots: raise MissingEvidence('installed run skill path missing')
    if len(roots) != 1: raise MissingEvidence('installed run skill path ambiguous')
    root = next(iter(roots))
    if not links.installed_root(root): raise MissingEvidence('installed run skill path outside the installed plugin')
    return root


def parent_reads(rows, candidate, dispatch_index):
    root = served_root(rows, dispatch_index)
    references = sorted((Path(candidate) / 'references').glob('*.md'))
    expected = {root + 'references/' + path.name: path.read_text() for path in references}
    if not full_reads(rows, expected, dispatch_index): raise MissingEvidence('parent installed reference reads incomplete')
    return {'installed_run_skill': 'observed before dispatch', 'installed_reference_reads': 'observed in native reads',
            'served_root': root}


def child_reads(rows, packet, candidate, root):
    """The child's reads come from the one root the parent's skill was served from."""
    stop = len(rows) - 1
    expected = {root + name: (Path(candidate) / name).read_text() for name in CHILD}
    expected[PACKET] = packet
    if set(full_reads(rows, expected, stop - 1)) == set(expected):
        return {'child_packet_read': 'observed', 'installed_resource_reads': 'observed in actor-scoped native reads'}
    raise MissingEvidence('child reads incomplete')
