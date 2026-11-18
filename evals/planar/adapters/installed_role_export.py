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
