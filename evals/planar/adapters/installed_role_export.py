"""Bounded collection for the installed-role smoke fixture.

Only the single task directory and result file are transported. Native logs use
GuardedDocker's existing separate log filter. This is a collection primitive,
not a live admission or grading decision.
"""
from __future__ import annotations
import io
import re
import tarfile
from pathlib import Path
from safe_export import MAX_ARCHIVE, MAX_FILE, MAX_FILES, select_archive, write_tree

TASK = '/workspace/home/projects/installed-role/tasks/T-001'
RESULT = '/workspace/repository/RESULT.txt'
TASK_FILE = re.compile(r'(?:record|worker-packet-1|worker-report-1|preflight-worker-1|session-[A-Za-z0-9_-]+-[1-9][0-9]*)\.md\Z')


def select_task(data):
    if len(data) > MAX_ARCHIVE: raise ValueError('task archive exceeds bound')
    files = {}
    root_seen = False
    total = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as archive:
        for member in archive:
            name = member.name
            if name in ('.', './') and member.isdir() and not root_seen:
                root_seen = True
                continue
            if name.startswith('./'): name = name[2:]
            if (not TASK_FILE.fullmatch(name) or not member.isfile() or name in files
                    or member.size > MAX_FILE or len(files) >= MAX_FILES):
                raise ValueError('invalid task evidence entry')
            total += member.size
            if total > MAX_ARCHIVE: raise ValueError('expanded task archive exceeds bound')
            reader = archive.extractfile(member)
            if reader is None: raise ValueError('unreadable task evidence')
            content = reader.read(MAX_FILE + 1)
            if len(content) != member.size: raise ValueError('invalid task evidence length')
            files[name] = content
    required = {'record.md', 'worker-packet-1.md', 'worker-report-1.md'}
    if not required <= files.keys(): raise ValueError('required task evidence missing')
    return files


CLAUDE_SLUG = r'-[A-Za-z0-9-]+'
CLAUDE_ID = r'[A-Za-z0-9_-]+'
CLAUDE_DIRECTORY = re.compile(CLAUDE_SLUG + '(?:/' + CLAUDE_ID + r'(?:/(?:subagents|tool-results))?)?\Z')
CLAUDE_FILE = re.compile(CLAUDE_SLUG + '/(?:' + CLAUDE_ID + r'\.jsonl|' + CLAUDE_ID + r'/subagents/agent-' + CLAUDE_ID + r'\.jsonl|' + CLAUDE_ID + r'/subagents/agent-' + CLAUDE_ID + r'\.meta\.json|' + CLAUDE_ID + r'/tool-results/' + CLAUDE_ID + r'\.txt)\Z')


def select_claude_logs(data):
    """Select only the session tree of /logs/agent/sessions/projects.

    Names come back under sessions/projects/. Configuration, plugin caches,
    credentials, links, special files and anything unlisted are refused.
    """
    if len(data) > MAX_ARCHIVE: raise ValueError('log archive exceeds bound')
    files = {}
    total = 0
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:*') as archive:
        for member in archive:
            name = member.name
            while name.startswith('./'): name = name[2:]
            name = name.rstrip('/') if member.isdir() else name
            if name in ('', '.') and member.isdir(): continue
            shown = repr(name)
            if any(part in ('', '.', '..') for part in name.split('/')): raise ValueError('unsafe log path: ' + shown)
            if member.isdir():
                if not CLAUDE_DIRECTORY.fullmatch(name): raise ValueError('unexpected Claude log directory: ' + shown)
                continue
            if not member.isfile(): raise ValueError('Claude log entry is not a regular file: ' + shown)
            if not CLAUDE_FILE.fullmatch(name): raise ValueError('unlisted Claude log name: ' + shown)
            if 'sessions/projects/' + name in files: raise ValueError('duplicate Claude log entry: ' + shown)
            if member.size > MAX_FILE: raise ValueError('Claude log entry exceeds the size bound: ' + shown)
            if len(files) >= MAX_FILES: raise ValueError('Claude log entry count bound reached at: ' + shown)
            total += member.size
            if total > MAX_ARCHIVE: raise ValueError('expanded log archive exceeds bound at: ' + shown)
            reader = archive.extractfile(member)
            if reader is None: raise ValueError('unreadable Claude log: ' + shown)
            content = reader.read(MAX_FILE + 1)
            if len(content) != member.size: raise ValueError('invalid Claude log length: ' + shown)
            files['sessions/projects/' + name] = content
    return files


async def collect(environment, target):
    task = select_task(await environment._archive(TASK + '/.'))
    result = select_archive(await environment._archive(RESULT), {'RESULT.txt'})
    if set(result) != {'RESULT.txt'}: raise ValueError('result evidence missing')
    if len(result['RESULT.txt']) > 2: raise ValueError('result evidence exceeds bound')
    evidence = {'task/' + name: data for name, data in task.items()}
    evidence['repository/RESULT.txt'] = result['RESULT.txt']
    write_tree(Path(target), evidence)


async def fixture_snapshot(environment, manifest):
    """Collect exactly the declared fixture files, never a home or Git tree."""
    import hashlib
    import json
    data = json.loads(Path(manifest).read_text())
    entries = data.get('files')
    if not isinstance(entries, dict) or not entries: raise ValueError('fixture manifest missing')
    selected = {}
    for name, expected in sorted(entries.items()):
        if (not isinstance(name, str) or not (name.startswith('home/') or name.startswith('repository/'))
                or any(part in ('', '.', '..') for part in name.split('/'))):
            raise ValueError('invalid fixture path')
        leaf = name.rsplit('/', 1)[-1]
        archive = await environment._archive('/workspace/' + name)
        content = select_archive(archive, {leaf})
        if set(content) != {leaf} or hashlib.sha256(content[leaf]).hexdigest() != expected:
            raise ValueError('fixture snapshot differs from baseline')
        selected[name] = content[leaf]
    return selected
