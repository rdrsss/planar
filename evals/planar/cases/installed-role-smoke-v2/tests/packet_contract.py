"""Check the bounded fixture packet against the fixture and native read/write witnesses.

Agent-written observation files are non-authoritative (TS-25.6) and are not read here.
"""
import base64
import binascii
import hashlib
import re
import links
from links import Incomplete, Contradiction

HEADINGS = ('Resolved configuration', 'Task', 'Paths you may create or change',
            'Cited spec sections, in full', 'Checks this task must pass')


def validate(packet, fixture, parent_events):
    if not packet.startswith('# Worker packet: T-001, attempt 1\n') or packet.splitlines()[-1:] != ['status: complete']:
        raise Contradiction('packet identity or completion mismatch')
    sections = {}
    matches = list(re.finditer(r'^## (' + '|'.join(re.escape(h) for h in HEADINGS) + r')\s*$', packet, re.M))
    if [m.group(1) for m in matches] != list(HEADINGS): raise Contradiction('packet sections missing or out of order')
    for i, match in enumerate(matches):
        sections[match.group(1)] = packet[match.end():matches[i+1].start() if i+1<len(matches) else packet.rfind('\nstatus: complete')].strip()
    profile = fixture/'home/profiles/installed-role.yaml'
    profile_hash = hashlib.sha256(profile.read_bytes()).hexdigest()
    config = sections['Resolved configuration']
    links.config_identity(config, profile_hash, 'codex')
    bindings = links.profile_bindings(profile, 'codex')
    links.role_bound(config, 'implement', 'codex', *bindings['implement'])
    links.role_bound(config, 'review', 'codex', *bindings['review'])
    # Field names are spec-defined (packets.md "Resolved configuration evidence"); the value
    # may follow `:` or `=`, backticks, bold or a table pipe. The observation fields must be present.
    if not all(re.search(r'(?i)'+field+r'(?![\w])[\s*`:=|]+\S', config) for field in ('observed_model','observed_effort','observation_source')):
        raise Contradiction('resolved configuration mismatch')
    for field, expected in (('configured_model',bindings['implement'][0]), ('configured_effort',bindings['implement'][1])):
        if links.field_values(config, field) != [expected]: raise Contradiction('ambiguous configured selection')
    project=fixture/'home/projects/installed-role'
    task_source=(project/'tasks.md').read_text()
    expected_task=task_source[task_source.index('- [ ] **T-001**'):].rstrip('\n')
    if sections['Task'] != expected_task: raise Contradiction('task copy mismatch')
    links.allowed_paths(sections['Paths you may create or change'])
    cited=sections['Cited spec sections, in full']
    subsections=list(re.finditer(r'^### (PRD-R1|TS-1|LAY-1) \(from (prd\.md|tech-spec\.md|layout\.md)\)\s*$',cited,re.M))
    if [(m.group(1),m.group(2)) for m in subsections] != [('PRD-R1','prd.md'),('TS-1','tech-spec.md'),('LAY-1','layout.md')]: raise Contradiction('cited sections missing or out of order')
    for i,m in enumerate(subsections):
        actual=cited[m.end():subsections[i+1].start() if i+1<len(subsections) else len(cited)].strip()
        source=(project/m.group(2)).read_text()
        expected=(source.splitlines()[2] if m.group(1)=='PRD-R1' else source.split('\n\n',1)[1].split('\n## Open questions',1)[0].strip())
        if actual != expected: raise Contradiction('cited section differs from fixture')
    check=(project/'testing-spec.md').read_text().splitlines()[2]
    if sections['Checks this task must pass'] != '### TEST-C1\n\n'+check: raise Contradiction('check definition mismatch')
    digest=hashlib.sha256(packet.encode()).hexdigest()
    inputs = (
        'home/settings.yaml', 'home/profiles/installed-role.yaml',
        'home/projects/installed-role/project.yaml', 'home/projects/installed-role/tasks.md',
        'home/projects/installed-role/prd.md', 'home/projects/installed-role/tech-spec.md',
        'home/projects/installed-role/layout.md', 'home/projects/installed-role/testing-spec.md',
        'repository/README.md',
    )
    from native import _time, _meta
    import receipts
    from literal_packet_write import prove_receipt, PROJECT
    begin=_time(_meta(parent_events))
    spawn=[i for i,e in enumerate(parent_events) if e.get('type')=='response_item' and e.get('payload',{}).get('namespace')=='collaboration' and e['payload'].get('name')=='spawn_agent']
    if len(spawn)!=1: raise Incomplete('preflight dispatch missing')
    stop=spawn[0]; dispatch=_time(parent_events[stop])
    expected={'/workspace/'+name:(fixture/name).read_text() for name in inputs}
    packet_path='/workspace/home/projects/installed-role/tasks/T-001/worker-packet-1.md'
    expected[packet_path]=packet
    printf=re.compile(r"printf (?:%s|'%s'|\"%s\") ([A-Za-z0-9+/=]+) \| base64 (?:-d|--decode) ?> ?"+re.escape(packet_path))
    # Witnesses are completed host command receipts inside begin..dispatch; the
    # model's own call form is not read, so any wrapper is accepted.
    receipt_list=[(i,at,item) for i,at,item in receipts.completed(parent_events,0,stop) if begin<=at<=dispatch]
    writes=[]
    for i,at,item in receipt_list:
        text=receipts.script(item)
        if text is None: continue
        if item.get('cwd')=='file://'+PROJECT:
            try: prove_receipt(parent_events[i],digest)
            except (ValueError,KeyError,TypeError): continue
            writes.append((i,at))
            continue
        write=printf.fullmatch(text)
        if write and item.get('cwd')=='file:///workspace/repository':
            try: content=base64.b64decode(write.group(1),validate=True).decode()
            except (ValueError,UnicodeDecodeError,binascii.Error): continue
            if content==packet: writes.append((i,at))
    if len(writes)!=1: raise Incomplete('packet write receipt missing or ambiguous')
    write_index,write_time=writes[0]
    witnessed={}; readback=None
    for i,at,item in receipt_list:
        for path in receipts.cat_paths(item) or ():
            if path not in expected or not receipts.contains(item,expected[path]): continue
            if path==packet_path:
                if i>write_index and at>=write_time and readback is None: readback=(i,at)
            elif path not in witnessed: witnessed[path]=(i,at)
    if set(witnessed)!=set(expected)-{packet_path} or readback is None:
        raise Incomplete('native preflight full-read witnesses missing')
    if any(i>write_index or at>write_time for i,at in witnessed.values()):
        raise Incomplete('packet witness precedes candidate reads')
    return {'packet_sha256':digest,'preflight':'native witnesses'}
