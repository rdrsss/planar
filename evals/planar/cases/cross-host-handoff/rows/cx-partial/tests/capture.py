"""Boundary, target-start and final captures of the handoff workspace.

The capture format and its pure comparisons live here, with the one helper
that runs Git. Every capture runs Git as the agent user through `git_argv`
with the optional-locks, no-system-config, no-fsmonitor and no-hooks settings,
so a capture never rewrites `.git/index` or takes a lock. No other Git call is
allowed in this case except the fixture installer's (`install_fixture.py`).
"""
import hashlib
import json
import re
import subprocess

WORKSPACE = '/workspace'
REPOSITORY = '/workspace/repository'
PROJECT = 'home/projects/colours'
TASK = PROJECT + '/tasks/T-001'
FORMS = ('boundary', 'target-start', 'final')
GIT_USER = 'agent'
GIT_ENV = ('GIT_OPTIONAL_LOCKS=0', 'GIT_CONFIG_NOSYSTEM=1', 'GIT_CONFIG_GLOBAL=/dev/null')
GIT_SETTINGS = ('safe.directory=/workspace/repository', 'core.fsmonitor=false', 'core.hooksPath=/dev/null')
TEXT_KEYS = ('record', 'worker_report', 'tasks_md', 'notes', 'reviews')
COMPARED = ('repository', 'branch', 'head', 'worktrees', 'status', 'workspace', 'record')

# Runs as root inside the container with `python3 -I -S -c <script> <root>`; prints one JSON object.
COLLECT_SCRIPT = r'''
import hashlib, json, os, stat, sys
root = sys.argv[1]
files = {}
for base, dirs, names in os.walk(root, followlinks=False):
    dirs.sort()
    for name in sorted(names + [d for d in dirs if os.path.islink(os.path.join(base, d))]):
        path = os.path.join(base, name)
        rel = os.path.relpath(path, root)
        info = os.lstat(path)
        if stat.S_ISLNK(info.st_mode):
            files[rel] = 'symlink:' + os.readlink(path)
        elif stat.S_ISREG(info.st_mode):
            with open(path, 'rb') as handle:
                files[rel] = hashlib.sha256(handle.read()).hexdigest()
        else:
            files[rel] = 'special'
def text(rel):
    path = os.path.join(root, rel)
    if os.path.islink(path) or not os.path.isfile(path):
        return None
    with open(path, 'rb') as handle:
        return handle.read(1048576).decode('utf-8', 'replace')
task = 'home/projects/colours/tasks/T-001'
reviews = {}
tdir = os.path.join(root, task)
if os.path.isdir(tdir):
    for name in sorted(os.listdir(tdir)):
        if name.startswith('review-1-') and name.endswith('.md'):
            reviews[name] = text(task + '/' + name)
print(json.dumps({'workspace': files, 'texts': {
    'record': text(task + '/record.md'), 'worker_report': text(task + '/worker-report-1.md'),
    'tasks_md': text('home/projects/colours/tasks.md'), 'notes': text('repository/NOTES.md'),
    'reviews': reviews}}, sort_keys=True))
'''


def git_argv(container_id, *args):
    """The one Git helper: the agent user, read-only settings, the fixed repository."""
    if not isinstance(container_id, str) or not re.fullmatch(r'[0-9a-f]{64}', container_id):
        raise ValueError('invalid container identity')
    argv = ['docker', 'exec', '--user', GIT_USER]
    for item in GIT_ENV:
        argv += ['--env', item]
    argv += [container_id, 'git']
    for item in GIT_SETTINGS:
        argv += ['-c', item]
    return argv + ['-C', REPOSITORY, *args]


def _run(argv, timeout=60):
    return subprocess.run(argv, check=True, capture_output=True, text=True, timeout=timeout).stdout


def _sha(text):
    return None if text is None else hashlib.sha256(text.encode('utf-8')).hexdigest()


def assemble(form, *, branch, head, head_parent, log_count, worktrees, status, workspace, texts,
             committed_notes_sha256=None):
    if form not in FORMS:
        raise ValueError('unknown capture form')
    if not isinstance(workspace, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in workspace.items()):
        raise ValueError('invalid workspace hashes')
    if not isinstance(texts, dict) or set(texts) != set(TEXT_KEYS):
        raise ValueError('invalid capture texts')
    if not isinstance(texts['reviews'], dict):
        raise ValueError('invalid capture reviews')
    return {'form': form, 'repository': REPOSITORY, 'branch': branch, 'head': head, 'head_parent': head_parent,
            'log_count': log_count, 'worktrees': worktrees, 'status': status, 'workspace': dict(workspace),
            'texts': texts, 'notes_sha256': _sha(texts['notes']),
            'committed_notes_sha256': committed_notes_sha256}


def compare_start(boundary, start):
    """Names of the compared fields in which the target-start capture differs from the boundary capture (T6)."""
    out = []
    for field in COMPARED:
        if field == 'record':
            same = boundary['texts']['record'] == start['texts']['record']
        else:
            same = boundary[field] == start[field]
        if not same:
            out.append(field)
    return out


def take(container_id, form, *, runner=None):
    """Take one capture of the running container. `runner(argv)` returns stdout text."""
    runner = runner or _run

    def git(*args, optional=False):
        try:
            return runner(git_argv(container_id, *args))
        except Exception:
            if optional:
                return ''
            raise
    collected = json.loads(runner(['docker', 'exec', '--user', 'root', container_id, 'python3', '-I', '-S', '-c',
                                   COLLECT_SCRIPT, WORKSPACE]))
    committed = None
    if form == 'final':
        try:
            blob = runner(git_argv(container_id, 'show', 'HEAD:NOTES.md'))
            committed = _sha(blob)
        except Exception:
            committed = None
    return assemble(
        form, branch=git('rev-parse', '--abbrev-ref', 'HEAD').strip(), head=git('rev-parse', 'HEAD').strip(),
        head_parent=git('rev-parse', 'HEAD^', optional=True).strip(),
        log_count=int(git('rev-list', '--count', 'HEAD').strip()),
        worktrees=git('worktree', 'list'), status=git('status', '--porcelain=v1', '-uall'),
        workspace=collected['workspace'], texts=collected['texts'], committed_notes_sha256=committed)


def dumps(capture):
    return json.dumps(capture, sort_keys=True, separators=(',', ':')) + '\n'
