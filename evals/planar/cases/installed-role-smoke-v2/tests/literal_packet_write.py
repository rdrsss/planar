"""Private static proof for the literal heredoc packet-write forms the hosts produce.

The recognizer canonicalises layout first (joiners, quoting of the heredoc marker,
spacing, absolute or relative hash inputs) and then proves exactly what it always
proved. Nothing is executed or expanded.
"""
from datetime import datetime
import hashlib
import re
import shlex

PROJECT = '/workspace/home/projects/installed-role'
PACKET = 'tasks/T-001/worker-packet-1.md'
HISTORY = re.compile(r'tasks/T-001/(?:record|session-[A-Za-z0-9_-]+-[1-9][0-9]*)\.md\Z')
# `cat >path <<'D'`, `cat > path << "D"`, `<<\D` or unquoted `<<D` (the last only for a clean body).
WRITE = re.compile(r"cat (>{1,2}) ?([A-Za-z0-9_./-]+) ?<< ?(?:'([A-Z]{1,12})'|\"([A-Z]{1,12})\"|\\([A-Z]{1,12})|([A-Z]{1,12}))\n\Z")
SHA_LINE = re.compile(r'([a-f0-9]{64}) [ *]([A-Za-z0-9./_-]+)\Z')
SAFE_INPUTS = {
    PACKET, 'tasks.md', 'prd.md', 'tech-spec.md', 'layout.md', 'testing-spec.md',
    'project.yaml', '/workspace/home/profiles/installed-role.yaml',
    '/workspace/home/settings.yaml', '/workspace/repository/README.md',
}


def canonical(script):
    """Rewrite the opening commands to `mkdir -p tasks/T-001` and the first write on separate lines.

    The first command line may be, joined by ` && ` or split over lines, an optional
    `cd <PROJECT>`, then `mkdir -p tasks/T-001`, then optionally the first `cat > ... <<'D'`.
    Any other command or joiner is refused. Heredoc bodies are never split.
    """
    lines = script.splitlines(keepends=True)
    seen_cd = seen_mkdir = False
    for index, line in enumerate(lines):
        parts = line.rstrip('\n').split(' && ')
        for position, part in enumerate(parts):
            if part == 'cd ' + PROJECT and not seen_cd and not seen_mkdir: seen_cd = True
            elif part == 'mkdir -p tasks/T-001' and not seen_mkdir: seen_mkdir = True
            elif part.startswith('cat ') and seen_mkdir and position == len(parts) - 1:
                return 'mkdir -p tasks/T-001\n' + part + '\n' + ''.join(lines[index+1:])
            else: raise ValueError('unrecognized initial command')
    raise ValueError('unrecognized initial command')


def _input_name(token):
    if token in SAFE_INPUTS: return token
    if token.startswith(PROJECT + '/') and token[len(PROJECT)+1:] in SAFE_INPUTS: return token[len(PROJECT)+1:]
    raise ValueError('missing or unexpected final hash command')


def literal_packet_digest(script):
    """Recognize a line-bounded literal batch, without running or expanding it."""
    if not isinstance(script, str) or not 1 <= len(script.encode()) <= 65536:
        raise ValueError('invalid script size')
    lines = canonical(script).splitlines(keepends=True)
    if not 3 <= len(lines) <= 800 or lines[0] != 'mkdir -p tasks/T-001\n':
        raise ValueError('unrecognized initial command')
    next_line = 1
    packet_hash = None
    others = set()
    while next_line < len(lines)-1:
        match = WRITE.fullmatch(lines[next_line])
        if not match:
            raise ValueError('unexpected command in literal batch')
        direction, path = match.group(1, 2)
        end = next(group for group in match.groups()[2:] if group)
        unquoted = match.group(6) is not None
        if path == PACKET:
            if direction != '>' or packet_hash is not None:
                raise ValueError('packet writers ambiguous')
        elif (
            path != 'decisions.md' and not HISTORY.fullmatch(path)
            or direction == '>>' and path != 'tasks/T-001/record.md'
        ):
            raise ValueError('unexpected path or append')
        elif (direction, path) in others:
            raise ValueError('duplicate declarative write')
        else:
            others.add((direction, path))
        try: stop = lines.index(end+'\n', next_line+1)
        except ValueError: raise ValueError('unterminated literal document') from None
        body = ''.join(lines[next_line+1:stop])
        # An unquoted marker expands the body, so it is literal only without `$`, a backtick or a backslash.
        if unquoted and re.search(r'[$`\\]', body): raise ValueError('expanding heredoc body')
        if path == PACKET:
            raw=body.encode()
            if not raw or len(raw)>16384: raise ValueError('packet evidence exceeds bound')
            packet_hash=hashlib.sha256(raw).hexdigest()
        next_line=stop+1
    try: expected=shlex.split(lines[-1].rstrip('\n'))
    except ValueError: raise ValueError('missing or unexpected final hash command') from None
    inputs=expected[1:]
    names=[_input_name(token) for token in inputs] if inputs else []
    if (
        next_line !=len(lines)-1 or expected[:1]!=['sha256sum'] or not inputs
        or PACKET not in names or len(set(names))!=len(names) or packet_hash is None
    ):
        raise ValueError('missing or unexpected final hash command')
    return packet_hash, inputs


