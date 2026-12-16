from __future__ import annotations

import base64
import http.client
import json
import re
import shutil

import pytest
import yaml

from conftest import make_row
from job_pilot import config, dashboard, gate, paths, queue, server, tracker, usage

JOB = "examplecorp__1"


@pytest.fixture
def web(home, monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "no-logs"))
    shutil.copy(paths.TEMPLATES / "facts.example.yaml", home / "facts.yaml")
    tracker.append_new([make_row(JOB, title="<img src=x onerror=alert(1)>"), make_row("examplecorp__2")])
    monkeypatch.setattr(dashboard, "_running", None)
    monkeypatch.setattr(dashboard, "_open_file", lambda path: None)      # tests never open a browser
    link = dashboard.start()
    yield Client(link, home)
    dashboard._running.shutdown()
    dashboard._running.server_close()
    for lock in queue._held.values():
        lock.release()
    queue._held.clear()


class Client:
    def __init__(self, link, home):
        self.home, (self.base, self.token) = home, link.split("/#token=")
        self.host = self.base.removeprefix("http://")

    def ask(self, path, body=None, **headers):
        h = {"Host": self.host, "X-Token": self.token, **({"Origin": self.base} if body is not None else {}), **headers}
        c = http.client.HTTPConnection(self.host, timeout=20)
        c.putrequest("POST" if body is not None else "GET", path, skip_host=True, skip_accept_encoding=True)
        raw = json.dumps(body).encode() if body is not None else b""
        for k, v in {**h, "Content-Length": str(len(raw))}.items():
            if v is not None:
                c.putheader(k, v)
        c.endheaders(raw)
        r = c.getresponse()
        text = r.read().decode()
        return r.status, (json.loads(text) if "json" in r.headers["Content-Type"] else text), r.headers

    def do(self, action, **body):
        return self.ask("/api/" + action, body)[:2]

    def state(self):
        code, data, _ = self.ask("/api/state")
        assert code == 200, data
        return data


# ---------------------------------------------------------------- who may ask
def test_listens_on_this_computer_only(web):
    assert dashboard._running.server_address[0] == "127.0.0.1"
    assert dashboard.start().endswith(web.token) and web.token in server.open_dashboard()   # one page, one link


@pytest.mark.parametrize("headers", [
    {"X-Token": None}, {"X-Token": "wrong"}, {"Host": "evil.example.com"}, {"Host": "localhost"},
    {"Origin": "https://evil.example.com"}, {"Origin": "null"}])
def test_strangers_are_refused(web, headers):
    assert web.ask("/api/state", **headers)[0] == 403
    assert web.ask("/api/apply", {"job_id": JOB}, **headers)[0] == 403
    assert queue.view()["entries"] == []


def test_changes_need_our_origin(web):
    assert web.ask("/api/apply", {"job_id": JOB}, Origin=None)[0] == 403
    assert web.ask("/api/state", Origin=None)[0] == 200


def test_page_is_locked_down_and_holds_no_data(web):
    code, page, h = web.ask("/", **{"X-Token": None})
    assert code == 200 and "__NONCE__" not in page and web.token not in page and JOB not in page
    csp = h["Content-Security-Policy"]
    rules = dict(r.strip().split(" ", 1) for r in csp.split(";"))
    nonce = rules["script-src"].removeprefix("'nonce-").removesuffix("'")
    assert rules["script-src"] == rules["style-src"] == f"'nonce-{nonce}'" and len(nonce) > 15
    assert rules["default-src"] == "'none'" and rules["connect-src"] == rules["font-src"] == "'self'"
    assert rules["base-uri"] == rules["form-action"] == rules["frame-ancestors"] == "'none'"
    assert rules["require-trusted-types-for"] == "'script'" and rules["trusted-types"] == "'none'"
    assert "unsafe" not in csp and "http" not in csp and "*" not in csp and h["Referrer-Policy"] == "no-referrer"
    assert web.ask("/")[2]["Content-Security-Policy"] != csp
    # every script and stylesheet is one of our files and carries the nonce; nothing is written into the page itself
    tags = re.findall(r"<(?:script|link|style)\b[^>]*>", page)
    assert tags and all(f'nonce="{nonce}"' in t for t in tags if "icon" not in t)
    assert "<style" not in page and " style=" not in page and not re.search(r"\son\w+=", page)
    assert re.findall(r"<script\b[^>]*>(.*?)</script>", page, re.S) == [""]
    assert all(u.startswith(("/", "data:")) and not u.startswith("//") for u in re.findall(r'(?:src|href)="([^"]*)"', page))


