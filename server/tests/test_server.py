from __future__ import annotations

import asyncio

from job_pilot import server


def tool_names() -> set[str]:
    return {t.name for t in asyncio.run(server.mcp.list_tools())}


def test_tracker_tools_registered():
    assert {"tracker_list", "tracker_set", "tracker_summary"} <= tool_names()


def test_tracker_set_reports_errors_as_text(home):
    out = server.tracker_set("missing", {"notes": "x"})
    assert out.startswith("ERROR:")
