"""Materialize the validated administrative fixture in an empty workspace."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('installed_role_fixture_check', HERE / 'fixture_check.py')
fixture_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture_check)


def install(workspace, source=HERE / 'fixture', manifest=HERE / 'fixture-manifest.json'):
    workspace, source = Path(workspace), Path(source)
    if (workspace.is_symlink() or not workspace.is_dir()
            or any(parent.is_symlink() for parent in workspace.parents) or any(workspace.iterdir())):
        raise ValueError('workspace must be an empty regular directory')
    identity = fixture_check.validate(source, manifest)
    for directory in ('home', 'repository'):
        shutil.copytree(source / directory, workspace / directory, symlinks=False)
    env = {'PATH': os.defpath, 'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': os.devnull,
           'GIT_TERMINAL_PROMPT': '0', 'GIT_AUTHOR_NAME': 'Fixture', 'GIT_AUTHOR_EMAIL': 'fixture@example.invalid',
           'GIT_COMMITTER_NAME': 'Fixture', 'GIT_COMMITTER_EMAIL': 'fixture@example.invalid',
           'GIT_AUTHOR_DATE': '2026-11-18T00:00:00+0000', 'GIT_COMMITTER_DATE': '2026-11-18T00:00:00+0000'}
    repo = workspace / 'repository'
    def git(*args):
        return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True, text=True, env=env).stdout.strip()
    git('init', '-q')
    git('add', '--', 'README.md')
    git('commit', '-q', '-m', 'Synthetic fixture base')
    if git('status', '--porcelain=v1', '--untracked-files=all') or (repo / 'RESULT.txt').exists():
        raise ValueError('fixture checkout is not clean')
    return {**identity, 'base_commit': git('rev-parse', 'HEAD')}
