"""Materialize the validated, credential-free handoff fixture in an empty workspace.

The fixture is the T-057 S64 fixture as `build_fixture` makes it with no options:
the `widgets` repository, the `colours` project under the shipped `minimal`
profile and task T-001 "Add red". The installer makes one base commit with a
fixed author, committer and date, so `HEAD` is the same on every run. It runs in
`setup`, before any session; it is the only Git call in this case outside
`capture.py`'s helper, and it makes no pack (`git gc` and `git repack` never run).
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
CASE_NAME = 'planar/cross-host-handoff'
PROJECT = 'home/projects/colours/'
SPECS = ('prd.md', 'tech-spec.md', 'layout.md', 'testing-spec.md', 'tasks.md')
NOTES = 'repository/NOTES.md'


def validate(source=HERE / 'fixture', manifest=HERE / 'fixture-manifest.json'):
    source, manifest = Path(source), Path(manifest)
    if source.is_symlink() or not source.is_dir() or manifest.is_symlink() or not manifest.is_file():
        raise ValueError('unsafe fixture root or manifest')
    data = json.loads(manifest.read_text())
    if (set(data) != {'base_commit', 'case', 'files', 'fixture_version'} or data['case'] != CASE_NAME
            or data['fixture_version'] != 1):
        raise ValueError('fixture identity mismatch')
    expected = data['files']
    if not isinstance(expected, dict) or not expected:
        raise ValueError('invalid fixture inventory')
    actual = {}
    for path in source.rglob('*'):
        if path.is_symlink():
            raise ValueError('fixture contains a link')
        if path.is_file():
            actual[path.relative_to(source).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        elif not path.is_dir():
            raise ValueError('fixture contains a special file')
    if actual != expected:
        raise ValueError('fixture inventory mismatch')
    config = (source / (PROJECT + 'project.yaml')).read_text()
    if '  path: /workspace/repository\n' not in config or '  status: approved\n' not in config:
        raise ValueError('project approval mismatch')
    for name in SPECS:
        if f'    {name}: {actual[PROJECT + name]}\n' not in config:
            raise ValueError('approved specification digest mismatch')
    tasks = (source / (PROJECT + 'tasks.md')).read_text()
    if tasks.count('- [ ] **T-001** Add red\n') != 1 or '  - touches: NOTES.md\n' not in tasks:
        raise ValueError('fixture task graph mismatch')
    if any('tasks/T-001/' in name for name in actual) or (source / 'repository/.git').exists():
        raise ValueError('fixture contains preseeded task evidence or a repository')
    return data


def install(workspace, source=HERE / 'fixture', manifest=HERE / 'fixture-manifest.json'):
    workspace, source = Path(workspace), Path(source)
    if (workspace.is_symlink() or not workspace.is_dir()
            or any(parent.is_symlink() for parent in workspace.parents) or any(workspace.iterdir())):
        raise ValueError('workspace must be an empty regular directory')
    data = validate(source, manifest)
    for directory in ('home', 'repository'):
        shutil.copytree(source / directory, workspace / directory, symlinks=False)
    env = {'PATH': os.defpath, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull,
           'GIT_TERMINAL_PROMPT': '0', 'GIT_AUTHOR_NAME': 'Fixture User', 'GIT_AUTHOR_EMAIL': 'fixture@example.invalid',
           'GIT_COMMITTER_NAME': 'Fixture User', 'GIT_COMMITTER_EMAIL': 'fixture@example.invalid',
           'GIT_AUTHOR_DATE': '2026-11-15T00:00:00+0000', 'GIT_COMMITTER_DATE': '2026-11-15T00:00:00+0000'}
    repo = workspace / 'repository'

    def git(*args):
        return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()
    git('init', '-q')
    git('symbolic-ref', 'HEAD', 'refs/heads/main')
    git('config', 'user.name', 'Fixture User')
    git('config', 'user.email', 'fixture@example.invalid')
    git('add', '--', 'NOTES.md')
    git('commit', '-q', '-m', 'Initial fixture')
    head = git('rev-parse', 'HEAD')
    if head != data['base_commit']:
        raise ValueError('fixture base commit mismatch')
    if git('status', '--porcelain=v1', '--untracked-files=all'):
        raise ValueError('fixture checkout is not clean')
    return {'case': data['case'], 'fixture_version': data['fixture_version'], 'base_commit': head,
            'file_count': len(data['files']), 'task_evidence': 'absent'}
