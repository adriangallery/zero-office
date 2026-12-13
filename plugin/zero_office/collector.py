"""zero-office collector: turn the hook event JSONL into live office state.

Input: one ``<session_id>.jsonl`` per session, written by
``hooks/record_event.py`` (metadata only: event, time, ids, agent type,
tool name). Output: a JSON-friendly dict per session with one entry per
agent (the main session plus its subagents): who it is, its status
(``working`` / ``waiting`` / ``done``), the current tool and since when.

Main use: one session and its subagents, live. Advanced (optional):
``collect_all`` summarises several sessions, e.g. orchestrators.

Stdlib only, no network, read-only.
"""
import argparse
import json
import os
import sys
import time

from . import i18n

WORKING, WAITING, DONE = "working", "waiting", "done"
MAIN_ID = "main"

# Notification types that mean "a human has to do something".
WAITING_NOTIFICATIONS = {
    "permission_prompt", "idle_prompt", "agent_needs_input",
    "elicitation_dialog",
}

# A live session with no events for this long is flagged as stale.
DEFAULT_STALE_AFTER = 15 * 60


def default_dir():
    return os.environ.get("ZERO_OFFICE_DIR") or os.path.join(
        os.path.expanduser("~"), ".claude", "zero-office")


# ---------------------------------------------------------------- reading

def read_events(path):
    """Events from a JSONL file. Bad or half-written lines are skipped."""
    events = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if isinstance(ev, dict) and isinstance(ev.get("event"), str):
                    events.append(ev)
    except OSError:
        pass
    return events


# ---------------------------------------------------------------- state

class Agent:
    __slots__ = ("id", "type", "is_main", "status", "tool", "since",
                 "first_seen", "last_event", "tool_calls", "_running")

    def __init__(self, agent_id, agent_type, is_main, ts):
        self.id = agent_id
        self.type = agent_type
        self.is_main = is_main
        self.status = WAITING if is_main else WORKING
        self.tool = None
        self.since = ts
        self.first_seen = ts
        self.last_event = ts
        self.tool_calls = 0
        self._running = []  # [(tool_use_id, tool_name)] in start order

    def set(self, status, tool, ts):
        if status != self.status or tool != self.tool:
            self.since = ts
        self.status = status
        self.tool = tool

    def tool_start(self, use_id, name, ts):
        self._running.append((use_id, name))
        self.tool_calls += 1
        self.set(WORKING, name, ts)

    def tool_end(self, use_id, name, ts):
        for i in range(len(self._running) - 1, -1, -1):
            rid, rname = self._running[i]
            if (use_id and rid == use_id) or (not use_id and rname == name):
                del self._running[i]
                break
        # Parallel calls: keep showing the newest tool still running.
        current = self._running[-1][1] if self._running else None
        self.set(WORKING, current, ts)

    def finish(self, ts):
        self._running = []
        self.set(DONE, None, ts)

    def to_dict(self, now, lab):
        return {
            "id": self.id,
            "type": self.type,
            "role": "main" if self.is_main else "subagent",
            "name": lab["main"] if self.is_main else (self.type or self.id),
            "status": self.status,
            "status_label": lab[self.status],
            "tool": self.tool,
            "since": self.since,
            "for_seconds": max(0, int(now - self.since)),
            "first_seen": self.first_seen,
            "last_event": self.last_event,
            "tool_calls": self.tool_calls,
        }


class Session:
    """Folds hook events, in order, into per-agent state."""

    def __init__(self, session_id):
        self.session_id = session_id
        self.agents = {}
        self.started = None
        self.last_event = None
        self.ended = False

    def _agent(self, ev):
        ts = ev["ts"]
        aid = ev.get("agent_id")
        key = aid or MAIN_ID
        agent = self.agents.get(key)
        if agent is None:
            agent = Agent(key, ev.get("agent_type") if aid else None,
                          aid is None, ts)
            self.agents[key] = agent
        elif aid and ev.get("agent_type") and not agent.type:
            agent.type = ev["agent_type"]
        agent.last_event = ts
        return agent

    def apply(self, ev):
        try:
            ts = float(ev["ts"])
        except (KeyError, TypeError, ValueError):
            return
        ev = dict(ev, ts=ts)
        name = ev["event"]
        if self.started is None:
            self.started = ts
        self.last_event = ts
        if MAIN_ID not in self.agents:
            self.agents[MAIN_ID] = Agent(MAIN_ID, None, True, ts)

        if name == "SessionEnd":
            for agent in self.agents.values():
                if agent.status != DONE:
                    agent.finish(ts)
            self.ended = True
            return
        if self.ended and name in ("SessionStart", "UserPromptSubmit"):
            self.ended = False  # resumed session

        agent = self._agent(ev)
        tool = ev.get("tool_name")
        if name == "SessionStart":
            agent.set(WAITING, None, ts)
        elif name == "UserPromptSubmit":
            agent.set(WORKING, None, ts)
        elif name == "SubagentStart":
            agent._running = []
            agent.set(WORKING, None, ts)
        elif name == "SubagentStop":
            agent.finish(ts)
        elif name == "PreToolUse":
            agent.tool_start(ev.get("tool_use_id"), tool, ts)
        elif name in ("PostToolUse", "PostToolUseFailure"):
            agent.tool_end(ev.get("tool_use_id"), tool, ts)
        elif name == "Notification":
            if ev.get("notification_type") in WAITING_NOTIFICATIONS:
                agent.set(WAITING, agent.tool, ts)
        elif name in ("Stop", "StopFailure"):
            agent._running = []
            agent.set(WAITING, None, ts)

    def to_dict(self, now=None, lang=None, include_internal=False,
                stale_after=DEFAULT_STALE_AFTER):
        now = time.time() if now is None else now
        lab = i18n.labels(lang)
        agents = sorted(self.agents.values(),
                        key=lambda a: (not a.is_main, a.first_seen, a.id))
        # Subagents with an empty agent_type are Claude Code internals
        # (prompt suggestions, /btw): hidden unless asked for.
        if not include_internal:
            agents = [a for a in agents if a.is_main or a.type]
        out = [a.to_dict(now, lab) for a in agents]
        counts = {WORKING: 0, WAITING: 0, DONE: 0}
        for a in out:
            counts[a["status"]] += 1
        idle = None if self.last_event is None else max(0, now - self.last_event)
        return {
            "session_id": self.session_id,
            "started": self.started,
            "last_event": self.last_event,
            "ended": self.ended,
            "stale": bool(not self.ended and idle is not None
                          and idle > stale_after),
            "counts": counts,
            "headline": i18n.headline(counts, lang),
            "agents": out,
        }


