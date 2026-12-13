#!/usr/bin/env python3
"""zero-office hook: append one sanitized line per Claude Code hook event.

Reads the hook JSON from stdin and appends a small record to
``<data dir>/<session_id>.jsonl``. Only an allow-list of metadata is kept:
event name, time, session/agent ids, agent type, tool name and notification
type. Prompts, tool inputs, tool outputs, messages and transcript paths are
NEVER written.

Data dir: ``$ZERO_OFFICE_DIR`` if set, else ``~/.claude/zero-office``.
Stdlib only, no network. Always exits 0 so it can never block Claude.
"""
import json
import os
import re
import sys
import time

# Hook events we record. Anything else is ignored.
EVENTS = {
    "SessionStart", "SessionEnd", "UserPromptSubmit",
    "PreToolUse", "PostToolUse", "PostToolUseFailure",
    "SubagentStart", "SubagentStop",
    "Notification", "Stop", "StopFailure",
}

_SAFE = re.compile(r"[^A-Za-z0-9_.:-]")


def _clean(value, limit=128):
    """Short identifier-like string or None. Never free text."""
    if not isinstance(value, str) or not value:
        return None
    return _SAFE.sub("_", value)[:limit]


def data_dir():
    return os.environ.get("ZERO_OFFICE_DIR") or os.path.join(
        os.path.expanduser("~"), ".claude", "zero-office")


def sanitize(payload, now=None):
    """Build the stored record from a hook payload (allow-list only)."""
    if not isinstance(payload, dict):
        return None
    event = payload.get("hook_event_name")
    session = _clean(payload.get("session_id"))
    if event not in EVENTS or not session:
        return None
    rec = {"ts": round(time.time() if now is None else now, 3),
           "event": event, "session_id": session}
    for key in ("agent_id", "agent_type", "tool_name", "tool_use_id",
                "notification_type"):
        val = _clean(payload.get(key))
        if val:
            rec[key] = val
    if event == "SessionStart":
        src = _clean(payload.get("source"), 16)
        if src:
            rec["source"] = src
    return rec


def append(rec, directory=None):
    directory = directory or data_dir()
    os.makedirs(directory, mode=0o700, exist_ok=True)
    path = os.path.join(directory, rec["session_id"] + ".jsonl")
    line = (json.dumps(rec, separators=(",", ":")) + "\n").encode("utf-8")
    # One O_APPEND write per line: concurrent hooks do not interleave.
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)
    return path


def main(stdin=None):
    try:
        raw = (stdin or sys.stdin).read()
        rec = sanitize(json.loads(raw) if raw.strip() else None)
        if rec:
            append(rec)
    except Exception:
        pass  # never break the user's session
    return 0


if __name__ == "__main__":
    sys.exit(main())
