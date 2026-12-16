"""Benchmark mode: it counts each browser's run, shares no names, and its jobs are never submitted automatically."""
from __future__ import annotations

import json

import pytest

from conftest import make_row
from job_pilot import benchmark, config, gate, paths, queue, server, tracker, usage
from test_gate import prepared_job, write_policy
from test_usage import CHROME, PF, Log, bench

PILOTFISH, EXTENSION = benchmark.BROWSERS
A, B = "examplecorp__1", "samplelabs__2"


@pytest.fixture
def ready(home, tmp_path, monkeypatch):
    """Two prepared jobs that auto-submit could send."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    monkeypatch.setattr(usage, "_not_ours", {})
    write_policy(home)
    for job, company, ats in ((A, "Example Corp", "greenhouse"), (B, "Sample Labs", "lever")):
        (prepared_job(home, job, company=company, ats=ats) / "answers.md").write_text("x")
    yield home
    for lock in queue._held.values():
        lock.release()
    queue._held.clear()


def run(job, browser, result="filled", reason=None) -> str:
    """One whole run through the tool. Returns its ID."""
    out = server.benchmark_report(job_id=job, browser=browser)
    assert out.startswith("run "), out
    assert " ended: " in server.benchmark_report(job_id=job, browser=browser, result=result, reason=reason)
    return out.split()[1]


# ---------------------------------------------------------------- never submitted
def test_a_benchmarked_job_is_never_picked_for_submit(ready):
    gate.stage_upload(A)
    assert gate.submit_check(A).startswith("OK") and {r["job_id"] for r in queue.best_jobs()} == {A, B}
    server.benchmark_report(job_id=A, browser=PILOTFISH)                # from the start, not only once it is done
    for status in ("prepared", "filled"):
        tracker.update(A, {"status": status, "fit_score": "100"})
        assert "used in a benchmark" in gate.submit_check(A) and not gate.submit_check(A).startswith("OK")
        assert gate.submit_next().startswith(B)
        assert [r["job_id"] for r in queue.best_jobs()] == [B]
    tracker.update(B, {"status": "skipped"})
    assert gate.submit_next().startswith("NONE")


def test_run_on_the_dashboard_leaves_it_out(ready):
    run(A, PILOTFISH)
    run(A, EXTENSION)
    queue.add_task("run", 5)
    got = [queue.next_entry()]
    while got[-1]:
        queue.update(got[-1]["id"], "done" if got[-1]["kind"] == "run" else "failed")
        got.append(queue.next_entry())
    assert {e["job_id"] for e in got if e and e["kind"] == "job"} == {B}


def test_the_queue_refuses_to_submit_it_but_the_user_may(ready):
    run(A, PILOTFISH)
    i = queue.add(job_id=A)[0]["id"]                                    # the user asks for it on the page
    queue.next_entry()
    with pytest.raises(queue.QueueError, match="Do NOT click submit"):
        queue.update(i, "submitting")
    queue.update(i, "filled")
    queue.sent(i, True)
    assert tracker.get_row(A)["status"] == "submitted"


def test_a_damaged_file_blocks_everything(ready):
    gate.stage_upload(A)
    (ready / "benchmarks").mkdir()
    (ready / "benchmarks" / "runs.json").write_text("{broken")
    assert server.submit_check(A).startswith("BLOCK") and server.submit_next().startswith("ERROR")
    with pytest.raises(config.ConfigError):
        queue.best_jobs()


# ---------------------------------------------------------------- starting and ending
def test_start_needs_a_prepared_free_job(ready):
    tracker.append_new([make_row("c__3", status="triaged")])
    for job, browser, msg in (("nope__1", PILOTFISH, "not in the tracker"), ("c__3", PILOTFISH, "is triaged"),
                              (A, "firefox", "browser must be"), (A, None, "browser must be")):
        assert msg in server.benchmark_report(job_id=job, browser=browser)
    (paths.job_dir(B) / "answers.md").unlink()
    assert "answers.md" in server.benchmark_report(job_id=B, browser=PILOTFISH)
    queue.add(job_id=A)
    assert "dashboard's queue" in server.benchmark_report(job_id=A, browser=PILOTFISH)
    assert benchmark.jobs() == set()                                    # nothing was marked


def test_start_refuses_while_a_form_holds_the_tab(ready):
    i = queue.add(job_id=B)[0]["id"]
    queue.next_entry()
    queue.update(i, "filled")
    assert "waiting for the user in the browser tab" in server.benchmark_report(job_id=A, browser=PILOTFISH)


def test_end_needs_an_open_run_and_a_known_reason(ready):
    end = lambda **kw: server.benchmark_report(job_id=A, browser=PILOTFISH, **kw)
    assert "no run of" in end(result="filled")
    end()
    assert "needs a reason" in end(result="needs_user")
    assert "needs a reason" in end(result="needs_user", reason="Example Corp wants a login")
    assert "result must be" in end(result="submitted") and "no reason" in end(result="filled", reason="login")
    assert "ended: needs_user (CAPTCHA)" in end(result="needs_user", reason="captcha")
    assert tracker.get_row(A)["status"] == "prepared"


def test_the_first_browser_alternates(ready):
    order = []
    while (said := server.benchmark_report(jobs=[A, B])).startswith("NEXT"):
        job, browser = said.split()[1], said.split()[3]
        order.append((job, browser))
        run(job, browser)
    assert order == [(A, PILOTFISH), (A, EXTENSION), (B, EXTENSION), (B, PILOTFISH)] and said.startswith("NONE")


# ---------------------------------------------------------------- the report
def test_report_compares_and_shares_no_names(ready, tmp_path):
    ids = {(j, b): run(j, b) for j, b in ((A, PILOTFISH), (A, EXTENSION), (B, EXTENSION))}
    ids[B, PILOTFISH] = run(B, PILOTFISH, "needs_user", "captcha")
    for n, ((job, browser), i) in enumerate(ids.items()):
        log = Log(tmp_path / "claude", f"s{n}", clock=n * 500)
        log.prompt("<command-name>/job-pilot:job-search</command-name>")
        bench(log, i, job, browser, PF + "browser_" if browser == PILOTFISH else CHROME, 98 if browser == PILOTFISH else 148)
        log.save()
    out = server.benchmark_report()
    saved = (ready / "benchmarks" / f"{gate.today()}.md").read_text()
    assert saved in out
    assert "| greenhouse 1 | pilotfish | filled | 2 | 99 | 20 | 2,000 | 2 | 2m 00s | 5m 00s |" in saved
    assert "| greenhouse 1 | Claude in Chrome | filled | 2 | 149 |" in saved and "| greenhouse 1 | difference |  | +0% | +51% |" in saved
    assert "| lever 1 | pilotfish | needed the user: CAPTCHA |" in saved and "| lever 1 | difference" not in saved
    assert "Over the 1 job(s)" in saved and "| pilotfish | 1 of 2 | 2 | 99 |" in saved and "| Claude in Chrome | 2 of 2 | 2 | 149 |" in saved
    for secret in ("example", "sample", A, B, "Software Engineer", "http", "SECRET"):
        assert secret.lower() not in saved.lower()
    assert f"- greenhouse 1: {A}" in out                                # the chat may name them


def test_report_without_logs_says_so(ready):
    assert "No finished" in server.benchmark_report()
    run(A, PILOTFISH)
    out = server.benchmark_report()
    assert "Not counted yet: greenhouse 1 with pilotfish" in out and "| greenhouse 1 | Claude in Chrome | not run |" in out


def test_a_second_run_replaces_the_first(ready):
    run(A, PILOTFISH, "needs_user", "login")
    run(A, PILOTFISH)
    assert "login" not in server.benchmark_report()
    assert len(json.loads((ready / "benchmarks" / "runs.json").read_text())["runs"]) == 2
