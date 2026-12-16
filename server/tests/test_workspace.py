from __future__ import annotations

import os
import subprocess

import pytest
import yaml

from job_pilot import paths, workspace


def test_init_creates_layout_and_never_overwrites(home):
    out = workspace.init_workspace()
    for p in ("jobs", "resume", "upload"):
        assert (home / p).is_dir()
    assert "ACTION NEEDED" in out and "/mcp" in out
    facts = yaml.safe_load((home / "facts.yaml").read_text())
    assert facts["apply_policy"]["auto_submit"] is False
    assert facts["apply_policy"]["auto_consent"] is False
    assert facts["apply_policy"]["auto_verify_code"] is False
    assert facts["apply_policy"]["read_reply_emails"] is False
    assert facts["apply_policy"]["reapply_cooldown_days"] == 90
    assert facts["apply_policy"]["no_response_days"] == 30
    assert (home / "tracker.csv").read_text().startswith("job_id,")

    (home / "facts.yaml").write_text("profile: {name: Someone Else}\n")
    out = workspace.init_workspace()
    assert "ACTION NEEDED" not in out
    assert "Someone Else" in (home / "facts.yaml").read_text()


@pytest.mark.parametrize("value, want", [
    ("~/data dir/upload", "data dir/upload"), ("", "job-pilot/upload"), ("/upload", "job-pilot/upload"),
    ("${user_config.job_pilot_home}/upload", "job-pilot/upload"), ("$HOME/x/upload", "x/upload")])
def test_the_browser_starts_with_its_upload_folder_made(tmp_path, monkeypatch, value, want):
    """pilotfish.sh resolves the folder as paths.py does, and npx gets it as an existing absolute path."""
    npx = tmp_path / "bin" / "npx"
    npx.parent.mkdir()
    npx.write_text('#!/bin/sh\n[ -d "$PILOTFISH_UPLOAD_DIR" ] && printf %s "$PILOTFISH_UPLOAD_DIR"\n')
    npx.chmod(0o755)
    env = {"HOME": str(tmp_path), "PATH": f"{npx.parent}{os.pathsep}/usr/bin:/bin", "PILOTFISH_UPLOAD_DIR": value}
    out = subprocess.run(["sh", str(paths.PLUGIN_ROOT / "server" / "pilotfish.sh")], env=env, capture_output=True, text=True)
    assert out.stdout == str(tmp_path / want)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PILOTFISH_UPLOAD_DIR", value)
    monkeypatch.delenv("JOB_PILOT_HOME", raising=False)
    assert paths.upload_dir() == (tmp_path / want).resolve()
