"""zero-office local server: the office page plus a live JSON API.

Stdlib only. Listens on 127.0.0.1 (a free port by default), never on the
network, and makes no outbound requests. Endpoints:

  GET /             the office page (one ZERO per agent)
  GET /api/state    collector state: ?session=<id> for one session,
                    ?all=1 for every recent session; default: the
                    session the server was started for, else the latest
  GET /zero.json    the ZERO art layers (CC BY-NC 4.0, see LICENSE-ART)
  GET /healthz      "zero-office ok"

``--background`` starts a detached server (or reuses the running one),
prints its URL and returns; ``--stop`` stops it. The pid/port live in
``<data dir>/server.json``.
"""
import argparse
import html
import json
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from zero_office import collector  # noqa: E402
else:
    from . import collector

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, "web")
HOST = "127.0.0.1"
HEALTH = b"zero-office ok"


def state_file(directory):
    return os.path.join(directory, "server.json")


def current_state(directory, session=None, all_sessions=False, lang="en"):
    lang = lang if lang in collector.i18n.LABELS else "en"
    if all_sessions:
        return collector.collect_all(directory, lang=lang, max_age=24 * 3600)
    sid = os.path.basename(session or "")
    path = os.path.join(directory, sid + ".jsonl")
    if sid and os.path.exists(path):
        return collector.collect_session(path, lang=lang)
    return collector.collect_latest(directory, lang=lang)


def render_page(template, state):
    """First paint without JavaScript: one card per agent (a ZERO each)."""
    sessions = [] if not state else state.get("sessions", [state])
    cards = []
    for st in sessions:
        for a in st["agents"]:
            e = lambda v: html.escape(str(v), quote=True)  # noqa: E731
            cards.append(
                f'<div class="card zero{" main" if a["role"] == "main" else ""}"'
                f' data-agent="{e(a["id"])}"'
                f' data-key="{e(st["session_id"])}/{e(a["id"])}"'
                f' data-status="{e(a["status"])}">'
                '<canvas width="96" height="60"></canvas><div class="b">'
                f'<h2>{e(a["name"])}</h2><span class="st {e(a["status"])}">'
                f'{e(a["status_label"])}</span></div></div>')
    if sessions:
        headline = state["headline"]
        meta = (f"Session {sessions[0]['session_id']}" if len(sessions) == 1
                else f"{len(sessions)} sessions")
    else:
        headline, meta = "No sessions yet", ""
    return (template.replace("<!--CARDS-->", "".join(cards))
            .replace("<!--HEADLINE-->", html.escape(headline))
            .replace("<!--META-->", html.escape(meta)))


def make_handler(directory, default_session):
    class Handler(BaseHTTPRequestHandler):
        server_version = "zero-office"

        def log_message(self, *args):  # quiet
            pass

        def _send(self, code, body, ctype):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; "
                "style-src 'self' 'unsafe-inline'; script-src 'self' "
                "'unsafe-inline'; connect-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def _file(self, name, ctype):
            try:
                with open(os.path.join(WEB, name), "rb") as fh:
                    self._send(200, fh.read(), ctype)
            except OSError:
                self._send(404, b"not found", "text/plain")

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            q = urllib.parse.parse_qs(url.query)
            lang = (q.get("lang") or ["en"])[0]
            session = (q.get("session") or [default_session or ""])[0]
            if url.path in ("/", "/index.html"):
                try:
                    with open(os.path.join(WEB, "index.html"),
                              encoding="utf-8") as fh:
                        tpl = fh.read()
                except OSError:
                    return self._send(404, b"not found", "text/plain")
                page = render_page(tpl, current_state(
                    directory, session, bool(q.get("all")), lang))
                return self._send(200, page.encode("utf-8"),
                                  "text/html; charset=utf-8")
            if url.path == "/zero.json":
                return self._file("zero.json", "application/json")
            if url.path == "/healthz":
                return self._send(200, HEALTH, "text/plain")
            if url.path == "/api/state":
                out = current_state(directory, session, bool(q.get("all")),
                                    lang)
                body = json.dumps(out, ensure_ascii=False).encode("utf-8")
                return self._send(200, body, "application/json; charset=utf-8")
            self._send(404, b"not found", "text/plain")

    return Handler


def serve(directory, port, session, record):
    os.makedirs(directory, exist_ok=True)
    httpd = ThreadingHTTPServer((HOST, port), make_handler(directory, session))
    port = httpd.server_address[1]
    if record:
        tmp = state_file(directory) + ".tmp"
        with open(tmp, "w") as fh:
            json.dump({"pid": os.getpid(), "port": port, "host": HOST}, fh)
        os.replace(tmp, state_file(directory))
    print(f"zero-office: http://{HOST}:{port}/", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def running(directory):
    """(pid, port) of a live server for this data dir, else None."""
    try:
        with open(state_file(directory)) as fh:
            st = json.load(fh)
        url = f"http://{HOST}:{int(st['port'])}/healthz"
        with urllib.request.urlopen(url, timeout=1) as r:
            if r.read() == HEALTH:
                return int(st["pid"]), int(st["port"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def start_background(directory, session):
    os.makedirs(directory, exist_ok=True)
    live = running(directory)
    if live:
        return live
    try:
        os.remove(state_file(directory))
    except OSError:
        pass
    cmd = [sys.executable, os.path.abspath(__file__), "--dir", directory,
           "--port", "0", "--record"]
    if session:
        cmd += ["--session", session]
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True,
                     close_fds=True)
    deadline = time.time() + 10
    while time.time() < deadline:
        live = running(directory)
        if live:
            return live
        time.sleep(0.1)
    return None


def stop(directory):
    live = running(directory)
    if not live:
        return False
    import signal
    try:
        os.kill(live[0], signal.SIGTERM)
    except OSError:
        return False
    try:
        os.remove(state_file(directory))
    except OSError:
        pass
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(prog="zero-office-server",
                                 description="Serve the ZERO office locally.")
    ap.add_argument("--dir", default=None, help="event directory")
    ap.add_argument("--port", type=int, default=0, help="0 = any free port")
    ap.add_argument("--session", default=None,
                    help="session to show by default (else the latest)")
    ap.add_argument("--background", action="store_true",
                    help="start detached (or reuse), print the URL, exit")
    ap.add_argument("--stop", action="store_true", help="stop the server")
    ap.add_argument("--record", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    directory = args.dir or collector.default_dir()
    session = args.session
    if session and (session.startswith("${") or "/" in session):
        session = None  # placeholder not substituted
    if args.stop:
        print("zero-office: stopped" if stop(directory)
              else "zero-office: not running")
        return 0
    if args.background:
        live = start_background(directory, session)
        if not live:
            print("zero-office: could not start the server", file=sys.stderr)
            return 1
        q = f"?session={urllib.parse.quote(session)}" if session else ""
        print(f"ZERO office: http://{HOST}:{live[1]}/{q}")
        print("Local only (127.0.0.1). Stop it with: python3 "
              f"\"{os.path.abspath(__file__)}\" --stop")
        return 0
    serve(directory, args.port, session, args.record)
    return 0


if __name__ == "__main__":
    sys.exit(main())
