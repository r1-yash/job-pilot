"""job-pilot MCP server. Every tool returns plain text meant to be read by Claude and the user."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # FastMCP in mcp 1.x

from . import doctor as doctor_mod
from . import fetch, gate, resume, tracker, workspace
from .config import ConfigError

mcp = MCPServer("job-pilot")
tool = mcp.tool(structured_output=False)


def _err(e: Exception) -> str:
    return f"ERROR: {e}"


# ---------------------------------------------------------------- fetch
@tool
def fetch_jobs(company: str | None = None, limit: int = 0, dry_run: bool = False) -> str:
    """Pull new postings from the public career boards listed in targets.yaml.

    Applies the title and location filters, skips jobs already tracked, and writes each new job to
    jobs/<job_id>/ (jd.md, meta.json) plus a tracker row with status=found. Returns a per-company
    summary; a company that errors probably has a changed slug.

    Args:
        company: only this company (slug or name; comma-separate several).
        limit: at most this many NEW jobs per company (0 = no limit).
        dry_run: list what would be added without writing anything.
    """
    try:
        return fetch.run(company, limit, dry_run)
    except (tracker.TrackerError, ConfigError) as e:
        return _err(e)


# ---------------------------------------------------------------- tracker
@tool
def tracker_list(status: str | None = None, verdict: str | None = None) -> str:
    """List tracked jobs as tab-separated rows (job_id, status, verdict, fit, company, title, location).

    Args:
        status: only rows with this status (found, triaged, prepared, filled, submitted, skipped, ...).
        verdict: only rows with this verdict (apply, stretch, skip).
    """
    try:
        return tracker.list_text(status, verdict)
    except (tracker.TrackerError, ConfigError) as e:
        return _err(e)


@tool
def tracker_set(job_id: str, fields: dict[str, str]) -> str:
    """Update one job's row in tracker.csv. Safe to call from parallel subagents (file-locked).

    Args:
        job_id: the job's id, e.g. "examplecorp__12345".
        fields: columns to set, e.g. {"verdict": "apply", "fit_score": "78", "status": "triaged",
            "notes": "one line"}. Writable: company, title, location, url, ats, found_date, verdict
            (apply|stretch|skip), fit_score (0-100), status, notes.
    """
    try:
        row = tracker.update(job_id, fields)
    except (tracker.TrackerError, ConfigError) as e:
        return _err(e)
    changed = ", ".join(f"{k}={row[k]!r}" for k in fields)
    return f"updated {job_id}: {changed}"


@tool
def tracker_summary() -> str:
    """Triaged jobs ranked by verdict then fit score (markdown table), plus counts by status."""
    try:
        return tracker.summary_text()
    except (tracker.TrackerError, ConfigError) as e:
        return _err(e)


# ---------------------------------------------------------------- setup and resume
@tool
def doctor() -> str:
    """Check the setup: Python dependencies, tectonic, node/npx, the data folder and upload folder
    (and that pilotfish's PILOTFISH_UPLOAD_DIR matches), facts.yaml completeness, targets.yaml and
    the tracker. Prints [ok]/[warn]/[FAIL] lines with fixes. Does not check that the pilotfish tools
    are reachable: look for them in the session's tool list."""
    try:
        return doctor_mod.run()
    except Exception as e:  # doctor must always answer
        return _err(e)


@tool
def init_workspace() -> str:
    """Create the data folder (JOB_PILOT_HOME, default ~/job-pilot) with jobs/, resume/, upload/,
    tracker.csv, and starter facts.yaml / targets.yaml copied from the plugin templates.
    Never overwrites existing files. Safe to run again. If it reports that upload/ was just created,
    the user must reconnect the pilotfish MCP server once (/mcp) before applying."""
    return workspace.init_workspace()


@tool
def extract_resume_text(path: str) -> str:
    """Return the text of the user's existing resume, and every hyperlink in it, so it can be
    converted to the job-pilot template.

    Supports .pdf and .docx (text, plus each link paired with the text it sits on: link targets
    such as a project's GitHub URL behind the word "link" are invisible otherwise) and
    .tex/.txt/.md (returned as is). For a PDF, also look at it with the Read tool for the layout.

    Args:
        path: absolute path, ~/..., or a path relative to the data folder.
    """
    try:
        return resume.extract_text(path)
    except Exception as e:  # corrupt or unreadable files
        return _err(e)


@tool
def build_resume(job_id: str | None = None, check_only: bool = False, master: bool = False,
                 approved: bool = False, fallback: bool = False) -> str:
    """Fact-check and compile a resume. A tailored resume must have exactly the target page count:
    facts.yaml `resume.pages` (1-3), else the default for the level in targets.yaml `profile`
    (fresher 1, mid 1, senior 2), else 1. With 2+ pages the last page must be at least half full.

    Job mode (job_id given): checks jobs/<job_id>/resume.tex against the master resume and
    facts.yaml, then compiles it to jobs/<job_id>/<Name>_Resume.pdf. ERROR lines block the PDF:
    fix the .tex, never the checker. WARN lines list new wording to review by hand. With the wrong
    page count or a sparse last page, the build FAILS: no resume PDF is made, only a
    *_DRAFT_<n>pages.pdf. Too long: drop bullets or projects. Too short: put back relevant master
    content, never padding. If the master has nothing more that is relevant, build again with
    fallback=true, which accepts one page fewer than the target, and tell the user.

    Master mode (master=true, used only by init): compiles resume/master.draft.tex (or the master)
    with no fact-check. The master may be longer than the target only for more content, not looser layout:
    it WARNs when it has more pages than facts.yaml `resume_source`. It lists every link (anchor -> URL),
    WARNs on a link only on a tiny or generic word, and ERRORs if a facts.yaml URL isn't a link in the PDF
    (approval is then refused). Pass approved=true ONLY after the user has looked at the rendered PDF
    and approved it: the draft then becomes the master.

    Args:
        job_id: the job whose tailored resume.tex to check and build.
        check_only: job mode only: run the fact-check without compiling.
        master: build the master draft instead of a job resume.
        approved: master mode only: the user approved the PDF, save the draft as the master.
        fallback: job mode only: accept one page fewer than the target, because the master's relevant
            content can't fill it. Use only after a build without it failed as too short.
    """
    try:
        if master:
            return resume.build_master(approved)
        if not job_id:
            return "ERROR: give a job_id, or master=true."
        return resume.build_job(job_id, check_only, fallback)
    except (resume.ResumeError, ConfigError, ValueError) as e:
        return _err(e)


# ---------------------------------------------------------------- applying
@tool
def stage_upload(job_id: str) -> str:
    """Empty the browser upload folder and copy in ONLY this job's tailored resume PDF.

    Run before attaching the resume with pilotfish's browser_upload. Refuses if the PDF is missing,
    older than its resume.tex, or the tailored resume no longer passes the fact-check.

    Args:
        job_id: the job being applied to.
    """
    try:
        return gate.stage_upload(job_id)
    except (ConfigError, resume.ResumeError, ValueError, OSError) as e:
        return _err(e)


@tool
def submit_check(job_id: str) -> str:
    """Run right before clicking submit. Prints OK only if every automatic guardrail passes:
    auto_submit is true, verdict matches only_verdict, status is prepared/filled, under the daily
    cap, not on hold, not already submitted, no application to the same company within
    apply_policy.reapply_cooldown_days (default 90), and the upload folder holds exactly this job's PDF.
    Anything else prints BLOCK lines: then do not click submit; stop and hand over to the user.

    Args:
        job_id: the job about to be submitted.
    """
    try:
        return gate.submit_check(job_id)
    except (ConfigError, tracker.TrackerError, ValueError) as e:
        return "BLOCK: " + str(e)


@tool
def submit_next() -> str:
    """The next job eligible for auto-submit (filled first, then highest fit), as one tab-separated
    line, or NONE if there is none or the daily cap is reached."""
    try:
        return gate.submit_next()
    except (ConfigError, tracker.TrackerError) as e:
        return _err(e)


@tool
def submit_log(job_id: str | None = None, company: str | None = None, title: str | None = None,
               url: str | None = None) -> str:
    """Record a confirmed submission in submissions.log (exactly once per job; safe to repeat).
    Call only after the confirmation page appeared, or after the user says they submitted it.

    For an application the user made outside job-pilot (by hand, a referral, another site), leave
    job_id out and give company and title (and url if known). It is added to tracker.csv as
    status=submitted, ats=manual, so its outcome can be tracked and the reapply cooldown sees it.

    Args:
        job_id: the submitted job, if job-pilot tracks it.
        company: outside application only: the company's name as the user gives it.
        title: outside application only: the role's title.
        url: outside application only, optional: the posting's URL.
    """
    try:
        return gate.submit_log(job_id, company, title, url)
    except (ConfigError, tracker.TrackerError) as e:
        return _err(e)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
