"""The dashboard: one local page, served from a thread inside the MCP server.

It does what the terminal does, through the queue: find, rate and apply to jobs, ask for anything, answer
questions. It also shows each job's files, the applications and token use. It can't
submit anything, change apply_policy, or set a verdict, a score, or the prepared and filled statuses:
submit_check trusts those.

Who can reach it:
  - it listens on 127.0.0.1 only, and answers only when Host is exactly that address (no DNS rebinding);
  - every data request needs the random token from the link, which travels in the URL fragment, so it is never
    sent to a server or left in a log;
  - another site's Origin is refused, and a change needs our own Origin;
  - the page runs only its own script (CSP nonce) and can't load or send anything elsewhere;
  - no text can become HTML or script in it: the CSP asks for trusted types and allows no way to make one.

The page is built from web/ into static/, which is committed, so nobody needs Node.js to use it.
Nothing here may write to stdout: it carries the MCP protocol.
"""
from __future__ import annotations

import base64
import binascii
import hmac
import json
import os
import secrets
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from . import answers, config, doctor, gate, outcomes, paths, permission, queue, resume, tracker, usage, versions

MAX_BODY = 64 * 1024
MAX_RESUME = 8 * 1024 * 1024
STATIC = paths.PACKAGE_DIR / "static"
ASSETS = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".woff2": "font/woff2"}
RESUME_TYPES = {".pdf": b"%PDF", ".docx": b"PK", ".tex": b""}      # and how such a file starts
JOB_FIELDS = ("job_id", "company", "title", "location", "url", "verdict", "fit_score", "status", "notes", "found_date")


class BadRequest(Exception):
    pass


# ---------------------------------------------------------------- reading
def _resume(job_id: str, facts: dict):
    """(the PDF to show for a job, "sent" | "current" | ""): the one it was sent with, if that was kept."""
    pdf = versions.sent_pdf(job_id)
    if pdf:
        return pdf, "sent"
    pdf = gate.job_pdf(job_id, facts)
    return pdf, "current" if pdf else ""


def _applications(rows: list[dict], changes: list[dict], entries: list[list[str]], facts: dict) -> list[dict]:
    sent = {e[1]: e[0] for e in entries if len(e) > 1}
    history: dict[str, list[dict]] = {}
    for h in changes:
        if h["new_status"] in tracker.APPLIED:
            history.setdefault(h["job_id"], []).append({"date": h["date"], "status": h["new_status"]})
    out = []
    for r in rows:
        if r["status"] not in tracker.APPLIED:
            continue
        hist = history.get(r["job_id"], [])
        date = sent.get(r["job_id"]) or next((h["date"] for h in hist if h["status"] == "submitted"), "")
        if date and not any(h["status"] == "submitted" for h in hist):
            hist = [{"date": date, "status": "submitted"}] + hist
        out.append({"job_id": r["job_id"], "date": date, "company": r["company"], "title": r["title"],
                    "url": r["url"], "status": r["status"], "note": r["notes"], "history": hist,
                    "resume": _resume(r["job_id"], facts)[1]})
    return sorted(out, key=lambda a: a["date"], reverse=True)


def _setup(facts: dict) -> dict:
    """Whether the profile still has to be made, and whether a master resume waits for the user's approval."""
    master = resume.master_path(facts)
    return {"needed": not master.is_file(), "draft": _draft(facts).is_file()}


def _draft(facts: dict):
    return (resume.master_path(facts).parent / resume.DRAFT_NAME).with_suffix(".pdf")


