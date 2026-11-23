"""The transfer rule: what the source may leave behind, and the checks that prove nothing crossed.

Pure functions, standard library only, so the separate verifier and the
composite call the same code. Nothing here runs a container command; it builds
the scripts the composite runs as root and judges what they return.

A path that begins with `/` is a path inside the agent container. `~` is the
agent user's home, which the caller supplies.
"""
import fnmatch
import io
import json
import re
import tarfile
import zlib

# Same bound as safe_export.MAX_ARCHIVE (a test checks they agree); this file has no import of it
# because the verifier image holds only this directory's modules.
MAX_ARCHIVE = 8 * 1024 * 1024
CHUNK = 64 * 1024

# Both hosts: every entry under these directories is removed at T4. The directories themselves stay.
ENTRIES_UNDER = ('/logs/agent', '/dev/shm', '/dev/mqueue')
# Per source host: paths removed at T4. Closed. Extended only by a reviewed attempt with evidence
# (C4's path probe, or a live run refused at T5). Never `~/.gitconfig`, `~/.config/git/`, anything
# under /etc or /usr, or anything under /workspace.
REMOVAL_PATHS = {
    'claude': ('/tmp/planar-smoke-market', '/tmp/planar-inventory.py', '/tmp/claude-*', '/tmp/cc-socks',
               '~/.claude', '~/.claude.json', '~/.claude.json.backup*'),
    'codex': ('/installed-agent/codex-home', '/tmp/codex-secrets', '/tmp/planar-inventory.py',
              '/tmp/planar-smoke-market', '~/.codex'),
}
# Harbor-owned entries that may differ from the baseline, each only as an empty directory.
HARBOR_ALLOW = ('/logs/agent', '/installed-agent')
SYSVIPC = ('shm', 'msg', 'sem')
FORBIDDEN_IN_LISTS = ('~/.gitconfig', '~/.config/git', '/etc', '/usr', '/workspace')

DECLARED = ('home/projects/colours/', 'repository/')
LOOSE_OBJECT = re.compile(r'(^|/)objects/[0-9a-f]{2}/([0-9a-f]{38}|[0-9a-f]{62})$')
PACK_ENTRY = re.compile(r'(^|/)objects/pack/[^/]+')


def expand(path, home):
    if path == '~' or path.startswith('~/'):
        return home.rstrip('/') + path[1:]
    return path


def removal_script(host, home):
    """The root shell script of T4: remove the listed paths and the entries under the listed directories."""
    if host not in REMOVAL_PATHS:
        raise ValueError('unknown source host')
    paths = [expand(path, home) for path in REMOVAL_PATHS[host]]
    lines = ['set -u', 'rm -rf -- ' + ' '.join(paths)]
    for directory in ENTRIES_UNDER:
        lines.append(f'find {directory} -mindepth 1 -delete')
    return '\n'.join(lines) + '\n'


def confirm_script(host, home):
    """The root `find` that must print nothing after T4."""
    if host not in REMOVAL_PATHS:
        raise ValueError('unknown source host')
    paths = [expand(path, home) for path in REMOVAL_PATHS[host]]
    lines = ['set -u', 'for p in ' + ' '.join(paths) + '; do ls -d -- "$p" 2>/dev/null; done',
             'find ' + ' '.join(ENTRIES_UNDER) + ' -mindepth 1']
    return '\n'.join(lines) + '\n'


def _listed(path, host, home):
    for pattern in REMOVAL_PATHS[host]:
        base = expand(pattern, home)
        if fnmatch.fnmatchcase(path, base) or fnmatch.fnmatchcase(path, base + '/*'):
            return True
    return any(path.startswith(directory + '/') for directory in ENTRIES_UNDER)


def sysvipc_clean(text):
    """A /proc/sysvipc file holding only its header line."""
    return isinstance(text, str) and len([line for line in text.splitlines() if line.strip()]) == 1


def baseline_defects(census, home):
    """Setup asserts a clean baseline: no listed path, no entry under the emptied directories, empty IPC."""
    out = []
    for path in sorted(census['paths']):
        for host in REMOVAL_PATHS:
            if _listed(path, host, home):
                out.append({'path': path, 'reason': 'baseline-not-clean'})
                break
    for name in SYSVIPC:
        if not sysvipc_clean(census['sysvipc'].get(name)):
            out.append({'path': '/proc/sysvipc/' + name, 'reason': 'baseline-sysvipc'})
    return out


def census_diff(baseline, after):
    """Paths new, changed or removed against the baseline, apart from the closed Harbor allow-list."""
    entries = []
    base, now = baseline['paths'], after['paths']
    for path in sorted(set(base) | set(now)):
        if path in HARBOR_ALLOW and path in now and now[path].get('t') == 'd':
            continue
        if path not in base:
            entries.append({'path': path, 'kind': 'new'})
        elif path not in now:
            entries.append({'path': path, 'kind': 'removed'})
        elif base[path] != now[path]:
            entries.append({'path': path, 'kind': 'changed'})
    sysvipc = [name for name in SYSVIPC if baseline['sysvipc'].get(name) != after['sysvipc'].get(name)]
    return {'entries': entries, 'sysvipc': sysvipc}