def test_page_files_are_served_by_exact_name_only(web):
    page = web.ask("/")[1]
    for name in re.findall(r'(?:src|href)="/([^"]+)"', page):
        assert web.ask("/" + name, **{"X-Token": None})[0] == 200, name
    for name, kind in {"app.js": "text/javascript", "index.css": "text/css"}.items():
        code, text, h = web.ask("/" + name, **{"X-Token": None})
        assert code == 200 and h["Content-Type"].startswith(kind) and h["X-Content-Type-Options"] == "nosniff"
        assert web.token not in text and JOB not in text and "__NONCE__" not in text
        assert web.ask("/" + name, Host="evil.example.com")[0] == 403
    (web.home / "app.css").write_text("not ours")
    for path in ("/index.html", "/app.css", "/../facts.yaml", "/static/app.js", "/%2e%2e/dashboard.py",
                 "/../dashboard.py", "/app.js/", "/facts.yaml"):
        assert web.ask(path)[0] == 404, path


def test_page_never_turns_text_into_html_or_calls_out():
    source = [f for f in (paths.PLUGIN_ROOT / "web").rglob("*")
              if f.suffix in (".ts", ".tsx", ".css", ".html") and "node_modules" not in f.parts]
    assert len(source) > 20
    for f in source:
        text = f.read_text(encoding="utf-8")
        for risky in ("dangerouslySetInnerHTML", "innerHTML", "insertAdjacentHTML", "outerHTML", "document.write",
                      "createContextualFragment", "DOMParser", "srcdoc", "eval(", "new Function", "javascript:",
                      "createPolicy", "sendBeacon", "WebSocket", "EventSource", "XMLHttpRequest"):
            assert risky not in text, (f.name, risky)
        if f.suffix in (".css", ".html"):
            assert not re.search(r"""(?:url\(|@import|src=|href=)\s*["']?(?:https?:)?//""", text), f.name
        for arg in re.findall(r"\bfetch\(\s*([^,)]+)", text):
            assert arg.startswith(('"/api/', "`/api/", "'/api/")), (f.name, arg)
    built = (dashboard.STATIC / "index.css").read_text(encoding="utf-8")
    assert not re.search(r"""(?:url\(|@import)\s*["']?(?:https?:)?//""", built)


def test_bad_requests_get_an_answer(web):
    assert web.ask("/api/nope", {})[0] == 404 and web.ask("/../facts.yaml")[0] == 404
    assert web.ask("/api/apply", [1])[0] == 400 and web.do("apply")[0] == 400
    assert web.ask("/api/add", {"url": "x" * 70000})[0] == 413
    (web.home / "queue.json").write_text("{broken")
    code, data = web.ask("/api/state")[:2]
    assert code == 400 and "damaged" in data["error"]


# ---------------------------------------------------------------- actions
def test_queue_actions(web):
    assert web.do("apply", job_id=JOB)[0] == 200
    assert web.do("add", url="https://www.linkedin.com/jobs/1")[0] == 400
    assert web.do("add", url="https://example.com/jobs/new")[0] == 200
    assert "already in the queue" in web.do("add", url="https://example.com/jobs/new")[1]["error"]
    i = queue.next_entry()["id"]
    assert web.do("remove", id=i)[0] == 400                        # being worked on
    queue.update(i, "filled")
    assert web.do("sent", id=i)[0] == 400
    assert web.do("sent", id=i, sent=True)[0] == 200
    s = web.state()
    assert s["applications"][0]["job_id"] == JOB and s["applications"][0]["date"] == gate.today()
    other = next(e for e in s["queue"]["entries"] if e["id"] != i)
    assert web.do("remove", id=other["id"])[0] == 200


