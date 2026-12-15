"""Approximate token use of job-pilot work, read from Claude Code's own session logs.

Only turns that did job-pilot work count: a turn is one prompt and everything up to the next, and it counts if
it ran a /job-pilot: command or used one of the plugin's tools (itself or through a subagent). Work on a queue
entry, from the queue_next that returned it to the queue_update that ended it, goes to that job.

Claude Code deletes old logs, so totals are kept in usage.json, per session. A session is recounted while its
log is there, and keeps its saved totals afterwards. Only dates, model names, job IDs and counts are stored.

Log facts this relies on: a message is logged once per content block with the same id and usage; subagent logs
sit in <session>/subagents/ and carry the parent's sessionId. If the format changes, counting finds nothing and
the page says so.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
from pathlib import Path

from . import paths, tracker

VERSION = 1                                             # raise it when the counting changes: sessions are recounted
KINDS = {"input": "input_tokens", "output": "output_tokens",
         "cache_write": "cache_creation_input_tokens", "cache_read": "cache_read_input_tokens"}
TOOL = re.compile(r"mcp__(?:plugin_job-pilot_|job-pilot__)")
MARKERS = (b"mcp__plugin_job-pilot_", b"mcp__job-pilot__", b"/job-pilot:")
JOB_TOOLS = {"build_resume", "stage_upload", "submit_check", "submit_log", "tracker_set"}
SETUP_TOOLS = {"init_workspace", "extract_resume_text"}
ENDS = {"needs_you", "filled", "submitted", "failed", "parked", "done"}
REFRESH = 30


def usage_path() -> Path:
    return paths.home() / "usage.json"


def logs_root() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude").expanduser() / "projects"


# ---------------------------------------------------------------- reading one session
def _records(path: Path) -> list[dict]:
    out = []
    with path.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue                                # the last line may still be being written
            if isinstance(d, dict) and d.get("type") in ("user", "assistant") and isinstance(d.get("message"), dict):
                out.append(d)
    return out


def _time(d: dict) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(d.get("timestamp")).replace("Z", "+00:00"))
    except ValueError:
        return None


def _blocks(d: dict) -> list[dict]:
    c = d["message"].get("content")
    return [b for b in c if isinstance(b, dict)] if isinstance(c, list) else []


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(str(b.get("text", "")) for b in content or [] if isinstance(b, dict))


class _Turn:
    """One prompt and the work after it. `marks` are the moments that show what the work was about."""

    def __init__(self, start, command: bool):
        self.start, self.ours = start, command
        self.marks: list[tuple[dt.datetime, str]] = []

    def saw(self, when, name: str, args: dict) -> str:
        """Note a tool call. Returns its short name if it is one of the plugin's tools."""
        if name == "Skill" and "job-pilot" in str(args.get("skill", "")):
            self.ours = True
        if not TOOL.match(name):
            return ""
        self.ours = True
        short = name.rsplit("__", 1)[-1]
        work = ""
        if short == "tracker_set" and "verdict" in str(args.get("fields")):
            work = "rating jobs"
        elif short in JOB_TOOLS and args.get("job_id"):
            work = "job:" + str(args["job_id"])
        elif short == "fetch_jobs":
            work = "finding jobs"
        elif short in SETUP_TOOLS or (short == "build_resume" and args.get("master")):
            work = "setup"
        if work and when:
            self.marks.append((when, work))
        return short

    def work(self, when) -> str:
        """What a message was for: the next thing acted on after it, else the last one. Reading a posting and
        writing its resume come before the build_resume call that names the job."""
        later = [m for m in self.marks if m[0] >= when]
        if later:
            return min(later)[1]
        return max(self.marks)[1] if self.marks else "other"


