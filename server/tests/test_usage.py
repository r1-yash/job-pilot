from __future__ import annotations

import datetime as dt
import json
import shutil

import pytest

from job_pilot import usage

JP = "mcp__plugin_job-pilot_job-pilot__"
T0 = dt.datetime(2026, 1, 5, 12, 0, tzinfo=dt.timezone.utc)


class Log:
    """Writes a made-up session log, with every message repeated the way Claude Code repeats them."""

    def __init__(self, root, sid="s1", clock=0):
        self.dir, self.sid, self.n, self.lines, self.subs = root / "projects" / "-x", sid, clock, [], {}

    def _add(self, lines, kind, message, **kw):
        self.n += 1
        lines.append(json.dumps({"type": kind, "message": message, "sessionId": self.sid,
                                 "timestamp": (T0 + dt.timedelta(minutes=self.n)).isoformat().replace("+00:00", "Z"), **kw}))

    def prompt(self, text):
        self._add(self.lines, "user", {"role": "user", "content": text}, promptId=f"p{self.n}")

    def say(self, out, *tools, sub=None):
        lines = self.lines if sub is None else self.subs.setdefault(sub, [])
        mid = f"{self.sid}-m{self.n}"
        uses = [{"type": "tool_use", "id": f"{mid}-{i}", "name": n, "input": a} for i, (n, a, _) in enumerate(tools)]
        m = {"id": mid, "model": "claude-x", "content": uses or [{"type": "text", "text": "SECRET"}],
             "usage": {"input_tokens": 1, "output_tokens": out, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 10}}
        self._add(lines, "assistant", m)
        lines.append(lines[-1])
        for i, (_, _, result) in enumerate(tools):
            self._add(lines, "user", {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": f"{mid}-{i}", "content": [{"type": "text", "text": result}]}]})

    def save(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / f"{self.sid}.jsonl").write_text("\n".join(self.lines) + '\n{"half a li')
        for name, lines in self.subs.items():
            p = self.dir / self.sid / "subagents" / f"{name}.jsonl"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("\n".join(lines) + "\n")


@pytest.fixture
def logs(home, tmp_path, monkeypatch):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(usage, "_not_ours", {})
    return tmp_path / "claude"


def out_by_work() -> dict[str, int]:
    got: dict[str, int] = {}
    for s in usage.recount().values():
        for r in s["rows"]:
            got[r["work"]] = got.get(r["work"], 0) + r["output"]
    return got


def test_only_job_pilot_turns_and_each_message_once(logs):
    log = Log(logs)
    log.prompt("fix my website")
    log.say(5000)
    log.prompt("<command-name>/job-pilot:job-search</command-name>")
    log.say(7)
    log.prompt("rate them")
    log.say(20, (JP + "tracker_set", {"job_id": "a__1", "fields": {"verdict": "apply"}}, "updated"))
    log.prompt("back to the website")
    log.say(9000)
    log.save()
    assert out_by_work() == {"other": 7, "rating jobs": 20}


def test_queue_entries_own_their_window_and_subagents(logs):
    log = Log(logs)
    log.prompt("go")
    log.say(1, (JP + "queue_next", {}, "entry_id: e1\nstate: working\njob_id: (not tracked yet: call add_job)"))
    log.say(10, (JP + "add_job", {"url": "u"}, "added: a__1 | A | T | status found"))
    log.say(50, sub="agent-1")                                       # it used no job-pilot tool itself
    log.say(100, (JP + "queue_update", {"entry_id": "e1", "state": "nope"}, "ERROR: state"))
    log.say(200, (JP + "queue_update", {"entry_id": "e1", "state": "filled"}, "entry e1: filled"))
    log.say(3, (JP + "queue_next", {}, "entry_id: e2\nstate: working\njob_id: b__2"))
    log.say(1000, (JP + "queue_update", {"entry_id": "e2", "state": "failed"}, "entry e2: failed"))
    log.prompt("unrelated")
    log.say(9999)
    log.say(9999, sub="agent-2")
    log.save()
    assert out_by_work() == {"other": 4, "job:a__1": 360, "job:b__2": 1000}


def test_a_run_is_split_by_what_comes_next(logs):
    log = Log(logs)
    log.prompt("run")
    log.say(1, (JP + "fetch_jobs", {}, "ok"))
    log.say(10)
    log.say(20, (JP + "build_resume", {"job_id": "a__1"}, "Built"))
    log.say(100)
    log.say(200, (JP + "stage_upload", {"job_id": "b__2"}, "Staged"))
    log.say(400)
    log.save()
    assert out_by_work() == {"finding jobs": 1, "job:a__1": 30, "job:b__2": 700}


def test_totals_outlive_the_logs_and_never_shrink(logs, home):
    log = Log(logs)
    log.prompt("go")
    log.say(10, (JP + "fetch_jobs", {}, "ok"))
    log.say(50, sub="agent-1")
    log.save()
    assert out_by_work() == {"finding jobs": 60}
    assert out_by_work() == {"finding jobs": 60}                      # counting again adds nothing
    shutil.rmtree(logs / "projects" / "-x" / "s1")                    # subagent logs cleaned up first
    assert out_by_work() == {"finding jobs": 60}
    shutil.rmtree(logs / "projects")
    assert out_by_work() == {"finding jobs": 60}
    two = Log(logs, "s2", clock=60 * 24)
    two.prompt("again")
    two.say(5, (JP + "fetch_jobs", {}, "ok"))
    two.save()
    assert out_by_work() == {"finding jobs": 65}
    two.say(6)
    two.save()                                                        # the session went on
    assert out_by_work() == {"finding jobs": 71}
    assert "SECRET" not in (home / "usage.json").read_text()


def test_summary_names_jobs_and_fills_empty_days(logs):
    log = Log(logs)
    log.prompt("go")
    log.say(10, (JP + "submit_check", {"job_id": "a__1"}, "OK"))
    log.save()
    s = usage.summarize(usage.recount(), {"a__1": {"title": "Engineer", "company": "Example Corp"}})
    assert s["work"][0]["title"] == "Engineer" and s["work"][0]["output"] == 10
    assert s["days"][-1]["date"] == dt.date.today().isoformat() and len(s["days"]) <= 60


def test_missing_logs_say_so(logs, home):
    usage._refresh(str(home))
    s = usage.snapshot({})
    assert s["available"] is False and "not found" in s["reason"]
