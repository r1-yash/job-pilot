from __future__ import annotations

import yaml

from job_pilot import workspace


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
