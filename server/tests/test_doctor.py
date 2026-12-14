from __future__ import annotations

import asyncio

from job_pilot import doctor, server, workspace

ALL_TOOLS = {"doctor", "init_workspace", "fetch_jobs", "tracker_list", "tracker_set", "tracker_summary",
             "build_resume", "stage_upload", "submit_check", "submit_next", "submit_log", "extract_resume_text"}


def test_all_tools_registered_with_docs():
    tools = asyncio.run(server.mcp.list_tools())
    assert {t.name for t in tools} == ALL_TOOLS
    assert all(t.description and len(t.description) > 40 for t in tools)


def test_doctor_on_empty_home(home):
    out = doctor.run()
    assert "[FAIL]" in out and "init" in out and "facts.yaml" in out


def test_doctor_after_init_flags_placeholders(home):
    workspace.init_workspace()
    out = doctor.run()
    assert "placeholder" in out
    assert "master resume" in out and "[FAIL]" in out      # no master yet
    assert "auto_submit: False" in out and "auto_consent: False" in out
    assert "auto_verify_code: False" in out
    assert f"upload folder: {home / 'upload'}" in out


def test_doctor_detects_upload_dir_mismatch(home, monkeypatch, tmp_path):
    workspace.init_workspace()
    monkeypatch.setenv("PILOTFISH_UPLOAD_DIR", str(tmp_path / "elsewhere"))
    (tmp_path / "elsewhere").mkdir()
    out = doctor.run()
    assert "outside the data folder" in out
