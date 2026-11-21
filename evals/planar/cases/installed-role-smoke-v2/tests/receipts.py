"""Host command receipts of a Codex rollout: the evidence for what a command did.

Every command the model runs, however its tool call is wrapped, ends as an
`item_completed` row whose item is a `CommandExecution` with status, exit code,
cwd, command and output. Those rows are the witness. The model's own call text is
never read here and never counts. A receipt that is incomplete or failed is
skipped, so it proves nothing; an ambiguous identity is refused.
"""
import links
from native import MissingEvidence, _time

ROOT = 'file:///workspace'


def _under_root(cwd):
    return isinstance(cwd, str) and (cwd == ROOT or cwd.startswith(ROOT + '/'))


def completed(events, begin_index, stop_index):
    """Yield (row index, time, item) of each valid receipt in [begin_index, stop_index)."""
    seen = set()
    for i, event in enumerate(events):
        if not isinstance(event, dict) or event.get('type') != 'event_msg': continue
        payload = event.get('payload')
        if not isinstance(payload, dict) or payload.get('type') != 'item_completed': continue
        item = payload.get('item')
        if not isinstance(item, dict) or item.get('type') != 'CommandExecution': continue
        ident = item.get('id')
        if not isinstance(ident, str) or not ident or ident in seen:
            raise MissingEvidence('ambiguous command receipt')
        seen.add(ident)
        if not begin_index <= i < stop_index: continue
        code = item.get('exit_code')
        if (item.get('status') != 'completed' or type(code) is not int or code != 0
                or not _under_root(item.get('cwd'))):
            continue
        yield i, _time(event), item


def script(item):
    command = item.get('command')
    if (isinstance(command, list) and len(command) == 3 and command[:2] == ['/bin/bash', '-lc']
            and isinstance(command[2], str)):
        return command[2]
    return None


def cat_paths(item):
    """Absolute paths of a pure `cat`/`cd` command, or None for any other command.

    A relative path is resolved against `cd` steps or the receipt's own `cwd`, which is
    host evidence. Recognition is the shared one in `links.parse_cat`.
    """
    text = script(item)
    if text is None: return None
    cwd = item.get('cwd')
    return links.parse_cat(text, cwd[len('file://'):] if isinstance(cwd, str) and cwd.startswith('file://') else None)


def contains(item, expected):
    output = item.get('aggregated_output')
    return isinstance(output, str) and isinstance(expected, str) and expected in output
