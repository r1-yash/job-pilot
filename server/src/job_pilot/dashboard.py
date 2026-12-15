"""The dashboard: one local page, served from a thread inside the MCP server.

It shows the tracker, the queue, the open questions and token use, and lets the user act on them. It can't
submit anything, change apply_policy, or set a verdict, a score, or the prepared and filled statuses:
submit_check trusts those.

Who can reach it:
  - it listens on 127.0.0.1 only, and answers only when Host is exactly that address (no DNS rebinding);
  - every data request needs the random token from the link, which travels in the URL fragment, so it is never
    sent to a server or left in a log;
  - another site's Origin is refused, and a change needs our own Origin;
  - the page runs only its own script (CSP nonce) and can't load or send anything elsewhere.
Nothing here may write to stdout: it carries the MCP protocol.
"""
from __future__ import annotations

import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from . import answers, config, doctor, gate, paths, permission, queue, tracker, usage

MAX_BODY = 64 * 1024
OUTCOMES = ("submitted", "interview", "offer", "rejected")
JOB_FIELDS = ("job_id", "company", "title", "location", "url", "verdict", "fit_score", "status", "notes", "found_date")


class BadRequest(Exception):
    pass


# ---------------------------------------------------------------- reading
def _applications(rows: list[dict], policy: dict) -> list[dict]:
    sent = {e[1]: e[0] for e in gate.logged_entries(policy) if len(e) > 1}
    history: dict[str, list[dict]] = {}
    for h in tracker.read_history():
        if h["new_status"] in OUTCOMES:
            history.setdefault(h["job_id"], []).append({"date": h["date"], "status": h["new_status"]})
    out = []
    for r in rows:
        if r["status"] not in OUTCOMES:
            continue
        hist = history.get(r["job_id"], [])
        date = sent.get(r["job_id"]) or next((h["date"] for h in hist if h["status"] == "submitted"), "")
        if date and not any(h["status"] == "submitted" for h in hist):
            hist = [{"date": date, "status": "submitted"}] + hist
        out.append({"job_id": r["job_id"], "date": date, "company": r["company"], "title": r["title"],
                    "url": r["url"], "status": r["status"], "note": r["notes"], "history": hist})
    return sorted(out, key=lambda a: a["date"], reverse=True)


def state() -> dict:
    facts = config.facts(required=False)
    policy = config.policy(facts)
    rows = tracker.read_rows()
    q = queue.view()
    return {
        "auto_submit": policy.get("auto_submit") is True,
        "permission": permission.waiting() if q["worker_alive"] else None,
        "queue": q,
        "jobs": [{k: r.get(k) or "" for k in JOB_FIELDS} for r in rows],
        "applications": _applications(rows, policy),
        "questions": [{"key": k, "label": answers.label(k), "kind": answers.kind(k)}
                      for k in doctor._nulls(facts.get("answers") or {}, "answers") if answers.KEY.fullmatch(k)],
        "tokens": usage.snapshot({r["job_id"]: r for r in rows}),
    }


# ---------------------------------------------------------------- acting
def _text(body: dict, key: str, required: bool = True) -> str:
    v = body.get(key)
    if v is None and not required:
        return ""
    if not isinstance(v, str) or (required and not v.strip()):
        raise BadRequest(f"{key} is missing")
    return v


def do_add(b: dict) -> None:
    if not queue.add(url=_text(b, "url"))[1]:
        raise BadRequest("That job is already in the queue.")


def do_apply(b: dict) -> None:
    queue.add(job_id=_text(b, "job_id"))


def do_retry(b: dict) -> None:
    queue.retry(_text(b, "id"), prepare_anyway=b.get("prepare_anyway") is True)


def do_sent(b: dict) -> None:
    if not isinstance(b.get("sent"), bool):
        raise BadRequest("sent is missing")
    queue.sent(_text(b, "id"), b["sent"])


def do_remove(b: dict) -> None:
    queue.remove(_text(b, "id"))


def do_answer(b: dict) -> None:
    key, value, entry = _text(b, "key"), _text(b, "value"), _text(b, "entry", required=False)
    asked = entry and any(e["id"] == entry and key in e["questions"] for e in queue.view()["entries"])
    if entry and not asked:
        raise BadRequest("That question is no longer open.")
    if key == queue.COMPANY and asked:
        queue.answered(entry, key, value)
        return
    answers.save(key, value, replace=bool(asked))
    queue.answer_everywhere(key)


