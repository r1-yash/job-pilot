"""The permission hook: it may only observe, and only for the session that works the queue."""
from __future__ import annotations

import json
import os
import shutil
import subprocess

import pytest

from job_pilot import paths

HOOKS = paths.PACKAGE_DIR.parents[2] / "hooks"
pytestmark = pytest.mark.skipif(not (shutil.which("node") and shutil.which("sh")), reason="needs node and sh")


@pytest.fixture
def hook(home):
    def run(mode, session="s1", option=str(home), raw=None, **data):
        env = {**os.environ, "CLAUDE_PLUGIN_OPTION_JOB_PILOT_HOME": option, "HOME": str(home.parent)}
        r = subprocess.run(["sh", str(HOOKS / "permission.sh"), mode], env=env, text=True, capture_output=True, timeout=20,
                           input=raw if raw is not None else json.dumps({"session_id": session, **data}))
        assert (r.returncode, r.stdout, r.stderr) == (0, "", "")      # any output could be read as a decision
        return home / "permission.json"
    return run


def test_notice_comes_and_goes(hook):
    hook("claim", tool_response=[{"type": "text", "text": "NONE: the queue is empty."}])
    note = hook("ask", tool_name="browser_type", tool_input={"text": "my private answer"})
    assert json.loads(note.read_text())["tool"] == "browser_type" and "private" not in note.read_text()
    assert hook("clear", session="other").exists()
    assert not hook("clear").exists()


def test_other_sessions_are_ignored(hook):
    assert not hook("ask", tool_name="Bash").exists()                 # nobody works the queue
    hook("claim", tool_response="entry_id: 1")
    hook("claim", session="s2", tool_response=[{"type": "text", "text": "ERROR: another session"}])
    assert not hook("ask", session="s2", tool_name="Bash").exists()
    assert hook("ask", tool_name="Bash").exists()


def test_bad_input_is_harmless(hook, home):
    hook("claim", raw="not json")
    hook("ask", raw="")
    hook("nonsense")
    hook("claim", option=str(home / "missing"))
    hook("claim", option=f"~/{home.name}")                            # ~ is expanded like paths.py does
    assert (home / "queue.session").read_text() == "s1"


def test_hooks_file_only_runs_that_script():
    d = json.loads((HOOKS / "hooks.json").read_text())
    for groups in d["hooks"].values():
        for g in groups:
            for h in g["hooks"]:
                assert h["command"].startswith('sh "${CLAUDE_PLUGIN_ROOT}/hooks/permission.sh" ') and h["timeout"] <= 5
