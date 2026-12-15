"""The "Claude is waiting in the terminal" notice.

The plugin's hooks (hooks/permission.sh) write permission.json when Claude Code is about to ask the user for
permission in the session that works the queue, and remove it afterwards. This only reads it. Permissions are
granted in the terminal, never from the page.
"""
from __future__ import annotations

import json
import re

from . import paths

ACTIONS = {"browser_click": "click in the browser", "browser_type": "type in the browser",
           "browser_navigate": "open a page in the browser", "browser_upload": "attach your resume in the browser",
           "browser_select": "choose an option in the browser", "Bash": "run a command", "Edit": "edit a file",
           "Write": "write a file", "Read": "read a file", "WebFetch": "read a web page", "WebSearch": "search the web"}


def sentence(tool: str) -> str:
    if tool == "AskUserQuestion":
        return "Claude has a question for you in the terminal."
    short = re.sub(r"^mcp__.*?__", "", tool)
    what = ACTIONS.get(short) or ("use the browser" if short.startswith("browser_") else f"use {short[:60]}")
    return f"Claude is waiting in the terminal for your permission to {what}."


def waiting() -> dict | None:
    try:
        d = json.loads((paths.home() / "permission.json").read_text(encoding="utf-8"))
        # A session that closed at a prompt leaves its note behind. Only the one working the queue now counts.
        if d["session_id"] != (paths.home() / "queue.session").read_text(encoding="utf-8"):
            return None
        return {"text": sentence(str(d["tool"])), "since": str(d.get("at", ""))}
    except (OSError, ValueError, KeyError, TypeError):
        return None
