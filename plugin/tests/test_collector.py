import json
import os

import record_event
from zero_office import collector

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "hook_payloads.jsonl")
BASE = 1_700_000_000.0


def record(directory, rows):
    """Run invented hook payloads through the real hook sanitizer."""
    for p in rows:
        rec = record_event.sanitize(p, now=BASE + p["_t"])
        if rec:
            record_event.append(rec, str(directory))


def demo_payloads():
    with open(FIXTURE) as fh:
        return [json.loads(line) for line in fh]


def ev(t, event, session="s1", **kw):
    d = {"_t": t, "hook_event_name": event, "session_id": session}
    d.update(kw)
    return d


def by_id(state):
    return {a["id"]: a for a in state["agents"]}


def test_main_session_with_subagents_live(tmp_path):
    record(tmp_path, demo_payloads())
    st = collector.collect_latest(str(tmp_path), now=BASE + 30)
    assert st["session_id"] == "sess-demo-0001"
    agents = by_id(st)
    assert list(agents) == ["main", "ag_a", "ag_b"]  # internal agent hidden
    main = agents["main"]
    assert (main["status"], main["tool"], main["role"]) == ("working", "Agent", "main")
    assert main["name"] == "Main session"
    rev = agents["ag_a"]
    assert (rev["status"], rev["tool"], rev["name"]) == ("done", None, "code-reviewer")
    assert rev["since"] == BASE + 21 and rev["for_seconds"] == 9
    tst = agents["ag_b"]
    assert (tst["status"], tst["tool"], tst["status_label"]) == ("waiting", "Bash", "Waiting")
    assert tst["since"] == BASE + 15
    assert st["counts"] == {"working": 1, "waiting": 1, "done": 1}
    assert st["headline"] == "3 agents · 1 working · 1 waiting · 1 done"
    assert not st["ended"] and not st["stale"]


def test_internal_agents_can_be_shown(tmp_path):
    record(tmp_path, demo_payloads())
    st = collector.collect_latest(str(tmp_path), now=BASE + 30, include_internal=True)
    assert by_id(st)["ag_internal"]["status"] == "done"


def test_spanish_labels_optional(tmp_path):
    record(tmp_path, demo_payloads())
    st = collector.collect_latest(str(tmp_path), now=BASE + 30, lang="es")
    agents = by_id(st)
    assert agents["main"]["name"] == "Sesión principal"
    assert agents["ag_b"]["status_label"] == "Esperando"
    assert agents["main"]["status"] == "working"  # states stay in English
    assert st["headline"].startswith("3 agentes")


def test_prompt_stop_cycle_and_since(tmp_path):
    record(tmp_path, [
        ev(0, "SessionStart"),
        ev(10, "UserPromptSubmit"),
        ev(11, "PreToolUse", tool_name="Bash", tool_use_id="t1"),
        ev(12, "Notification", notification_type="permission_prompt"),
        ev(20, "PostToolUse", tool_name="Bash", tool_use_id="t1"),
        ev(25, "Stop"),
    ])
    path = os.path.join(str(tmp_path), "s1.jsonl")
    events = collector.read_events(path)
    s = collector.build_session(events[:1])
    assert s.to_dict(BASE)["agents"][0]["status"] == "waiting"
    s = collector.build_session(events[:3])
    a = s.to_dict(BASE + 11)["agents"][0]
    assert (a["status"], a["tool"], a["since"]) == ("working", "Bash", BASE + 11)
    s = collector.build_session(events[:4])
    a = s.to_dict(BASE + 12)["agents"][0]
    assert (a["status"], a["tool"]) == ("waiting", "Bash")
    s = collector.build_session(events[:5])
    a = s.to_dict(BASE + 20)["agents"][0]
    assert (a["status"], a["tool"]) == ("working", None)
    a = collector.collect_session(path, now=BASE + 40)["agents"][0]
    assert (a["status"], a["since"], a["for_seconds"], a["tool_calls"]) == ("waiting", BASE + 25, 15, 1)


