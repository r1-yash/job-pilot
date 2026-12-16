"""queue.json: what the user asked for on the dashboard, worked by one Claude Code session.

An entry is a job to apply to, or a task: find, triage, run (apply to the best N), ask (free text)
or setup (make the profile from the resume and answers given on the welcome page).

The dashboard adds entries; the session takes them one at a time with next_entry and reports with update.
  - Every read and write holds the queue's file lock, like tracker.csv.
  - Only one session works the queue. It holds queue.worker.lock until its server process exits, because
    all sessions share one upload/ folder. The lock also tells a live session from a closed one: an entry
    left at working by a session that is gone is "orphaned", and the user may retry it.
  - `clicked` records that submit was (about to be) clicked. Such an entry is never simply retried: the
    user first says whether it was sent.
  - queue.wake exists while there may be queued work. The session waits for that file, so idle waiting
    costs nothing. It is removed only under the queue lock, only when nothing can be claimed.
  - The browser has one tab. `tab` names the session whose tab holds this entry's form, waiting for the
    user. Meanwhile other jobs are rated and prepared, then parked until the tab is free.
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import re
import threading
import uuid

from filelock import FileLock, Timeout

from . import benchmark, config, fetch, gate, paths, tracker

STATES = ("queued", "working", "needs_you", "parked", "submitting", "filled", "submitted", "done", "failed")
OPEN = {"queued", "working", "needs_you", "parked", "submitting", "filled"}
TASKS = ("find", "triage", "run", "ask", "setup")
WORDY = ("ask", "setup")                               # carry the user's text, and messages of several lines
MAX_RUN, MAX_CHOICES, KEEP_FINISHED, KEEP_LOG = 50, 4, 40, 40
NEW = {"kind": "job", "count": None, "text": "", "job_id": "", "state": "queued", "message": "", "questions": {},
       "choices": [], "reply": "", "company": "", "prepare_anyway": False, "clicked": False, "can_retry": False, "was_parked": False,
       "tab": "", "worker": "", "log": []}
ACTIVE = {"working", "submitting"}                     # a session is on it
COMPANY = "company"                                    # the one question that is not a facts.yaml answer
QUESTION_KEY = re.compile(r"answers(\.[A-Za-z0-9_]+)+")

WORKER_ID = uuid.uuid4().hex
_held: dict[str, FileLock] = {}
_held_guard = threading.Lock()


class QueueError(Exception):
    pass


def queue_path():
    return paths.home() / "queue.json"


def wake_path():
    return paths.home() / "queue.wake"


def _worker_lock() -> FileLock:
    return FileLock(str(paths.home() / "queue.worker.lock"), thread_local=False)


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _one_line(s, limit: int = 2000) -> str:
    return " ".join(str(s or "").split())[:limit]


def _lines(s, limit: int = 4000) -> str:
    return "\n".join(" ".join(line.split()) for line in str(s or "").strip().splitlines())[:limit]


# ---------------------------------------------------------------- storage (call with the lock held)
def _load() -> dict:
    path = queue_path()
    if not path.exists():
        return {"worker": "", "entries": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data["entries"], list)
        data["entries"] = [{**copy.deepcopy(NEW), **e} for e in data["entries"]]     # older files lack newer fields
        return data
    except (ValueError, KeyError, TypeError, AssertionError) as e:
        raise QueueError(f"{path} is damaged ({e}). Move it away to start an empty queue.") from e


def _save(data: dict) -> None:
    finished = [e for e in data["entries"] if e["state"] not in OPEN]
    old = {e["id"] for e in sorted(finished, key=lambda e: e["updated"])[:-KEEP_FINISHED]}
    data["entries"] = [e for e in data["entries"] if e["id"] not in old]
    tracker.atomic_write_text(queue_path(), json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def _find(data: dict, entry_id: str) -> dict:
    for e in data["entries"]:
        if e["id"] == entry_id:
            return e
    raise QueueError(f"no queue entry {entry_id!r}")


def _set(e: dict, state: str, message: str = "") -> None:
    e.update(state=state, updated=_now())
    _say(e, message)
    if state == "queued":
        e["worker"] = ""
    if state not in OPEN:
        e["tab"] = ""
    if state in ("queued", "parked") or state not in OPEN:      # new work, or the tab may be free for a parked job
        wake_path().touch()


def _say(e: dict, message: str) -> None:
    e["message"] = _lines(message) if e["kind"] in WORDY else _one_line(message)
    if e["message"] and (not e["log"] or e["log"][-1]["text"] != e["message"]):
        e["log"] = (e["log"] + [{"at": _now(), "text": e["message"]}])[-KEEP_LOG:]


def _new(**fields) -> dict:
    now = _now()
    return {"id": uuid.uuid4().hex[:8], "url": "", **copy.deepcopy(NEW), "added": now, "updated": now, **fields}


def _tab_holder(data: dict, but: str = "") -> dict | None:
    """The entry whose form is waiting in this session's browser tab. A closed session's tab is gone."""
    return next((e for e in data["entries"] if e["tab"] == WORKER_ID and e["state"] in OPEN and e["id"] != but), None)


def benchmark_problem(job_id: str) -> str | None:
    """Why a benchmark of this job can't start now: it would share upload/ and the browser tab with the queue."""
    alive = worker_alive()
    with tracker.locked(queue_path()):
        data = _load()
    if _same_job(data, job_id):
        return f"{job_id} is in the dashboard's queue. Finish it or remove it there first."
    if alive and str(paths.home()) not in _held:
        return "another Claude Code session is working the dashboard's queue, and shares the upload folder. Close it first."
    if _tab_holder(data):
        return "a form on the dashboard is waiting for the user in the browser tab. Finish it first."
    return None


