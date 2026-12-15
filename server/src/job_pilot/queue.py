"""queue.json: jobs the user asked for on the dashboard, worked by one Claude Code session.

The dashboard adds entries; the session takes them one at a time with next_entry and reports with update.
  - Every read and write holds the queue's file lock, like tracker.csv.
  - Only one session works the queue. It holds queue.worker.lock until its server process exits, because
    all sessions share one upload/ folder. The lock also tells a live session from a closed one: an entry
    left at working by a session that is gone is "orphaned", and the user may retry it.
  - `clicked` records that submit was (about to be) clicked. Such an entry is never simply retried: the
    user first says whether it was sent.
  - queue.wake exists while there may be queued work. The session waits for that file, so idle waiting
    costs nothing. It is removed only under the queue lock, only when nothing is queued.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import uuid

from filelock import FileLock, Timeout

from . import config, fetch, gate, paths, tracker

STATES = ("queued", "working", "needs_you", "submitting", "filled", "submitted", "failed")
OPEN = {"queued", "working", "needs_you", "submitting", "filled"}
ACTIVE = {"working", "submitting"}                     # a session is on it
APPLIED = {"submitted", "rejected", "interview", "offer"}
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


# ---------------------------------------------------------------- storage (call with the lock held)
def _load() -> dict:
    path = queue_path()
    if not path.exists():
        return {"worker": "", "entries": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data["entries"], list)
        return data
    except (ValueError, KeyError, TypeError, AssertionError) as e:
        raise QueueError(f"{path} is damaged ({e}). Move it away to start an empty queue.") from e


def _save(data: dict) -> None:
    tracker.atomic_write_text(queue_path(), json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def _find(data: dict, entry_id: str) -> dict:
    for e in data["entries"]:
        if e["id"] == entry_id:
            return e
    raise QueueError(f"no queue entry {entry_id!r}")


def _set(e: dict, state: str, message: str = "") -> None:
    e.update(state=state, message=_one_line(message), updated=_now())
    if state == "queued":
        e["worker"] = ""
        wake_path().touch()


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
        if row["status"] in APPLIED:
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
        now = _now()
        e = {"id": uuid.uuid4().hex[:8], "url": url, "job_id": job_id, "state": "queued", "message": "",
             "questions": {}, "company": "", "prepare_anyway": False, "clicked": False, "worker": "",
             "added": now, "updated": now}
        data["entries"].append(e)
        _save(data)
        wake_path().touch()
        return e, True


# ---------------------------------------------------------------- the session's side
def next_entry() -> dict | None:
    """Claim the next entry: this session's own unfinished one first, then the oldest queued."""
    _become_worker()
    with tracker.locked(queue_path()):
        data = _load()
        data["worker"] = WORKER_ID
        e = next((e for e in data["entries"] if e["state"] in ACTIVE and e["worker"] == WORKER_ID), None)
        if e is None:
            e = next((e for e in data["entries"] if e["state"] == "queued"), None)
            if e:
                _set(e, "working")
                e["worker"] = WORKER_ID
            else:
                wake_path().unlink(missing_ok=True)
        _save(data)
        return e


def update(entry_id: str, state: str | None = None, message: str | None = None,
           questions: dict[str, str] | None = None, job_id: str | None = None) -> dict:
    """The session reports on the entry it is working."""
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
        if job_id:
            twin = _same_job(data, job_id, but=entry_id)
            if twin:
                raise QueueError(f"{job_id} is already in the queue as entry {twin['id']} ({twin['state']}). "
                                 "Set this entry to failed and say so.")
            e["job_id"] = job_id
        if state == "submitted" and not gate.is_logged(gate.logged_entries(config.policy()), e["job_id"]):
            raise QueueError("not in submissions.log yet. Call submit_log after the confirmation page, then set submitted.")
        if state:
            _set(e, state, e["message"] if message is None else message)
            if state == "submitting":
                e["clicked"] = True
            e["questions"] = {k: _one_line(v, 500) for k, v in (questions or {}).items()}
        elif message is not None:
            e.update(message=_one_line(message), updated=_now())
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
        e["questions"] = {}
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
            raise QueueError("a session is working on this job right now")
        data["entries"].remove(e)
        _save(data)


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
            actions = ["sent"]
        elif stopped and row.get("verdict") == "skip" and not e["prepare_anyway"]:
            actions = ["prepare_anyway"]
        elif stopped and not e["questions"]:
            actions = ["retry"]
        if e["state"] not in ACTIVE or orphaned:
            actions.append("remove")
        out.append({k: e[k] for k in ("id", "url", "job_id", "state", "message", "questions", "added", "updated",
                                      "clicked", "prepare_anyway")}
                   | {"company": row.get("company") or e["company"], "title": row.get("title", ""),
                      "orphaned": orphaned, "actions": actions})
    return {"worker_alive": alive, "entries": out}
