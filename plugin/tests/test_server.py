import json
import os
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from zero_office import server

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "hook_payloads.jsonl")


def _write_session(tmp_path):
    sid = "sess-x"
    evs = [
        {"ts": 1, "event": "SessionStart", "session_id": sid},
        {"ts": 2, "event": "UserPromptSubmit", "session_id": sid},
        {"ts": 3, "event": "SubagentStart", "session_id": sid,
         "agent_id": "a1", "agent_type": "Explore"},
        {"ts": 4, "event": "SubagentStop", "session_id": sid,
         "agent_id": "a1", "agent_type": "Explore"},
    ]
    (tmp_path / f"{sid}.jsonl").write_text(
        "".join(json.dumps(e) + "\n" for e in evs))
    return sid


def test_render_page_one_card_per_agent(tmp_path):
    sid = _write_session(tmp_path)
    st = server.current_state(str(tmp_path), sid)
    page = server.render_page("<!--HEADLINE-->|<!--CARDS-->", st)
    assert page.count('data-agent="') == 2
    assert ">Working<" in page and ">Done<" in page


def test_render_page_escapes(tmp_path):
    st = {"session_id": "s", "headline": "<b>", "agents": [{
        "id": "<x>", "role": "subagent", "name": "<img>", "status": "done",
        "status_label": "Done"}]}
    page = server.render_page("<!--HEADLINE--><!--CARDS-->", st)
    assert "<img>" not in page and "&lt;b&gt;" in page


def test_http_api_and_page(tmp_path):
    sid = _write_session(tmp_path)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0),
                                server.make_handler(str(tmp_path), sid))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        st = json.load(urllib.request.urlopen(base + "/api/state"))
        assert len(st["agents"]) == 2
        page = urllib.request.urlopen(base + "/").read().decode()
        assert "googleapis" not in page
        assert page.count('class="card zero') >= 2
        assert urllib.request.urlopen(base + "/healthz").read() == server.HEALTH
    finally:
        httpd.shutdown()
        httpd.server_close()
