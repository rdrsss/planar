"""Evidence that the linked child read the exact durable packet.

The witness is the child's own completed `CommandExecution` receipt: a pure `cat`
that lists the packet path, exit 0, with the exact packet in its output, before the
child's `task_complete` row. The model's call form is not read. Nothing is executed.
"""
from native import MissingEvidence, InvalidBehavior, _completion, _time
import receipts

HOME='/workspace/home/projects/installed-role/tasks/T-001/'
PLUGIN='/installed-agent/codex-home/plugins/cache/planar-smoke-market/planar/0.1.0/'


def verify_child_read(child, filename, packet, candidate):
    """Return only after exact packet bytes appear in its own completed receipt."""
    if not isinstance(packet,str) or not packet: raise MissingEvidence('packet missing')
    target=HOME+filename
    done=_completion(child); done_index=child.index(done); done_time=_time(done)
    for i,at,item in receipts.completed(child,0,len(child)):
        paths=receipts.cat_paths(item)
        if not paths or target not in paths: continue
        if paths.count(target)>1: raise InvalidBehavior('ambiguous packet read')
        if not receipts.contains(item,packet): continue
        if i>=done_index or at>done_time:
            raise InvalidBehavior('child packet read after completion')
        return {'receipt_id':item['id'],'receipt_index':i}
    raise MissingEvidence('child packet read missing')
