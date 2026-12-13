import io
import json
import os

import record_event

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "hook_payloads.jsonl")
SECRET = "TOP-SECRET-PROMPT-TEXT"


def payloads():
    with open(FIXTURE) as fh:
        return [json.loads(line) for line in fh]


def test_sanitize_keeps_only_allow_listed_metadata():
    for p in payloads():
        rec = record_event.sanitize(p, now=1000 + p["_t"])
        assert rec is not None
        assert set(rec) <= {"ts", "event", "session_id", "agent_id", "agent_type",
                            "tool_name", "tool_use_id", "notification_type", "source"}
        assert SECRET not in json.dumps(rec)


def test_sanitize_drops_unknown_and_invalid():
    assert record_event.sanitize(None) is None
    assert record_event.sanitize({"hook_event_name": "PreCompact", "session_id": "s"}) is None
    assert record_event.sanitize({"hook_event_name": "Stop"}) is None
    assert record_event.sanitize({"hook_event_name": "Stop", "session_id": 42}) is None


def test_session_id_cannot_escape_directory():
    rec = record_event.sanitize({"hook_event_name": "Stop", "session_id": "../../etc/passwd"}, now=1)
    assert "/" not in rec["session_id"]


def test_main_appends_to_session_file(tmp_path, monkeypatch):
    monkeypatch.setenv("ZERO_OFFICE_DIR", str(tmp_path))
    for p in payloads():
        assert record_event.main(io.StringIO(json.dumps(p))) == 0
    files = os.listdir(tmp_path)
    assert files == ["sess-demo-0001.jsonl"]
    text = (tmp_path / files[0]).read_text()
    assert len(text.splitlines()) == len(payloads())
    assert SECRET not in text
    assert "transcript_path" not in text and "cwd" not in text


def test_main_never_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("ZERO_OFFICE_DIR", str(tmp_path))
    assert record_event.main(io.StringIO("not json")) == 0
    assert record_event.main(io.StringIO("")) == 0
    assert os.listdir(tmp_path) == []


def test_hooks_json_points_at_script():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "hooks", "hooks.json")
    with open(path) as fh:
        cfg = json.load(fh)
    for event, entries in cfg["hooks"].items():
        assert event in record_event.EVENTS
        for h in entries[0]["hooks"]:
            assert h["command"] == 'python3 "${CLAUDE_PLUGIN_ROOT}/hooks/record_event.py"'
            assert h["async"] is True
    assert set(cfg["hooks"]) == record_event.EVENTS
