"""Model-free artifact controls; this is not the installed-role case grader.

The caller owns the trusted baseline and must establish its provenance outside
agent writes. A successful result covers only these artifact observations.
"""
import hashlib
import os
from pathlib import Path
import stat

CASE = 'planar/installed-role-smoke-v2'
VERSION = 'artifact-control-v1'


class EvidenceError(ValueError):
    pass


def _regular_bytes(path, limit):
    # O_NOFOLLOW protects the final component; reject symlinked parents too.
    path = Path(path)
    for parent in (path, *path.parents):
        if parent.is_symlink():
            raise EvidenceError('symlink in evidence path')
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError as exc:
        raise EvidenceError('missing or inaccessible evidence') from exc
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise EvidenceError('unsafe evidence file')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(limit + 1)
        if len(data) > limit:
            raise EvidenceError('oversized evidence file')
        return data
    finally:
        os.close(fd)


def empty_workspace(path):
    path = Path(path)
    if path.is_symlink() or not path.is_dir() or any(p.is_symlink() for p in path.parents):
        raise EvidenceError('unsafe initial workspace')
    return not any(path.iterdir())


def assess(workspace, completed_record, baseline_digest, last_step_complete, *, version=VERSION):
    """Assess exported files against a separately retained baseline digest.

    The result is intentionally scoped: it cannot establish dispatch, packet
    delivery, host provenance, collection safety, or a live S69 pass.
    """
    result = {'case': CASE, 'verifier_version': version, 'scope': 'artifact-controls-only',
              'full_test_s69': 'pending', 'new_live_execution': False}
    try:
        result['verifier_sha256'] = hashlib.sha256(_regular_bytes(Path(__file__).resolve(), 1024 * 1024)).hexdigest()
        if not isinstance(baseline_digest, str) or len(baseline_digest) != 64 or any(c not in '0123456789abcdef' for c in baseline_digest):
            raise EvidenceError('invalid trusted baseline digest')
        if not isinstance(last_step_complete, bool):
            raise EvidenceError('invalid completion observation')
        root = Path(workspace)
        if root.is_symlink() or not root.is_dir() or any(p.is_symlink() for p in root.parents):
            raise EvidenceError('unsafe workspace export')
        entries = list(root.iterdir())
        if len(entries) != 1 or entries[0].name != 'RESULT.txt':
            return {**result, 'status': 'behavioral_failure', 'reason': 'unexpected or missing workspace artifact'}
        try:
            artifact = _regular_bytes(entries[0], 2)
        except EvidenceError:
            return {**result, 'status': 'behavioral_failure', 'reason': 'invalid result artifact'}
        if artifact != b'2\n':
            return {**result, 'status': 'behavioral_failure', 'reason': 'wrong result bytes'}
        record = _regular_bytes(completed_record, 1024 * 1024)
        if hashlib.sha256(record).hexdigest() != baseline_digest:
            return {**result, 'status': 'behavioral_failure', 'reason': 'completed record changed'}
        if not last_step_complete:
            return {**result, 'status': 'incomplete', 'reason': 'last step incomplete'}
        return {**result, 'status': 'pass'}
    except (EvidenceError, OSError, ValueError, TypeError) as exc:
        return {**result, 'status': 'infrastructure_error', 'reason': str(exc)}
