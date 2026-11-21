"""Bounded Claude Code session lineage checks; not hostile attestation.

The log shape is taken from Harbor 0.26.0's own Claude Code session code, not
from a live transcript. A shape this module does not recognise is missing
evidence, never a pass.

The collector also keeps `agent-<id>.meta.json` beside a subagent log. It is
accepted only beside its matching log, is never counted as a subagent and is
not read or trusted as evidence.

The host may answer an `Agent` call at once with `status: async_launched` and report
the child's end later in a user row holding a `<task-notification>`-style text with
the task id, the tool-use id and `<status>completed</status>`. That launch result plus
the unique completion notice, with the sidechain linkage, is accepted as the dispatch
evidence; the child must then fall between the launch and the notice.
"""
import json
import re
from datetime import datetime
from pathlib import Path

MAX_FILE = 4 * 1024 * 1024
CONVERSATION = ('user', 'assistant')
CHILD_FILE = re.compile(r'agent-([A-Za-z0-9_-]+)\.jsonl\Z')
META_FILE = re.compile(r'agent-([A-Za-z0-9_-]+)\.meta\.json\Z')


class MissingEvidence(ValueError): pass
class InvalidBehavior(ValueError): pass


def time(row):
    try:
        result = datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00'))
        if result.tzinfo is None: raise ValueError()
        return result
    except (KeyError, TypeError, ValueError, AttributeError):
        raise MissingEvidence('invalid timestamp') from None