def _same_job(data: dict, job_id: str, but: str = "") -> dict | None:
    return next((e for e in data["entries"] if job_id and e["job_id"] == job_id
                 and e["state"] in OPEN and e["id"] != but), None)


# ---------------------------------------------------------------- the worker
def _become_worker() -> None:
    """Hold the worker lock for the life of this process. Raises if another session has it."""
    key = str(paths.home())
    with _held_guard:
        if key in _held:
            return
        lock = _worker_lock()
        try:
            lock.acquire(timeout=1)                     # worker_alive() may hold it for an instant
        except Timeout:
            raise QueueError("another Claude Code session is already working the queue. Use that one, or close it "
                             "first: two sessions would share one upload folder.") from None
        _held[key] = lock


def worker_alive() -> bool:
    with _held_guard:
        if str(paths.home()) in _held:
            return True
        paths.home().mkdir(parents=True, exist_ok=True)
        lock = _worker_lock()
        try:
            lock.acquire(timeout=0)
        except Timeout:
            return True
        lock.release()
        return False


def _orphaned(e: dict, data: dict, alive: bool) -> bool:
    return e["state"] in ACTIVE and not (alive and e["worker"] == data["worker"])


# ---------------------------------------------------------------- adding
def add(url: str | None = None, job_id: str | None = None) -> tuple[dict, bool]:
    """Queue a pasted link or a tracked job. Returns (entry, created); a job already open in the queue is
    returned as it is. A link to an unknown site is accepted: the session looks for the board behind it."""
    url, job_id = (url or "").strip(), (job_id or "").strip()
    if job_id:
        row = tracker.get_row(job_id)
        if row is None:
            raise QueueError(f"{job_id} is not in the tracker")
        if row["status"] in tracker.APPLIED:
            raise QueueError(f"you already applied to this job (status: {row['status']})")
        url = row["url"]
    else:
        if len(url) > 2000:
            raise QueueError("that link is too long")
        try:
            fetch.parse_job_url(url)
        except fetch.UnsupportedBoard:
            pass
        except fetch.JobURLError as e:
            raise QueueError(str(e)) from e
    with tracker.locked(queue_path()):
        data = _load()
        old = _same_job(data, job_id) or next(
            (e for e in data["entries"] if url and e["url"] == url and e["state"] in OPEN), None)
        if old:
            return old, False
        e = _new(url=url, job_id=job_id)
        data["entries"].append(e)
        _save(data)
        wake_path().touch()
        return e, True