def count_session(main: Path, subagents: list[Path]) -> list[dict]:
    """Token totals of one session's job-pilot turns: [{date, model, work, input, output, ...}]."""
    turns: list[_Turn] = []
    claims: list[dict] = []                             # {start, end, job}: work on one queue entry
    calls: dict[str, tuple[str, dict]] = {}
    used: dict[str, tuple] = {}                         # message id -> (time, model, usage, turn, claim)
    open_claim: dict | None = None
    prompt = object()

    def note(d, turn, claim):
        m = d["message"]
        if isinstance(m.get("usage"), dict) and m.get("id") and _time(d):
            used[m["id"]] = (_time(d), str(m.get("model") or ""), m["usage"], turn, claim)

    for d in _records(main):
        if d["type"] == "user":
            results = [b for b in _blocks(d) if b.get("type") == "tool_result"]
            for b in results:
                name, args = calls.pop(str(b.get("tool_use_id")), ("", {}))
                said = _text(b.get("content"))
                if name == "queue_next":
                    if open_claim:
                        open_claim["end"] = _time(d)
                    open_claim = None
                    if said.startswith("entry_id:"):
                        job = re.search(r"^job_id: (\S+__\S+)", said, re.M)
                        open_claim = {"start": _time(d), "end": None, "job": job[1] if job else ""}
                        claims.append(open_claim)
                elif name == "add_job" and open_claim and (m := re.match(r"(?:added|already tracked): (\S+)", said)):
                    open_claim["job"] = m[1]
                elif name == "queue_update" and open_claim and not said.startswith("ERROR"):
                    open_claim["job"] = str(args.get("job_id") or open_claim["job"])
                    if args.get("state") in ENDS:
                        open_claim["end"], open_claim = _time(d), None
            if results or d.get("isMeta") or (d.get("promptId") is not None and d.get("promptId") == prompt):
                continue
            prompt = d.get("promptId")
            turns.append(_Turn(_time(d), "<command-name>/job-pilot:" in _text(d["message"].get("content"))))
        elif turns:
            for b in _blocks(d):
                if b.get("type") == "tool_use":
                    args = b.get("input") if isinstance(b.get("input"), dict) else {}
                    short = turns[-1].saw(_time(d), str(b.get("name")), args)
                    if short:
                        calls[str(b.get("id"))] = (short, args)
            note(d, turns[-1], open_claim)

    for path in subagents:
        recs = _records(path)
        start = next((t for t in map(_time, recs) if t), None)
        turn = next((t for t in reversed(turns) if t.start and start and t.start <= start), None)
        if turn is None:
            continue
        claim = next((c for c in claims if c["start"] and c["start"] <= start and (not c["end"] or start < c["end"])), None)
        for d in recs:
            if d["type"] == "assistant":
                for b in _blocks(d):
                    if b.get("type") == "tool_use":
                        turn.saw(_time(d), str(b.get("name")), b.get("input") if isinstance(b.get("input"), dict) else {})
                note(d, turn, claim)

    rows: dict[tuple, dict] = {}
    for when, model, u, turn, claim in used.values():
        if not turn.ours:
            continue
        n = {k: u.get(v) if isinstance(u.get(v), int) else 0 for k, v in KINDS.items()}
        if not any(n.values()):
            continue
        work = "job:" + claim["job"] if claim and claim["job"] else turn.work(when)
        key = (when.astimezone().date().isoformat(), model, work)
        row = rows.setdefault(key, {"date": key[0], "model": model, "work": work, **dict.fromkeys(KINDS, 0)})
        for k, v in n.items():
            row[k] += v
    return list(rows.values())


# ---------------------------------------------------------------- keeping the totals
_not_ours: dict[str, list] = {}                         # logs without job-pilot work, by size and time


