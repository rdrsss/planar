"""Validate the administrative fixture before copying it into an isolated trial.

The caller must keep this module, its manifest and the source outside agent
writes. Validation is model-free and does not establish a live host pass.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

CASE = Path(__file__).resolve().parent
FIXTURE = CASE / 'fixture'
MANIFEST = CASE / 'fixture-manifest.json'
SPECS = ('prd.md', 'tech-spec.md', 'layout.md', 'testing-spec.md', 'tasks.md')
PROJECT = 'home/projects/installed-role/'


def validate(source=FIXTURE, manifest=MANIFEST):
    source, manifest = Path(source), Path(manifest)
    if source.is_symlink() or not source.is_dir() or manifest.is_symlink() or not manifest.is_file():
        raise ValueError('unsafe fixture root or manifest')
    data = json.loads(manifest.read_text())
    if data.get('case') != 'planar/installed-role-smoke-v2' or data.get('fixture_version') != 1:
        raise ValueError('fixture identity mismatch')
    expected = data.get('files')
    if not isinstance(expected, dict) or not expected:
        raise ValueError('invalid fixture inventory')
    actual = {}
    for path in source.rglob('*'):
        if path.is_symlink():
            raise ValueError('fixture contains a link')
        if path.is_file():
            name = path.relative_to(source).as_posix()
            actual[name] = hashlib.sha256(path.read_bytes()).hexdigest()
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
    settings = (source / 'home/settings.yaml').read_text()
    profile = (source / 'home/profiles/installed-role.yaml').read_text()
    tasks = (source / (PROJECT + 'tasks.md')).read_text()
    if ('  mode: skill\n' not in settings or 'profile: installed-role\n' not in settings
            or '    worktree: none\n' not in settings or '    commit: none\n' not in settings
            or 'name: installed-role\n' not in profile or '    agent: worker\n' not in profile
            or 'codex: {model: gpt-6.1-terra, effort: medium}' not in profile
            or tasks.count('**T-001**') != 1 or '  - touches: RESULT.txt\n' not in tasks
            or '  - after: none\n' not in tasks):
        raise ValueError('fixture settings, profile or graph mismatch')
    if any('tasks/T-001/' in name or name.endswith('/RESULT.txt') for name in actual):
        raise ValueError('fixture contains preseeded output or task evidence')
    return {'case': data['case'], 'fixture_version': data['fixture_version'],
            'manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest(),
            'file_count': len(actual), 'initial_result': 'absent', 'task_evidence': 'absent'}