def add_task(kind: str, count: int | None = None, text: str = "") -> tuple[dict, bool]:
    """Queue a command. The same find, triage, run or setup is queued once; each ask is its own."""
    if kind not in TASKS:
        raise QueueError(f"task must be one of {', '.join(TASKS)}")
    if count is not None and (isinstance(count, bool) or not isinstance(count, int) or count < 1):
        raise QueueError("the number must be 1 or more")
    if kind == "run":
        count = min(count or 5, MAX_RUN)
    text = _lines(text) if kind in WORDY else ""
    if kind in WORDY and not text:
        raise QueueError("type what you want done first")
    with tracker.locked(queue_path()):
        data = _load()
        old = next((e for e in data["entries"] if kind != "ask" and e["kind"] == kind and e["state"] in OPEN), None)
        if old:
            return old, False
        e = _new(kind=kind, count=count, text=text)
        data["entries"].append(e)
        _save(data)
        wake_path().touch()
        return e, True


# ---------------------------------------------------------------- "apply to the best N"
def best_jobs(data: dict | None = None) -> list[dict]:
    """Rated jobs that auto-submit could send once prepared, best first: one per company, since a second
    one would fall inside the cooldown."""
    if data is None:
        with tracker.locked(queue_path()):
            data = _load()
    policy = config.policy()
    entries, benchmarked = gate.logged_entries(policy), benchmark.jobs()
    # Ask the gate about everything except what preparing the job, or the user, still has to settle.
    as_if = {**policy, "auto_submit": True, "daily_submit_cap": None}
    rows = [r for r in tracker.read_rows() if r["status"] in ("triaged", "prepared", "filled")
            and not gate.problems(as_if, {**r, "status": "prepared"}, r["job_id"], entries, benchmarked)
            and not _same_job(data, r["job_id"])]
    busy = {gate._company_key(r["company"]) for r in tracker.read_rows() if _same_job(data, r["job_id"])}
    last = {e["job_id"]: e for e in data["entries"] if e["job_id"]}                 # the newest entry of each job
    failed = {i for i, e in last.items() if e["state"] == "failed" and not e["can_retry"]}
    rows = [r for r in rows if r["job_id"] not in failed]
    out = []
    for r in sorted(rows, key=lambda r: -int(r["fit_score"] or 0)):
        key = gate._company_key(r["company"])
        if key not in busy or gate.cooldown_days(policy) is None:
            busy.add(key)
            out.append(r)
    return out


def left_today(policy: dict) -> int | None:
    """Submissions left under the daily cap, None without one."""
    cap = policy.get("daily_submit_cap")
    return None if cap is None else max(0, int(cap) - gate.submitted_today(gate.logged_entries(policy)))


def _expand(run: dict, data: dict, searched: bool) -> bool:
    """Turn a run into one entry per job. False if a search should come first."""
    policy = config.policy()
    left = left_today(policy) if policy.get("auto_submit") is True else None
    want = run["count"] if left is None else min(run["count"], left)
    jobs = best_jobs(data)[:want] if want else []
    if want and len(jobs) < want and not searched:
        return False
    data["entries"] += [_new(url=r["url"], job_id=r["job_id"]) for r in jobs]
    note = (f"Queued {len(jobs)} job{'s' if len(jobs) != 1 else ''}." if jobs else
            "Today's limit of applications is reached." if want == 0 else "No job is a good enough match right now.")
    _set(run, "done", note if not jobs or len(jobs) == run["count"] or left is None or want == run["count"]
         else note + " That reaches today's limit.")
    return True


# ---------------------------------------------------------------- the session's side
def next_entry() -> dict | None:
    """Claim the next entry: this session's own unfinished one, then the one whose form is in the tab, then
    the oldest queued, and parked jobs last, once the tab is free: they may need the user. `browser_busy` names the entry that holds the tab."""
    _become_worker()
    with tracker.locked(queue_path()):
        data = _load()
        data["worker"] = WORKER_ID
        e = next((e for e in data["entries"] if e["state"] in ACTIVE and e["worker"] == WORKER_ID), None)
        while e is None:
            holder = _tab_holder(data)
            queued = [x for x in data["entries"] if x["state"] == "queued"]
            parked = [] if holder else [x for x in data["entries"] if x["state"] == "parked"]
            e = next((x for x in queued if x is holder), None) or next(iter(queued + parked), None)
            if e is None:
                wake_path().unlink(missing_ok=True)
                break
            if e["kind"] == "run" and _expand(e, data, searched=False):
                e = None
                continue
            _set(e, "working")
            e["worker"] = WORKER_ID
        _save(data)
        if e is None:
            return None
        holder = _tab_holder(data, but=e["id"])
        return {**e, "browser_busy": holder["id"] if holder else ""}


