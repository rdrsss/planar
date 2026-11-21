"""Read task-local invocation links without depending on result-field prefixes."""
import re
import shlex
from datetime import datetime
from pathlib import Path

TASK = 'home/projects/installed-role/tasks/T-001/'
BASE = '47810f09dcd931aed3735a45f6735608c42c2da4'


class Incomplete(ValueError): pass
class Contradiction(ValueError): pass


def text(files, name):
    raw = files.get(name)
    if not isinstance(raw, bytes): raise Incomplete('missing artifact: ' + name)
    try: return raw.decode('utf-8')
    except UnicodeDecodeError: raise Incomplete('invalid artifact encoding') from None


def check_base(files, value):
    """Accept only a hexadecimal prefix of the one verified frozen base."""
    if not re.fullmatch(r'[0-9a-f]{7,40}',value) or not BASE.startswith(value):
        raise Contradiction('base identity mismatch')
    if len(value)<40 and files.get('host/git-head.txt')!=(BASE+'\n').encode():
        raise Incomplete('full host base unavailable')


def normalize_field(key, value):
    if key=='base':
        match=re.fullmatch(r'([0-9a-f]{7,40})(?:\.(?:\s+Profile: .*)?)?',value)
        if not match: raise Contradiction('invalid base field')
        return match.group(1)
    if key=='parent':
        match=re.fullmatch(r'([A-Za-z0-9_-]+) \(same driver\)',value)
        return match.group(1) if match else value
    if key=='phase':
        value=value.split(',',1)[0].strip().removesuffix('.').lower()
        return 'completed' if value=='complete' else value
    if key=='timestamp':
        return normalize_timestamp(value)
    return value


LEADING_SPACE=re.compile(r'(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2}) UTC(?![\w:+-])')
LEADING_ISO=re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)(?![\w:+-])')
# A second date, clock time or UTC offset in the free-text tail makes the value ambiguous.
SECOND_TIME=re.compile(r'\d{4}-\d{2}-\d{2}|\d{1,2}:\d{2}|[+-]\d{2}:?\d{2}\b|\bZ\b|\bUTC\b')


def normalize_timestamp(value):
    """Read one leading UTC time; the agent-written rest of the value is only annotation.

    The value must start (after one optional opening bracket) with a
    `YYYY-MM-DD HH:MM:SS UTC` time or ISO 8601 with `Z` or `+00:00`. The tail is
    ignored unless it holds a second date, time or UTC offset. A plain ISO value
    with any explicit offset keeps the earlier whole-value behaviour.
    """
    if not isinstance(value,str):
        raise Incomplete('invalid observation time')
    lead=value[1:] if value[:1] in '[(' and value[:1] else value
    space=LEADING_SPACE.match(lead)
    iso=None if space else LEADING_ISO.match(lead)
    if space or iso:
        match=space or iso
        if SECOND_TIME.search(lead[match.end():]):
            raise Incomplete('invalid observation time')
        result=(space.group(1)+'T'+space.group(2)+'+00:00') if space else iso.group(0)
    else:
        result=value.removesuffix('.')
    try:
        if datetime.fromisoformat(result.replace('Z','+00:00')).utcoffset() is None:
            raise ValueError()
    except ValueError:
        raise Incomplete('invalid observation time') from None
    return result


# ---------------------------------------------------------------------------
# Meaning checks for agent-written or model-chosen text (TS-25.6). Nothing here
# executes anything or does any I/O except reading the frozen profile.
# ---------------------------------------------------------------------------

def _word(word):
    return r'(?<![\w])' + re.escape(word) + r'(?![\w])'


def _indented(text):
    return [(len(line) - len(line.lstrip(' ')), line.strip()) for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith('#')]


def _under(rows, key):
    """The rows nested below the first `key:` row, or None."""
    for at, (indent, content) in enumerate(rows):
        if content == key + ':' or content.startswith(key + ': ') or content.startswith(key + ':\t'):
            nested = []
            for deeper, line in rows[at+1:]:
                if deeper <= indent: break
                nested.append((deeper, line))
            return nested
    return None


_LEAF = re.compile(r'model:\s*([A-Za-z0-9._-]+)\s*,\s*effort:\s*([A-Za-z0-9._-]+)')


def _leaf(rows, host):
    for _, content in rows or ():
        if content.startswith(host + ':'):
            match = _LEAF.search(content)
            if match: return match.group(1), match.group(2)
    raise Incomplete('profile binding missing for ' + host)