def test_answer_requeues_and_saves(web):
    web.do("apply", job_id=JOB)
    i = queue.next_entry()["id"]
    queue.update(i, "needs_you", questions={"answers.notice_period": "Notice?", "company": "Which company?"})
    assert web.do("answer", key="answers.notice_period", value="30 days", entry="wrong")[0] == 400
    assert web.do("answer", key="answers.notice_period", value="30 days", entry=i)[0] == 200
    assert web.do("answer", key="company", value="Example Corp", entry=i)[0] == 200
    assert config.facts()["answers"]["notice_period"] == "30 days"
    e = queue.next_entry()
    assert e["id"] == i and e["company"] == "Example Corp"
    assert "answers.notice_period" not in [q["key"] for q in web.state()["questions"]]
    assert web.do("answer", key="company", value="x")[0] == 400   # not a fact, and not asked


def test_policy_and_gate_inputs_cannot_be_changed(web):
    before = config.policy()
    assert web.do("answer", key="apply_policy.auto_submit", value="yes")[0] == 400
    for status in ("prepared", "filled", "triaged"):
        assert web.do("outcome", job_id=JOB, status=status)[0] == 400
    assert web.do("outcome", job_id=JOB, status="submitted")[0] == 400           # no application yet
    gate.submit_log(JOB)
    tracker.update(JOB, {"status": "submitted"})
    assert web.do("outcome", job_id=JOB, status="filled")[0] == 400
    assert web.do("outcome", job_id=JOB, verdict="apply", fit_score="99", note="ok")[0] == 200
    row = tracker.get_row(JOB)
    assert (row["verdict"], row["fit_score"], row["notes"], row["status"]) == ("", "", "ok", "submitted")
    assert config.policy() == before and web.state()["policy"]["auto_submit"] is False


def test_outcomes_keep_their_history(web):
    assert web.do("log", company="Sample Labs", title="Engineer", url="javascript:alert(1)")[0] == 400
    assert web.do("log", company="Sample\tLabs", title="Engineer", url="")[0] == 200
    assert "already added" in web.do("log", company="Sample Labs", title="Engineer")[1]["error"]
    i = web.state()["applications"][0]["job_id"]
    assert web.do("outcome", job_id=i, status="replied")[0] == 200
    web.do("outcome", job_id=i, status="interview")
    web.do("outcome", job_id=i, status="rejected")
    a = web.state()["applications"][0]
    assert a["company"] == "Sample Labs"
    assert [h["status"] for h in a["history"]] == ["submitted", "replied", "interview", "rejected"]


def test_permission_notice(web):
    (web.home / "permission.json").write_text(json.dumps(
        {"session_id": "s", "tool": "mcp__plugin_job-pilot_pilotfish__browser_click", "at": "2026-01-01T00:00:00Z"}))
    assert web.state()["permission"] is None                        # no session is working the queue
    queue.next_entry()
    (web.home / "queue.session").write_text("a later session")
    assert web.state()["permission"] is None                        # left behind by a session that closed
    (web.home / "queue.session").write_text("s")
    assert web.state()["permission"]["text"] == \
        "Claude is waiting in the terminal for your permission to click in the browser."


def test_works_before_init(home, monkeypatch, tmp_path):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "none"))
    s = dashboard.state()
    assert s["jobs"] == [] and s["questions"] == [] and s["policy"]["auto_submit"] is False


def test_commands_and_replies(web):
    assert web.do("task", kind="find")[0] == 200
    assert web.do("task", kind="find") == (400, {"error": "That is already in the queue."})
    assert web.do("task", kind="run", count="5")[0] == 400
    assert web.do("task", kind="ask", text="Skip every sales role")[0] == 200
    e = queue.next_entry()
    queue.update(e["id"], "needs_you", "Which?", choices=["A", "B"])
    assert web.do("reply", id=e["id"], text="A")[0] == 200
    assert queue.next_entry()["reply"] == "A"