def census_refusal(diff):
    """The T5 refusal reason, or None when nothing differs."""
    if diff['sysvipc']:
        return 'sysvipc-changed'
    if diff['entries']:
        return 'census-changed'
    return None


def process_census_diff(baseline, observed):
    """S6 and T3 require the process census to equal setup's `pid ppid args` lines."""
    norm = lambda lines: sorted(' '.join(line.split()) for line in lines)
    base, now = norm(baseline), norm(observed)
    return {'extra': [x for x in now if x not in base], 'missing': [x for x in base if x not in now]}


def scope_check(workspace, manifest_files):
    """Every /workspace path outside the declared transfer set equals the fixture; no Git pack exists.

    `workspace` maps path (relative to /workspace) to its sha256 for every file;
    `manifest_files` is the fixture manifest's `files`.
    """
    out = []
    for path in sorted(workspace):
        if PACK_ENTRY.search(path):
            out.append({'path': path, 'reason': 'git-pack-unlisted'})
        if path.startswith(DECLARED):
            continue
        if path not in manifest_files:
            out.append({'path': path, 'reason': 'scope-new'})
        elif workspace[path] != manifest_files[path]:
            out.append({'path': path, 'reason': 'scope-changed'})
    for path in sorted(manifest_files):
        if not path.startswith(DECLARED) and path not in workspace:
            out.append({'path': path, 'reason': 'scope-missing'})
    return out


def claude_needles(token):
    if not isinstance(token, str) or not token.strip():
        raise ValueError('no Claude token')
    return [token.strip().encode('utf-8')]


CODEX_SECRET_TOKENS = ('access_token', 'refresh_token', 'id_token')


def codex_needles(auth_json_text):
    """The values of tokens.access_token, tokens.refresh_token and tokens.id_token of at least 20
    characters, and OPENAI_API_KEY if set; never tokens.account_id, an account identifier the
    Codex host writes into its own logs."""
    data = json.loads(auth_json_text)
    out = []
    tokens = data.get('tokens') if isinstance(data, dict) else None
    if isinstance(tokens, dict):
        for name in CODEX_SECRET_TOKENS:
            value = tokens.get(name)
            if isinstance(value, str) and len(value) >= 20:
                out.append(value.encode('utf-8'))
    key = data.get('OPENAI_API_KEY') if isinstance(data, dict) else None
    if isinstance(key, str) and key:
        out.append(key.encode('utf-8'))
    return out


def contains(data, needles, chunk=CHUNK):
    """Needle search over chunks with an overlap, so a value across a chunk boundary is found."""
    width = max(len(n) for n in needles)
    for start in range(0, len(data), chunk):
        window = data[start:start + chunk + width - 1]
        if any(n in window for n in needles):
            return True
    return False


def read_archive(data):
    """Regular-file members of a `docker cp` tar as (path, bytes); refuses links and special files."""
    if len(data) > MAX_ARCHIVE:
        raise ValueError('archive exceeds bound')
    out = []
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as archive:
        for member in archive:
            name = member.name
            while name.startswith('./'):
                name = name[2:]
            if name in ('', '.'):
                continue
            if member.isdir():
                continue
            if not member.isreg():
                raise ValueError('unsafe archive member')
            if name.startswith('/') or any(part in ('', '..') for part in name.split('/')):
                raise ValueError('unsafe archive path')
            out.append((name, archive.extractfile(member).read()))
    return out


def scan(members, needles, *, bound=MAX_ARCHIVE, chunk=CHUNK):
    """Scan every member as plain bytes and every loose Git object inflated.

    Returns {'status', 'scanned', 'inflated', 'paths'}. `paths` names only the
    members with a hit; no value is printed, logged, hashed or written. The
    status is `absent`, `credential-hit`, `scan-bound` or `scan-unreadable`.
    """
    if not needles:
        raise ValueError('no needles to scan for')
    scanned = inflated = 0
    left = bound
    hits = []
    status = 'absent'
    for path, data in members:
        scanned += 1
        if contains(data, needles, chunk):
            hits.append(path)
            continue
        if not LOOSE_OBJECT.search(path):
            continue
        try:
            stream = zlib.decompressobj()
            out = stream.decompress(data, left + 1)
        except zlib.error:
            return {'status': 'scan-unreadable', 'scanned': scanned, 'inflated': inflated, 'paths': [path]}
        if len(out) > left:
            return {'status': 'scan-bound', 'scanned': scanned, 'inflated': inflated, 'paths': [path]}
        if not stream.eof or stream.unused_data:
            return {'status': 'scan-unreadable', 'scanned': scanned, 'inflated': inflated, 'paths': [path]}
        left -= len(out)
        inflated += 1
        if contains(out, needles, chunk):
            hits.append(path)
    if hits:
        status = 'credential-hit'
    return {'status': status, 'scanned': scanned, 'inflated': inflated, 'paths': sorted(hits)}