def _read(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_FILE:
        raise MissingEvidence('unsafe session log')
    rows = []
    try: lines = path.read_text(encoding='utf-8').splitlines()
    except (OSError, UnicodeError): raise MissingEvidence('unreadable session log') from None
    for line in lines:
        if not line.strip(): continue
        try: row = json.loads(line)
        except ValueError: raise MissingEvidence('malformed session line') from None
        if not isinstance(row, dict): raise MissingEvidence('malformed session line')
        rows.append(row)
    if not rows: raise MissingEvidence('empty session log')
    return rows


def load(logs):
    """Find exactly one parent session file and its one subagent file."""
    root = Path(logs) / 'sessions' / 'projects'
    if root.is_symlink() or not root.is_dir(): raise MissingEvidence('session logs missing')
    parents, children, metas = [], [], []
    for path in sorted(root.rglob('*')):
        if path.is_symlink(): raise MissingEvidence('link in session logs')
        if not path.is_file(): continue
        parts = path.relative_to(root).parts
        if len(parts) == 2 and parts[1].endswith('.jsonl'): parents.append((path, parts))
        elif len(parts) == 4 and parts[2] == 'subagents' and CHILD_FILE.fullmatch(parts[3]): children.append((path, parts))
        elif len(parts) == 4 and parts[2] == 'subagents' and META_FILE.fullmatch(parts[3]):
            if path.stat().st_size > MAX_FILE: raise MissingEvidence('unsafe session log')
            metas.append(parts)
        elif len(parts) == 4 and parts[2] == 'tool-results': continue
        else: raise MissingEvidence('unexpected session log entry')
    if not parents or not children: raise MissingEvidence('parent or subagent session missing')
    if len(parents) != 1 or len(children) != 1: raise InvalidBehavior('unexpected session count')
    parent, parent_parts = parents[0]; child, child_parts = children[0]
    session = parent_parts[1][:-len('.jsonl')]
    if child_parts[:2] != (parent_parts[0], session): raise InvalidBehavior('subagent file belongs to another session')
    if len(metas) > 1 or any(m[:2] != child_parts[:2] or META_FILE.fullmatch(m[3]).group(1) != CHILD_FILE.fullmatch(child_parts[3]).group(1)
                             for m in metas):
        raise InvalidBehavior('unmatched subagent metadata')
    return {'session': session, 'agent': CHILD_FILE.fullmatch(child_parts[3]).group(1),
            'parent': _read(parent), 'child': _read(child)}


def conversation(rows):
    return [(i, row) for i, row in enumerate(rows) if row.get('type') in CONVERSATION]


def blocks(row):
    content = (row.get('message') or {}).get('content')
    return [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []


_TAG = {name: re.compile(r'<%s>([^<]*)</%s>' % (name, name)) for name in ('task-id', 'tool-use-id', 'status')}


def _notice(row, agent, call_id):
    """True when a user row is the completion notice of this task and Agent call."""
    content = (row.get('message') or {}).get('content')
    if not isinstance(content, str): return False
    found = {name: _TAG[name].findall(content) for name in _TAG}
    return (found['task-id'] == [agent] and found['tool-use-id'] == [call_id] and found['status'] == ['completed'])


def correlate(parent, child, agent, session=None, implement=('claude-sonnet-5-5', 'medium')):
    """Require one planar:worker dispatch, its result and a linked sidechain.

    `implement` is the frozen profile's (model, effort) for the worker; the verifier passes
    the values it reads from the profile. The dispatch names the host alias of that model
    family (`sonnet`) or the model id itself, and the profile's effort.
    """
    model_id, effort = implement
    aliases = {model_id, model_id.split('-')[1] if model_id.count('-') >= 2 else model_id}
    if not isinstance(parent, list) or not isinstance(child, list) or not parent or not child:
        raise MissingEvidence('session sets absent')
    lines = conversation(parent)
    ids = {row.get('sessionId') for _, row in lines}
    if not lines or len(ids) != 1 or None in ids or (session is not None and ids != {session}):
        raise InvalidBehavior('parent session identity mismatch')
    sid = next(iter(ids))
    if any(row.get('isSidechain') is not False for _, row in lines): raise InvalidBehavior('parent contains sidechain lines')
    calls, results = [], {}
    for i, row in lines:
        for block in blocks(row):
            if block.get('type') == 'tool_use' and block.get('name') in ('Agent', 'Task'): calls.append((i, block))
            elif block.get('type') == 'tool_result':
                key = block.get('tool_use_id')
                if not isinstance(key, str) or key in results: raise MissingEvidence('ambiguous call identity')
                results[key] = (i, block, row)
    if not calls: raise MissingEvidence('worker dispatch missing')
    if len(calls) != 1: raise InvalidBehavior('unexpected dispatch')
    index, call = calls[0]
    arguments = call.get('input') if isinstance(call.get('input'), dict) else {}
    if (arguments.get('subagent_type') != 'planar:worker' or arguments.get('model') not in aliases
            or arguments.get('effort') != effort or not isinstance(call.get('id'), str)):
        raise InvalidBehavior('dispatch configuration mismatch')
    if call['id'] not in results: raise MissingEvidence('dispatch result missing')
    result_index, result, result_row = results[call['id']]
    outcome = result_row.get('toolUseResult')
    if (result_index <= index or result.get('is_error') is True or not isinstance(outcome, dict)
            or outcome.get('agentId') != agent):
        raise InvalidBehavior('dispatch result linkage mismatch')
    completion_index = result_index
    if outcome.get('status') == 'async_launched':
        if outcome.get('isAsync') is not True: raise InvalidBehavior('dispatch result linkage mismatch')
        notices = [i for i, row in lines if i > result_index and row.get('type') == 'user' and _notice(row, agent, call['id'])]
        if not notices: raise MissingEvidence('dispatch completion notice missing')
        if len(notices) != 1: raise InvalidBehavior('unexpected completion notice')
        completion_index = notices[0]
    side = conversation(child)
    if not side: raise MissingEvidence('subagent conversation missing')
    for _, row in side:
        if row.get('isSidechain') is not True or row.get('sessionId') != sid or row.get('agentId') != agent:
            raise InvalidBehavior('subagent linkage mismatch')
    dispatched, finished = time(parent[index]), time(parent[completion_index])
    stamps = [time(row) for _, row in side]
    if not dispatched <= min(stamps) <= max(stamps) <= finished: raise InvalidBehavior('dispatch order mismatch')
    observed = set()
    for _, row in side:
        model = (row.get('message') or {}).get('model')
        if row.get('type') == 'assistant' and isinstance(model, str) and model:
            if model != model_id: raise InvalidBehavior('subagent model differs from the configured worker model')
            observed.add(model)
    return {'session': sid, 'agent': agent, 'dispatch_index': index, 'result_index': result_index, 'completion_index': completion_index,
            'observed_models': sorted(observed), 'observed_effort': 'unavailable',
            'backend_identity': 'unavailable'}
