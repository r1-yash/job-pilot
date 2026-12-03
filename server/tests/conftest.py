from __future__ import annotations

import pytest


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A fresh, empty data folder for each test."""
    d = tmp_path / "job-pilot-home"
    d.mkdir()
    monkeypatch.setenv("JOB_PILOT_HOME", str(d))
    monkeypatch.delenv("PILOTFISH_UPLOAD_DIR", raising=False)
    return d


def make_row(job_id: str, **kw) -> dict:
    row = {"job_id": job_id, "company": "Example Corp", "title": "Software Engineer",
           "location": "Remote", "url": f"https://example.com/jobs/{job_id}", "ats": "greenhouse",
           "found_date": "2026-01-01", "verdict": "", "fit_score": "", "status": "found", "notes": ""}
    row.update(kw)
    return row
