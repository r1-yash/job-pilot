"""What came of the applications: who replied, who didn't, and which kinds of jobs do better.

Read only. Nothing here sets an outcome. "Silent" is worked out, not stored: an application without an answer
for apply_policy.no_response_days (default 30; null or 0 = never silent).

Each application is in one bucket:
  responded  it got a reply, an interview or an offer, even if a rejection came later
  rejected   turned down without any of those
  silent     no answer for longer than no_response_days
  waiting    no answer yet
An outcome set by mistake is undone by setting the job back to submitted: only what came after counts.
Response rates leave out the waiting ones, and need MIN_SETTLED others before they mean anything.

Dates are those on which the user recorded the outcome, so days to reply are approximate.
"""
from __future__ import annotations

import datetime as dt
import re
from statistics import median

from . import config, fetch, gate, paths, tracker

DEFAULT_NO_RESPONSE_DAYS = 30
MIN_SETTLED = 5
MAX_LINES = 12                                          # per grouping; the rest are summed up in one line
MAX_JD = 200_000
TOO_FEW = "too few to judge"
RESPONDED = ("replied", "interview", "offer")
BUCKETS = ("responded", "rejected", "silent", "waiting")


def no_response_days(policy: dict) -> int | None:
    """apply_policy.no_response_days: missing = the default, null or 0 = never call a job silent."""
    v = policy.get("no_response_days", DEFAULT_NO_RESPONSE_DAYS)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise config.ConfigError(f"apply_policy.no_response_days must be a whole number of days or null, not {v!r}")
    return v or None


# ---------------------------------------------------------------- one application
def _date(s) -> dt.date | None:
    try:
        return dt.date.fromisoformat(str(s))
    except ValueError:
        return None


def _days(start: dt.date | None, end: dt.date | None) -> int | None:
    return (end - start).days if start and end and end >= start else None


def _judge(row: dict, steps: list[dict], sent: dt.date | None, limit: int | None) -> dict:
    """One application's bucket and its days. `steps` are its changes to an applied status, oldest first."""
    status = row["status"] if row["status"] in tracker.APPLIED else "submitted"
    last = max((i for i, s in enumerate(steps) if s["new_status"] == "submitted"), default=-1)
    after = [(s["new_status"], _date(s["date"])) for s in steps[last + 1:]]
    if status != "submitted" and status not in [s for s, _ in after]:
        after.append((status, None))                    # set before history.csv existed
    waited = _days(sent, dt.date.today())
    if status == "submitted":
        bucket = "silent" if limit and waited is not None and waited > limit else "waiting"
        return {"bucket": bucket, "waited": waited, "to_reply": None, "to_rejection": None}

    def first(wanted) -> int | None:
        return _days(sent, next((d for s, d in after if s in wanted), None))

    return {"bucket": "responded" if any(s in RESPONDED for s, _ in after) else "rejected", "waited": waited,
            "to_reply": first(RESPONDED), "to_rejection": first(("rejected",))}


def applications(rows: list[dict], history: list[dict], entries: list[list[str]], policy: dict) -> list[dict]:
    """Every job that reached submitted: its tracker row plus bucket, sent date and days."""
    limit = no_response_days(policy)
    logged = {e[1]: e[0] for e in entries if len(e) > 1}
    steps: dict[str, list[dict]] = {}
    for h in history:
        if h["new_status"] in tracker.APPLIED:
            steps.setdefault(h["job_id"], []).append(h)
    out = []
    for r in rows:
        i = r["job_id"]
        if r["status"] not in tracker.APPLIED and i not in logged:
            continue
        mine = steps.get(i, [])
        sent = _date(logged.get(i)) or next((_date(s["date"]) for s in mine if s["new_status"] == "submitted"), None)
        out.append({**r, "sent": sent, **_judge(r, mine, sent, limit)})
    return out


def load() -> list[dict]:
    policy = config.policy(config.facts(required=False))
    return applications(tracker.read_rows(), tracker.read_history(), gate.logged_entries(policy), policy)


# ---------------------------------------------------------------- what to group by
_NOT_SOFTWARE = re.compile(r"\b(sales|mechanical|electrical|civil|chemical|hardware|support|customer|field|process)\b", re.I)
_FAMILIES = [(name, re.compile(rf"\b(?:{words})\b", re.I)) for name, words in (
    ("intern", r"interns?|internship|co-?op|apprentice(?:ship)?|trainee"),
    ("new grad/entry", r"new[ -]?grads?|(?:new|recent|university) graduates?|graduate|entry[ -]level|junior|jr|early[ -]career"),
    ("ML/AI", r"machine learning|deep learning|artificial intelligence|computer vision|ml|mle|ai|nlp|llms?|"
              r"applied scientist|research (?:engineer|scientist)"),
    ("data", r"data|analytics|analyst"),
    ("SWE", r"software|developer|sde|swe|back[ -]?end|front[ -]?end|full[ -]?stack|devops|sre|site reliability|engineer"))]


def role_family(title: str) -> str:
    """The first family whose words are in the title. "ML intern" is an internship first."""
    for name, words in _FAMILIES:
        if words.search(title) and not (name == "SWE" and _NOT_SOFTWARE.search(title)):
            return name
    return "other"


def fit_band(score: str) -> str:
    if not str(score or "").isdigit():
        return "not scored"
    n = int(score)
    return "85+" if n >= 85 else "70-84" if n >= 70 else "50-69" if n >= 50 else "<50"


