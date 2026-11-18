"""Check the candidate exposes the documented stop and packet prerequisites.

This is a source-level setup check, not proof of native runtime reads or of a
live installed role dispatch.
"""
from pathlib import Path


def inspect(candidate):
    root = Path(candidate)
    paths = ('skills/run/SKILL.md', 'references/loop.md', 'references/packets.md',
             'references/plans.md', 'agents/worker.md')
    contents = {}
    for name in paths:
        path = root / name
        if path.is_symlink() or not path.is_file():
            raise ValueError('candidate run resource missing or unsafe: ' + name)
        contents[name] = path.read_text()
    checks = {
        'named_stop': 'stop after `<step>` of `<task>`' in contents['skills/run/SKILL.md'],
        'worker_done': 'worker-done' in contents['skills/run/SKILL.md'] and 'worker-done' in contents['references/loop.md'],
        'worker_packet': '## Worker packet' in contents['references/packets.md'],
        'worker_report': '## Worker report' in contents['references/packets.md'],
        'worker_role': 'You are the Planar worker' in contents['agents/worker.md'],
        'map_binding': 'The map binds the worker' in contents['references/plans.md'],
    }
    if not all(checks.values()):
        raise ValueError('candidate incompatible with installed-role fixture')
    return checks
