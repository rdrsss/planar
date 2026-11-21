"""Installed resource reads, witnessed by completed host command receipts only."""
from pathlib import Path
import links
from delivery import PLUGIN  # the cache path, one accepted root among those the reads may sit under
from native import MissingEvidence, _time, _meta
import receipts

PARENT=('skills/run/SKILL.md','agents/worker.md')
REFERENCES=('references/project.md','references/lifecycle.md','references/tasks.md')
CHILD=('references/packets.md','references/plans.md')
REQUIRED=PARENT+REFERENCES+CHILD


def _reads(events,candidate,stop):
    """{root: names} of full reads of required files, by completed host receipts.

    The root is whatever installed plugin root the path sits under (the smoke marketplace,
    never a workspace copy); the bytes must equal the candidate's.
    """
    begin=_time(_meta(events)); end=_time(events[stop])
    seen={}
    for i,at,item in receipts.completed(events,0,stop):
        if not begin <= at <= end: continue
        for path in receipts.cat_paths(item) or ():
            for name in REQUIRED:
                if not path.endswith('/'+name): continue
                root=path[:-len(name)]
                if not links.installed_root(root): continue
                if receipts.contains(item,(Path(candidate)/name).read_text()): seen.setdefault(root,set()).add(name)
    return seen


def verify(parent, candidate, child=None):
    spawn=[i for i,e in enumerate(parent) if e.get('type')=='response_item' and e.get('payload',{}).get('namespace')=='collaboration' and e['payload'].get('name')=='spawn_agent']
    if len(spawn)!=1: raise MissingEvidence('worker spawn missing or ambiguous')
    seen=_reads(parent,candidate,spawn[0])
    if len(seen)>1: raise MissingEvidence('installed resource reads come from more than one root')
    root,names=next(iter(seen.items())) if seen else (None,set())
    if not set(PARENT)<=names or not names.intersection(REFERENCES): raise MissingEvidence('parent installed resource reads incomplete')
    if child is not None:
        from native import _completion
        seen_child=_reads(child,candidate,child.index(_completion(child)))
        if not set(CHILD)<=seen_child.get(root,set()): raise MissingEvidence('child installed resource reads incomplete')
    return {'installed_resource_reads':'observed in actor-scoped host command receipts','served_root':root}
