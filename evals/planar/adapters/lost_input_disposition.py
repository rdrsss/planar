"""Released starts whose frozen inputs are lost, and byte-exact restore of frozen read roots (TS-25.11 (b) and (c)).

A start whose release re-derives from frozen read roots, that has a resolved marker, and whose recorded frozen
copy is lost, is released only through three files, each binding only files written before it: a disposition
record (written by `write_record`), an independent gate-reviewer report that names the record's SHA-256 and
approves it, and a binding (written last by `publish` under the admission lock). `released` is the one reader
`codex_run.shared_pending` consults; every other start stays pending (fail closed).

A disposition releases the shared account only. It credits no outcome and never edits a start, launcher, gate,
resolved marker or job evidence, and it never fabricates a resolution marker.

`read_root` is the byte-exact restore lookup: a derivation whose recorded read root is missing, empty or does not
match the recorded digest reads instead the restored copy that `restore` wrote at one fixed place in the selected
eval output root. It finds that copy from the execution ID and the recorded digest alone, never from a path an
operator supplies.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import uuid

import candidate as candidate_module
import launch
from retained_b_early_evidence import read_safe, safe_path
from terminal_failure_schema import unique

RECORD_SCHEMA = 'planar-lost-input-disposition-v1'
BINDING_SCHEMA = 'planar-lost-input-binding-v1'
RESTORED_SCHEMA = 'planar-restored-input-v1'
RESTORED_DIR = 'planar-restored-inputs-v1'
LOST_DIR = 'planar-lost-inputs-v1'
EID = re.compile(r'planar-t044-[0-9a-f]{32}')
HEX = re.compile(r'[0-9a-f]{64}')
KINDS = ('case', 'candidate')
RECORD_KEYS = {'schema', 'execution_id', 'case', 'start', 'resolved', 'launcher', 'gate', 'lost_roots', 'evidence', 'written_at'}
BINDING_KEYS = {'schema', 'execution_id', 'record_path', 'record_sha256', 'review_path', 'review_sha256', 'report_path'}
ROOT_KEYS = ('field', 'path', 'digest_field', 'recorded_sha256')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode() + b'\n'


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _now():
    return datetime.now(timezone.utc).isoformat()


def _codex_run():
    experiments = str(launch.EVALS / 'planar/experiments')
    # Stays on the path for the life of the process: `codex_run.shared_pending` imports `schema2_admission` lazily from this directory.
    if experiments not in sys.path:
        sys.path.insert(0, experiments)
    import codex_run
    return codex_run


def _out():
    return launch.reviews_root().resolve(strict=True)


def restored_root():
    return _out() / RESTORED_DIR


def lost_root():
    return _out() / LOST_DIR


def launcher_id(start):
    stem = Path(start).name.removesuffix('.start.json')
    return stem if stem.startswith('planar-t044-') else 'planar-t044-' + stem


def _eid(execution_id):
    value = execution_id if str(execution_id).startswith('planar-t044-') else 'planar-t044-' + str(execution_id)
    if not EID.fullmatch(value):
        raise ValueError('invalid execution identity')
    return value


def _start_path(records, execution_id):
    eid = _eid(execution_id)
    for name in (eid, eid.removeprefix('planar-t044-')):
        path = Path(records) / (name + '.start.json')
        if path.exists() or path.is_symlink():
            return path
    raise ValueError('start record missing')


def _obj(raw):
    return json.loads(raw, object_pairs_hook=unique)


def _is_link_free(path, stop):
    """True when neither `path` nor any ancestor below `stop` is a link."""
    path, stop = Path(path), Path(stop)
    part = path
    while part != stop:
        if part.is_symlink():
            return False
        if part.parent == part:
            return False
        part = part.parent
    return True


def root_state(kind, path):
    """`(digest, refusal)` of a frozen read root: the digest is None when it cannot be computed."""
    path = Path(path)
    try:
        if path.is_symlink() or not path.is_dir():
            return None, 'root missing or not a directory'
        if kind == 'case':
            return launch.case_inventory(path), None
        if kind == 'candidate':
            return candidate_module.inventory(path)['sha256'], None
    except (OSError, ValueError) as error:
        return None, str(error)
    raise ValueError('unknown kind')


def root_digest(kind, path):
    return root_state(kind, path)[0]


def read_root(execution_id, kind, recorded, recorded_sha256):
    """The read root a derivation reads (TS-25.11 (c)): the recorded root when it matches the recorded digest,
    else the restored copy for this execution and digest when that matches, else the recorded root unchanged.
    """
    recorded = Path(recorded)
    if root_digest(kind, recorded) == recorded_sha256:
        return recorded
    try:
        out = _out()
        found = restored_root() / str(execution_id) / f'{kind}-{recorded_sha256}'
        if (HEX.fullmatch(str(recorded_sha256)) and found.is_dir() and _is_link_free(found, out)
                and root_digest(kind, found) == recorded_sha256):
            return found
    except (OSError, ValueError, RuntimeError):
        pass
    return recorded


def _fsync_dir(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _create(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    _fsync_dir(Path(path).parent)


def _mkdir(path):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('lost-input directory cannot be a link')
    path.mkdir(mode=0o700, exist_ok=True)
    if not path.is_dir():
        raise ValueError('lost-input directory unavailable')
    return path


def _copy_tree(source, target):
    source = Path(source)
    if source.is_symlink() or not source.is_dir():
        raise ValueError('retained source is not a directory')
    target.mkdir(mode=0o700)
    for path in sorted(source.rglob('*')):
        if '__pycache__' in path.parts:
            continue
        relative = path.relative_to(source)
        if path.is_symlink():
            raise ValueError('link in retained source')
        if path.is_dir():
            (target / relative).mkdir(mode=0o700, exist_ok=True)
        elif path.is_file():
            shutil.copyfile(path, target / relative)
        else:
            raise ValueError('special file in retained source')


def _extract_commit(commit, path, target):
    if not re.fullmatch(r'[0-9a-f]{40}', str(commit)):
        raise ValueError('restore commit must be a full hash')
    relative = Path(str(path))
    if not str(path) or relative.is_absolute() or '..' in relative.parts:
        raise ValueError('restore path must be repository-relative')
    result = subprocess.run(['git', 'archive', '--format=tar', f'{commit}:{relative.as_posix()}'], cwd=launch.ROOT,
                            capture_output=True, timeout=60)
    if result.returncode:
        raise ValueError('git archive refused the restore source')
    target.mkdir(mode=0o700)
    with tarfile.open(fileobj=io.BytesIO(result.stdout), mode='r:') as archive:
        archive.extractall(target, filter='data')


def restore(execution_id, kind, *, commit=None, path=None, retained=None):
    """Restore a lost frozen case or candidate copy byte-exactly into project storage (TS-25.11 (c)).

    The digest is the one the start's gate recorded, never one the caller supplies. The copy is written only after
    its digest matches, and its source is recorded beside it.
    """
    eid = _eid(execution_id)
    if kind not in KINDS:
        raise ValueError('restore kind must be case or candidate')
    if (commit is None) == (retained is None) or (commit is not None and not path) or (retained is not None and (commit or path)):
        raise ValueError('give exactly one source: commit with path, or retained')
    codex_run = _codex_run()
    with codex_run.admission_scope() as records:
        out = _out()
        start = _start_path(records, eid)
        data = _obj(read_safe(start, out))
        gate = data.get('gate_authority')
        recorded = gate.get(kind + '_sha256') if isinstance(gate, dict) else None
        if not isinstance(recorded, str) or not HEX.fullmatch(recorded):
            raise ValueError('the start records no digest for the ' + kind)
        top = restored_root()
        base = top / eid
        final = base / f'{kind}-{recorded}'
        if final.exists() or final.is_symlink():
            raise ValueError('a restored copy is already present')
        top_existed, base_existed = top.exists(), base.exists()
        _mkdir(top)
        _mkdir(base)
        staging = base / ('.staging-' + uuid.uuid4().hex)
        try:
            if commit is not None:
                _extract_commit(commit, path, staging)
                source = {'commit': commit, 'path': str(path)}
            else:
                _copy_tree(Path(retained), staging)
                source = {'retained': str(Path(retained).resolve(strict=True))}
            found = root_digest(kind, staging)
            if found != recorded:
                raise ValueError('restore source differs from the recorded digest')
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            for directory, existed in ((base, base_existed), (top, top_existed)):
                if not existed:
                    try:
                        directory.rmdir()
                    except OSError:
                        pass
            raise
        os.rename(staging, final)
        record = {'schema': RESTORED_SCHEMA, 'execution_id': eid, 'kind': kind, 'sha256': recorded, 'source': source,
                  'restored_at': _now()}
        _create(base / f'{kind}-{recorded}.source.json', canonical(record))
        return record


def _root_specs(start_data, launcher):
    pre = launcher['prerequisites']
    gate = start_data.get('gate_authority')
    gate = gate if isinstance(gate, dict) else {}
    specs = [('case_read_root', 'case', 'case_sha256', launcher.get('case_sha256')),
             ('package_read_root', 'candidate', 'candidate_sha256', launcher.get('candidate_sha256'))]
    if 'source_packet_root' in pre:
        specs.append(('source_packet_root', 'source_packet', 'source_packet_sha256', pre.get('source_packet_sha256')))
    for field, _, digest_field, recorded in specs:
        if field not in pre or not isinstance(recorded, str) or not HEX.fullmatch(recorded):
            raise ValueError('launcher records no digest for ' + field)
        if digest_field in gate and gate[digest_field] != recorded:
            raise ValueError('launcher and gate disagree on ' + digest_field)
    return [(field, kind, digest_field, recorded, pre[field]) for field, kind, digest_field, recorded in specs]


def _packet_state(path):
    path = Path(path)
    if path.is_symlink() or not path.is_dir():
        return 'root missing or not a directory'
    try:
        if not any(item.is_file() and not item.is_symlink() for item in path.rglob('*')):
            return 'root holds no regular file'
    except OSError as error:
        return str(error)
    return None


def _launcher(start, out):
    evidence = launch.jobs_root() / launcher_id(start)
    return evidence, _obj(read_safe(evidence / 'launcher.json', out))


def lost_roots(start):
    """The frozen read roots of this start that are lost, each as `{field, path, digest_field, recorded_sha256, refusal}`."""
    start = Path(start)
    out = _out()
    data = _obj(read_safe(start, out))
    _, launcher = _launcher(start, out)
    eid = launcher_id(start)
    lost = []
    for field, kind, digest_field, recorded, path in _root_specs(data, launcher):
        if kind == 'source_packet':
            refusal = _packet_state(path)
        else:
            found, refusal = root_state(kind, read_root(eid, kind, path, recorded))
            if found == recorded:
                refusal = None
            elif refusal is None:
                refusal = 'digest differs from the recorded digest'
        if refusal is not None:
            lost.append({'field': field, 'path': str(path), 'digest_field': digest_field, 'recorded_sha256': recorded, 'refusal': refusal})
    return sorted(lost, key=lambda item: item['field'])


def gate_of(start_data, evidence, resolved_marker):
    """The gate path and SHA-256 of a start, by the form its start record takes (TS-25.11 (b))."""
    out = _out()
    if 'gate_path' in start_data and 'gate_sha256' in start_data:
        path, expected = Path(start_data['gate_path']), start_data['gate_sha256']
    elif (Path(evidence) / 'retained-admission.json').is_file():
        admission = _obj(read_safe(Path(evidence) / 'retained-admission.json', out))
        path, expected = Path(admission['gate_path']), admission['gate_raw_sha256']
        if expected != start_data.get('gate_sha256'):
            raise ValueError('admission and start disagree on the gate')
    elif 'gate_raw_sha256' in start_data:
        path, expected = Path(resolved_marker['review_binding']['gate_path']), start_data['gate_raw_sha256']
    else:
        raise ValueError('the start names no gate')
    raw = read_safe(path, out)
    if digest(raw) != expected:
        raise ValueError('gate bytes differ from the start')
    return path, expected


def _files(start):
    """The start, resolved marker, launcher and gate of a start, each as `{path, sha256}`, and the start data."""
    start = Path(start)
    out = _out()
    resolved = start.with_name(start.name.replace('.start.json', '.resolved.json'))
    start_raw = read_safe(start, out)
    data = _obj(start_raw)
    resolved_raw = read_safe(resolved, out)
    evidence = launch.jobs_root() / launcher_id(start)
    launcher_path = evidence / 'launcher.json'
    launcher_raw = read_safe(launcher_path, out)
    gate_path, gate_sha = gate_of(data, evidence, _obj(resolved_raw))
    return data, {'start': {'path': str(start), 'sha256': digest(start_raw)}, 'resolved': {'path': str(resolved), 'sha256': digest(resolved_raw)},
                  'launcher': {'path': str(launcher_path), 'sha256': digest(launcher_raw)}, 'gate': {'path': str(gate_path), 'sha256': gate_sha}}


def _regular(path):
    path = Path(path)
    return path.is_file() and not path.is_symlink()


def write_record(execution_id, evidence_paths):
    """The disposition record, the first of the three files (TS-25.11 (b))."""
    eid = _eid(execution_id)
    codex_run = _codex_run()
    with codex_run.admission_scope() as records:
        out = _out()
        start = _start_path(records, eid)
        resolved = start.with_name(start.name.replace('.start.json', '.resolved.json'))
        closed = start.with_name(start.name.replace('.start.json', '.closed.json'))
        if not _regular(resolved) or closed.exists() or closed.is_symlink():
            raise ValueError('a disposition needs a resolved start that is not closed')
        if start not in codex_run.shared_pending(records):
            raise ValueError('the start is not pending')
        lost = lost_roots(start)
        if not lost:
            raise ValueError('no frozen read root is lost: the release re-derives')
        reviews = Path(launch.context().project_reviews_dir).resolve(strict=True)
        evidence = []
        for item in evidence_paths:
            path = Path(item)
            if not path.is_absolute():
                path = launch.project_dir() / path
            evidence.append({'path': str(path), 'sha256': digest(read_safe(path, reviews))})
        data, files = _files(start)
        record = {'schema': RECORD_SCHEMA, 'execution_id': eid, 'case': data.get('case'), **files, 'lost_roots': lost,
                  'evidence': evidence, 'written_at': _now()}
        target = _mkdir(lost_root()) / (start.name.removesuffix('.start.json') + '.disposition.json')
        _create(target, canonical(record))
        return {'record_path': str(target), 'record_sha256': digest(canonical(record))}


def approves(report_raw, record_sha256):
    """True when the report names exactly this record by one `disposition-record-sha256:` line and ends approve, complete."""
    try:
        lines = report_raw.decode('utf-8').split('\n')
    except UnicodeDecodeError:
        return False
    named = [match.group(1) for line in lines if (match := re.fullmatch(r'disposition-record-sha256: ([0-9a-f]{64})', line))]
    if len(named) != 1 or named[0] != record_sha256:
        return False
    tail = [line for line in lines if line.strip()][-2:]
    return tail == ['verdict: approve', 'status: complete']


def check_record(start, resolved, record_raw):
    """True only when the record is canonical, names this start and its files as they are now, and its lost roots still hold."""
    try:
        start, resolved = Path(start), Path(resolved)
        record = _obj(record_raw)
        if record_raw != canonical(record) or not isinstance(record, dict) or set(record) != RECORD_KEYS or record['schema'] != RECORD_SCHEMA:
            return False
        if record['execution_id'] != launcher_id(start):
            return False
        data, files = _files(start)
        if files['resolved']['path'] != str(resolved) or any(record[name] != files[name] for name in files):
            return False
        if record['case'] != data.get('case'):
            return False
        current = lost_roots(start)
        recorded = record['lost_roots']
        if not current or not isinstance(recorded, list) or len(current) != len(recorded):
            return False
        for now, then in zip(current, sorted(recorded, key=lambda item: item.get('field', ''))):
            if any(now[key] != then.get(key) for key in ROOT_KEYS):
                return False
        return True
    except Exception:
        return False


def _binding_path(start):
    start = Path(start)
    return start.with_name(start.name.replace('.start.json', '.lost-input.json'))


def released(start, resolved):
    """True when the start has a valid reviewed disposition binding (TS-25.11 (b)); every other case is False."""
    try:
        codex_run = _codex_run()
        start, resolved = Path(start), Path(resolved)
        records = start.parent
        binding_path = _binding_path(start)
        if not binding_path.exists() and not binding_path.is_symlink():
            return False
        if codex_run._ACTIVE_ADMISSION.get() != records.resolve():
            return False
        closed = start.with_name(start.name.replace('.start.json', '.closed.json'))
        if start.is_symlink() or resolved.is_symlink() or not resolved.is_file() or closed.exists() or closed.is_symlink():
            return False
        out = _out()
        jobs = launch.jobs_root().resolve()
        raw = read_safe(binding_path, out)
        binding = _obj(raw)
        if raw != canonical(binding) or not isinstance(binding, dict) or set(binding) != BINDING_KEYS or binding['schema'] != BINDING_SCHEMA:
            return False
        if binding['execution_id'] != launcher_id(start):
            return False
        record_path, review_path = safe_path(binding['record_path'], out), safe_path(binding['review_path'], out)
        if record_path.is_relative_to(jobs) or review_path.is_relative_to(jobs):
            return False
        record_raw, review_raw = read_safe(record_path, out), read_safe(review_path, out)
        if digest(record_raw) != binding['record_sha256'] or digest(review_raw) != binding['review_sha256']:
            return False
        return approves(review_raw, binding['record_sha256']) and check_record(start, resolved, record_raw)
    except Exception:
        return False


def publish(execution_id, report_path):
    """Copy the approving gate-reviewer report into the eval output root and write the binding, the last of the three files."""
    eid = _eid(execution_id)
    codex_run = _codex_run()
    reviews = Path(launch.context().project_reviews_dir).resolve(strict=True)
    report = Path(report_path)
    if not report.is_absolute():
        report = launch.project_dir() / report
    report = safe_path(report, reviews)
    if not (report.name.startswith('gate-') and report.name.endswith('.md')):
        raise ValueError('the report must be a gate-reviewer report in the project reviews')
    report_raw = read_safe(report, reviews)
    report_sha = digest(report_raw)
    with codex_run.admission_scope() as records:
        out = _out()
        start = _start_path(records, eid)
        resolved = start.with_name(start.name.replace('.start.json', '.resolved.json'))
        binding_path = _binding_path(start)
        if binding_path.exists() or binding_path.is_symlink():
            raise ValueError('a binding is already present')
        if start not in codex_run.shared_pending(records):
            raise ValueError('the start is not pending')
        stem = start.name.removesuffix('.start.json')
        record_path = lost_root() / (stem + '.disposition.json')
        record_raw = read_safe(record_path, out)
        if not check_record(start, resolved, record_raw):
            raise ValueError('the disposition record does not hold')
        record_sha = digest(record_raw)
        if not approves(report_raw, record_sha):
            raise ValueError('the report does not name this record and approve it')
        copy = _mkdir(lost_root()) / f'{stem}.review-{report_sha}.md'
        if copy.exists() or copy.is_symlink():
            if read_safe(copy, out) != report_raw:
                raise ValueError('a review copy with other bytes is already present')
        else:
            _create(copy, report_raw)
        if digest(read_safe(copy, out)) != report_sha:
            raise ValueError('the review copy differs from the report')
        binding = {'schema': BINDING_SCHEMA, 'execution_id': launcher_id(start), 'record_path': str(record_path), 'record_sha256': record_sha,
                   'review_path': str(copy), 'review_sha256': report_sha, 'report_path': str(report)}
        _create(binding_path, canonical(binding))
        if not released(start, resolved):
            binding_path.unlink()
            raise ValueError('the binding does not release the start')
        return binding


def census():
    """Read-only: each start's frozen read roots outside the selected storage and what each still matches."""
    codex_run = _codex_run()
    with codex_run.admission_scope() as records:
        out = _out()
        storage = launch._selected_storage()
        rows = []
        for start in sorted(Path(records).glob('*.start.json')):
            row = {'start': start.name, 'resolved': _regular(start.with_name(start.name.replace('.start.json', '.resolved.json'))),
                   'binding': _binding_path(start).exists(), 'roots': []}
            try:
                data = _obj(read_safe(start, out))
                _, launcher = _launcher(start, out)
                eid = launcher_id(start)
                for field, kind, digest_field, recorded, path in _root_specs(data, launcher):
                    if launch._is_inside(path, storage):
                        continue
                    if kind == 'source_packet':
                        matches, restored = _packet_state(path) is None, None
                    else:
                        matches = root_digest(kind, path) == recorded
                        copy = restored_root() / eid / f'{kind}-{recorded}'
                        restored = copy.is_dir() and root_digest(kind, copy) == recorded
                    row['roots'].append({'field': field, 'path': str(path), 'digest_field': digest_field, 'recorded_sha256': recorded,
                                         'matches_recorded_digest': matches, 'restored_copy_matches': restored})
            except (OSError, ValueError, KeyError, TypeError) as error:
                row['launcher'] = 'unavailable: ' + str(error)
            rows.append(row)
        return rows


def pending():
    codex_run = _codex_run()
    with codex_run.admission_scope() as records:
        return [path.name for path in codex_run.shared_pending(records)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('census')
    sub.add_parser('pending')
    one = sub.add_parser('restore')
    one.add_argument('--execution-id', required=True)
    one.add_argument('--kind', required=True, choices=KINDS)
    one.add_argument('--commit')
    one.add_argument('--path')
    one.add_argument('--retained')
    two = sub.add_parser('record')
    two.add_argument('--execution-id', required=True)
    two.add_argument('--evidence', action='append', required=True)
    three = sub.add_parser('publish')
    three.add_argument('--execution-id', required=True)
    three.add_argument('--report', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'census':
            result = census()
        elif args.command == 'pending':
            result = pending()
        elif args.command == 'restore':
            result = restore(args.execution_id, args.kind, commit=args.commit, path=args.path, retained=args.retained)
        elif args.command == 'record':
            result = write_record(args.execution_id, args.evidence)
        else:
            result = publish(args.execution_id, args.report)
    except (OSError, ValueError, KeyError, TypeError, ImportError, subprocess.SubprocessError, tarfile.TarError, BlockingIOError) as error:
        print(json.dumps({'refused': str(error)}, sort_keys=True))
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