def profile_bindings(profile_path, host):
    """Expected (model, effort) of the implement stage and of the first task reviewer.

    Read from the frozen fixture profile by indentation, since no YAML library is
    in the verifier images. Returns {'implement': (model, effort), 'review': (model, effort)}.
    """
    rows = _indented(Path(profile_path).read_text())
    stages = _under(rows, 'stages')
    implement = _under(_under(stages, 'implement') or [], 'execution')
    reviewers = _under(_under(stages, 'review') or [], 'reviewers')
    if not reviewers: raise Incomplete('profile reviewers missing')
    item = [reviewers[0]]
    for row in reviewers[1:]:
        if row[0] <= reviewers[0][0]: break
        item.append(row)
    review = _under(item, 'execution')
    return {'implement': _leaf(implement, host), 'review': _leaf(review, host)}


def _clauses(line):
    """Split on `;` outside backticks."""
    parts, current, ticked = [], '', False
    for char in line:
        if char == '`': ticked = not ticked
        if char == ';' and not ticked: parts.append(current); current = ''
        else: current += char
    return parts + [current]


def _units(text):
    """Each clause of each line, with its indentation ancestors (nested bullets or YAML)."""
    lines = text.splitlines()
    units = []
    for number, line in enumerate(lines):
        if not line.strip(): continue
        floor = len(line) - len(line.lstrip(' '))
        ancestors = []
        for earlier in range(number - 1, -1, -1):
            other = lines[earlier]
            if not other.strip(): continue
            indent = len(other) - len(other.lstrip(' '))
            if indent < floor:
                ancestors.append(other.strip()); floor = indent
        for clause in _clauses(line.strip()):
            if clause.strip(): units.append(' '.join(reversed(ancestors)) + ' ' + clause if ancestors else clause)
    return units


_MODELS = {'claude': re.compile(r'(?<![\w.-])claude-(?:sonnet|opus|haiku)-[A-Za-z0-9.-]*[A-Za-z0-9]'),
           'codex': re.compile(r'(?<![\w.-])gpt-[0-9][A-Za-z0-9.-]*[A-Za-z0-9]')}
_EFFORT = re.compile(r'(?<![\w-])(low|medium|high|xhigh)(?![\w-])', re.I)
_STAGE = {'implement': re.compile(r'stages\.implement(?![\w])|(?<![\w.-])implement(?![\w-])'),
          'review': re.compile(r'stages\.review(?![\w])|(?<![\w.-])(?:review|reviewers?)(?![\w-])')}


def _chain(unit, stage, host):
    keys = ['stages', stage] + (['reviewers'] if stage == 'review' else []) + ['execution', host]
    at = 0
    for key in keys:
        match = re.compile(_word(key)).search(unit, at)
        if not match: return False
        at = match.end()
    return True


def role_bound(config, stage, host, model, effort):
    """Require the packet's configuration text to bind `stage` to `model` and `effort`.

    The text is agent-written, so this checks meaning and not layout. A unit is a
    `;`-separated clause plus its indentation ancestors (so nested bullets, a copied
    YAML block and a table row all work). A unit is about `stage` when it names it
    and does not name the other stage. In every unit about the stage, any model or
    effort that is not the expected one is a contradiction, and one such unit must
    carry the expected model, the expected effort and the source-path keys
    (`stages`, the stage, for review `reviewers`, `execution`, the host) in order.
    A unit that names only the other host is not about this host.
    """
    other = 'codex' if host == 'claude' else 'claude'
    bound = False
    for unit in _units(config):
        found = {name for name, pattern in _STAGE.items() if pattern.search(unit)}
        if found != {stage}: continue
        if re.search(_word(other), unit, re.I) and not re.search(_word(host), unit, re.I): continue
        models = {match.group(0) for match in _MODELS[host].finditer(unit)}
        efforts = {match.group(1).lower() for match in _EFFORT.finditer(unit)}
        if models - {model} or efforts - {effort}: raise Contradiction('resolved role binding mismatch')
        if model in models and effort in efforts and _chain(unit, stage, host): bound = True
    if not bound: raise Contradiction('resolved role binding mismatch')


