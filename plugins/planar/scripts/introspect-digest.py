#!/usr/bin/env python3
"""Condense agent session logs into redacted per-agent digests.

Implements PRD-R50 (process introspection), TS-27.2 (session logs), TS-27.3
(digest helper), TS-27.4 (modes) and layout entry LAY-10.3.

This is the one scoped exception to Planar's engine-free rule, recorded in
gaps.md with its reason (decision 59, D1). It uses the Python 3 standard
library only. It reads the logs read-only, writes only inside the scratch
directory it is given, gives the same output for the same input, and replaces
every string that matches a credential pattern with [REDACTED] before it
writes. The patterns are the single definition in
references/conventions.md, "Credential patterns", read at run time.

  digest --out DIR [--host claude|codex] [--cwd PATH]... [--since ISO]
         [--until ISO] [--group-bytes N] INPUT...
  scan PATH...

Both host layouts are those of references/hosts.md, "Session logs for process
introspection" (TS-27.2). --host defaults to claude; --cwd is for codex only
and, repeated, picks the threads whose first line names one of those working
directories (and every subagent of such a thread).

Sessions are selected before any log's shape is checked (TS-27.2, TS-27.3). A
Claude session, or a Codex thread, is selected when a line of its own log (on
Claude, of one of its subagents' logs too; on Codex, one of its own lines, not
the parent history a forked thread copies) has a timestamp inside the span:
--since inclusive, --until exclusive, the digester's window. The pre-pass reads
only each line's timestamp and passes over a line it cannot parse; with no
bound every session is selected. Only selected sessions are checked and
digested. A Codex parent is selected with a selected child. The first stdout
line gives the counts; then one line per name: `skipped: <id> (<reason>)` for a
session not selected, `no digest: <id>` for a selected one that yields no
digest (selected, not skipped), and, under --cwd, `unreadable, directory
unknown: <n> (<reason>)`. A Codex thread whose line 1 cannot be read or
recognised is skipped and named with its reason, never refused; under --cwd it
is counted with its reason and not named, and threads --cwd excludes are neither
counted nor named. A subagent metadata file may lack `model` only when
`launchedWithDefaults` is true; the model is then recorded as null.

Exit 0 on success; 1 from `scan` when a credential pattern matches; 2 on a
refusal or an unrecognised log of a selected session, with a one-line message
on stderr and nothing written.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REDACTED = '[REDACTED]'
CLIPS = {'USER': 1500, 'SAY': 1200, 'CALL': 600, 'RES': 250, 'ERR': 700}
FAILURE = re.compile(
    r'(?i)\b(?:error|exit code [1-9]\d*|non-zero exit|failed|denied|refus\w*|not found|traceback)\b')
MARKER = re.compile(
    r'(?i)refus|denied|stop|stall|retry|again|deviat|disclos|blocked|question|interrupt|timeout|permission')
SCRATCH_NAME = re.compile(r'scratch-introspect-[0-9]+')
NEWLINES = re.compile(r'\s*\n\s*')
AGENT_TOOLS = ('Agent', 'Task')


def die(message):
    print(message, file=sys.stderr)
    sys.exit(2)


# Credential patterns -------------------------------------------------------

def load_patterns():
    path = Path(__file__).resolve().parent.parent / 'references' / 'conventions.md'
    try:
        lines = path.read_text(encoding='utf-8').splitlines()
    except OSError as err:
        die(f'credential patterns cannot be loaded: {err.strerror}')
    try:
        i = next(k for k, ln in enumerate(lines) if ln.strip() == '## Credential patterns')
    except StopIteration:
        die('credential patterns cannot be loaded: section missing in references/conventions.md')
    block, state = [], 0
    for ln in lines[i + 1:]:
        if state == 0:
            if ln.startswith('## '):
                break
            if ln.strip().startswith('```'):
                state = 1
        elif ln.strip().startswith('```'):
            state = 2
            break
        else:
            block.append(ln)
    if state != 2 or not any(ln.strip() for ln in block):
        die('credential patterns cannot be loaded: block missing or empty in references/conventions.md')
    compiled = []
    for ln in block:
        if not ln.strip():
            continue
        try:
            compiled.append(re.compile(ln))
        except re.error as err:
            die(f'credential patterns cannot be loaded: a pattern does not compile ({err})')
    return compiled


def make_redactor(patterns):
    def redact(text):
        for _ in range(10):
            before = text
            for pattern in patterns:
                text = pattern.sub(REDACTED, text)
            if text == before:
                break
        return text
    return redact


# Helpers -------------------------------------------------------------------

def as_text(value):
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def parse_ts(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace('Z', '+00:00'))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def in_span(when, since, until):
    """The digester's window: since inclusive, until exclusive."""
    if since is None and until is None:
        return True
    if when is None:
        return False
    return (since is None or when >= since) and (until is None or when < until)


