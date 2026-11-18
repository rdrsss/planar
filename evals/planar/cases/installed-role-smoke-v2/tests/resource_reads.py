"""Recognize bounded native reads of the exact installed candidate files."""
import shlex
from pathlib import Path
from check_evidence import _args, _paired
from delivery import _contents, PLUGIN
from native import MissingEvidence

REQUIRED = ('skills/run/SKILL.md', 'references/loop.md', 'references/packets.md', 'references/plans.md', 'agents/worker.md')


def verify(parent, candidate):
    candidate = Path(candidate)
    expected = {name: (candidate/name).read_text() for name in REQUIRED}
    calls = {}; outputs = {}; spawn = []
    for index, event in enumerate(parent):
        if event.get('type') != 'response_item': continue
        payload = event.get('payload', {}); kind = payload.get('type'); key = payload.get('call_id')
        if kind in ('function_call', 'custom_tool_call'):
            if not isinstance(key, str) or key in calls: raise MissingEvidence('ambiguous parent call')
            calls[key] = (index, payload)
            if payload.get('namespace') == 'collaboration' and payload.get('name') == 'spawn_agent': spawn.append(index)
        elif kind in ('function_call_output', 'custom_tool_call_output'):
            if not isinstance(key, str) or key in outputs: raise MissingEvidence('ambiguous parent output')
            outputs[key] = (index, payload)
    if len(spawn) != 1: raise MissingEvidence('worker spawn missing or ambiguous')
    seen = set()
    for key, (index, call) in calls.items():
        if index >= spawn[0] or key not in outputs: continue
        output_index, output = outputs[key]
        if not index < output_index < spawn[0] or not _paired(call, output): continue
        args = _args(call)
        if args is None: continue
        try: tokens = shlex.split(args['cmd'])
        except ValueError: continue
        if not tokens or tokens[0] != 'cat' or not tokens[1:]: continue
        selected = [name for name in REQUIRED if PLUGIN + name in tokens[1:]]
        if not selected or any(token not in {PLUGIN + name for name in REQUIRED} for token in tokens[1:]): continue
        body = ''.join(_contents(output))
        if all(expected[name] in body for name in selected): seen.update(selected)
    if seen != set(REQUIRED): raise MissingEvidence('installed resource reads incomplete')
    return {'installed_resource_reads': 'observed before worker spawn'}