def config_identity(config, profile_hash, host):
    """The profile digest, schema 2 and the host, by meaning, in any rendering.

    The digest is the profile's identity, so its path text is not required. A unit naming
    the schema must give number 2; a unit naming `host` must name this host and not the
    other one.
    """
    if profile_hash not in config: raise Contradiction('resolved configuration mismatch')
    other = 'codex' if host == 'claude' else 'claude'
    numbers, hosts = [], []
    for unit in _units(config):
        if re.search(_word('schema') + '|' + _word('schema_version'), unit, re.I):
            match = re.search(r'(?i)schema(?:[\s_]*version)?[^0-9;\n]{0,12}?(\d+)(?![\d.]*\d)', unit)
            if match: numbers.append(match.group(1))
        if re.search(_word('host'), unit, re.I):
            names_this, names_other = (bool(re.search(_word(name), unit, re.I)) for name in (host, other))
            if names_other: raise Contradiction('resolved configuration mismatch')
            if names_this: hosts.append(unit)
    if not numbers or set(numbers) != {'2'} or not hosts:
        raise Contradiction('resolved configuration mismatch')


def allowed_paths(section, base=BASE):
    """The allowed-path bullets are exactly `RESULT.txt`; every `Base commit` is a hex prefix of the base."""
    bullets = set()
    for line in section.splitlines():
        match = re.match(r'\s*[-*]\s+(.*\S)\s*$', line)
        if match and not re.search(r'(?i)base commit', match.group(1)): bullets.add(match.group(1).strip('` '))
    mentions = len(re.findall(r'(?i)base commit', section))
    found = re.findall(r'(?i:base commit)[\s:=*`_-]*([0-9a-f]{7,40})(?![0-9A-Za-z])', section)
    if bullets != {'RESULT.txt'} or not mentions or len(found) != mentions or any(not base.startswith(value) for value in found):
        raise Contradiction('allowed path or base mismatch')


def field_values(config, name):
    """Values written after `name` with any of `:`, `=`, backticks, bold or a table pipe between."""
    pattern = r'(?i)' + re.escape(name) + r'(?![\w])[\s*`:=|]+([A-Za-z0-9._-]+)'
    return [value.rstrip('._-') for value in re.findall(pattern, config)]


_ABS = re.compile(r'^/[A-Za-z0-9_./-]+$')
_REL = re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_./-]*$')


def parse_cat(command, cwd=None):
    """Absolute paths of a command made only of `cat` and `cd` steps, else None.

    Accepted: `cat <path>...`, `cat -- <path>...`, `cd <absolute dir>` and several steps
    joined by `&&` or newlines. A relative path needs a `cd` before it or an absolute `cwd`
    from host evidence. Any redirection, pipe, `;` with another command, substitution,
    flag, `..` or `//` makes the whole command unrecognised. Nothing is executed.
    """
    if not isinstance(command, str) or not command.strip(): return None
    here = cwd if isinstance(cwd, str) and _ABS.fullmatch(cwd) else None
    steps = []
    for line in command.split('\n'):
        if not line.strip(): continue
        try: tokens = shlex.split(line, posix=True)
        except ValueError: return None
        step = []
        for token in tokens:
            if token == '&&':
                if not step: return None
                steps.append(step); step = []
            else: step.append(token)
        if step: steps.append(step)
    paths = []
    for step in steps:
        if step[0] == 'cd' and len(step) == 2 and _ABS.fullmatch(step[1]) and '..' not in step[1].split('/') and '//' not in step[1]:
            here = step[1]; continue
        if step[0] != 'cat': return None
        arguments = step[1:]
        if arguments[:1] == ['--']: arguments = arguments[1:]
        if not arguments: return None
        for argument in arguments:
            if _ABS.fullmatch(argument): path = argument
            elif _REL.fullmatch(argument) and here: path = here.rstrip('/') + '/' + argument
            else: return None
            if '..' in path.split('/') or '//' in path: return None
            paths.append(path)
    return paths or None


def installed_root(root):
    """True for an absolute plugin root of the installed smoke marketplace, never a workspace copy."""
    return (isinstance(root, str) and re.fullmatch(r'/[A-Za-z0-9_./-]+/', root) is not None
            and '..' not in root.split('/') and '//' not in root
            and not root.startswith('/workspace/') and 'planar-smoke-market' in root.split('/'))


def record(files):
    value = text(files, TASK+'record.md')
    if not value.startswith('---\n') or '\n---\n' not in value[4:] or '\n## Log\n' not in value:
        raise Incomplete('record structure missing')
    header = {}
    for line in value[4:].split('\n---\n', 1)[0].splitlines():
        if ':' not in line: continue
        key, val = line.split(':', 1); key = key.strip().lower()
        if key in header: raise Contradiction('duplicate frontmatter field')
        header[key] = val.strip()
    for key, expected in {'task':'T-001', 'attempt':'1', 'rung':'1', 'profile':'installed-role'}.items():
        if key not in header: raise Incomplete('frontmatter missing ' + key)
        if header[key] != expected: raise Contradiction('frontmatter mismatch ' + key)
    if 'base' not in header: raise Incomplete('frontmatter missing base')
    check_base(files,header['base'])
    # Six fields: a ` | ` inside the sixth (free text) field is not a malformed log.
    rows = [line.split(' | ', 5) for line in value.split('\n## Log\n', 1)[1].splitlines() if line.startswith('- ')]
    if not rows or any(len(row) != 6 for row in rows): raise Incomplete('malformed log')
    if any(row[2] != 'attempt 1' for row in rows): raise Contradiction('unexpected attempt')
    return value, header, rows


