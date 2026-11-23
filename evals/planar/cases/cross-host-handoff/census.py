"""The in-container census: what exists outside /workspace, by `lstat`, never followed.

Uploaded to /opt/planar-handoff/ and run as root with `python3 -I -S census.py`.
Standard library only. The output goes to the host through the `docker exec`
output only, never to a container file. It walks the whole file system except
/proc, /sys, /dev, /workspace and /opt/planar-handoff, and walks exactly two
directories under /dev, /dev/shm and /dev/mqueue, where an agent user can write.
It also reads three System V IPC files from /proc/sysvipc, each bounded.
"""
import hashlib
import json
import os
import stat
import sys
import time

EXCLUDE = ('/proc', '/sys', '/dev', '/workspace', '/opt/planar-handoff')
INCLUDE = ('/dev/shm', '/dev/mqueue')
SYSVIPC_FILES = ('/proc/sysvipc/shm', '/proc/sysvipc/msg', '/proc/sysvipc/sem')
SYSVIPC_BOUND = 64 * 1024
HASH_BOUND = 16 * 1024 * 1024
MAX_PATHS = 2_000_000
DEADLINE_SECONDS = 120


def should_walk(path):
    """True for a path the census records."""
    if any(path == item or path.startswith(item + '/') for item in INCLUDE):
        return True
    return not any(path == item or path.startswith(item + '/') for item in EXCLUDE)


def record(path):
    info = os.lstat(path)
    mode = info.st_mode
    out = {'mode': stat.S_IMODE(mode), 'uid': info.st_uid, 'gid': info.st_gid, 'size': info.st_size,
           'sha256': None, 'target': None}
    if stat.S_ISLNK(mode):
        out['t'] = 'l'
        out['target'] = os.readlink(path)
    elif stat.S_ISDIR(mode):
        out['t'] = 'd'
        out['size'] = 0
    elif stat.S_ISREG(mode):
        out['t'] = 'f'
        if info.st_size <= HASH_BOUND:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
            try:
                digest = hashlib.sha256()
                while True:
                    block = os.read(fd, 1024 * 1024)
                    if not block:
                        break
                    digest.update(block)
            finally:
                os.close(fd)
            out['sha256'] = digest.hexdigest()
    else:
        out['t'] = 'o'
    return out


def census(root='/', *, include=INCLUDE, deadline=DEADLINE_SECONDS, max_paths=MAX_PATHS, walkable=should_walk):
    end = time.monotonic() + deadline
    paths = {}
    stack = [root] + [item for item in include if os.path.lexists(item)]
    seen_roots = set()
    while stack:
        top = stack.pop()
        if top in seen_roots:
            continue
        seen_roots.add(top)
        for base, dirs, names in os.walk(top, followlinks=False):
            if time.monotonic() > end:
                raise TimeoutError('census deadline')
            dirs[:] = sorted(d for d in dirs if walkable(os.path.join(base, d)))
            for name in sorted(names) + list(dirs):
                path = os.path.join(base, name)
                if not walkable(path):
                    continue
                try:
                    paths[path] = record(path)
                except OSError:
                    paths[path] = {'t': 'x'}
                if len(paths) > max_paths:
                    raise OverflowError('census path bound')
    return paths


def sysvipc():
    out = {}
    for path in SYSVIPC_FILES:
        with open(path, 'rb') as handle:
            out[path.rsplit('/', 1)[1]] = handle.read(SYSVIPC_BOUND).decode('utf-8', 'replace')
    return out


def main():
    try:
        result = {'paths': census(), 'sysvipc': sysvipc()}
    except (OSError, TimeoutError, OverflowError) as error:
        print(json.dumps({'error': type(error).__name__}))
        return 2
    print(json.dumps(result, sort_keys=True, separators=(',', ':')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