def _load() -> dict:
    try:
        data = json.loads(usage_path().read_text(encoding="utf-8"))
        return data["sessions"] if isinstance(data["sessions"], dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _total(rows: list[dict]) -> int:
    return sum(r[k] for r in rows for k in KINDS)


def recount() -> dict:
    """Count new and changed sessions, save, and return every session's totals."""
    found = {}
    for main in logs_root().glob("*/*.jsonl"):
        subs = sorted((main.parent / main.stem).glob("subagents/**/*.jsonl"))
        try:
            sig = [VERSION] + [x for p in [main, *subs] for x in (p.stat().st_size, p.stat().st_mtime_ns)]
        except OSError:
            continue
        found[main.stem] = (main, subs, sig)
    saved, fresh = _load(), {}
    for sid, (main, subs, sig) in found.items():
        if (saved.get(sid) or {}).get("sig") == sig or _not_ours.get(sid) == sig:
            continue
        try:
            raw = main.read_bytes()
            rows = count_session(main, subs) if any(m in raw for m in MARKERS) else []
        except OSError:
            continue
        if rows:
            fresh[sid] = {"sig": sig, "rows": rows}
        else:
            _not_ours[sid] = sig
    if fresh:
        with tracker.locked(usage_path()):
            saved = _load()
            for sid, s in fresh.items():
                old = saved.get(sid)
                # Part of a session's logs may be cleaned up before the rest: never count down.
                if old and old["sig"][0] == VERSION and _total(old["rows"]) > _total(s["rows"]):
                    s = {"sig": s["sig"], "rows": old["rows"]}
                saved[sid] = s
            tracker.atomic_write_text(usage_path(), json.dumps({"sessions": saved}) + "\n")
    return saved


def summarize(sessions: dict, jobs: dict[str, dict]) -> dict:
    days: dict[str, dict] = {}
    work: dict[str, dict] = {}
    for s in sessions.values():
        for r in s["rows"]:
            for box, key in ((days, r["date"]), (work, r["work"])):
                t = box.setdefault(key, dict.fromkeys(KINDS, 0))
                for k in KINDS:
                    t[k] += r[k]
    if days:                                            # days without work are part of the picture
        d, last = dt.date.fromisoformat(min(days)), dt.date.today()
        while d <= last:
            days.setdefault(d.isoformat(), dict.fromkeys(KINDS, 0))
            d += dt.timedelta(days=1)

    def named(key: str, t: dict) -> dict:
        if not key.startswith("job:"):
            return {"name": key, **t}
        job = jobs.get(key[4:]) or {}
        return {"name": key[4:], "title": job.get("title") or key[4:], "company": job.get("company") or "No longer tracked", **t}

    def weight(item) -> tuple:
        key, t = item
        return (not key.startswith("job:"), -(t["input"] + t["output"] + t["cache_write"]))

    return {"available": True, "days": [{"date": d, **days[d]} for d in sorted(days)][-60:],
            "work": [named(k, t) for k, t in sorted(work.items(), key=weight)]}


_state: dict = {"home": "", "at": 0.0, "busy": False, "sessions": None, "error": ""}
_guard = threading.Lock()


def _refresh(home: str) -> None:
    sessions, error = None, ""
    try:
        sessions = recount()
        if not sessions and not logs_root().is_dir():
            error = "Claude Code's session logs were not found on this computer."
    except Exception as e:                              # a log format we don't know must not break the page
        error = f"Claude Code's session logs could not be read ({type(e).__name__})."
        sessions = _load() or None
    with _guard:
        _state.update(home=home, at=time.monotonic(), busy=False, sessions=sessions, error=error)


def snapshot(jobs: dict[str, dict]) -> dict:
    """The latest totals, at once. Counting happens on its own thread, at most every REFRESH seconds."""
    home = str(paths.home())
    with _guard:
        known = _state["home"] == home
        if not _state["busy"] and (not known or time.monotonic() - _state["at"] > REFRESH):
            _state["busy"] = True
            threading.Thread(target=_refresh, args=(home,), name="usage", daemon=True).start()
        sessions, error = (_state["sessions"], _state["error"]) if known else (None, "")
    if sessions:
        return summarize(sessions, jobs)
    if error:
        return {"available": False, "reason": error, "days": [], "work": []}
    return {"available": True, "loading": not known, "days": [], "work": []}