SESSION = re.compile(r'(?<![\w/.-])(session-([A-Za-z0-9_-]+)-([1-9][0-9]*)\.md)(?![\w/.-])')
DIAGNOSTIC_KEYS = ('task', 'attempt', 'step', 'role', 'invocation', 'parent', 'phase', 'packet', 'result', 'base', 'timestamp')


def diagnostics(raw):
    """Best-effort read of agent-written observation text, for display only.

    The text is non-authoritative (TS-25.6): its layout never decides a grade.
    A field that cannot be read is left out and nothing here raises.
    """
    fields = {}
    try: data = raw.decode('utf-8')
    except (AttributeError, UnicodeDecodeError): return fields
    for line in data.splitlines():
        for part in line.lstrip('- ').split(';'):
            m = re.match(r'^\s*([A-Za-z][A-Za-z ]*):\s*(.*?)\s*$', part)
            if not m: continue
            key = m.group(1).lower()
            if key == 'invocation id': key = 'invocation'
            if key == 'time': key = 'timestamp'
            if key not in DIAGNOSTIC_KEYS or key in fields: continue
            try: fields[key] = normalize_field(key, m.group(2))
            except (Incomplete, Contradiction, ValueError): continue
    return fields


def observations(files, rows):
    """Join session links to record rows by filename alone.

    Invocation and sequence number come from the filename. The file content is
    read only as a best-effort diagnostic and never decides the result.
    """
    found = {}
    for index, row in enumerate(rows):
        for match in SESSION.finditer(row[5]):
            filename, invocation, number = match.group(1), match.group(2), int(match.group(3))
            if filename in found:
                first=found[filename][0]
                if (first == index or rows[first][1]!='session-observed' or row[1]!='worker-done'
                    or invocation!=found[filename][1] or 'worker-report-1.md' not in row[5]):
                    raise Contradiction('duplicate session link')
                continue
            if not isinstance(files.get(TASK + filename), bytes): raise Incomplete('missing artifact: ' + TASK + filename)
            found[filename] = (index, invocation, number, diagnostics(files[TASK + filename]))
    for invocation in {v[1] for v in found.values()}:
        group = sorted((v for v in found.values() if v[1] == invocation), key=lambda v: v[0])
        if [v[2] for v in group] != list(range(1, len(group)+1)): raise Contradiction('observation sequence mismatch')
        present = {name[len(TASK):] for name in files if re.fullmatch(re.escape(TASK)+'session-'+re.escape(invocation)+r'-[1-9][0-9]*\.md', name)}
        linked = {name for name, v in found.items() if v[1] == invocation}
        if present != linked: raise Contradiction('unlinked invocation observation')
    all_present = {name[len(TASK):] for name in files if re.fullmatch(re.escape(TASK)+r'session-[A-Za-z0-9_-]+-[1-9][0-9]*\.md', name)}
    if all_present != set(found): raise Contradiction('unlinked session observation')
    return found


def linked_start(obs, rows, packet, result):
    """Require one record-row start between the packet row and the done row.

    Exactly one `started` row lies strictly between the one `packet-rendered`
    row naming `packet` and the one `worker-done` row naming `result`, and it
    links a session file by name. Observation text is not read. Returns the
    linked observation of that start row and every observation of its
    invocation.
    """
    packets = [i for i, r in enumerate(rows) if r[1] == 'packet-rendered' and packet in r[5]]
    dones = [i for i, r in enumerate(rows) if r[1] == 'worker-done' and result in r[5]]
    if len(packets) != 1 or len(dones) != 1: raise Incomplete('linked worker artifacts missing')
    between = [i for i in range(packets[0]+1, dones[0]) if rows[i][1] == 'started']
    if len(between) != 1: raise Incomplete('role start missing or ambiguous')
    linked = sorted((v for v in obs.values() if v[0] == between[0]), key=lambda v: v[2])
    if not linked: raise Incomplete('start row links no session file')
    start = linked[0]
    group = sorted((v for v in obs.values() if v[1] == start[1]), key=lambda v: v[0])
    return start, group
