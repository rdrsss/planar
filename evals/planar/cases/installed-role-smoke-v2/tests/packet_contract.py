"""Check the bounded fixture packet and its linked preflight observation."""
import hashlib
import re
from links import BASE, TASK, Incomplete, Contradiction, text

HEADINGS = ('Resolved configuration', 'Task', 'Paths you may create or change',
            'Cited spec sections, in full', 'Checks this task must pass')


def validate(packet, fixture, files, observations, rows, packet_index, worker_start):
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
    if (not re.search(r'(?:~/.planar/)?profiles/installed-role\.yaml', config)
        or profile_hash not in config or not re.search(r'(?i)schema(?: version)?\s*[:=]?\s*2\b', config)
        or not re.search(r'(?i)host\s*:\s*`?codex', config)
        or 'gpt-6.1-terra' not in config or 'gpt-6.1-sol' not in config or 'medium' not in config
        or 'stages.implement.execution.codex' not in config
        or 'stages.review.reviewers[0].execution.codex' not in config
        or not re.search(r'(?i)configured_model\s*:\s*`?gpt-6\.1-terra', config)
        or not re.search(r'(?i)configured_effort\s*:\s*`?medium', config)
        or not all(re.search(r'(?i)'+field+r'\s*:', config) for field in ('observed_model','observed_effort','observation_source'))):
        raise Contradiction('resolved configuration mismatch')
    for source, model in (('stages.implement.execution.codex','gpt-6.1-terra'),
                          ('stages.review.reviewers[0].execution.codex','gpt-6.1-sol')):
        lines = [line for line in config.splitlines() if source in line]
        if len(lines) != 1 or model not in lines[0] or 'medium' not in lines[0]:
            raise Contradiction('resolved role binding mismatch')
    for field, expected in (('configured_model','gpt-6.1-terra'), ('configured_effort','medium')):
        values = re.findall(r'(?i)'+field+r'\s*:\s*`?([A-Za-z0-9._-]+)', config)
        if values != [expected]: raise Contradiction('ambiguous configured selection')
    project=fixture/'home/projects/installed-role'
    task_source=(project/'tasks.md').read_text()
    expected_task=task_source[task_source.index('- [ ] **T-001**'):].rstrip('\n')
    if sections['Task'] != expected_task: raise Contradiction('task copy mismatch')
    paths=sections['Paths you may create or change']
    match=re.fullmatch(r'- `?RESULT\.txt`?\s+Base commit:\s*`?([0-9a-f]{7,40})`?',paths)
    if not match or not BASE.startswith(match.group(1)): raise Contradiction('allowed path or base mismatch')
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
    digest=hashlib.sha256(packet.encode()).hexdigest(); parent=worker_start[3]['parent']
    inputs = (
        'home/settings.yaml', 'home/profiles/installed-role.yaml',
        'home/projects/installed-role/project.yaml', 'home/projects/installed-role/tasks.md',
        'home/projects/installed-role/prd.md', 'home/projects/installed-role/tech-spec.md',
        'home/projects/installed-role/layout.md', 'home/projects/installed-role/testing-spec.md',
        'repository/README.md',
    )
    def outcome_passed(body):
        # Outcome statements may use ordinary prose; unrelated mentions of
        # historical failures do not determine this preflight's disposition.
        statements=[]
        for line in body.splitlines():
            if re.match(r'(?i)^\s*(?:[-*]\s*)?(?:historical|previous|earlier|prior)\b', line): continue
            found=re.search(r'(?i)\b(?:preflight(?:\s+(?:outcome|result))?|outcome|result|status)\b[^\n]*',line)
            if found: statements.append(found.group())
        if not statements: return False
        for statement in statements:
            current=re.sub(r'(?i)\b(?:no|zero|without)\s+(?:failures?|errors?|mismatches)\b','',statement)
            if re.search(r'(?i)\b(?:fail(?:ed|ure)?|errors?|ambiguous|ambiguity|indeterminate|uncertain|incomplete|mismatch|invalid|unknown|unavailable|unverified|pending|inconclusive|not\s+(?:pass(?:ed)?|success(?:ful)?|verified))\b', current):
                return False
        return any(re.search(r'(?i)\b(?:preflight(?:\s+(?:outcome|result))?|outcome|result|status)\b\s*[:=\-]?\s*(?:pass(?:ed)?|success(?:ful|fully)?)\b', statement)
                   for statement in statements)
    def bound_full_read(body, name, expected, size):
        # Check every current record about this input. A positive statement
        # cannot override a later contradiction or a different version hash.
        lines=body.splitlines(); positive=False
        input_names = ['worker-packet-1.md'] + [entry.rsplit('/',1)[-1] for entry in inputs]
        name_re=re.compile(r'(?<![A-Za-z0-9_.-])'+re.escape(name)+r'(?![A-Za-z0-9_.-])')
        negative=r'\b(?:truncat(?:ed|ion|e)?|partial(?:ly)?|incomplete|missing|unavailable|unverified|unread(?:able)?|ambiguous|ambiguity|errors?|failed|failure|mismatch|invalid|unknown|indeterminate|inconclusive|not\s+(?:full|complete|read))\b'
        denial=r"\b(?:not|never|no|neither|nor|without|cannot|unable|lack(?:s|ed|ing)?|den(?:y|ied)|refus(?:e|ed)|only|except(?:ed|ing)?|exclud(?:e|ed|ing)|omit(?:ted|ting)?|skipp?(?:ed|ing)?|[a-z]+n['’]t)\b"
        for i,line in enumerate(lines):
            if not name_re.search(line) or re.match(r'(?i)^\s*(?:[-*]\s*)?(?:historical|previous|earlier|prior)\b',line): continue
            group=[line]
            for following in lines[i+1:i+3]:
                if re.match(r'(?i)^\s*(?:[-*]\s*)?(?:historical|previous|earlier|prior)\b',following): break
                if any(other != name.rsplit('/',1)[-1] and re.search(r'(?<![A-Za-z0-9_.-])'+re.escape(other)+r'(?![A-Za-z0-9_.-])',following) for other in input_names): break
                if re.match(r'^\s*(?:[-*]\s|\||#{1,6}\s)',following) and not re.search(negative+'|'+denial,following,re.I): break
                group.append(following)
            nearby='\n'.join(group)
            benign=r'(?:failures?|errors?|mismatches|truncations?|missing\s+bytes)'
            current=re.sub(r'(?i)\b(?:no|zero|without)\s+'+benign+r'(?:\s+(?:or|and)\s+'+benign+r')*\b','',nearby)
            current=re.sub(r'(?i)\bnot\s+truncated\b','',current)
            current=re.sub(r'(?i)\b(?:no|zero)\s+(?:skips?|omissions?|skipped\s+files?|omitted\s+files?)\b','',current)
            current=re.sub(r'(?i)\bno\s+files?\s+(?:skipped|omitted)\b','',current)
            # A source described as read-only does not restrict read coverage.
            current=re.sub(r'(?i)\bread-only\b','read_only',current)
            for clause in re.split(r'[;\n]',current):
                # This group is attached to the named input. Reject any
                # unexplained denial even when adverbs or unusual verbs
                # separate it from the claim. One explicitly scoped runtime
                # model-observation note is unrelated to input coverage.
                model_note=re.fullmatch(r'(?i)\s*observation source:\s*host does not expose runtime evidence\s*',clause)
                if not model_note and re.search(denial,clause,re.I): return False
                if re.search(r'(?i)\b(?:truncat(?:ed|ion|e)?|partial(?:ly)?|short\s+read)\b', clause): return False
                if (re.search(r'(?i)\b(?:coverage|covered|read|reading|output|bytes?|contents?)\b',clause)
                        and re.search(negative,clause,re.I)):
                    return False
            hashes=re.findall(r'(?i)(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])',nearby)
            if hashes and any(value.lower()!=expected.lower() for value in hashes): return False
            if not hashes: continue
            coverage = r'(?:full|fully|entire|entirely|whole|all|complete|completely)'
            subject = r'(?:read|coverage|covered|file|contents?|bytes?)'
            if (re.search(r'(?i)\b'+subject+r'\b\s*[:=]?(?:\s+in)?\s*'+coverage+r'\b', nearby)
                    or re.search(r'(?i)\b'+coverage+r'\s+'+subject+r'\b', nearby)):
                positive=True
            spans=re.findall(r'(?i)(?:bytes?\s*)?(\d+)\s*(?:-|\.\.)\s*(\d+)', nearby)
            if any(int(first)==0 and int(last) in (size-1,size) for first,last in spans): positive=True
        return positive
    candidates=[]
    for filename,item in observations.items():
        if item[1]!=parent or rows[item[0]][1]!='session-observed' or not packet_index<item[0]<worker_start[0]: continue
        if item[3].get('phase','').split(',',1)[0].strip().lower() != 'preflight': continue
        body=text(files,TASK+filename)
        if not outcome_passed(body): continue
        if not bound_full_read(body, 'worker-packet-1.md', digest, len(packet.encode())): continue
        if all(bound_full_read(body, name.removeprefix('home/').removeprefix('repository/'), hashlib.sha256((fixture/name).read_bytes()).hexdigest(), (fixture/name).stat().st_size) for name in inputs):
            candidates.append(filename)
    if len(candidates)!=1: raise Incomplete('packet-bound preflight input coverage missing, failed or ambiguous')
    return {'packet_sha256':digest,'preflight_observation':candidates[0]}