def test_job_files_only_for_tracked_jobs(web, monkeypatch):
    d = paths.job_dir(JOB)
    d.mkdir(parents=True, exist_ok=True)
    (d / "triage.md").write_text("# Why")
    code, data = web.do("job", job_id=JOB)
    assert code == 200 and data["docs"] == {"triage": "# Why", "answers": "", "posting": ""} and not data["resume"]
    assert web.do("job", job_id="../..")[0] == 400
    opened = []
    monkeypatch.setattr(dashboard, "_open_file", opened.append)
    assert web.do("resume", job_id=JOB)[0] == 400 and not opened
    (d / "Your_Name_Resume.pdf").write_bytes(b"%PDF")
    assert web.do("resume", job_id=JOB)[0] == 200 and opened == [str(d / "Your_Name_Resume.pdf")]


def test_settings_missing_from_an_old_profile_are_asked_for(web):
    assert "ASK ONCE" not in server.open_dashboard()
    (web.home / "facts.yaml").write_text(yaml.safe_dump({"apply_policy": {"auto_submit": True}}))
    assert "auto_consent or auto_verify_code or read_reply_emails" in server.open_dashboard()


def test_opens_the_browser_once(web, monkeypatch):
    opened = []
    monkeypatch.setattr(dashboard, "_open_file", opened.append)
    assert "Opened in the browser" in server.open_dashboard() and opened == [dashboard.start()]
    web.state()                                                         # the page is open and asking for data
    server.open_dashboard()
    assert len(opened) == 1
    dashboard._running.seen -= 60                                       # it was closed
    server.open_dashboard()
    assert len(opened) == 2


def test_the_link_is_given_when_no_browser_opens(web, monkeypatch):
    def fail(path):
        raise dashboard.BadRequest("no browser")
    monkeypatch.setattr(dashboard, "_open_file", fail)
    out = server.open_dashboard()
    assert dashboard.start() in out and "could not be opened" in out


# ---------------------------------------------------------------- the resume behind each application
def test_each_application_opens_the_resume_it_was_sent_with(web, monkeypatch):
    opened = []
    monkeypatch.setattr(dashboard, "_open_file", opened.append)
    d = paths.job_dir(JOB)
    d.mkdir(parents=True)
    (d / "Resume.pdf").write_bytes(b"%PDF sent")
    assert web.do("job", job_id=JOB)[1]["resume"] == "current"
    gate.submit_log(JOB)
    tracker.update(JOB, {"status": "submitted"})
    (d / "Resume.pdf").write_bytes(b"%PDF rebuilt")
    assert web.state()["applications"][0]["resume"] == web.do("job", job_id=JOB)[1]["resume"] == "sent"
    assert web.do("resume", job_id=JOB)[0] == 200 and opened == [str(d / "sent" / "Resume.pdf")]
    assert (d / "sent" / "Resume.pdf").read_bytes() == b"%PDF sent"


def test_older_and_outside_applications_say_what_they_have(web, monkeypatch):
    opened = []
    monkeypatch.setattr(dashboard, "_open_file", opened.append)
    d = paths.job_dir(JOB)
    d.mkdir(parents=True)
    (d / "Resume.pdf").write_bytes(b"%PDF")
    tracker.update(JOB, {"status": "submitted"})                        # sent before copies were kept
    web.do("log", company="Sample Labs", title="Engineer")
    assert {a["job_id"]: a["resume"] for a in web.state()["applications"]} == \
        {JOB: "current", "manual__sample-labs__engineer": ""}
    assert web.do("resume", job_id=JOB)[0] == 200 and opened == [str(d / "Resume.pdf")]
    assert web.do("resume", job_id="manual__sample-labs__engineer")[0] == 400
    assert web.do("resume", job_id="../" + JOB)[0] == 400 and web.do("resume", job_id="nope__1")[0] == 400
    assert len(opened) == 1


