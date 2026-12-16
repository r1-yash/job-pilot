from __future__ import annotations

import asyncio

from job_pilot import doctor, server, workspace

ALL_TOOLS = {"doctor", "init_workspace", "fetch_jobs", "tracker_list", "tracker_set", "tracker_summary",
             "build_resume", "stage_upload", "submit_check", "submit_next", "submit_log", "extract_resume_text",
             "add_job", "open_dashboard", "queue_next", "queue_update", "outcomes_summary", "benchmark_report"}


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
    assert "auto_verify_code: False" in out and "read_reply_emails: False" in out
    assert "reapply cooldown: 90 days" in out and "no response after: 30 days" in out
    assert f"upload folder: {home / 'upload'}" in out


def test_doctor_detects_upload_dir_mismatch(home, monkeypatch, tmp_path):
    workspace.init_workspace()
    monkeypatch.setenv("PILOTFISH_UPLOAD_DIR", str(tmp_path / "elsewhere"))
    (tmp_path / "elsewhere").mkdir()
    out = doctor.run()
    assert "outside the data folder" in out


def test_doctor_shows_level_and_resume_length(home):
    import yaml

    workspace.init_workspace()
    out = doctor.run()
    assert "no years_experience or level" in out and "tailored resume: 1 page" in out

    t = yaml.safe_load((home / "targets.yaml").read_text())
    t["profile"] = {"years_experience": 7, "level": None}
    (home / "targets.yaml").write_text(yaml.safe_dump(t))
    out = doctor.run()
    assert "level: senior (7 years), tailored resume: 2 pages" in out
    assert "more than the" not in out
    # the template's beginner settings no longer match a senior level
    assert "target_levels (new-grad, junior) doesn't include it" in out
    assert "title_exclude still drops senior, sr" in out

    f = yaml.safe_load((home / "facts.yaml").read_text())
    f["resume"] = {"pages": 3}
    (home / "facts.yaml").write_text(yaml.safe_dump(f))
    out = doctor.run()
    assert "resume.pages is 3, more than the 2 recommended for senior" in out

    f["resume"] = {"pages": 5}
    (home / "facts.yaml").write_text(yaml.safe_dump(f))
    assert "[FAIL] facts.yaml resume.pages must be 1, 2 or 3" in doctor.run()