def do_outcome(b: dict) -> None:
    job_id, fields = _text(b, "job_id"), {}
    if "status" in b:
        fields["status"] = _text(b, "status")
        if fields["status"] not in OUTCOMES:
            raise BadRequest("that is not an outcome")
    if "note" in b:
        fields["notes"] = _text(b, "note", required=False)[:1000]
    row = tracker.get_row(job_id)
    if row is None or row["status"] not in OUTCOMES:
        raise BadRequest("that job has no application yet")
    tracker.update(job_id, fields)


def do_log(b: dict) -> None:
    url = _text(b, "url", required=False).strip()
    if url and urlsplit(url).scheme not in ("http", "https"):
        raise BadRequest("The link must start with https://")
    company, title = _text(b, "company"), _text(b, "title")
    if max(len(company), len(title), len(url)) > 2000:
        raise BadRequest("that is too long")
    out = gate.submit_log(company=company, title=title, url=url)
    if out.startswith("already"):
        raise BadRequest("You already added this application.")
    if out.startswith("ERROR"):
        raise BadRequest(out)


ACTIONS = {"add": do_add, "apply": do_apply, "retry": do_retry, "sent": do_sent, "remove": do_remove,
           "answer": do_answer, "outcome": do_outcome, "log": do_log}
REFUSED = (BadRequest, queue.QueueError, tracker.TrackerError, config.ConfigError, ValueError)


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server: "Dashboard"
    timeout = 30
    server_version, sys_version = "job-pilot", ""

    def log_message(self, *args) -> None:              # the default writes every request to stderr
        pass

    def _send(self, code: int, body: bytes, kind: str, csp: str = "default-src 'none'") -> None:
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                     "Content-Security-Policy": csp + "; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
                     "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                     "Cross-Origin-Resource-Policy": "same-origin"}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data: dict) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

    def _allowed(self, change: bool) -> bool:
        origin = self.headers.get("Origin")             # browsers leave it out on plain same-origin reads
        if self.headers.get("Host") != self.server.address or (origin is None and change) \
                or (origin is not None and origin != f"http://{self.server.address}"):
            self._json(403, {"error": "refused"})
            return False
        return True

    def _authorized(self) -> bool:
        if hmac.compare_digest((self.headers.get("X-Token") or "").encode(), self.server.token.encode()):
            return True
        self._json(403, {"error": "This link has expired."})
        return False

    def do_GET(self) -> None:
        self.close_connection = True
        if not self._allowed(change=False):
            return
        path = urlsplit(self.path).path
        if path == "/":
            nonce = secrets.token_urlsafe(16)
            page = (paths.PACKAGE_DIR / "dashboard.html").read_text(encoding="utf-8").replace("__NONCE__", nonce)
            self._send(200, page.encode(), "text/html; charset=utf-8", f"default-src 'none'; connect-src 'self'; "
                       f"script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'")
        elif path != "/api/state":
            self._json(404, {"error": "not found"})
        elif self._authorized():
            self._run(state)

    def do_POST(self) -> None:
        self.close_connection = True
        if not self._allowed(change=True) or not self._authorized():
            return
        action = ACTIONS.get(urlsplit(self.path).path.removeprefix("/api/"))
        if action is None:
            return self._json(404, {"error": "not found"})
        length = self.headers.get("Content-Length") or ""
        if not length.isdigit() or int(length) > MAX_BODY:
            return self._json(413, {"error": "that is too long"})
        try:
            body = json.loads(self.rfile.read(int(length)))
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self._json(400, {"error": "bad request"})
        self._run(lambda: action(body) or {"ok": True})

    def _run(self, work) -> None:
        try:
            data = work()
        except REFUSED as e:
            return self._json(400, {"error": str(e)[:1].upper() + str(e)[1:]})
        except Exception as e:                          # the page must get an answer, and the server must live on
            return self._json(500, {"error": f"Something went wrong ({type(e).__name__}: {e})"})
        self._json(200, data)


class Dashboard(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.token = secrets.token_urlsafe(32)
        self.address = f"127.0.0.1:{self.server_address[1]}"

    @property
    def link(self) -> str:
        return f"http://{self.address}/#token={self.token}"

    def handle_error(self, request, client_address) -> None:   # a closed tab is not an error worth printing
        pass


_running: Dashboard | None = None
_guard = threading.Lock()


def start() -> str:
    """Start the page, or return the link of the one this process already serves."""
    global _running
    with _guard:
        if _running is None:
            _running = Dashboard()
            threading.Thread(target=_running.serve_forever, name="dashboard", daemon=True).start()
        return _running.link
