"""Which resume an application was sent with: short hashes, and a copy of the PDF itself.

jobs/<job_id>/versions.json notes the PDF's hash and its master's hash twice: when it was built, and when it was
staged for the browser. submit_log uses the staged one, because the resume may be rebuilt, or another job staged,
before the user says the application was sent. The tracker stores hashes only, never resume text.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from . import config, paths, resume, tracker

LENGTH = 12


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:LENGTH]


def _note_path(job_id: str) -> Path:
    return paths.job_dir(job_id) / "versions.json"


def _notes(job_id: str) -> dict:
    try:
        data = json.loads(_note_path(job_id).read_text(encoding="utf-8"))
        return {k: v for k, v in data.items() if isinstance(v, dict)}
    except (OSError, ValueError, AttributeError):
        return {}


def note(job_id: str, step: str, pdf: Path, master: str) -> None:
    """Remember the PDF that was `built` or `staged`, and the hash of the master behind it."""
    data = {**_notes(job_id), step: {"pdf": digest(pdf), "master": master}}
    tracker.atomic_write_text(_note_path(job_id), json.dumps(data) + "\n")


def master_of(job_id: str, pdf: Path, facts: dict) -> str:
    """The hash of the master this PDF was built from. A PDF from before builds were noted counts for the
    current master only if that is the older of the two. "" when it can't be told."""
    built = _notes(job_id).get("built") or {}
    if built.get("pdf") == digest(pdf):
        return str(built.get("master") or "")
    master = resume.master_path(facts)
    return digest(master) if master.exists() and master.stat().st_mtime <= pdf.stat().st_mtime else ""


def sent_pdf(job_id: str) -> Path | None:
    """The PDF kept when the application was logged."""
    return next(iter(sorted((paths.job_dir(job_id) / "sent").glob("*.pdf"))), None)


def record_sent(job_id: str, pdf: Path | None) -> None:
    """Write the versions to the tracker and keep a copy of the PDF that was sent. `pdf` is the job's current one."""
    facts = config.facts(required=False)
    staged = _notes(job_id).get("staged") or {}
    if staged.get("pdf"):
        version, master = str(staged["pdf"]), str(staged.get("master") or "")
        up = paths.upload_dir()
        uploads = [p for p in up.glob("*.pdf") if p.is_file()] if up.is_dir() else []
        pdf = next((p for p in [*([pdf] if pdf else []), *uploads] if digest(p) == version), None)
    elif pdf:
        version, master = digest(pdf), master_of(job_id, pdf, facts)
    else:
        return
    tracker.set_versions(job_id, version, master)
    if pdf and sent_pdf(job_id) is None:
        folder = paths.job_dir(job_id) / "sent"
        folder.mkdir(exist_ok=True)
        tmp = folder / f".{pdf.name}.tmp"
        shutil.copy2(pdf, tmp)
        tmp.replace(folder / pdf.name)