def test_whats_working_panel(web):
    assert web.state()["outcomes"]["total"]["n"] == 0
    for i in range(5):
        tracker.append_new([make_row(f"a__{i}", ats="lever", fit_score="90", status="replied" if i < 2 else "rejected")])
    tracker.update(JOB, {"status": "submitted"})
    o = web.state()["outcomes"]
    rows = {g["key"]: {r["name"]: r for r in g["rows"]} for g in o["groups"]}
    assert o["total"]["n"] == 6 and rows["ats"]["lever"]["rate"] == 40 and rows["ats"]["lever"]["enough"]
    assert not rows["ats"]["greenhouse"]["enough"] and rows["fit"]["85+"]["n"] == 5 and rows["role"]["SWE"]["n"] == 5
    assert "too few to judge" in web.ask("/app.js")[1]


# ---------------------------------------------------------------- the welcome page
FORM = {"name": "../../My CV.PDF", "file": base64.b64encode(b"%PDF-1.7 made up").decode(),
        "roles": "Backend\nengineer", "places": "Remote", "years": "0"}


def test_setup_keeps_the_resume_and_queues_one_task(web):
    facts = (web.home / "facts.yaml").read_bytes()
    assert web.state()["setup"] == {"needed": True, "draft": False}
    assert web.do("setup", **FORM)[0] == 200
    saved = web.home / "resume" / "original.pdf"
    assert saved.read_bytes() == b"%PDF-1.7 made up" and [p.name for p in saved.parent.iterdir()] == ["original.pdf"]
    assert web.do("setup", **FORM) == (400, {"error": "Setup is already running."})
    out = server.queue_next()
    assert "kind: setup" in out and str(saved) in out and "Roles I want: Backend engineer" in out
    assert (web.home / "facts.yaml").read_bytes() == facts                # only the session writes the profile
    e = queue.next_entry()
    queue.update(e["id"], "needs_you", "Name: Your Name\nEmail: you@example.com", choices=["Looks right"])
    assert web.state()["queue"]["entries"][0]["message"].count("\n") == 1
    assert web.do("reply", id=e["id"], text="Looks right")[0] == 200
    e = queue.next_entry()
    assert e["reply"] == "Looks right" and str(saved) in e["text"]


@pytest.mark.parametrize("change", [
    {"name": "cv.exe"}, {"file": "not base64!"}, {"file": base64.b64encode(b"MZ").decode()}, {"years": "three"},
    {"years": "nan"}, {"years": "-1"}, {"roles": " "}, {"places": "x" * 501}])
def test_setup_refuses_bad_input(web, change):
    assert web.do("setup", **{**FORM, **change})[0] == 400
    assert not (web.home / "resume").exists() and queue.view()["entries"] == []


def test_setup_takes_a_big_file_but_not_too_big(web, monkeypatch):
    big = base64.b64encode(b"%PDF" + b"x" * 100_000).decode()
    assert web.do("task", kind="setup", text="x")[0] == 400
    assert web.do("setup", **{**FORM, "file": big})[0] == 200
    queue.remove(queue.view()["entries"][0]["id"])
    monkeypatch.setattr(dashboard, "MAX_RESUME", 50_000)
    assert web.do("setup", **{**FORM, "file": big})[0] in (400, 413)


def test_the_draft_opens_and_an_approved_master_ends_setup(web, monkeypatch):
    opened = []
    monkeypatch.setattr(dashboard, "_open_file", opened.append)
    assert web.do("draft")[0] == 400 and not opened
    (web.home / "resume").mkdir()
    (web.home / "resume" / "master.draft.pdf").write_bytes(b"%PDF")
    assert web.state()["setup"] == {"needed": True, "draft": True}
    assert web.do("draft", path="/etc/hosts")[0] == 200 and opened == [str(web.home / "resume" / "master.draft.pdf")]
    (web.home / "resume" / "master.draft.pdf").unlink()
    (web.home / "resume" / "master.tex").write_text("x")
    assert web.state()["setup"] == {"needed": False, "draft": False}