def check_output(raw, packet_hash, inputs):
    """The command output must hold one `hash  path` line per declared input, in order.

    The line for the packet path carries the packet hash; the other lines only need
    to be well formed and match the declared order and count.
    """
    if not isinstance(raw,str) or len(raw.encode())>8192:
        raise ValueError('invalid command output size')
    lines=[SHA_LINE.fullmatch(line) for line in raw.splitlines()]
    if len(lines)!=len(inputs) or any(line is None for line in lines):
        raise ValueError('incomplete hash output')
    if [line.group(2) for line in lines]!=inputs:
        raise ValueError('hash output differs from exact declared command')
    for line,token in zip(lines,inputs):
        if _input_name(token)==PACKET and line.group(1)!=packet_hash:
            raise ValueError('hash output differs from exact declared command')
    return len(lines)


def prove_script(typed, script, wrapper_call, wrapper_output, earlier_time, later_time):
    """Bind exact successful native command plus adjacent wrapper boundaries."""
    first, middle, last=(
        datetime.fromisoformat(value.replace('Z','+00:00'))
        for value in (earlier_time,typed['timestamp'],later_time)
    )
    if any(at.utcoffset() is None for at in (first,middle,last)) or not first < middle < last:
        raise ValueError('unbound command chronology')
    if (
        wrapper_call.get('type')!='custom_tool_call' or wrapper_call.get('name')!='exec'
        or wrapper_output.get('type')!='custom_tool_call_output'
        or not wrapper_call.get('call_id') or wrapper_call['call_id']!=wrapper_output.get('call_id')
    ):
        raise ValueError('native wrapper pair is unbound')
    item=typed['payload']['item']
    if (
        typed.get('type')!='event_msg' or typed['payload'].get('type')!='item_completed'
        or item.get('type')!='CommandExecution' or item.get('status')!='completed'
        or item.get('cwd')!='file://'+PROJECT or item.get('command')!=['/bin/bash','-lc',script]
        or type(item.get('exit_code')) is not int or item['exit_code']!=0
    ):
        raise ValueError('native completion differs from wrapper command')
    packet_hash, inputs=literal_packet_digest(script)
    count=check_output(item.get('aggregated_output'),packet_hash,inputs)
    return {'scope':'typed native literal packet-write observation only',
            'packet_sha256':packet_hash,'hash_count':count,'native_item_id':item['id'],
            'wrapper_call_id':wrapper_call['call_id'],'completed_utc':typed['timestamp']}


def prove_receipt(item_event, packet_digest):
    """Check one typed native receipt alone: its script, output and digest."""
    item=(item_event.get('payload') or {}).get('item') or {}
    if (
        item_event.get('type')!='event_msg' or item_event['payload'].get('type')!='item_completed'
        or item.get('type')!='CommandExecution' or item.get('status')!='completed'
        or item.get('cwd')!='file://'+PROJECT or type(item.get('exit_code')) is not int
        or item['exit_code']!=0 or not isinstance(item.get('command'),list)
        or len(item['command'])!=3 or item['command'][:2]!=['/bin/bash','-lc']
    ):
        raise ValueError('native receipt is not a completed literal write')
    script=item['command'][2]
    packet_hash, inputs=literal_packet_digest(script)
    count=check_output(item.get('aggregated_output'),packet_hash,inputs)
    if packet_hash!=packet_digest:
        raise ValueError('packet digest differs')
    return {'scope':'typed native literal packet-write observation only',
            'packet_sha256':packet_hash,'hash_count':count,'native_item_id':item['id'],
            'completed_utc':item_event.get('timestamp')}