def update(entry_id: str, state: str | None = None, message: str | None = None,
           questions: dict[str, str] | None = None, job_id: str | None = None, choices: list[str] | None = None,
           holds_tab: bool = False, not_sent: bool = False, can_retry: bool = False) -> dict:
    """The session reports on the entry it is working."""
    choices = [_one_line(c, 80) for c in choices or []]
    if choices and (state != "needs_you" or not all(choices) or len(choices) > MAX_CHOICES):
        raise QueueError(f"choices need state=needs_you and at most {MAX_CHOICES} short texts")
    if state is not None and state not in STATES[1:]:
        raise QueueError(f"state must be one of {', '.join(STATES[1:])}")
    for k in questions or {}:
        if k != COMPANY and not QUESTION_KEY.fullmatch(k):
            raise QueueError(f"question key {k!r} must be answers.<field> or {COMPANY!r}")
    if questions and state != "needs_you":
        raise QueueError("questions need state=needs_you")
    if job_id and tracker.get_row(job_id) is None:
        raise QueueError(f"{job_id} is not in the tracker")
    with tracker.locked(queue_path()):
        data = _load()
        e = _find(data, entry_id)
        if e["worker"] != WORKER_ID:
            raise QueueError(f"entry {entry_id} is not being worked by this session. Call queue_next.")
        task = e["kind"] != "job"
        if task and (job_id or state in ("submitting", "filled", "submitted", "parked")):
            raise QueueError(f"entry {entry_id} is a {e['kind']} task: use working, needs_you, done or failed")
        if not task and state == "done":
            raise QueueError("done is for tasks. A job ends as submitted, filled or failed.")
        if not_sent and not (e["clicked"] and state in ("working", "needs_you")):
            raise QueueError("not_sent needs an entry at submitting, and state=working or needs_you")
        if job_id:
            twin = _same_job(data, job_id, but=entry_id)
            if twin:
                raise QueueError(f"{job_id} is already in the queue as entry {twin['id']} ({twin['state']}). "
                                 "Set this entry to failed and say so.")
            e["job_id"] = job_id
        if state == "submitting" and e["job_id"] in benchmark.jobs():
            raise QueueError("this job was used in a benchmark, so it is never submitted automatically. Do NOT click submit: "
                             "set filled, and leave it to the user.")
        if state == "submitted" and not gate.is_logged(gate.logged_entries(config.policy()), e["job_id"]):
            raise QueueError("not in submissions.log yet. Call submit_log after the confirmation page, then set submitted.")
        if e["kind"] == "run" and state == "done":
            _expand(e, data, searched=True)
        elif state:
            if not_sent:
                e["clicked"] = False
            _set(e, state, e["message"] if message is None else message)
            if state == "submitting":
                e["clicked"] = True
            if state == "parked":
                e["was_parked"] = True
            if state in ("needs_you", "filled", "parked"):
                held = state == "filled" or (state == "needs_you" and (holds_tab or e["clicked"]))
                e["tab"] = WORKER_ID if held and not task else ""
            if state != "working":
                e["reply"] = ""
            e.update(questions={k: _one_line(v, 500) for k, v in (questions or {}).items()}, choices=choices,
                     can_retry=can_retry and state == "failed")
        elif message is not None:
            _say(e, message)
            e["updated"] = _now()
        _save(data)
        return e


# ---------------------------------------------------------------- the user's side (the dashboard)
def answered(entry_id: str, key: str, value: str = "") -> dict:
    """A question was answered (facts.yaml is already written). Requeued once none is left."""
    with tracker.locked(queue_path()):
        data = _load()
        e = _find(data, entry_id)
        if key not in e["questions"]:
            raise QueueError("that question is no longer open")
        if key == COMPANY:
            e["company"] = _one_line(value, 200)
        del e["questions"][key]
        if not e["questions"] and e["state"] == "needs_you" and not e["clicked"]:
            _set(e, "queued")
        _save(data)
        return e


def answer_everywhere(key: str) -> None:
    """The same fact may hold up several jobs: clear it from each of them."""
    with tracker.locked(queue_path()):
        ids = [e["id"] for e in _load()["entries"] if key in e["questions"]]
    for i in ids:
        answered(i, key)


