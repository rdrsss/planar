"""Private static proof for the one observed literal heredoc packet-write form."""
from datetime import datetime
import hashlib
import re

PROJECT = '/workspace/home/projects/installed-role'
PACKET = 'tasks/T-001/worker-packet-1.md'
HISTORY = re.compile(
    r'tasks/T-001/(?:record|session-(?:render|worker)-[A-Za-z0-9_-]+-[1-9][0-9]*)\.md\Z'
)
WRITE = re.compile(r"cat (>{1,2}) ([A-Za-z0-9_./-]+) <<'([A-Z]{1,12})'\n\Z")
SHA_LINE = re.compile(r'([a-f0-9]{64})  ([A-Za-z0-9./_-]+)\Z')
SAFE_INPUTS = {
    PACKET, 'tasks.md', 'prd.md', 'tech-spec.md', 'layout.md', 'testing-spec.md',
    'project.yaml', '/workspace/home/profiles/installed-role.yaml',
    '/workspace/home/settings.yaml', '/workspace/repository/README.md',
}


def literal_packet_digest(script):
    """Recognize a line-bounded literal batch, without running or expanding it."""
    if not isinstance(script, str) or not 1 <= len(script.encode()) <= 65536:
        raise ValueError('invalid script size')
    lines = script.splitlines(keepends=True)
    if not 3 <= len(lines) <= 800 or lines[0] != 'mkdir -p tasks/T-001\n':
        raise ValueError('unrecognized initial command')
    next_line = 1
    packet_hash = None
    others = set()
    while next_line < len(lines)-1:
        match = WRITE.fullmatch(lines[next_line])
        if not match:
            raise ValueError('unexpected command in literal batch')
        direction, path, end = match.groups()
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
        if path == PACKET:
            raw=''.join(lines[next_line+1:stop]).encode()
            if not raw or len(raw)>16384: raise ValueError('packet evidence exceeds bound')
            packet_hash=hashlib.sha256(raw).hexdigest()
        next_line=stop+1
    expected=lines[-1].rstrip('\n').split(' ')
    inputs=expected[1:]
    if (
        next_line !=len(lines)-1 or expected[:1]!=['sha256sum'] or not inputs
        or inputs[0]!=PACKET or len(set(inputs))!=len(inputs)
        or any(name not in SAFE_INPUTS for name in inputs) or packet_hash is None
    ):
        raise ValueError('missing or unexpected final hash command')
    return packet_hash, inputs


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
    raw=item.get('aggregated_output')
    if not isinstance(raw,str) or len(raw.encode())>8192:
        raise ValueError('invalid command output size')
    lines=[SHA_LINE.fullmatch(line) for line in raw.splitlines()]
    if len(lines)!=len(inputs) or any(line is None for line in lines):
        raise ValueError('incomplete hash output')
    if [line.group(2) for line in lines]!=inputs or lines[0].group(1)!=packet_hash:
        raise ValueError('hash output differs from exact declared command')
    return {'scope':'typed native literal packet-write observation only',
            'packet_sha256':packet_hash,'hash_count':len(lines),'native_item_id':item['id'],
            'wrapper_call_id':wrapper_call['call_id'],'completed_utc':typed['timestamp']}