def state() -> dict:
    facts = config.facts(required=False)
    policy = config.policy(facts)
    rows = tracker.read_rows()
    q = queue.view()
    changes, entries = tracker.read_history(), gate.logged_entries(policy)
    return {
        "policy": {k: policy.get(k) is True for k in ("auto_submit", "auto_consent", "auto_verify_code")}
                  | {"left_today": queue.left_today(policy), "cap": policy.get("daily_submit_cap")},
        "setup": _setup(facts),
        "best": [r["job_id"] for r in queue.best_jobs()] if policy else [],
        "permission": permission.waiting() if q["worker_alive"] else None,
        "queue": q,
        "jobs": [{k: r.get(k) or "" for k in JOB_FIELDS} for r in rows],
        "applications": _applications(rows, changes, entries, facts),
        "outcomes": outcomes.panel(outcomes.applications(rows, changes, entries, policy)),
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


def do_task(b: dict) -> None:
    kind = _text(b, "kind")
    if kind == "setup":
        raise BadRequest("add your resume first")
    if not queue.add_task(kind, b.get("count"), _text(b, "text", required=False))[1]:
        raise BadRequest("That is already in the queue.")


def do_reply(b: dict) -> None:
    queue.reply(_text(b, "id"), _text(b, "text"))


def do_setup(b: dict) -> None:
    """The welcome page: keep the resume in the data folder and queue the setup. The session writes the profile."""
    name, want = _text(b, "name"), {k: " ".join(_text(b, k).split()) for k in ("roles", "places", "years")}
    kind = next((t for t in RESUME_TYPES if name.lower().endswith(t)), None)
    if kind is None:
        raise BadRequest("Choose a PDF, Word (.docx) or LaTeX (.tex) file.")
    if max(map(len, want.values())) > 500:
        raise BadRequest("that is too long")
    try:
        years = float(want["years"])
    except ValueError:
        years = -1
    if not 0 <= years <= 60:
        raise BadRequest("Type your years of experience as a number, such as 3. Use 0 if you are just starting.")
    try:
        data = base64.b64decode(_text(b, "file"), validate=True)
    except (binascii.Error, ValueError) as e:
        raise BadRequest("That file could not be read. Try again.") from e
    if len(data) > MAX_RESUME:
        raise BadRequest("That file is too big. The limit is 8 MB.")
    if not data.startswith(RESUME_TYPES[kind]):
        raise BadRequest(f"That doesn't look like a {kind} file.")
    if any(e["kind"] == "setup" and e["state"] in queue.OPEN for e in queue.view()["entries"]):
        raise BadRequest("Setup is already running.")
    path = paths.resume_dir() / f"original{kind}"           # our own name, never the one the browser sent
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    queue.add_task("setup", text=f"Resume: {path}\nRoles I want: {want['roles']}\nWhere: {want['places']}\n"
                                 f"Years of full-time experience: {want['years']}")


def do_draft(b: dict) -> None:
    """Open the master resume that waits for the user's approval."""
    pdf = _draft(config.facts(required=False))
    if not pdf.is_file():
        raise BadRequest("There is no draft to look at yet.")
    _open_file(str(pdf))


# Files of one tracked job, for reading. The job ID must be in the tracker, so it can't name another folder.
DOCS = {"triage": "triage.md", "answers": "answers.md", "posting": "jd.md"}
MAX_DOC = 200_000


def _job(b: dict) -> str:
    job_id = _text(b, "job_id")
    if tracker.get_row(job_id) is None:
        raise BadRequest("that job is not in the tracker")
    return job_id


def do_job(b: dict) -> dict:
    job_id = _job(b)
    d, out = paths.job_dir(job_id), {}
    for key, name in DOCS.items():
        f = d / name
        out[key] = f.read_text(encoding="utf-8", errors="replace")[:MAX_DOC] if f.is_file() else ""
    return {"docs": out, "resume": _resume(job_id, config.facts(required=False))[1]}


def do_resume(b: dict) -> None:
    """Open the job's PDF in the computer's own viewer: the one that was sent, once it has been."""
    pdf = _resume(_job(b), config.facts(required=False))[0]
    if pdf is None:
        raise BadRequest("There is no resume for this job yet.")
    _open_file(str(pdf))


def _open_file(path: str) -> None:
    if sys.platform == "win32":
        os.startfile(path)
        return
    try:                                                # never let it write to stdout: that carries MCP
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError as e:
        raise BadRequest(f"It could not be opened: {path}") from e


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
        if fields["status"] not in tracker.APPLIED:
            raise BadRequest("that is not an outcome")
    if "note" in b:
        fields["notes"] = _text(b, "note", required=False)[:1000]
    row = tracker.get_row(job_id)
    if row is None or row["status"] not in tracker.APPLIED:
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


ACTIONS = {"setup": do_setup, "draft": do_draft, "add": do_add, "apply": do_apply, "task": do_task, "reply": do_reply, "job": do_job, "resume": do_resume, "retry": do_retry, "sent": do_sent, "remove": do_remove,
           "answer": do_answer, "outcome": do_outcome, "log": do_log}
REFUSED = (BadRequest, queue.QueueError, tracker.TrackerError, config.ConfigError, ValueError)


# ---------------------------------------------------------------- HTTP
def _asset(path: str):
    """The built file this exact path names, if there is one. The request never becomes a file path."""
    return next((f for f in STATIC.iterdir() if path == "/" + f.name and f.suffix in ASSETS and f.is_file()), None)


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
            page = (STATIC / "index.html").read_text(encoding="utf-8").replace("__NONCE__", nonce)
            self._send(200, page.encode(), "text/html; charset=utf-8", f"default-src 'none'; connect-src 'self'; "
                       f"font-src 'self'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; "
                       f"require-trusted-types-for 'script'; trusted-types 'none'")
        elif asset := _asset(path):                     # the program itself, no data in it, so no token
            self._send(200, asset.read_bytes(), ASSETS[asset.suffix])
        elif path != "/api/state":
            self._json(404, {"error": "not found"})
        elif self._authorized():
            self.server.seen = time.monotonic()
            self._run(state)

    def do_POST(self) -> None:
        self.close_connection = True
        if not self._allowed(change=True) or not self._authorized():
            return
        name = urlsplit(self.path).path.removeprefix("/api/")
        action, limit = ACTIONS.get(name), MAX_RESUME * 4 // 3 + MAX_BODY if name == "setup" else MAX_BODY
        if action is None:
            return self._json(404, {"error": "not found"})
        length = self.headers.get("Content-Length") or ""
        if not length.isdigit() or int(length) > limit:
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
        self.seen: float | None = None                  # when an open page last asked for data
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


PAGE_GONE = 10                                          # seconds; an open page asks every 3


def show() -> bool:
    """Open the page in the user's browser, unless it is open already. False if it couldn't be opened.
    A page in a background tab stops asking, so it may be opened a second time."""
    start()
    if _running.seen is not None and time.monotonic() - _running.seen < PAGE_GONE:
        return True
    try:
        _open_file(_running.link)
        return True
    except (BadRequest, OSError):
        return False
