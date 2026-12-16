"""tracker.csv: one row per job, safe under concurrent updates.

Every read-modify-write holds an exclusive file lock (<file>.lock). A new FileLock
object is created on each call: the MCP server runs tool calls on worker threads,
and a shared lock object would be re-entrant across them. Writes go to a unique
temp file in the same folder and are atomically renamed over the original.
Reads take the lock too, so a reader never holds the file open during a replace
(which fails on Windows).

history.csv gets one line per status change (date, job_id, old status, new status), written under
the tracker's lock, so `interview` then `rejected` keeps both dates.

A tracker.csv made by an older version lacks the newer FIELDS. Reading fills them with "", and the next write
adds the columns. Columns the user added are kept.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from filelock import FileLock

from . import paths

FIELDS = [
    "job_id", "company", "title", "location", "url", "ats",
    "found_date", "verdict", "fit_score", "status", "notes",
    "resume_version", "master_version",
]
READ_ONLY = {"job_id", "resume_version", "master_version"}     # the versions are set by submit_log only
VERDICTS = {"apply", "stretch", "skip", ""}
STATUSES = {"found", "triaged", "prepared", "filled", "submitted", "skipped",
            "replied", "rejected", "interview", "offer"}
APPLIED = ("submitted", "replied", "interview", "offer", "rejected")      # an application was sent
HISTORY_FIELDS = ["date", "job_id", "old_status", "new_status"]
LOCK_TIMEOUT = 60


class TrackerError(Exception):
    pass


@contextmanager
def locked(path: Path) -> Iterator[None]:
    """Exclusive lock for `path`, shared by every thread and process using it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with FileLock(str(path) + ".lock", timeout=LOCK_TIMEOUT):
        yield


def atomic_write_text(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _read(path: Path) -> tuple[list[str], list[dict]]:
    if not path.exists():
        return list(FIELDS), []
    with path.open(newline="", encoding="utf-8") as f:
        r = csv.DictReader(f)
        fields = list(r.fieldnames or FIELDS)
        missing = [k for k in FIELDS if k not in fields]
        return fields + missing, [{**dict.fromkeys(missing, ""), **row} for row in r]


def _write(path: Path, fields: list[str], rows: list[dict]) -> None:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    atomic_write_text(path, buf.getvalue())


def _record(changes: list[tuple[str, str, str]]) -> None:
    """Append (job_id, old, new) status changes to history.csv. Call with the tracker lock held."""
    changes = [c for c in changes if c[1] != c[2]]
    if not changes:
        return
    path = paths.history_path()
    buf = io.StringIO()
    w = csv.writer(buf)
    if not path.exists():
        w.writerow(HISTORY_FIELDS)
    today = dt.date.today().isoformat()
    w.writerows([today, *c] for c in changes)
    with path.open("a", newline="", encoding="utf-8") as f:
        f.write(buf.getvalue())


def read_history() -> list[dict]:
    """Every recorded status change, oldest first."""
    with locked(paths.tracker_path()):
        path = paths.history_path()
        if not path.exists():
            return []
        with path.open(newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))


def read_rows() -> list[dict]:
    path = paths.tracker_path()
    with locked(path):
        return _read(path)[1]


def get_row(job_id: str) -> dict | None:
    return next((r for r in read_rows() if r["job_id"] == job_id), None)


def validate(fields: list[str], updates: dict[str, str]) -> dict[str, str]:
    clean: dict[str, str] = {}
    for k, v in updates.items():
        v = "" if v is None else str(v)
        if k not in fields or k in READ_ONLY:
            raise TrackerError(f"Unknown or read-only field {k!r}. Writable: {[f for f in fields if f not in READ_ONLY]}")
        if k == "verdict" and v not in VERDICTS:
            raise TrackerError(f"verdict must be one of {sorted(VERDICTS - {''})}")
        if k == "status" and v not in STATUSES:
            raise TrackerError(f"status must be one of {sorted(STATUSES)}")
        if k == "fit_score" and v and not (v.isdigit() and 0 <= int(v) <= 100):
            raise TrackerError("fit_score must be an integer 0-100")
        clean[k] = v.replace("\r", " ").replace("\n", " ")
    if not clean:
        raise TrackerError("no fields given")
    return clean


def update(job_id: str, updates: dict[str, str]) -> dict:
    """Apply `updates` to one row under the lock. Returns the updated row."""
    path = paths.tracker_path()
    with locked(path):
        if not path.exists():
            raise TrackerError("tracker.csv not found. Run fetch_jobs first.")
        fields, rows = _read(path)
        clean = validate(fields, updates)
        for r in rows:
            if r["job_id"] == job_id:
                old = r.get("status") or ""
                r.update(clean)
                _write(path, fields, rows)
                _record([(job_id, old, r.get("status") or "")])
                return dict(r)
    raise TrackerError(f"job_id {job_id!r} not in tracker.csv")


def set_versions(job_id: str, resume_version: str, master_version: str) -> None:
    """Which resume an application was sent with (hashes only). Called by gate.submit_log."""
    path = paths.tracker_path()
    with locked(path):
        fields, rows = _read(path)
        for r in rows:
            if r["job_id"] == job_id:
                r.update(resume_version=resume_version, master_version=master_version)
                _write(path, fields, rows)
                return


def append_new(new_rows: list[dict]) -> list[dict]:
    """Append rows whose job_id isn't already tracked. Returns the rows actually added."""
    path = paths.tracker_path()
    with locked(path):
        fields, rows = _read(path)
        seen = {r["job_id"] for r in rows}
        added = []
        for r in new_rows:
            if r["job_id"] in seen:
                continue
            seen.add(r["job_id"])
            added.append({f: r.get(f, "") for f in fields})
        if added:
            _write(path, fields, rows + added)
            _record([(r["job_id"], "", r.get("status") or "") for r in added])
        return added


def tracked_ids() -> set[str]:
    return {r["job_id"] for r in read_rows()}


# ---------------------------------------------------------------- views
def list_text(status: str | None = None, verdict: str | None = None) -> str:
    rows = [r for r in read_rows()
            if (not status or r["status"] == status) and (not verdict or r["verdict"] == verdict)]
    if not rows:
        return "No matching jobs."
    lines = ["job_id\tstatus\tverdict\tfit\tcompany\ttitle\tlocation"]
    for r in rows:
        lines.append(f"{r['job_id']}\t{r['status']}\t{r['verdict'] or '-'}\t{r['fit_score'] or '-'}\t"
                     f"{r['company']}\t{r['title']}\t{r['location']}")
    lines.append(f"\n{len(rows)} job(s).")
    return "\n".join(lines)


def summary_text() -> str:
    rows = read_rows()
    done = [r for r in rows if r["verdict"]]
    order = {"apply": 0, "stretch": 1, "skip": 2}
    done.sort(key=lambda r: (order.get(r["verdict"], 3), -int(r["fit_score"] or 0)))
    out = ["| # | Verdict | Fit | Status | Company | Title | Location | job_id |",
           "|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(done, 1):
        out.append(f"| {i} | {r['verdict']} | {r['fit_score']} | {r['status']} | {r['company']} | "
                   f"{r['title']} | {r['location']} | {r['job_id']} |")
    counts: dict[str, int] = {}
    for r in rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    by_status = ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) or "none"
    pending = counts.get("found", 0)
    out.append(f"\n{len(done)} triaged, {pending} awaiting triage. By status: {by_status}.")
    return "\n".join(out)
