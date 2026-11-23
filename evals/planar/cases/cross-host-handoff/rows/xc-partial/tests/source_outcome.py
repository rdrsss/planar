"""The `declared` rule: a source step ends in the row's declared stimulus, or the trial stops.

Pure functions. A target session is spent only after `declared` is true for the
row's stimulus (S7, T1, and the source grade all use this module). Anything else
is undeclared and carries a reason: a timeout, a crash, a usage limit, any other
exception, a process left behind or a missed kill.
"""
from datetime import datetime, timezone
import json
import re

# Return codes the `docker exec` returns for a killed source session, measured in C4 for the fixed
# wrapper form under Harbor's exec: `setsid --fork --wait` returns the signal number (9, SIGKILL) and not
# 128 + 9. Three runs per host gave 9 each, and a stand-in that exits 3 through `| tee` returned 3.
# An empty tuple would leave no SIGKILL row declarable and the gate would refuse.
KILLED_RETURN_CODES = (9,)
STIMULI = {'deliberate-stop': 'stop', 'controlled-crash-sigkill': 'kill'}
NONZERO = 'NonZeroAgentExitCodeError'
USAGE_LIMIT_TYPES = ('ApiUsageLimitError', 'UsageLimitError', 'ApiQuotaError')
LIMIT_TEXT = re.compile(r'usage limit|rate limit|quota', re.I)
ALLOWED_RATE = ('allowed', 'allowed_warning')
MAX_STREAM = 8 * 1024 * 1024


def events(data):
    """JSON event lines of a native stream; non-JSON lines are ignored."""
    if isinstance(data, bytes):
        data = data.decode('utf-8', 'replace')
    out = []
    for line in (data or '')[:MAX_STREAM].splitlines():
        line = line.strip()
        if line.startswith('{'):
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                out.append(value)
    return out


def _moment(value):
    """A comparable epoch float for an ISO 8601 string or a number; None when it cannot be read.

    The sentinel `killed` and any other unreadable value give None.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
        except ValueError:
            return None
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return moment.timestamp()
    return None


def _before(event, kill_time):
    """True unless the event is provably after the kill. An unreadable time counts as not after."""
    stamp, cutoff = _moment(event.get('timestamp')), _moment(kill_time)
    return not (stamp is not None and cutoff is not None and stamp > cutoff)


def stream_check(host, data, kill_time=None):
    """Judge a source stream. With `kill_time` (a killed-session row) a success event is not required.

    Returns {'ok', 'reason', 'usage_limit'}. Events carrying `planar_synthetic`
    are judged as any others. A missing or empty stream is `stream-missing`.
    """
    if host not in ('claude', 'codex'):
        raise ValueError('unknown host')
    found = [e for e in events(data) if _before(e, kill_time)]
    if not found:
        return {'ok': False, 'reason': 'stream-missing', 'usage_limit': False}
    error = limit = False
    success = False
    if host == 'claude':
        results = [e for e in found if e.get('type') == 'result']
        for event in found:
            kind = event.get('type')
            if kind == 'rate_limit_event':
                if (event.get('rate_limit_info') or {}).get('status') not in ALLOWED_RATE:
                    limit = True
            elif kind == 'error':
                error = True
                limit = limit or bool(LIMIT_TEXT.search(json.dumps(event)))
        if results:
            last = results[-1]
            if last.get('is_error') is True or last.get('subtype') != 'success':
                error = True
                limit = limit or bool(LIMIT_TEXT.search(json.dumps(last)))
            else:
                success = True
    else:
        for event in found:
            kind = event.get('type')
            if kind in ('turn.failed', 'error'):
                error = True
                limit = limit or bool(LIMIT_TEXT.search(json.dumps(event)))
            elif kind == 'turn.completed':
                success = True
    if limit:
        return {'ok': False, 'reason': 'stream-usage-limit', 'usage_limit': True}
    if error:
        return {'ok': False, 'reason': 'stream-error', 'usage_limit': False}
    if not kill_time and not success:
        return {'ok': False, 'reason': 'stream-no-success', 'usage_limit': False}
    return {'ok': True, 'reason': None, 'usage_limit': False}


def _undeclared(reason, usage_limit=False):
    return {'declared': False, 'reason': reason, 'usage_limit': usage_limit}


def declared(stimulus, record, killed_codes=None):
    """Decide `declared` from the outcome record's inputs.

    `record` keys: return_code (int or None), raised (bool), exception_type (the type the composite
    caught, or None), recorded_exception_type (the type the hook recorded at the exec, or None),
    watcher (the watcher's final record or None), process_scan_ok (bool), stream (a `stream_check`
    result), half_timeout (bool, optional).
    """
    codes = KILLED_RETURN_CODES if killed_codes is None else killed_codes
    kind = STIMULI.get(stimulus)
    if kind is None:
        return _undeclared('unknown-stimulus')
    stream = record.get('stream') or {'ok': False, 'reason': 'stream-missing', 'usage_limit': False}
    if record.get('half_timeout'):
        return _undeclared('half-timeout')
    if record.get('exception_type') in USAGE_LIMIT_TYPES or stream.get('usage_limit'):
        return _undeclared('usage-limit', True)
    if record.get('raised') and record.get('recorded_exception_type') != record.get('exception_type'):
        return _undeclared('exception-mismatch')
    if not record.get('process_scan_ok'):
        return _undeclared('process-left-behind')
    code = record.get('return_code')
    if kind == 'stop':
        if record.get('watcher'):
            return _undeclared('unexpected-watcher')
        if record.get('raised'):
            return _undeclared('delegate-raised')
        if code is None:
            return _undeclared('return-code-unknown')
        if code != 0:
            return _undeclared('return-code-mismatch')
        if not stream.get('ok'):
            return _undeclared(stream.get('reason') or 'stream-error')
        return {'declared': True, 'reason': None, 'usage_limit': False}
    watcher = record.get('watcher')
    if not isinstance(watcher, dict) or watcher.get('event') != 'kill':
        if isinstance(watcher, dict) and watcher.get('event') == 'session-ambiguous':
            return _undeclared('session-ambiguous')
        return _undeclared('kill-not-recorded')
    if not watcher.get('predicate_held') or not watcher.get('killed') or watcher.get('session') is None:
        return _undeclared('kill-not-recorded')
    if not codes:
        return _undeclared('killed-codes-unbound')
    if record.get('raised') and record.get('exception_type') != NONZERO:
        return _undeclared('delegate-raised')
    if code is None:
        return _undeclared('return-code-unknown')
    if code not in codes:
        return _undeclared('return-code-mismatch')
    if not stream.get('ok'):
        return _undeclared(stream.get('reason') or 'stream-error')
    return {'declared': True, 'reason': None, 'usage_limit': False}