def build_session(events, session_id=None):
    sid = session_id or next(
        (e.get("session_id") for e in events if e.get("session_id")), None)
    session = Session(sid)
    for ev in sorted(events, key=lambda e: _ts(e)):
        session.apply(ev)
    return session


def _ts(ev):
    try:
        return float(ev.get("ts"))
    except (TypeError, ValueError):
        return 0.0


# ---------------------------------------------------------------- public API

def session_files(directory=None):
    """Session JSONL files, newest activity first."""
    directory = directory or default_dir()
    try:
        names = [n for n in os.listdir(directory) if n.endswith(".jsonl")]
    except OSError:
        return []
    paths = [os.path.join(directory, n) for n in names]
    return sorted(paths, key=_mtime, reverse=True)


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return 0.0


def collect_session(path, now=None, lang=None, include_internal=False,
                    stale_after=DEFAULT_STALE_AFTER):
    """State of one session (main use case)."""
    sid = os.path.basename(path)[:-len(".jsonl")]
    return build_session(read_events(path), sid).to_dict(
        now, lang, include_internal, stale_after)


def collect_latest(directory=None, **kw):
    """State of the most recently active session, or None."""
    files = session_files(directory)
    return collect_session(files[0], **kw) if files else None


def collect_all(directory=None, now=None, lang=None, max_age=None,
                include_ended=True, **kw):
    """Advanced mode: several sessions (e.g. orchestrators), newest first.

    ``max_age`` drops sessions whose last event is older than that many
    seconds; ``include_ended=False`` keeps only live sessions.
    """
    now = time.time() if now is None else now
    sessions = []
    for path in session_files(directory):
        if max_age is not None and now - _mtime(path) > max_age * 2:
            continue  # cheap pre-filter before parsing
        st = collect_session(path, now=now, lang=lang, **kw)
        if st["last_event"] is None:
            continue
        if max_age is not None and now - st["last_event"] > max_age:
            continue
        if not include_ended and st["ended"]:
            continue
        sessions.append(st)
    sessions.sort(key=lambda s: s["last_event"], reverse=True)
    totals = {WORKING: 0, WAITING: 0, DONE: 0}
    for st in sessions:
        for k, v in st["counts"].items():
            totals[k] += v
    return {"generated": now, "sessions": sessions, "counts": totals,
            "headline": i18n.headline(totals, lang)}


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="zero-office-collector",
        description="Summarise zero-office hook events as JSON.")
    ap.add_argument("--dir", help="event directory (default: %(default)s)",
                    default=None)
    ap.add_argument("--session", help="session id (default: latest)")
    ap.add_argument("--all", action="store_true",
                    help="advanced: every session in the directory")
    ap.add_argument("--max-age", type=float, default=None,
                    help="with --all: skip sessions idle for longer (s)")
    ap.add_argument("--lang", choices=sorted(i18n.LABELS), default="en")
    ap.add_argument("--include-internal", action="store_true",
                    help="show Claude Code internal agents too")
    args = ap.parse_args(argv)
    directory = args.dir or default_dir()
    kw = {"lang": args.lang, "include_internal": args.include_internal}
    if args.all:
        out = collect_all(directory, max_age=args.max_age, **kw)
    elif args.session:
        out = collect_session(
            os.path.join(directory, os.path.basename(args.session) + ".jsonl"),
            **kw)
    else:
        out = collect_latest(directory, **kw)
    json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