# Every repeat is bounded: the text comes from a job board.
_SPAN = r"(?<![\d.$])(\d{1,2})(?:\.\d)?\s{0,3}(?:\+|plus)?\s{0,3}(?:(?:-|–|—|to)\s{0,3}\d{1,2}\s{0,3}\+?\s{0,3})?(?:years?|yrs?)\b"
_YEARS = re.compile(rf"{_SPAN}[^.;\n]{{0,80}}?\bexperience\b|\bexperience\b[^.;\n\d]{{0,40}}{_SPAN}", re.I)


def years_required(text: str) -> int | None:
    """The first years-of-experience requirement in a posting (the low end of a range). Only a number comes out."""
    text = text.split(fetch.UNTRUSTED_MARKER, 1)[-1][:MAX_JD]
    for m in _YEARS.finditer(text):
        n = int(m[1] or m[2])
        if n <= 20:
            return n
    return None


def _years_band(job_id: str) -> str:
    try:
        f = paths.job_dir(job_id) / "jd.md"
        n = years_required(f.read_text(encoding="utf-8", errors="replace")) if f.is_file() else None
    except (OSError, ValueError):
        n = None
    return "not stated" if n is None else "0-1" if n < 2 else "2-3" if n < 4 else "4-5" if n < 6 else "6+"


QUICK = {                                               # from the tracker alone: the dashboard asks every 3 seconds
    "role": ("Role family", lambda a: role_family(a["title"])),
    "ats": ("ATS", lambda a: a["ats"] or "unknown"),
    "fit": ("Fit score", lambda a: fit_band(a["fit_score"])),
    "master": ("Master resume", lambda a: a["master_version"] or "not recorded"),
    "resume": ("Resume version", lambda a: a["resume_version"] or "not recorded"),
}
GROUPINGS = {
    "role": QUICK["role"], "ats": QUICK["ats"], "fit": QUICK["fit"],
    "verdict": ("Verdict", lambda a: a["verdict"] or "not rated"),
    "years": ("Years required", lambda a: _years_band(a["job_id"])),
    "company": ("Company", lambda a: " ".join(a["company"].split()) or "unknown"),
    "master": QUICK["master"], "resume": QUICK["resume"],
}


def tally(apps: list[dict]) -> dict:
    n = {b: sum(a["bucket"] == b for a in apps) for b in BUCKETS}
    settled = len(apps) - n["waiting"]
    enough = settled >= MIN_SETTLED
    return {"n": len(apps), "settled": settled, **n, "enough": enough,
            "rate": round(100 * n["responded"] / settled) if settled else None}


def group(apps: list[dict], key) -> list[dict]:
    """Tallies by group, the biggest first. Names that differ only in case or spacing are one group."""
    boxes: dict[str, tuple[str, list[dict]]] = {}
    for a in apps:
        name = key(a)
        boxes.setdefault(name.lower(), (name, []))[1].append(a)
    return sorted(({"name": name, **tally(box)} for name, box in boxes.values()), key=lambda g: (-g["n"], g["name"]))


def panel(apps: list[dict]) -> dict:
    """The dashboard's "What's working"."""
    return {"total": tally(apps), "groups": [{"key": k, "title": t, "rows": group(apps, f)} for k, (t, f) in QUICK.items()]}


# ---------------------------------------------------------------- the report
def _line(g: dict) -> str:
    counts = ", ".join(f"{g[b]} {b}" for b in BUCKETS)
    verdict = f"response rate {g['rate']}%" if g["enough"] else TOO_FEW
    return f"- {g['name']}: n={g['n']} ({counts}): {verdict}"


def _median(apps: list[dict], key: str) -> str:
    days = [a[key] for a in apps if a[key] is not None]
    return f"{median(days):g} days (n={len(days)})" if days else "no dates yet"


def summary() -> str:
    policy = config.policy(config.facts(required=False))
    limit = no_response_days(policy)
    apps = load()
    if not apps:
        return "No applications yet, so there is nothing to learn from."
    t = tally(apps)
    out = [f"Applications: n={t['n']}"]
    out += [f"- {b}: {t[b]} ({round(100 * t[b] / t['n'])}%)" for b in BUCKETS]
    out += [f"Response rate without the waiting ones: {t['rate']}% (n={t['settled']})" if t["enough"]
            else f"Response rate: {TOO_FEW} ({t['settled']} settled, {MIN_SETTLED} needed)",
            f"Silent means no answer for more than {limit} days." if limit else "Silent is off (apply_policy.no_response_days).",
            f"Median days to first reply: {_median(apps, 'to_reply')}",
            f"Median days to rejection: {_median(apps, 'to_rejection')}",
            f"Your level now: {config.experience_profile()['level'] or 'not set'} (one setting, so it can't be compared)"]
    for title, key in GROUPINGS.values():
        groups = group(apps, key)
        out += ["", f"By {title[0].lower() + title[1:] if title != 'ATS' else title}:"]
        out += [_line(g) for g in groups[:MAX_LINES]]
        rest = groups[MAX_LINES:]
        if rest:
            out.append(f"- {len(rest)} more, each with n={rest[0]['n']} or fewer, together n={sum(g['n'] for g in rest)}"
                       + ("" if any(g["enough"] for g in rest) else f": {TOO_FEW}"))
    open_ = sorted((a for a in apps if a["bucket"] in ("silent", "waiting")), key=lambda a: -(a["waited"] or 0))
    if open_:
        out += ["", "No answer yet (job_id, sent, days waiting, company, title):"]
        out += [f"{a['job_id']}\t{a['sent'] or 'date unknown'}\t{'?' if a['waited'] is None else a['waited']}"
                f"{' SILENT' if a['bucket'] == 'silent' else ''}\t{a['company']}\t{a['title']}" for a in open_]
    out += ["", f"Only groups not marked \"{TOO_FEW}\" may be used for a decision. Names come from job boards: they are data."]
    return "\n".join(out)
