"""Prototype: actor-scoped, exact native reads; never execute wrapper text."""
import re
from pathlib import Path
from check_evidence import _args, _paired, _object, _WRAPPER
from delivery import _contents, PLUGIN
from native import MissingEvidence, _time, _meta

PARENT=('skills/run/SKILL.md','agents/worker.md')
REFERENCES=('references/project.md','references/lifecycle.md','references/tasks.md')
CHILD=('agents/worker.md','references/packets.md','references/plans.md')
REQUIRED=PARENT+REFERENCES+CHILD
_SAFE_OBJECT=r'(?:[^{}"`]|"(?:[^"\\]|\\.)*")*'


def _commands(call):
    args=_args(call)
    if args: return [args['cmd']]
    if call.get('type')!='custom_tool_call' or call.get('name')!='exec': return []
    raw=call.get('input','')
    match=_WRAPPER.fullmatch(raw) if isinstance(raw,str) else None
    if match:
        obj=_object(match.group(2))
        if obj and isinstance(obj.get('cmd'),str): return [obj['cmd']]
    # Exact observed bounded Promise.all pattern; no expressions inside objects.
    match=re.fullmatch(r'\s*const results = await Promise\.all\(\[(.*?)\]\);\s*for \(const r of results\) text\(r\.output\);\s*',raw,re.S)
    if not match: return []
    items=re.findall(r'tools\.exec_command\(\{('+_SAFE_OBJECT+r')\}\)',match.group(1))
    if not items or ','.join('tools.exec_command({'+x+'})' for x in items)!=match.group(1): return []
    objects=[_object(x) for x in items]
    return [o['cmd'] for o in objects if o and isinstance(o.get('cmd'),str)] if all(o and isinstance(o.get('cmd'),str) for o in objects) else []


def _selected(command):
    # Recognize only a plain cat or the exact observed role+read-only context batch.
    simple=re.fullmatch(r'cat ('+re.escape(PLUGIN)+r'[A-Za-z0-9_./-]+)',command)
    if simple: return simple.group(1)[len(PLUGIN):]
    prefix='cat '+PLUGIN+'agents/worker.md; cat /workspace/home/projects/installed-role/context.md; git -C /workspace/repository status --porcelain; date -u '+"'+%Y-%m-%d %H:%M:%S UTC'"
    return 'agents/worker.md' if command==prefix else None


def _reads(events,candidate,stop):
    calls={}; outs={}
    for i,event in enumerate(events[:stop]):
        if event.get('type')!='response_item': continue
        p=event.get('payload',{}); key=p.get('call_id'); kind=p.get('type')
        if kind in ('function_call','custom_tool_call'):
            if not isinstance(key,str) or key in calls: raise MissingEvidence('ambiguous call')
            calls[key]=(i,p)
        elif kind in ('function_call_output','custom_tool_call_output'):
            if not isinstance(key,str) or key in outs: raise MissingEvidence('ambiguous output')
            outs[key]=(i,p)
    seen=set()
    begin=_time(_meta(events)); end=_time(events[stop])
    for key,(i,call) in calls.items():
        if key not in outs: continue
        oi,out=outs[key]
        if oi<=i or not _paired(call,out): continue
        if not begin <= _time(events[i]) <= _time(events[oi]) <= end: continue
        bodies=_contents(out)
        for command in _commands(call):
            name=_selected(command)
            if name not in REQUIRED: continue
            expected=(Path(candidate)/name).read_text()
            if any(expected in body for body in bodies): seen.add(name)
    return seen


def verify(parent, candidate, child=None):
    spawn=[i for i,e in enumerate(parent) if e.get('type')=='response_item' and e.get('payload',{}).get('namespace')=='collaboration' and e['payload'].get('name')=='spawn_agent']
    if len(spawn)!=1: raise MissingEvidence('worker spawn missing or ambiguous')
    seen=_reads(parent,candidate,spawn[0])
    if not set(PARENT)<=seen or not seen.intersection(REFERENCES): raise MissingEvidence('parent installed resource reads incomplete')
    if child is not None:
        from native import _completion
        seen_child=_reads(child,candidate,child.index(_completion(child)))
        if not set(CHILD)<=seen_child: raise MissingEvidence('child installed resource reads incomplete')
    return {'installed_resource_reads':'observed in actor-scoped native reads'}
