"""Where user data lives.

Code ships in the plugin; every user file lives in one data folder:
  $JOB_PILOT_HOME (set by the plugin's job_pilot_home option), default ~/job-pilot.

Layout of the data folder:
  facts.yaml         the candidate's facts: the only source of truth about them
  targets.yaml       companies to watch and title/location filters
  tracker.csv        one row per job (edit only through the tracker tools)
  history.csv        one line per status change, with its date (written by the tracker)
  submissions.log    one line per submitted application
  queue.json         the dashboard's apply queue (with queue.wake, queue.worker.lock, queue.session)
  permission.json    there only while Claude Code waits for the user's permission in the terminal
  usage.json         token totals per session, kept after Claude Code deletes its logs
  benchmarks/        runs.json (the jobs it lists are never auto-submitted) and one report per day
  jobs/<job_id>/     jd.md, meta.json, triage.md, resume.tex, <Name>_Resume.pdf, answers.md,
                     versions.json (hashes), sent/ (the PDF an application was sent with)
  resume/master.tex  the approved master resume (path configurable: facts.yaml resume_tex)
  upload/            the only folder the browser may upload from (PILOTFISH_UPLOAD_DIR)
"""
from __future__ import annotations

import os
from pathlib import Path

# The plugin's own files (templates/) sit two levels above the server package root.
PACKAGE_DIR = Path(__file__).resolve().parent
PLUGIN_ROOT = Path(os.environ.get("CLAUDE_PLUGIN_ROOT") or PACKAGE_DIR.parents[2])
TEMPLATES = PLUGIN_ROOT / "templates"

DEFAULT_HOME = "~/job-pilot"


def _expand(value: str) -> Path:
    return Path(os.path.expandvars(value)).expanduser().resolve()


def home() -> Path:
    """The data folder. An empty or unexpanded value falls back to ~/job-pilot."""
    raw = (os.environ.get("JOB_PILOT_HOME") or "").strip()
    if not raw or "${" in raw:
        raw = DEFAULT_HOME
    return _expand(raw)


def facts_path() -> Path:
    return home() / "facts.yaml"


def targets_path() -> Path:
    return home() / "targets.yaml"


def tracker_path() -> Path:
    return home() / "tracker.csv"


def history_path() -> Path:
    return home() / "history.csv"


def jobs_dir() -> Path:
    return home() / "jobs"


def job_dir(job_id: str) -> Path:
    if not job_id or "/" in job_id or "\\" in job_id or job_id.startswith("."):
        raise ValueError(f"invalid job_id {job_id!r}")
    return jobs_dir() / job_id


def resume_dir() -> Path:
    return home() / "resume"


def upload_dir() -> Path:
    """Where pilotfish may upload from. Must match pilotfish's PILOTFISH_UPLOAD_DIR."""
    raw = (os.environ.get("PILOTFISH_UPLOAD_DIR") or "").strip()
    if raw and "${" not in raw and not raw.startswith("/upload"):
        return _expand(raw)
    return home() / "upload"


def submissions_log_path(policy: dict | None = None) -> Path:
    name = (policy or {}).get("submission_log") or "submissions.log"
    p = Path(name).expanduser()
    return p if p.is_absolute() else home() / p
