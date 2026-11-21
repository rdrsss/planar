"""Claude contract for the fixture packet and its native read and write witnesses.

The host-neutral checks are copied from the Codex contract, which stays
unchanged. The configuration rules and the native witness are Claude's.
Agent-written observation files are non-authoritative and are not read here.
"""
import hashlib
import re

import links
from links import Incomplete, Contradiction
import literal_packet_write
import reads_claude
from native_claude import time as stamp, conversation

HEADINGS = ('Resolved configuration', 'Task', 'Paths you may create or change',
            'Cited spec sections, in full', 'Checks this task must pass')


def validate(packet, fixture, parent_lines, dispatch_index):
    if not packet.startswith('# Worker packet: T-001, attempt 1\n') or packet.splitlines()[-1:] != ['status: complete']:
        raise Contradiction('packet identity or completion mismatch')
    sections = {}
    matches = list(re.finditer(r'^## (' + '|'.join(re.escape(h) for h in HEADINGS) + r')\s*$', packet, re.M))
    if [m.group(1) for m in matches] != list(HEADINGS): raise Contradiction('packet sections missing or out of order')
    for i, match in enumerate(matches):
        sections[match.group(1)] = packet[match.end():matches[i+1].start() if i+1 < len(matches) else packet.rfind('\nstatus: complete')].strip()
    profile = fixture / 'home/profiles/installed-role.yaml'
    profile_hash = hashlib.sha256(profile.read_bytes()).hexdigest()
    config = sections['Resolved configuration']
    links.config_identity(config, profile_hash, 'claude')
    bindings = links.profile_bindings(profile, 'claude')
    links.role_bound(config, 'implement', 'claude', *bindings['implement'])
    links.role_bound(config, 'review', 'claude', *bindings['review'])
    project = fixture / 'home/projects/installed-role'
    task_source = (project / 'tasks.md').read_text()
    expected_task = task_source[task_source.index('- [ ] **T-001**'):].rstrip('\n')
    if sections['Task'] != expected_task: raise Contradiction('task copy mismatch')
    links.allowed_paths(sections['Paths you may create or change'])
    cited = sections['Cited spec sections, in full']
    subsections = list(re.finditer(r'^### (PRD-R1|TS-1|LAY-1) \(from (prd\.md|tech-spec\.md|layout\.md)\)\s*$', cited, re.M))
    if [(m.group(1), m.group(2)) for m in subsections] != [('PRD-R1', 'prd.md'), ('TS-1', 'tech-spec.md'), ('LAY-1', 'layout.md')]:
        raise Contradiction('cited sections missing or out of order')
    for i, m in enumerate(subsections):
        actual = cited[m.end():subsections[i+1].start() if i+1 < len(subsections) else len(cited)].strip()
        source = (project / m.group(2)).read_text()
        expected = (source.splitlines()[2] if m.group(1) == 'PRD-R1' else source.split('\n\n', 1)[1].split('\n## Open questions', 1)[0].strip())
        if actual != expected: raise Contradiction('cited section differs from fixture')
    check = (project / 'testing-spec.md').read_text().splitlines()[2]
    if sections['Checks this task must pass'] != '### TEST-C1\n\n' + check: raise Contradiction('check definition mismatch')
    digest = hashlib.sha256(packet.encode()).hexdigest()
    inputs = (
        'home/settings.yaml', 'home/profiles/installed-role.yaml',
        'home/projects/installed-role/project.yaml', 'home/projects/installed-role/tasks.md',
        'home/projects/installed-role/prd.md', 'home/projects/installed-role/tech-spec.md',
        'home/projects/installed-role/layout.md', 'home/projects/installed-role/testing-spec.md',
        'repository/README.md',
    )
    lines = conversation(parent_lines)
    if not lines: raise Incomplete('parent conversation missing')
    begin = min(stamp(row) for _, row in lines)
    dispatch = stamp(parent_lines[dispatch_index])
    packet_path = reads_claude.PACKET
    expected = {'/workspace/' + name: (fixture / name).read_text() for name in inputs}
    expected[packet_path] = packet
    calls, results = reads_claude.index(parent_lines[:dispatch_index])
    # Reads: a pure `cat` (one or several paths) or a full `Read`; the paired
    # non-error tool result is the witness, whichever form the model chose. Order is
    # the log row order of the result rows, and the stamps must agree with it: a result
    # whose stamp contradicts its row position is not a witness.
    witnessed = {}
    for path, (i, j) in reads_claude.full_reads(parent_lines, expected, dispatch_index).items():
        if begin <= stamp(parent_lines[i]) <= stamp(parent_lines[j]) <= dispatch:
            witnessed[path] = (j, stamp(parent_lines[j]))
    if set(witnessed) != set(expected): raise Incomplete('native preflight full-read witnesses missing')
    writes = []
    for key, (i, call, _) in calls.items():
        if call.get('name') == 'Write' and key in results:
            arguments = call.get('input') if isinstance(call.get('input'), dict) else {}
            j, block, row = results[key]
            outcome = row.get('toolUseResult') if isinstance(row.get('toolUseResult'), dict) else {}
            if (arguments.get('file_path') == packet_path and arguments.get('content') == packet
                    and j > i and block.get('is_error') is not True and outcome.get('filePath') == packet_path
                    and begin <= stamp(parent_lines[i]) <= stamp(parent_lines[j]) <= dispatch):
                writes.append((j, stamp(parent_lines[j])))
            continue
        command = (call.get('input') or {}).get('command') if call.get('name') == 'Bash' else None
        if not isinstance(command, str) or key not in results: continue
        try: packet_hash, declared = literal_packet_write.literal_packet_digest(command)
        except ValueError: continue
        j, block, row = results[key]
        try: literal_packet_write.check_output(reads_claude.result_text(block, row), packet_hash, declared)
        except ValueError: continue
        if j <= i or block.get('is_error') is True or packet_hash != digest: continue
        if begin <= stamp(parent_lines[i]) <= stamp(parent_lines[j]) <= dispatch: writes.append((j, stamp(parent_lines[j])))
    if len(writes) != 1: raise Incomplete('packet write receipt missing or ambiguous')
    (write_row, write_time), (readback_row, readback_time) = writes[0], witnessed[packet_path]
    if (any(row > write_row or at > write_time for path, (row, at) in witnessed.items() if path != packet_path)
            or write_row > readback_row or write_time > readback_time):
        raise Incomplete('packet witness precedes candidate reads')
    return {'packet_sha256': digest, 'preflight': 'native witnesses'}