def dumps(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def write_text(path, text):
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(text)


def open_log(path):
    if str(path).endswith('.zst'):
        try:
            from compression import zstd
        except ImportError:
            die(f'unrecognised: {path}: compressed log needs Python 3.14 or later')
        return zstd.open(path, 'rt', encoding='utf-8', errors='replace')
    return open(path, 'r', encoding='utf-8', errors='replace')


def try_open_log(path):
    """Open as open_log does, but return (handle, None) or (None, reason); never die."""
    try:
        if str(path).endswith('.zst'):
            try:
                from compression import zstd
            except ImportError:
                return None, 'compressed log needs Python 3.14 or later'
            return zstd.open(path, 'rt', encoding='utf-8', errors='replace'), None
        return open(path, 'r', encoding='utf-8', errors='replace'), None
    except (OSError, EOFError, ValueError) as err:
        return None, getattr(err, 'strerror', None) or type(err).__name__


def read_errors():
    errors = [OSError, EOFError, ValueError]
    try:
        from compression import zstd
        errors.append(zstd.ZstdError)
    except (ImportError, AttributeError):
        pass
    return tuple(errors)


def has_line_in_window(path, since, until, accept=None):
    """Selection pre-pass: does the log have a line whose timestamp is in the window?

    Reads only each line's timestamp. A line that is blank, not JSON, not an
    object or without a parseable timestamp is passed over, and so is a file
    that cannot be opened or read. With no bound it selects without reading.
    accept(number, entry), when given, can pass over a line that is not the
    session's own.
    """
    if since is None and until is None:
        return True
    handle, reason = try_open_log(path)
    if handle is None:
        return False
    try:
        with handle:
            for number, raw in enumerate(handle, 1):
                try:
                    entry = json.loads(raw)
                except ValueError:
                    continue
                if not isinstance(entry, dict) or parse_ts(entry.get('timestamp')) is None:
                    continue
                if accept is not None and not accept(number, entry):
                    continue
                if in_span(parse_ts(entry.get('timestamp')), since, until):
                    return True
    except read_errors():
        return False
    return False


# Inputs and validation -----------------------------------------------------

def collect_sessions(inputs):
    """Return [(session_id, main_path, [(subagent_path, meta_path or None)])]."""
    mains = {}
    for given in inputs:
        path = Path(given)
        if path.is_dir():
            found = sorted(p for p in path.glob('*.jsonl') if p.is_file())
            if not found:
                die(f'no session files in {given}')
        elif path.is_file():
            found = [path]
        else:
            die(f'input not found: {given}')
        for main in found:
            mains[str(main.resolve())] = main
    sessions = []
    for key in sorted(mains, key=lambda k: (mains[k].stem, k)):
        main = mains[key]
        subs = []
        subdir = main.parent / main.stem / 'subagents'
        if subdir.is_dir():
            for sub in sorted(subdir.glob('*.jsonl')):
                meta = sub.with_suffix('.meta.json')
                subs.append((sub, meta if meta.is_file() else None))
        sessions.append((main.stem, main, subs))
    return sessions


ROLLOUT = re.compile(r'rollout-.+-([0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12})\.jsonl(?:\.zst)?')
SPAWN_ROLES = ('orchestrator', 'planner', 'decider', 'worker', 'mapper')


def rollout_id(path):
    match = ROLLOUT.fullmatch(Path(path).name)
    return match.group(1) if match else None


def is_obj_list(value):
    return isinstance(value, list) and all(isinstance(x, dict) for x in value)


def codex_first_line(path, thread_id):
    """Check line 1 of a rollout file; return (session_meta payload, None) or (None, reason)."""
    handle, reason = try_open_log(path)
    raw = ''
    if handle is not None:
        try:
            with handle:
                raw = handle.readline()
        except read_errors() as err:
            reason = getattr(err, 'strerror', None) or type(err).__name__
    if reason is not None:
        return None, f'line 1 cannot be read: {reason}'
    if not raw:
        return None, 'line 1 cannot be read: empty file'
    payload = None
    try:
        entry = json.loads(raw)
    except ValueError:
        entry = None
        reason = 'not valid JSON'
    if reason is None:
        payload = entry.get('payload') if isinstance(entry, dict) else None
        if not isinstance(entry, dict) or entry.get('type') != 'session_meta':
            reason = 'line 1 is not a session_meta line'
        elif not isinstance(entry.get('timestamp'), str) or not isinstance(payload, dict):
            reason = 'session_meta line without a string timestamp and an object payload'
        elif payload.get('id') != thread_id:
            reason = 'session_meta id differs from the thread ID in the file name'
        elif not isinstance(payload.get('cwd'), str):
            reason = 'session_meta without a string cwd'
        elif any(payload.get(k) is not None and not isinstance(payload.get(k), str)
                 for k in ('parent_thread_id', 'agent_path')):
            reason = 'session_meta parent_thread_id or agent_path is not a string'
        else:
            start = payload.get('subagent_history_start_ordinal')
            if start is not None and (not isinstance(start, int) or isinstance(start, bool)):
                reason = 'session_meta subagent_history_start_ordinal is not an integer'
    if reason:
        return None, reason
    return payload, None


def collect_codex_threads(inputs, cwds):
    """Return (kept, unreadable).

    kept is [(thread_id, [(path, line-1 payload)])] for the readable threads the
    --cwd filter keeps, sorted by thread ID (a thread ID in several files has
    several entries). unreadable is [(thread_id, reason)] for the threads whose
    line 1 cannot be read or recognised, sorted.
    """
    files = {}
    for given in inputs:
        path = Path(given)
        if path.is_dir():
            found = []
            for root, dirs, names in os.walk(path, followlinks=False):
                dirs[:] = sorted(d for d in dirs if not os.path.islink(os.path.join(root, d)))
                for name in sorted(names):
                    full = Path(root) / name
                    if rollout_id(full) and full.is_file() and not full.is_symlink():
                        found.append(full)
            # An existing directory with no rollout file contributes no thread.
        elif path.is_file():
            if not rollout_id(path):
                die(f'unrecognised: {given}: not a rollout file name')
            found = [path]
        else:
            die(f'input not found: {given}')
        for item in found:
            files[str(item.resolve())] = item
    if not files:
        die('no session files in the inputs')
    threads, unreadable = {}, []
    for key in sorted(files):
        path = files[key]
        tid = rollout_id(path)
        payload, reason = codex_first_line(path, tid)
        if reason is not None:
            unreadable.append((tid, reason))
            continue
        threads.setdefault(tid, []).append((path, payload))
    if not cwds:
        kept = set(threads)
    else:
        wanted = {os.path.normpath(c) for c in cwds}
        kept = {t for t, e in threads.items() if os.path.normpath(e[0][1]['cwd']) in wanted}
        changed = True
        while changed:
            changed = False
            for t, e in threads.items():
                if t not in kept and e[0][1].get('parent_thread_id') in kept:
                    kept.add(t)
                    changed = True
    return [(t, threads[t]) for t in sorted(kept)], sorted(unreadable)


def validate_codex_log(path, thread_id):
    start = None
    with open_log(path) as handle:
        for number, raw in enumerate(handle, 1):
            if not raw.strip():
                continue
            reason = None
            try:
                entry = json.loads(raw)
            except ValueError:
                entry = None
                reason = 'not valid JSON'
            if reason is None:
                reason = codex_line_problem(entry, number, start)
            if reason is None and number == 1:
                start = entry['payload'].get('subagent_history_start_ordinal')
            if reason:
                die(f'unrecognised: {path}:{number}: {reason}')


def codex_line_problem(entry, number, start):
    if not isinstance(entry, dict) or not isinstance(entry.get('type'), str):
        return 'not a JSON object with a string type'
    if not isinstance(entry.get('timestamp'), str):
        return 'line without a string timestamp'
    payload = entry.get('payload')
    if not isinstance(payload, dict):
        return 'line without an object payload'
    if start is not None and (not isinstance(entry.get('ordinal'), int) or isinstance(entry.get('ordinal'), bool)):
        return 'line without an integer ordinal'
    kind = entry['type']
    if number == 1:
        if kind != 'session_meta' or not isinstance(payload.get('id'), str) \
                or not isinstance(payload.get('cwd'), str):
            return 'line 1 is not a session_meta line with a string id and cwd'
        if payload.get('subagent_history_start_ordinal') is not None:
            if not isinstance(entry.get('ordinal'), int) or isinstance(entry.get('ordinal'), bool):
                return 'line without an integer ordinal'
        return None
    if kind == 'turn_context':
        for key in ('model', 'effort'):
            if payload.get(key) is not None and not isinstance(payload.get(key), str):
                return f'turn_context {key} is not a string'
    elif kind == 'response_item':
        ptype = payload.get('type')
        if not isinstance(ptype, str):
            return 'response_item payload without a string type'
        if ptype == 'message':
            content = payload.get('content')
            if not isinstance(payload.get('role'), str):
                return 'message without a string role'
            if not isinstance(content, list) or not all(
                    isinstance(x, dict) and isinstance(x.get('type'), str) for x in content):
                return 'message content is not a list of objects with a string type'
        elif ptype == 'agent_message':
            content = payload.get('content')
            if not isinstance(content, list) or not all(
                    isinstance(x, dict) and isinstance(x.get('type'), str) for x in content):
                return 'agent_message content is not a list of objects with a string type'
        elif ptype == 'function_call':
            if not all(isinstance(payload.get(k), str) for k in ('name', 'call_id', 'arguments')):
                return 'function_call without string name, call_id and arguments'
        elif ptype == 'custom_tool_call':
            if not all(isinstance(payload.get(k), str) for k in ('name', 'call_id', 'input')):
                return 'custom_tool_call without string name, call_id and input'
        elif ptype in ('function_call_output', 'custom_tool_call_output'):
            output = payload.get('output')
            if not isinstance(payload.get('call_id'), str):
                return f'{ptype} without a string call_id'
            if not (isinstance(output, str) or is_obj_list(output)):
                return f'{ptype} output is neither a string nor a list of objects'
    return None


def validate_log(path):
    with open_log(path) as handle:
        for number, raw in enumerate(handle, 1):
            if not raw.strip():
                continue
            reason = None
            try:
                entry = json.loads(raw)
            except ValueError:
                reason = 'not valid JSON'
            else:
                if not isinstance(entry, dict) or not isinstance(entry.get('type'), str):
                    reason = 'not a JSON object with a string type'
                elif entry['type'] in ('user', 'assistant'):
                    message = entry.get('message')
                    content = message.get('content') if isinstance(message, dict) else None
                    if not isinstance(message, dict):
                        reason = f'{entry["type"]} line without an object message'
                    elif not isinstance(entry.get('timestamp'), str):
                        reason = f'{entry["type"]} line without a string timestamp'
                    elif isinstance(content, list):
                        if not all(isinstance(b, dict) and isinstance(b.get('type'), str) for b in content):
                            reason = 'message content holds an item that is not an object with a string type'
                    elif not isinstance(content, str):
                        reason = 'message content is neither a string nor a list'
            if reason:
                die(f'unrecognised: {path}:{number}: {reason}')


def validate_meta(path):
    try:
        with open_log(path) as handle:
            data = json.load(handle)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        die(f'unrecognised: {path}:1: meta file is not a JSON object')
    # An agent launched with the host's defaults has no model (TS-27.2).
    defaults = data.get('launchedWithDefaults') is True
    for key in ('agentType', 'description', 'model', 'toolUseId'):
        if key not in data and not (key == 'model' and defaults):
            die(f'unrecognised: {path}:1: meta file lacks the key {key}')


# Digest --------------------------------------------------------------------

class Digester:
    def __init__(self, redact, since, until):
        self.redact = redact
        self.since = since
        self.until = until
        self.agent_calls = {}

    def scrub(self, value):
        """Redact every string inside a value, so JSON encoding cannot hide a match."""
        if isinstance(value, str):
            return self.redact(value)
        if isinstance(value, dict):
            return {self.redact(str(k)): self.scrub(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self.scrub(v) for v in value]
        return value

    def clip(self, value, limit):
        text = NEWLINES.sub(' ⏎ ', self.redact(as_text(self.scrub(value))))
        if len(text) <= limit:
            return text
        return text[:limit] + f' …[+{len(text) - limit}]'

    def in_window(self, when):
        return in_span(when, self.since, self.until)

    def call_text(self, block):
        name = as_text(block.get('name'))
        inp = block.get('input')
        if not isinstance(inp, dict):
            inp = {'input': inp}
        if name == 'Bash':
            body = as_text(inp.get('command', ''))
        elif name in AGENT_TOOLS:
            body = (f"{as_text(inp.get('subagent_type'))} model={as_text(inp.get('model'))} "
                    f"effort={as_text(inp.get('effort'))} desc={as_text(inp.get('description'))} "
                    f":: {as_text(inp.get('prompt', ''))}")
        elif name == 'Write':
            body = f"{as_text(inp.get('file_path'))} ({len(as_text(inp.get('content', '')))} chars)"
        elif name == 'Edit':
            body = (f"{as_text(inp.get('file_path'))} old={self.clip(inp.get('old_string', ''), 150)} "
                    f"new={self.clip(inp.get('new_string', ''), 150)}")
        else:
            body = dumps(self.scrub(inp))
        return name, body

    def agent(self, path, name, meta):
        """Digest one log. Returns (header, lines, marked) or None when no line is kept."""
        lines, skipped, calls, errors = [], 0, 0, 0
        first = last = None
        kept = False
        with open_log(path) as handle:
            for raw in handle:
                if not raw.strip():
                    continue
                entry = json.loads(raw)
                kind = entry['type']
                if kind not in ('user', 'assistant'):
                    skipped += 1
                    continue
                content = entry['message']['content']
                when = parse_ts(entry.get('timestamp'))
                if kind == 'assistant' and isinstance(content, list):
                    for block in content:
                        if block['type'] == 'tool_use' and block.get('name') in AGENT_TOOLS \
                                and isinstance(block.get('id'), str):
                            inp = block.get('input') if isinstance(block.get('input'), dict) else {}
                            self.agent_calls[block['id']] = (name, inp.get('model'), inp.get('effort'))
                if not self.in_window(when):
                    continue
                kept = True
                stamp = entry.get('timestamp')
                if isinstance(stamp, str):
                    first = first or stamp
                    last = stamp
                tag = self.redact(as_text(stamp)) if stamp is not None else '-'
                say = 'USER' if kind == 'user' else 'SAY'
                if isinstance(content, str):
                    lines.append((say, f'[{tag}] {say}: {self.clip(content, CLIPS[say])}'))
                    continue
                for block in content:
                    bt = block['type']
                    if bt == 'text':
                        lines.append((say, f'[{tag}] {say}: {self.clip(block.get("text", ""), CLIPS[say])}'))
                    elif bt == 'tool_use':
                        calls += 1
                        tool, body = self.call_text(block)
                        lines.append(('CALL', f'[{tag}] CALL {self.clip(tool, 80)}: {self.clip(body, CLIPS["CALL"])}'))
                    elif bt == 'tool_result':
                        result = block.get('content')
                        if isinstance(result, list):
                            result = ' '.join(as_text(x.get('text', '')) for x in result if isinstance(x, dict))
                        result = as_text(self.scrub(result)) if result is not None else ''
                        flagged = bool(block.get('is_error'))
                        if flagged:
                            errors += 1
                        bad = flagged or bool(FAILURE.search(result[:400]))
                        label = 'ERR' if bad else 'RES'
                        lines.append((label, f'[{tag}] {label}: {self.clip(result, CLIPS[label])}'))
        if not kept:
            return None
        header = {
            'agent': name,
            'agentType': self.field(meta, 'agentType'),
            'description': self.field(meta, 'description'),
            'end': last,
            'model': self.field(meta, 'model'),
            'skipped_lines': skipped,
            'start': first,
            'tool_calls': calls,
            'tool_errors': errors,
        }
        marked = [text for label, text in lines if label == 'ERR' or MARKER.search(text)]
        return header, [text for _, text in lines], marked

    def codex_agent(self, path, name, first_meta):
        """Digest one Codex thread's own lines. Returns (header, lines, marked) or None."""
        lines, skipped, calls, errors = [], 0, 0, 0
        first = last = model = None
        kept = False
        start = first_meta.get('subagent_history_start_ordinal')
        thread_id = first_meta['id']
        number = 0
        with open_log(path) as handle:
            for raw in handle:
                if not raw.strip():
                    continue
                number += 1
                if number == 1:
                    continue
                entry = json.loads(raw)
                if start is not None and entry['ordinal'] < start:
                    skipped += 1
                    continue
                kind = entry['type']
                payload = entry['payload']
                ptype = payload.get('type')
                if kind == 'turn_context':
                    if model is None and isinstance(payload.get('model'), str):
                        model = payload['model']
                    skipped += 1
                    continue
                if kind == 'response_item' and ptype == 'function_call' \
                        and payload['name'] == 'spawn_agent':
                    self.record_spawn(thread_id, name, payload['arguments'])
                label, text = None, None
                if kind == 'response_item':
                    if ptype == 'message' and payload['role'] in ('user', 'assistant'):
                        label = 'USER' if payload['role'] == 'user' else 'SAY'
                        text = self.joined(payload['content'])
                    elif ptype == 'agent_message':
                        label = 'USER'
                        text = f"{as_text(payload.get('author'))}: {self.joined(payload['content'])}"
                    elif ptype == 'function_call':
                        label = 'CALL'
                        tool, text = self.codex_call(payload)
                    elif ptype == 'custom_tool_call':
                        label = 'CALL'
                        tool, text = payload['name'], payload['input']
                    elif ptype in ('function_call_output', 'custom_tool_call_output'):
                        result = payload['output']
                        if isinstance(result, list):
                            result = ' '.join(as_text(x.get('text', '')) for x in result)
                        result = as_text(self.scrub(result))
                        failed = result.startswith('Script failed')
                        label = 'ERR' if failed or FAILURE.search(result[:400]) else 'RES'
                        text = result
                        entry['_failed'] = failed
                elif kind == 'event_msg' and ptype == 'turn_aborted':
                    label, text = 'ERR', f"turn aborted: {as_text(payload.get('reason'))}"
                elif kind == 'event_msg' and ptype == 'task_complete' and payload.get('error'):
                    error = payload['error']
                    label = 'ERR'
                    text = as_text(error.get('message') if isinstance(error, dict) else error)
                if label is None:
                    skipped += 1
                    continue
                when = parse_ts(entry.get('timestamp'))
                if not self.in_window(when):
                    continue
                kept = True
                stamp = entry.get('timestamp')
                first = first or stamp
                last = stamp
                tag = self.redact(as_text(stamp))
                if label == 'CALL':
                    calls += 1
                    lines.append((label, f'[{tag}] CALL {self.clip(tool, 80)}: {self.clip(text, CLIPS["CALL"])}'))
                    continue
                if entry.get('_failed'):
                    errors += 1
                lines.append((label, f'[{tag}] {label}: {self.clip(text, CLIPS[label])}'))
        if not kept:
            return None
        header = {
            'agent': name,
            'agentType': None,
            'description': None,
            'end': last,
            'model': None if model is None else self.redact(model),
            'skipped_lines': skipped,
            'start': first,
            'tool_calls': calls,
            'tool_errors': errors,
        }
        marked = [text for label, text in lines if label == 'ERR' or MARKER.search(text)]
        return header, [text for _, text in lines], marked

    def joined(self, content):
        return '\n'.join(x['text'] for x in content if isinstance(x.get('text'), str))

    def parse_args(self, raw):
        try:
            value = json.loads(raw)
        except ValueError:
            return None
        return value if isinstance(value, dict) else None

    def codex_call(self, payload):
        namespace = payload.get('namespace')
        name = payload['name']
        tool = f'{as_text(namespace)}.{name}' if isinstance(namespace, str) and namespace else name
        if name == 'spawn_agent':
            args = self.parse_args(payload['arguments'])
            if args is not None:
                return tool, (f"{as_text(args.get('task_name'))} agent_type={as_text(args.get('agent_type'))} "
                              f"model={as_text(args.get('model'))} "
                              f"effort={as_text(args.get('reasoning_effort'))} "
                              f"fork_turns={as_text(args.get('fork_turns'))} "
                              f":: {as_text(args.get('message', ''))}")
        return tool, payload['arguments']

    def record_spawn(self, thread_id, name, raw):
        args = self.parse_args(raw)
        if args is None or not isinstance(args.get('task_name'), str):
            return
        key = (thread_id, args['task_name'])
        if key in self.agent_calls:
            self.agent_calls[key] = None
        else:
            self.agent_calls[key] = (name, args.get('model'), args.get('reasoning_effort'),
                                     args.get('agent_type'))

    def field(self, meta, key):
        value = meta.get(key) if meta else None
        return None if value is None else self.redact(as_text(value))


def role_of(entry):
    role = (entry['agentType'] or '').split(':')[-1]
    if entry.get('_codex') and role not in SPAWN_ROLES:
        words = set(re.split(r'[^a-z]+', (entry['description'] or '').lower()))
        role = next((r for r in SPAWN_ROLES if r in words), role)
    return role


def group_name(entry):
    role = role_of(entry)
    if entry.get('_main'):
        return 'main'
    if role in ('planner', 'decider'):
        return 'planners'
    if role in ('worker', 'mapper'):
        return 'workers'
    return 'others'


def codex_key(meta):
    parent = meta.get('parent_thread_id')
    path = meta.get('agent_path')
    if isinstance(parent, str) and isinstance(path, str):
        return (parent, path.split('/')[-1])
    return None


def run_digest(args):
    out_given = Path(args.out)
    out = out_given.resolve()
    if not (SCRATCH_NAME.fullmatch(out.name) and out.parent.name == 'scratch'):
        die('--out must be a directory named scratch-introspect-<n> inside a directory named scratch')
    absolute = Path(os.path.abspath(out_given))
    if absolute.is_symlink() or absolute.parent.is_symlink():
        die('--out must not be, or sit in, a symlink')
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        die('--out exists and is not empty')
    patterns = load_patterns()
    since = until = None
    for label in ('since', 'until'):
        text = getattr(args, label)
        if text is not None:
            value = parse_ts(text)
            if value is None:
                die(f'--{label} is not an ISO 8601 time: {text}')
            if label == 'since':
                since = value
            else:
                until = value
    codex = args.host == 'codex'
    redact = make_redactor(patterns)
    skipped, no_digest, unreadable_counts = [], [], {}
    selected_count = 0
    if codex:
        kept, unreadable = collect_codex_threads(args.inputs, args.cwd)
        sessions = []
    else:
        sessions = collect_sessions(args.inputs)
    for given in args.inputs:
        root = Path(given).resolve()
        for guard in (root, root.parent / root.stem):
            if out == guard or guard in out.parents:
                die('--out must not be inside an input')

    # Selection: only sessions with a line in the span are checked (TS-27.2).
    if codex:
        threads = []
        for tid, reason in unreadable:
            if args.cwd:
                unreadable_counts[reason] = unreadable_counts.get(reason, 0) + 1
            else:
                skipped.append((tid, reason))
        chosen = set()
        for tid, entries in kept:
            for path, first_meta in entries:
                start = first_meta.get('subagent_history_start_ordinal')

                def own(number, entry, start=start):
                    ordinal = entry.get('ordinal')
                    return number == 1 or start is None or (
                        isinstance(ordinal, int) and not isinstance(ordinal, bool) and ordinal >= start)

                if has_line_in_window(path, since, until, own):
                    chosen.add(tid)
                    break
        by_kept = {tid: entries for tid, entries in kept}
        for tid in sorted(chosen):
            parent = by_kept[tid][0][1].get('parent_thread_id')
            while isinstance(parent, str) and parent in by_kept and parent not in chosen:
                chosen.add(parent)
                parent = by_kept[parent][0][1].get('parent_thread_id')
        for tid, entries in kept:
            if tid not in chosen:
                skipped.append((tid, 'no line in the span'))
            elif len(entries) > 1:
                die(f'duplicate agent name: {tid}')
            else:
                threads.append((tid, entries[0][0], entries[0][1]))
        selected_count = len(threads)
    else:
        chosen_sessions = []
        for sid, main, subs in sessions:
            if has_line_in_window(main, since, until) \
                    or any(has_line_in_window(sub, since, until) for sub, _ in subs):
                chosen_sessions.append((sid, main, subs))
            else:
                skipped.append((sid, 'no line in the span'))
        sessions = chosen_sessions
        selected_count = len(sessions)

    names = {}
    if codex:
        for tid, path, first_meta in threads:
            validate_codex_log(path, tid)
    for sid, main, subs in sessions:
        for path, name in [(main, f'main-{sid[:8]}')] + [(p, p.stem) for p, _ in subs]:
            if name in names:
                die(f'duplicate agent name: {name}')
            names[name] = path
    for sid, main, subs in sessions:
        validate_log(main)
        for sub, meta in subs:
            validate_log(sub)
            if meta is None:
                die(f'unrecognised: {sub}:1: subagent has no sibling .meta.json')
            validate_meta(meta)

    out.mkdir(parents=True, exist_ok=True)
    digester = Digester(redact, since, until)
    records = []
    if codex:
        by_id = {tid: meta for tid, _, meta in threads}
        done = []
        for tid, path, meta in threads:
            sub = isinstance(meta.get('parent_thread_id'), str)
            name = f'agent-{tid}' if sub else f'main-{tid}'
            result = digester.codex_agent(path, name, meta)
            if result is not None:
                done.append((tid, name, sub, meta, result))
            else:
                no_digest.append(tid)
        for tid, name, sub, meta, (header, lines, marked) in done:
            top = tid
            while isinstance(by_id[top].get('parent_thread_id'), str) \
                    and by_id[top]['parent_thread_id'] in by_id:
                top = by_id[top]['parent_thread_id']
            header['session'] = digester.redact(top)
            if sub:
                call = digester.agent_calls.get(codex_key(meta))
                path_text = meta.get('agent_path')
                last_seg = path_text.split('/')[-1] if isinstance(path_text, str) else None
                header['description'] = None if last_seg is None else digester.redact(last_seg)
                if call and call[3] is not None:
                    header['agentType'] = digester.redact(as_text(call[3]))
            else:
                header['agentType'] = 'main'
                header['description'] = 'main session'
            text = dumps(header) + '\n' + ''.join(line + '\n' for line in lines)
            write_text(out / f'{name}.txt', text)
            records.append({'header': header, 'marked': marked, 'meta': meta, 'main': not sub,
                            'file': f'{name}.txt', 'bytes': len(text.encode('utf-8'))})
    for sid, main, subs in sessions:
        items = [(main, f'main-{sid[:8]}', None, True)]
        for sub, meta in subs:
            data = None
            if meta:
                with open_log(meta) as handle:
                    data = json.load(handle)
            items.append((sub, sub.stem, data, False))
        produced = False
        for path, name, meta, is_main in items:
            result = digester.agent(path, name, meta)
            if result is None:
                continue
            produced = True
            header, lines, marked = result
            header['session'] = digester.redact(sid)
            if is_main:
                header['agentType'] = 'main'
                header['description'] = 'main session'
            text = dumps(header) + '\n' + ''.join(line + '\n' for line in lines)
            write_text(out / f'{name}.txt', text)
            records.append({'header': header, 'marked': marked, 'meta': meta, 'main': is_main,
                            'file': f'{name}.txt', 'bytes': len(text.encode('utf-8'))})
        if not produced:
            no_digest.append(sid)

    def sort_key(record):
        when = parse_ts(record['header']['start'])
        return (when.isoformat() if when else '', record['header']['agent'])

    records.sort(key=sort_key)
    index = []
    for record in records:
        header = record['header']
        if codex:
            call = digester.agent_calls.get(codex_key(record['meta']))
        else:
            call = digester.agent_calls.get((record['meta'] or {}).get('toolUseId'))
        entry = dict(header)
        entry.update({
            'digest_bytes': record['bytes'],
            'digest_file': record['file'],
            'dispatched_effort': None if not call or call[2] is None else digester.redact(as_text(call[2])),
            'dispatched_model': None if not call or call[1] is None else digester.redact(as_text(call[1])),
            'marked_lines': len(record['marked']),
            'parent': call[0] if call else None,
            '_main': record['main'],
            '_codex': codex,
        })
        index.append(entry)

    groups, orch, orch_bytes = {}, 0, 0
    for entry in index:
        role = role_of(entry)
        if entry['_main'] or role != 'orchestrator':
            name = group_name(entry)
        else:
            if orch == 0 or orch_bytes + entry['digest_bytes'] > args.group_bytes:
                orch += 1
                orch_bytes = 0
            orch_bytes += entry['digest_bytes']
            name = f'orch-{orch}'
        groups.setdefault(name, []).append(entry)
    for entry in index:
        del entry['_main']
        del entry['_codex']
    for name in sorted(groups):
        for entry in groups[name]:
            entry.pop('_main', None)
            entry.pop('_codex', None)
        write_text(out / f'group-{name}.jsonl', ''.join(dumps(e) + '\n' for e in groups[name]))
    write_text(out / 'INDEX.jsonl', ''.join(dumps(e) + '\n' for e in index))
    write_text(out / 'MARKED.txt', ''.join(
        f'{r["header"]["agent"]}\t{line}\n' for r in records for line in r['marked']))
    first = (f'agents: {len(index)}; groups: {len(groups)}; '
             f'digest_bytes: {sum(e["digest_bytes"] for e in index)}; '
             f'selected: {selected_count}; skipped: {len(skipped)}; no digest: {len(no_digest)}')
    if args.cwd:
        first += f'; unreadable, directory unknown: {sum(unreadable_counts.values())}'
    print(first)
    for name, reason in sorted(skipped):
        print(redact(f'skipped: {name} ({reason})'))
    for name in sorted(no_digest):
        print(redact(f'no digest: {name}'))
    for reason in sorted(unreadable_counts):
        print(redact(f'unreadable, directory unknown: {unreadable_counts[reason]} ({reason})'))
    return 0


# Scan ----------------------------------------------------------------------

def run_scan(args):
    patterns = load_patterns()
    found = False

    def scan_file(path):
        nonlocal found
        with open_log(path) as handle:
            for number, line in enumerate(handle, 1):
                if any(p.search(line) for p in patterns):
                    print(f'{path}:{number}')
                    found = True

    for given in args.paths:
        if os.path.islink(given):
            continue
        if os.path.isfile(given):
            scan_file(given)
            continue
        for root, dirs, files in os.walk(given, followlinks=False):
            dirs[:] = sorted(d for d in dirs if not os.path.islink(os.path.join(root, d)))
            for name in sorted(files):
                path = os.path.join(root, name)
                if os.path.isfile(path) and not os.path.islink(path):
                    scan_file(path)
    return 1 if found else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description='Condense session logs into redacted digests (TS-27.3).')
    sub = parser.add_subparsers(dest='command', required=True)
    dig = sub.add_parser('digest', help='write digests, an index and group files')
    dig.add_argument('--out', required=True)
    dig.add_argument('--host', choices=('claude', 'codex'), default='claude')
    dig.add_argument('--cwd', action='append', default=[])
    dig.add_argument('--since')
    dig.add_argument('--until')
    dig.add_argument('--group-bytes', type=int, default=1000000)
    dig.add_argument('inputs', nargs='+', metavar='INPUT')
    scn = sub.add_parser('scan', help='list file:line of credential-pattern matches')
    scn.add_argument('paths', nargs='+', metavar='PATH')
    args = parser.parse_args(argv)
    if args.command == 'digest' and args.cwd and args.host != 'codex':
        die('--cwd is for --host codex only')
    return run_digest(args) if args.command == 'digest' else run_scan(args)


if __name__ == '__main__':
    sys.exit(main())
