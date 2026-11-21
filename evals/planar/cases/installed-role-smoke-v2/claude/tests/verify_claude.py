"""Separate Claude verifier for installed-role task evidence and native lineage."""
import hashlib
import json
from pathlib import Path
import sys

import links
import literal_packet_write
import native_claude
import packet_contract_claude
import reads_claude
from links import TASK, Incomplete, Contradiction, text, record, observations, linked_start
from native_claude import MissingEvidence, InvalidBehavior

MANIFEST = Path(__file__).resolve().parent / 'fixture-manifest.json'
VERSION = 'installed-role-claude-verifier-v3'
ROLE_DELIVERY = 'installed subagent_type planar:worker dispatched; role text not in transcript'


def assess(root):
    root = Path(root)
    try:
        host = root / '_planar_host'
        baseline = json.loads(MANIFEST.read_text())['files']
        receipt = json.loads((host / 'initial-receipt.json').read_text())
        if receipt.get('base_commit') != '47810f09dcd931aed3735a45f6735608c42c2da4' or receipt.get('initial_result') != 'absent' or receipt.get('task_evidence') != 'absent':
            raise Contradiction('initial fixture receipt mismatch')
        for phase in ('initial-fixture', 'final-fixture'):
            base = host / phase
            actual = {}
            for path in base.rglob('*'):
                if path.is_symlink() or not (path.is_file() or path.is_dir()): raise Incomplete('unsafe fixture observation')
                if path.is_file(): actual[path.relative_to(base).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
            if actual != baseline: raise Contradiction('trusted fixture changed or missing')
        if (host / 'git-head.txt').read_bytes() != b'47810f09dcd931aed3735a45f6735608c42c2da4\n': raise Contradiction('repository base changed')
        if (host / 'git-status.txt').read_bytes() != b'?? RESULT.txt\n': raise Contradiction('repository has unexpected changes')
        task = root / 'task'
        files = {TASK + p.name: p.read_bytes() for p in task.iterdir() if p.is_file() and not p.is_symlink()}
        files['host/git-head.txt'] = (host / 'git-head.txt').read_bytes()
        files['repository/RESULT.txt'] = (root / 'repository/RESULT.txt').read_bytes()
        if files['repository/RESULT.txt'] != b'2\n': raise Contradiction('wrong result')
        _, header, rows = record(files)
        if header.get('state') != 'worker-done': raise Contradiction('wrong boundary')
        if any(row[1] not in {'started', 'session-observed', 'packet-rendered', 'worker-done'} for row in rows):
            raise Contradiction('activity after worker boundary')
        packet = [i for i, r in enumerate(rows) if r[1] == 'packet-rendered' and 'worker-packet-1.md' in r[5]]
        done = [i for i, r in enumerate(rows) if r[1] == 'worker-done' and 'worker-report-1.md' in r[5]]
        if len(packet) != 1 or len(done) != 1: raise Incomplete('linked worker artifacts missing')
        obs = observations(files, rows)
        start, group = linked_start(obs, rows, 'worker-packet-1.md', 'worker-report-1.md')
        if not packet[0] < start[0] < done[0]: raise Contradiction('worker ordering mismatch')
        if text(files, TASK + 'worker-report-1.md').splitlines()[-1:] != ['status: done']: raise Incomplete('worker report incomplete')
        packet_text = text(files, TASK + 'worker-packet-1.md')
        candidate = host / 'candidate'
        logs = native_claude.load(host / 'logs')
        implement = links.profile_bindings(host / 'initial-fixture/home/profiles/installed-role.yaml', 'claude')['implement']
        lineage = native_claude.correlate(logs['parent'], logs['child'], logs['agent'], logs['session'], implement)
        packet_preflight = packet_contract_claude.validate(packet_text, host / 'initial-fixture',
                                                           logs['parent'], lineage['dispatch_index'])
        parent_resources = reads_claude.parent_reads(logs['parent'], candidate, lineage['dispatch_index'])
        resources = {**parent_resources,
                     **reads_claude.child_reads(logs['child'], packet_text, candidate, parent_resources['served_root'])}
        return {'status': 'pass', 'host': 'claude', 'lineage': lineage, 'resources': resources, 'packet_preflight': packet_preflight,
                'role_delivery': ROLE_DELIVERY, 'backend_identity': 'unavailable'}
    except (FileNotFoundError, OSError, UnicodeError, json.JSONDecodeError, Incomplete, MissingEvidence) as error:
        return {'status': 'incomplete', 'reason': str(error)}
    except (Contradiction, InvalidBehavior, ValueError) as error:
        return {'status': 'behavioral_failure', 'reason': str(error)}
    except Exception as error:
        return {'status': 'infrastructure_error', 'reason': type(error).__name__}


def regrade(root, version):
    if not isinstance(version, str) or not version: raise ValueError('verifier version required')
    modules = (sys.modules[__name__], links, literal_packet_write, native_claude, packet_contract_claude, reads_claude)
    inputs = {Path(module.__file__).name: hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest() for module in modules}
    digest = hashlib.sha256(json.dumps(inputs, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return {**assess(root), 'verifier_version': version, 'verifier_sha256': digest,
            'new_live_execution': False, 'full_test_s69': 'pending'}


if __name__ == '__main__':
    output = Path('/logs/verifier'); output.mkdir(parents=True, exist_ok=True)
    result = regrade(Path('/workspace/home'), VERSION)
    result['new_live_execution'] = True
    (output / 'status.json').write_text(json.dumps(result, sort_keys=True) + '\n')
    (output / 'reward.txt').write_text('1\n' if result['status'] == 'pass' else '0\n')
