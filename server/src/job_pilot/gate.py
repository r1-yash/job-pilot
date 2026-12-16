"""Submission guardrails, the submissions log, and staging the upload folder.

submit_check enforces facts.yaml apply_policy and the upload folder:
  - auto_submit is true (only the user turns it on)
  - verdict is only_verdict (default apply), status is prepared or filled
  - under daily_submit_cap (if set), not on hold, not already in submissions.log
  - no application to the same company in the last reapply_cooldown_days (default 90, null = off),
    including ones the user made outside job-pilot and logged with submit_log
  - the job was never used in a benchmark (benchmark.py)
  - upload/ holds exactly one file, byte-identical to this job's tailored PDF
  - that PDF has the target page count: facts.yaml resume.pages, else the level's default, else 1
    (or one fewer, the fallback), and with 2+ pages a last page at least half full (counted again
    here, not trusted from build_resume)
"Every field was answered from facts.yaml" can't be checked by code: the skill enforces it.
"""
from __future__ import annotations

import datetime as dt
import filecmp
import re
import shutil
from pathlib import Path

from . import benchmark, config, paths, resume, tracker, versions


def today() -> str:
    return dt.date.today().isoformat()


# ---------------------------------------------------------------- submissions.log
def _read_log(path: Path) -> list[list[str]]:
    if not path.exists():
        return []
    return [l.split("\t") for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def logged_entries(policy: dict) -> list[list[str]]:
    path = paths.submissions_log_path(policy)
    with tracker.locked(path):
        return _read_log(path)


def submitted_today(entries: list[list[str]]) -> int:
    t = today()
    return sum(1 for l in entries if l and l[0] == t)


def is_logged(entries: list[list[str]], job_id: str) -> bool:
    return any(len(l) > 1 and l[1] == job_id for l in entries)


DEFAULT_COOLDOWN_DAYS = 90


def cooldown_days(policy: dict) -> int | None:
    """apply_policy.reapply_cooldown_days: missing = the default, null or 0 = off."""
    if "reapply_cooldown_days" not in policy:
        return DEFAULT_COOLDOWN_DAYS
    v = policy["reapply_cooldown_days"]
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise config.ConfigError(f"apply_policy.reapply_cooldown_days must be a whole number of days or null, not {v!r}")
    return v or None


def _company_key(name: str) -> str:
    return " ".join(str(name).lower().split())


def recent_at_company(entries: list[list[str]], company: str, job_id: str, days: int) -> list[list[str]]:
    """Log lines for other jobs at this company within the last `days` days, oldest first."""
    since = dt.date.today() - dt.timedelta(days=days)
    out = []
    for l in entries:
        if len(l) < 4 or l[1] == job_id or _company_key(l[2]) != _company_key(company):
            continue
        try:
            when = dt.date.fromisoformat(l[0])
        except ValueError:
            continue
        if when >= since:
            out.append(l)
    return sorted(out, key=lambda l: l[0])


# ---------------------------------------------------------------- job PDF and upload folder
def page_problem(pdf: Path, facts: dict) -> str | None:
    """None if the PDF has an allowed page count and fill, else why not. Never trusts the build step."""
    try:
        n = config.target_pages(facts, config.targets(required=False))
        pages = resume.pdf_pages(pdf)
        fill = resume.last_page_fill(pdf) if pages > 1 else 1.0
    except (resume.ResumeError, config.ConfigError) as e:
        return str(e)
    allowed = resume.allowed_pages(n)
    if pages not in allowed:
        want = "exactly 1 page" if n == 1 else f"{n} pages (or {n - 1} as a fallback)"
        return (f"{pdf.name} is {pages} page{'s' if pages != 1 else ''}; a resume must be {want} "
                "(fix the content and run build_resume again)")
    if pages > 1 and fill < resume.MIN_LAST_PAGE_FILL:
        return (f"{pdf.name}'s last page is only {fill:.0%} full; it must be at least "
                f"{resume.MIN_LAST_PAGE_FILL:.0%} (run build_resume again)")
    return None


def job_pdf(job_id: str, facts: dict) -> Path | None:
    d = paths.job_dir(job_id)
    preferred = d / resume.pdf_name(facts)
    if preferred.exists():
        return preferred
    pdfs = sorted(d.glob("*Resume.pdf")) if d.exists() else []
    return pdfs[0] if len(pdfs) == 1 else None


def upload_problem(job_id: str, facts: dict) -> str | None:
    up = paths.upload_dir()
    pdf = job_pdf(job_id, facts)
    if pdf is None:
        return f"no tailored PDF in jobs/{job_id}/ (run build_resume)"
    if not up.is_dir():
        return f"upload folder {up} is missing (run init_workspace, then reconnect pilotfish)"
    files = [p for p in up.iterdir() if not p.name.startswith(".")]
    if len(files) != 1:
        return f"upload folder must hold exactly this job's PDF, it holds {len(files)} file(s) (run stage_upload)"
    if files[0].name != pdf.name or not filecmp.cmp(files[0], pdf, shallow=False):
        return "the file in the upload folder is not this job's PDF (run stage_upload)"
    return page_problem(files[0], facts)


def stage_upload(job_id: str) -> str:
    """Empty the upload folder and copy in only this job's PDF, after re-checking it."""
    facts = config.facts()
    up = paths.upload_dir()
    home = paths.home()
    user_home = Path.home().resolve()
    if up in (home, user_home) or up in home.parents or up in user_home.parents:
        return f"ERROR: refusing to empty {up}: the upload folder must be a dedicated folder such as {home / 'upload'}."
    if not up.is_dir():
        return (f"ERROR: upload folder {up} is missing. Run init_workspace, then ask the user to "
                "reconnect pilotfish (/mcp).")
    tex = paths.job_dir(job_id) / "resume.tex"
    pdf = job_pdf(job_id, facts)
    if pdf is None or not tex.exists():
        return f"ERROR: jobs/{job_id}/ has no tailored resume.tex and PDF. Run prepare (build_resume) first."
    if tex.stat().st_mtime > pdf.stat().st_mtime:
        return f"ERROR: {tex.name} changed after {pdf.name} was built. Run build_resume({job_id!r}) again."
    pages = page_problem(pdf, facts)
    if pages:
        return f"ERROR: {pages}. Nothing was staged."
    master = resume.master_path(facts)
    if not master.exists():
        return f"ERROR: master resume {master} not found."
    res = resume.check_against_master(master.read_text(encoding="utf-8"), tex.read_text(encoding="utf-8"), facts)
    if not res.ok:
        return "ERROR: the tailored resume no longer passes the fact-check:\n" + "\n".join(res.errors)

    with tracker.locked(up):
        subdirs = [p for p in up.iterdir() if p.is_dir()]
        if subdirs:
            return f"ERROR: {up} contains folders ({', '.join(p.name for p in subdirs)}). Remove them by hand."
        removed = [p.name for p in up.iterdir() if p.is_file()]
        for name in removed:
            (up / name).unlink()
        shutil.copy2(pdf, up / pdf.name)
        versions.note(job_id, "staged", up / pdf.name, versions.master_of(job_id, pdf, facts))
    gone = f" Removed: {', '.join(removed)}." if removed else ""
    return (f"Staged {pdf.name} for {job_id} in {up}.{gone}\n"
            f"Attach it with browser_upload using the file name only: {pdf.name}")


# ---------------------------------------------------------------- the gate
def problems(policy: dict, row: dict | None, job_id: str, entries: list[list[str]], benchmarked: set[str]) -> list[str]:
    """Why this job may not be submitted automatically. `benchmarked` is benchmark.jobs(): no caller may leave it out."""
    out = []
    if policy.get("auto_submit") is not True:
        out.append("apply_policy.auto_submit is not true (only the user can turn it on)")
    if row is None:
        return out + [f"{job_id} not in tracker.csv"]
    want = policy.get("only_verdict") or "apply"
    if row["verdict"] != want:
        out.append(f"verdict is {row['verdict']!r}, need {want!r}")
    if row["status"] not in ("prepared", "filled"):
        out.append(f"status is {row['status']!r}, need prepared or filled")
    cap = policy.get("daily_submit_cap")
    n = submitted_today(entries)
    if cap is not None and n >= int(cap):
        out.append(f"daily cap reached ({n}/{cap} today)")
    if is_logged(entries, job_id):
        out.append("already in submissions.log")
    if job_id in benchmarked:
        out.append("this job was used in a benchmark, so it is never submitted automatically (the user may submit it)")
    hold = policy.get("hold") or {}
    if job_id in (hold.get("job_ids") or []):
        out.append(f"job {job_id} is in apply_policy.hold.job_ids")
    if _company_key(row["company"]) in {_company_key(c) for c in hold.get("companies") or []}:
        out.append(f"company {row['company']} is in apply_policy.hold.companies")
    days = cooldown_days(policy)
    if days:
        recent = recent_at_company(entries, row["company"], job_id, days)
        if recent:
            last = recent[-1]
            out.append(f"already applied to {row['company']} on {last[0]} ({last[3]}), within "
                       f"apply_policy.reapply_cooldown_days ({days})")
    return out


def _cap_text(policy: dict, entries) -> str:
    return f"{submitted_today(entries)} today, cap {policy.get('daily_submit_cap') or 'none'}"


def submit_check(job_id: str) -> str:
    facts = config.facts()
    policy = config.policy(facts)
    entries = logged_entries(policy)
    errs = problems(policy, tracker.get_row(job_id), job_id, entries, benchmark.jobs())
    up = upload_problem(job_id, facts)
    if up:
        errs.append(up)
    if errs:
        return "\n".join(f"BLOCK: {e}" for e in errs) + "\nDo NOT click submit. Stop before submit and hand over to the user."
    return f"OK: {job_id} may be submitted ({_cap_text(policy, entries)})"


def submit_next() -> str:
    facts = config.facts()
    policy = config.policy(facts)
    entries = logged_entries(policy)
    benchmarked = benchmark.jobs()
    cands = [r for r in tracker.read_rows() if not problems(policy, r, r["job_id"], entries, benchmarked)]
    cands.sort(key=lambda r: (r["status"] != "filled", -int(r["fit_score"] or 0)))
    if not cands:
        return f"NONE: no eligible job ({_cap_text(policy, entries)})"
    r = cands[0]
    return f"{r['job_id']}\t{r['status']}\t{r['fit_score']}\t{r['company']}\t{r['title']}"


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")


def _one_line(s) -> str:
    """Collapse tabs and every kind of line break: submissions.log is tab-separated, one line each."""
    return " ".join(str(s or "").split())


def submit_log(job_id: str | None = None, company: str | None = None, title: str | None = None,
               url: str | None = None) -> str:
    """Log a submission. With job_id: a tracked job. With company and title instead: an application
    the user made outside job-pilot. It gets a tracker row (ats manual, status submitted) so its
    outcome can be tracked, and it counts for the cooldown.
    A tracked job also gets its resume's version, and keeps a copy of the PDF in jobs/<job_id>/sent/."""
    policy = config.policy()
    if not job_id:
        company, title, url = _one_line(company), _one_line(title), _one_line(url)
        if not company or not title:
            return "ERROR: give a job_id, or company and title for an application made outside job-pilot."
        job_id = f"manual__{_slug(company)}__{_slug(title)}"
        tracker.append_new([{"job_id": job_id, "company": company, "title": title, "url": url,
                             "ats": "manual", "found_date": today(), "status": "submitted",
                             "notes": "applied outside job-pilot"}])
    row = tracker.get_row(job_id)
    if row is None:
        return (f"ERROR: {job_id} not in tracker.csv. For an application made outside job-pilot, "
                "give company and title instead of job_id.")
    path = paths.submissions_log_path(policy)
    with tracker.locked(path):
        if is_logged(_read_log(path), job_id):
            return f"already logged: {job_id}"
        line = "\t".join(_one_line(x) for x in (today(), job_id, row["company"], row["title"], row["url"]))
        with path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    if row["ats"] != "manual":
        try:
            versions.record_sent(job_id, job_pdf(job_id, config.facts(required=False)))
        except (OSError, ValueError, config.ConfigError, tracker.TrackerError) as e:   # it was sent: the log stands
            return f"logged {job_id} (but its resume version was not saved: {e})"
    return f"logged {job_id}"
