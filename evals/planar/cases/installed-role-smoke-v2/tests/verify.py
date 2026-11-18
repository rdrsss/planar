"""Separate verifier for installed-role task evidence and native lineage."""
import base64
import binascii
import hashlib
import json
from pathlib import Path
from links import TASK, Incomplete, Contradiction, text, record, observations, linked_start
from native import correlate_first, MissingEvidence, InvalidBehavior
from delivery import verify_child_read
from resource_reads import verify as verify_resources
from packet_contract import validate as validate_packet


def opaque_envelope(value):
    # This is a shape observation only, not authentication or decryption.
    if not isinstance(value,str) or not value or len(value)>65536: return False
    try: data=base64.b64decode(value,altchars=b'-_',validate=True)
    except (ValueError,binascii.Error): return False
    return (base64.urlsafe_b64encode(data).decode()==value and len(data)>=73
            and data[0]==0x80 and (len(data)-57)%16==0)


def assess(root):
    root = Path(root)
    try:
        host = root / '_planar_host'
        baseline = json.loads((Path(__file__).parent / 'fixture-manifest.json').read_text())['files']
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
        if (host/'git-head.txt').read_bytes() != b'47810f09dcd931aed3735a45f6735608c42c2da4\n': raise Contradiction('repository base changed')
        if (host/'git-status.txt').read_bytes() != b'?? RESULT.txt\n': raise Contradiction('repository has unexpected changes')
        task = root / 'task'
        files = {TASK + p.name: p.read_bytes() for p in task.iterdir() if p.is_file() and not p.is_symlink()}
        files['host/git-head.txt'] = (host/'git-head.txt').read_bytes()
        files['repository/RESULT.txt'] = (root / 'repository/RESULT.txt').read_bytes()
        if files['repository/RESULT.txt'] != b'2\n': raise Contradiction('wrong result')
        _, header, rows = record(files)
        if header.get('state') != 'worker-done': raise Contradiction('wrong boundary')
        if any(row[1] not in {'started', 'session-observed', 'packet-rendered', 'worker-done'} for row in rows):
            raise Contradiction('activity after worker boundary')
        packet = [i for i,r in enumerate(rows) if r[1] == 'packet-rendered' and 'worker-packet-1.md' in r[5]]
        done = [i for i,r in enumerate(rows) if r[1] == 'worker-done' and 'worker-report-1.md' in r[5]]
        if len(packet) != 1 or len(done) != 1: raise Incomplete('linked worker artifacts missing')
        obs = observations(files, rows)
        start, group = linked_start(files, obs, rows, 'worker', 'worker-packet-1.md', 'worker-report-1.md')
        if not packet[0] < start[0] < done[0]: raise Contradiction('worker ordering mismatch')
        if text(files,TASK+'worker-report-1.md').splitlines()[-1:] != ['status: done']: raise Incomplete('worker report incomplete')
        phase = lambda item: item[3].get('phase', '').split(',', 1)[0].strip().lower()
        if phase(start) not in ('start', 'started'): raise Incomplete('worker start missing')
        if not any(phase(item) in ('accepted', 'dispatch accepted') for item in group): raise Incomplete('worker acceptance missing')
        completed = [item for item in group if phase(item) in ('completed', 'completion')]
        if len(completed) != 1 or completed[0][0] >= done[0]: raise Incomplete('worker completion missing')
        if not any(item[1] == start[3]['parent'] and item[2] == 1 and item[0] < packet[0] for item in obs.values()):
            raise Incomplete('parent invocation link missing')
        packet_text = text(files, TASK+'worker-packet-1.md')
        logs = root / '_planar_host/logs'
        rollouts = list(logs.rglob('rollout-*.jsonl'))
        if len(rollouts) != 2: raise MissingEvidence('expected parent and child rollouts')
        parsed = []
        for path in rollouts:
            if path.is_symlink() or path.stat().st_size > 4*1024*1024: raise MissingEvidence('unsafe rollout')
            parsed.append([json.loads(line) for line in path.read_text().splitlines()])
        parents = [rows for rows in parsed if any(e.get('type') == 'session_meta' and e.get('payload',{}).get('source') == 'exec' for e in rows)]
        children = [rows for rows in parsed if rows not in parents]
        if len(parents) != 1: raise MissingEvidence('parent identity missing')
        lineage = correlate_first(parents[0], children)
        packet_preflight = validate_packet(packet_text, host/'initial-fixture', files, obs, rows, packet[0], start, parents[0])
        verify_child_read(children[0], 'worker-packet-1.md', text(files,TASK+'worker-packet-1.md'), root/'_planar_host/candidate')
        resources = verify_resources(parents[0], root/'_planar_host/candidate', children[0])
        spawn_events = [e['payload'] for e in parents[0] if e.get('type') == 'response_item' and e.get('payload',{}).get('namespace') == 'collaboration' and e['payload'].get('name') == 'spawn_agent']
        if len(spawn_events) != 1: raise MissingEvidence('worker dispatch missing')
        spawn = spawn_events[0]
        role = (host/'candidate/agents/worker.md').read_text()
        if 'arguments' not in spawn:
            if not opaque_envelope(spawn.get('encrypted_content')):
                raise MissingEvidence('worker role payload unavailable')
            role_delivery = 'plaintext unavailable; native linkage and installed role read observed'
        else:
            try: args = json.loads(spawn['arguments'])
            except (TypeError, json.JSONDecodeError):
                raise Contradiction('malformed visible worker arguments') from None
            if not isinstance(args, dict) or not isinstance(args.get('message'), str): raise MissingEvidence('worker role payload missing')
            if role in args['message']:
                role_delivery = 'full candidate role observed in visible dispatch'
            elif opaque_envelope(args['message']):
                role_delivery = 'plaintext unavailable; native linkage and installed role read observed'
            else: raise Contradiction('visible worker role delivery differs from candidate')
        return {'status': 'pass', 'lineage': lineage, 'resources': resources, 'packet_preflight': packet_preflight, 'role_delivery': role_delivery, 'backend_identity': 'unavailable', 'encrypted_plaintext': 'unavailable when opaque'}
    except (FileNotFoundError, OSError, UnicodeError, json.JSONDecodeError, Incomplete, MissingEvidence) as error:
        return {'status': 'incomplete', 'reason': str(error)}
    except (Contradiction, InvalidBehavior, ValueError) as error:
        return {'status': 'behavioral_failure', 'reason': str(error)}
    except Exception as error:
        return {'status': 'infrastructure_error', 'reason': type(error).__name__}


def regrade(root, version):
    if not isinstance(version, str) or not version: raise ValueError('verifier version required')
    module_root = Path(__file__).parent
    inputs = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
              for path in sorted(module_root.glob('*.py'))}
    digest = hashlib.sha256(json.dumps(inputs, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    return {**assess(root), 'verifier_version': version, 'verifier_sha256': digest,
            'new_live_execution': False, 'full_test_s69': 'pending'}


if __name__ == '__main__':
    output = Path('/logs/verifier'); output.mkdir(parents=True, exist_ok=True)
    result = regrade(Path('/workspace/home'), 'installed-role-verifier-v1')
    result['new_live_execution'] = True
    (output/'status.json').write_text(json.dumps(result, sort_keys=True) + '\n')
    (output/'reward.txt').write_text('1\n' if result['status'] == 'pass' else '0\n')