def test_parallel_tools_show_newest_still_running(tmp_path):
    record(tmp_path, [
        ev(0, "PreToolUse", tool_name="Read", tool_use_id="a"),
        ev(1, "PreToolUse", tool_name="Grep", tool_use_id="b"),
        ev(2, "PostToolUse", tool_name="Grep", tool_use_id="b"),
    ])
    a = collector.collect_latest(str(tmp_path), now=BASE + 3)["agents"][0]
    assert a["tool"] == "Read"


def test_subagent_without_start_and_resume(tmp_path):
    record(tmp_path, [
        ev(0, "PreToolUse", agent_id="x", agent_type="explorer", tool_name="Glob", tool_use_id="g"),
        ev(1, "SubagentStop", agent_id="x", agent_type="explorer"),
        ev(5, "SubagentStart", agent_id="x", agent_type="explorer"),
    ])
    x = by_id(collector.collect_latest(str(tmp_path), now=BASE + 6))["x"]
    assert (x["status"], x["tool"], x["since"]) == ("working", None, BASE + 5)


def test_session_end_marks_everyone_done(tmp_path):
    record(tmp_path, [
        ev(0, "SessionStart"),
        ev(1, "SubagentStart", agent_id="x", agent_type="explorer"),
        ev(2, "SessionEnd"),
    ])
    st = collector.collect_latest(str(tmp_path), now=BASE + 3)
    assert st["ended"]
    assert {a["status"] for a in st["agents"]} == {"done"}


def test_stale_flag(tmp_path):
    record(tmp_path, [ev(0, "UserPromptSubmit")])
    st = collector.collect_latest(str(tmp_path), now=BASE + 10_000)
    assert st["stale"] and st["agents"][0]["status"] == "working"


def test_tolerates_garbage_lines(tmp_path):
    record(tmp_path, [ev(0, "SessionStart"), ev(1, "UserPromptSubmit")])
    with open(tmp_path / "s1.jsonl", "a") as fh:
        fh.write("not json\n[1,2]\n{\"event\": \"Stop\"}\n{\"ts\": 5, \"ev")
    st = collector.collect_latest(str(tmp_path), now=BASE + 2)
    assert st["agents"][0]["status"] == "working"


def test_missing_directory():
    assert collector.collect_latest("/nonexistent/zero-office") is None
    assert collector.collect_all("/nonexistent/zero-office")["sessions"] == []


def test_advanced_mode_several_sessions(tmp_path):
    record(tmp_path, [
        ev(0, "SessionStart", session="orch-a"),
        ev(1, "SubagentStart", session="orch-a", agent_id="w1", agent_type="worker"),
        ev(2, "SubagentStart", session="orch-a", agent_id="w2", agent_type="worker"),
        ev(3, "SubagentStop", session="orch-a", agent_id="w1", agent_type="worker"),
        ev(0, "UserPromptSubmit", session="orch-b"),
        ev(9, "PreToolUse", session="orch-b", tool_name="Edit", tool_use_id="e"),
        ev(-5000, "SessionStart", session="old"),
        ev(-4999, "SessionEnd", session="old"),
    ])
    for name, t in (("orch-a", 3), ("orch-b", 9), ("old", -4999)):
        os.utime(tmp_path / f"{name}.jsonl", (BASE + t, BASE + t))
    out = collector.collect_all(str(tmp_path), now=BASE + 10)
    assert [s["session_id"] for s in out["sessions"]] == ["orch-b", "orch-a", "old"]
    assert out["counts"] == {"working": 2, "waiting": 1, "done": 2}
    out = collector.collect_all(str(tmp_path), now=BASE + 10, max_age=600)
    assert [s["session_id"] for s in out["sessions"]] == ["orch-b", "orch-a"]
    out = collector.collect_all(str(tmp_path), now=BASE + 10, include_ended=False)
    assert "old" not in [s["session_id"] for s in out["sessions"]]


def test_cli_outputs_json(tmp_path, capsys):
    record(tmp_path, demo_payloads())
    assert collector.main(["--dir", str(tmp_path), "--session", "sess-demo-0001"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["session_id"] == "sess-demo-0001" and len(out["agents"]) == 3
    assert collector.main(["--dir", str(tmp_path), "--all", "--lang", "es"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["headline"].startswith("3 agentes")
