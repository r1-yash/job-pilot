"""job-pilot MCP server. Every tool returns plain text meant to be read by Claude and the user."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # FastMCP in mcp 1.x

from . import fetch, tracker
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


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