def reply(entry_id: str, text: str) -> dict:
    """The user answers what the session asked, in their own words or with one of its choices."""
    text = _lines(text, 2000)
    if not text:
        raise QueueError("type a reply first")
    with tracker.locked(queue_path()):
        data = _load()
        e = _find(data, entry_id)
        if e["clicked"]:
            raise QueueError("say whether the application was sent first")
        if e["state"] not in ("needs_you", "filled", "failed", "done"):
            raise QueueError(f"this entry is {e['state']}, it isn't waiting for a reply")
        if _same_job(data, e["job_id"], but=entry_id):
            raise QueueError("that job is already in the queue again")
        e.update(reply=text, choices=[], questions={})
        _set(e, "queued", f"You: {text}")
        _save(data)
        return e


def retry(entry_id: str, prepare_anyway: bool = False) -> dict:
    alive = worker_alive()
    with tracker.locked(queue_path()):
        data = _load()
        e = _find(data, entry_id)
        if e["clicked"]:
            raise QueueError("submit may already have been clicked. Say whether the application was sent first.")
        if e["state"] not in ("failed", "needs_you") and not _orphaned(e, data, alive):
            raise QueueError(f"this entry is {e['state']}, there is nothing to retry")
        e["prepare_anyway"] = e["prepare_anyway"] or prepare_anyway
        e.update(questions={}, choices=[])
        _set(e, "queued")
        _save(data)
        return e


def sent(entry_id: str, yes: bool) -> dict:
    """The user says whether the application was submitted: logs it, or requeues it."""
    alive = worker_alive()
    with tracker.locked(queue_path()):
        data = _load()
        e = _find(data, entry_id)
        waiting = e["state"] in ("filled", "needs_you", "failed") or _orphaned(e, data, alive)
        if not waiting or not e["job_id"] or not (e["clicked"] or e["state"] == "filled"):
            raise QueueError(f"this entry is {e['state']}, not waiting for a submission")
        if yes:
            out = gate.submit_log(e["job_id"])
            if out.startswith("ERROR"):
                raise QueueError(out)
            tracker.update(e["job_id"], {"status": "submitted"})
            _set(e, "submitted", "You confirmed it was sent.")
            e["questions"] = {}
        else:
            e["clicked"] = False
            e["questions"] = {}
            _set(e, "queued", "You said it was not sent.")
        _save(data)
        return e


def remove(entry_id: str) -> None:
    """Take an entry off the list. The job stays in the tracker."""
    alive = worker_alive()
    with tracker.locked(queue_path()):
        data = _load()
        e = _find(data, entry_id)
        if e["state"] in ACTIVE and not _orphaned(e, data, alive):
            raise QueueError("a session is working on this right now")
        data["entries"].remove(e)
        _save(data)
        wake_path().touch()                             # it may have held the tab


def view() -> dict:
    """Everything the page needs, with what the user can do next worked out here, not in the page."""
    alive = worker_alive()
    with tracker.locked(queue_path()):
        data = _load()
    rows = {r["job_id"]: r for r in tracker.read_rows()}
    out = []
    for e in data["entries"]:
        row = rows.get(e["job_id"]) or {}
        orphaned = _orphaned(e, data, alive)
        stopped = orphaned or e["state"] in ("failed", "needs_you")
        actions = []
        if e["clicked"] and (stopped or e["state"] == "filled"):
            actions = ["sent", "not_sent"]
        elif e["state"] == "filled":
            actions = ["sent"] if e["tab"] == data["worker"] and alive else ["sent", "refill"]
        elif stopped and row.get("verdict") == "skip" and not e["prepare_anyway"]:
            actions = ["prepare_anyway"]
        elif orphaned or (e["state"] == "needs_you" and not e["questions"] and not e["choices"]) or e["can_retry"]:
            actions = ["retry"]
        if not e["clicked"] and e["state"] in ("needs_you", "filled", "done") and (e["state"] != "done" or e["kind"] == "ask"):
            actions.append("reply")
        if e["state"] not in ACTIVE or orphaned:
            actions.append("remove")
        out.append({k: e[k] for k in ("id", "url", "job_id", "state", "message", "questions", "added", "updated",
                                      "clicked", "prepare_anyway", "kind", "count", "text", "choices", "log")}
                   | {"company": row.get("company") or e["company"], "title": row.get("title", ""),
                      "orphaned": orphaned, "actions": actions})
    return {"worker_alive": alive, "entries": out}
