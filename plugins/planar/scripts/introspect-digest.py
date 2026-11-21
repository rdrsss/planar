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

  digest --out DIR [--since ISO] [--until ISO] [--group-bytes N] INPUT...
  scan PATH...

Exit 0 on success; 1 from `scan` when a credential pattern matches; 2 on a
refusal or an unrecognised log, with a one-line message on stderr and nothing
written.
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


def dumps(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False)


def write_text(path, text):
    with open(path, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write(text)


def open_log(path):
    return open(path, 'r', encoding='utf-8', errors='replace')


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
    for key in ('agentType', 'description', 'model', 'toolUseId'):
        if key not in data:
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
        if self.since is None and self.until is None:
            return True
        if when is None:
            return False
        return (self.since is None or when >= self.since) and (self.until is None or when < self.until)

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

    def field(self, meta, key):
        value = meta.get(key) if meta else None
        return None if value is None else self.redact(as_text(value))


def group_name(entry):
    role = (entry['agentType'] or '').split(':')[-1]
    if entry.get('_main'):
        return 'main'
    if role in ('planner', 'decider'):
        return 'planners'
    if role in ('worker', 'mapper'):
        return 'workers'
    return 'others'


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
    sessions = collect_sessions(args.inputs)
    for given in args.inputs:
        root = Path(given).resolve()
        for guard in (root, root.parent / root.stem):
            if out == guard or guard in out.parents:
                die('--out must not be inside an input')
    names = {}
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
    digester = Digester(make_redactor(patterns), since, until)
    records = []
    for sid, main, subs in sessions:
        items = [(main, f'main-{sid[:8]}', None, True)]
        for sub, meta in subs:
            data = None
            if meta:
                with open_log(meta) as handle:
                    data = json.load(handle)
            items.append((sub, sub.stem, data, False))
        for path, name, meta, is_main in items:
            result = digester.agent(path, name, meta)
            if result is None:
                continue
            header, lines, marked = result
            header['session'] = digester.redact(sid)
            if is_main:
                header['agentType'] = 'main'
                header['description'] = 'main session'
            text = dumps(header) + '\n' + ''.join(line + '\n' for line in lines)
            write_text(out / f'{name}.txt', text)
            records.append({'header': header, 'marked': marked, 'meta': meta, 'main': is_main,
                            'file': f'{name}.txt', 'bytes': len(text.encode('utf-8'))})

    def sort_key(record):
        when = parse_ts(record['header']['start'])
        return (when.isoformat() if when else '', record['header']['agent'])

    records.sort(key=sort_key)
    index = []
    for record in records:
        header = record['header']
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
        })
        index.append(entry)

    groups, orch, orch_bytes = {}, 0, 0
    for entry in index:
        role = (entry['agentType'] or '').split(':')[-1]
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
    for name in sorted(groups):
        for entry in groups[name]:
            entry.pop('_main', None)
        write_text(out / f'group-{name}.jsonl', ''.join(dumps(e) + '\n' for e in groups[name]))
    write_text(out / 'INDEX.jsonl', ''.join(dumps(e) + '\n' for e in index))
    write_text(out / 'MARKED.txt', ''.join(
        f'{r["header"]["agent"]}\t{line}\n' for r in records for line in r['marked']))
    print(f'agents: {len(index)}; groups: {len(groups)}; digest_bytes: {sum(e["digest_bytes"] for e in index)}')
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
    dig.add_argument('--since')
    dig.add_argument('--until')
    dig.add_argument('--group-bytes', type=int, default=1000000)
    dig.add_argument('inputs', nargs='+', metavar='INPUT')
    scn = sub.add_parser('scan', help='list file:line of credential-pattern matches')
    scn.add_argument('paths', nargs='+', metavar='PATH')
    args = parser.parse_args(argv)
    return run_digest(args) if args.command == 'digest' else run_scan(args)


if __name__ == '__main__':
    sys.exit(main())
