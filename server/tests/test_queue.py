from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
import yaml

from conftest import make_row
from job_pilot import gate, queue, server, tracker

JOB = "examplecorp__1"


@pytest.fixture(autouse=True)
def release_worker():
    yield
    for lock in queue._held.values():
        lock.release()
    queue._held.clear()


@pytest.fixture
def jobs(home):
    (home / "facts.yaml").write_text(yaml.safe_dump({"apply_policy": {"auto_submit": False}}))
    tracker.append_new([make_row(f"examplecorp__{i}") for i in range(20)])
    return home


def restart(monkeypatch):
    """What another session sees once this one has closed."""
    for lock in queue._held.values():
        lock.release()
    queue._held.clear()
    monkeypatch.setattr(queue, "WORKER_ID", "another-session")


def entry(i: str) -> dict:
    return next(e for e in queue.view()["entries"] if e["id"] == i)


def test_add_refuses_bad_links_and_applied_jobs(jobs):
    for url, msg in [("https://www.linkedin.com/jobs/view/1", "LinkedIn"), ("hello", "not a web link"),
                     ("javascript:alert(1)", "not a web link"), ("https://jobs.lever.co/samplelabs", "one job posting")]:
        with pytest.raises(queue.QueueError, match=msg):
            queue.add(url=url)
    with pytest.raises(queue.QueueError, match="not in the tracker"):
        queue.add(job_id="nope__1")
    for status in ("submitted", "replied", "interview", "offer", "rejected"):
        tracker.update(JOB, {"status": status})
        with pytest.raises(queue.QueueError, match="already applied"):
            queue.add(job_id=JOB)
    assert queue.add(url="https://example.com/careers?gh_jid=1")[1]      # unknown site: the session looks into it


def test_same_job_is_queued_once(jobs):
    with ThreadPoolExecutor(max_workers=20) as pool:
        made = [c for _, c in pool.map(lambda _: queue.add(job_id=JOB), range(20))]
    assert made.count(True) == 1 and len(queue.view()["entries"]) == 1
    assert queue.add(url=tracker.get_row(JOB)["url"])[1] is False


def test_claims_are_one_at_a_time_and_resume(jobs):
    a, b = queue.add(job_id=JOB)[0], queue.add(job_id="examplecorp__2")[0]
    with ThreadPoolExecutor(max_workers=20) as pool:
        got = {e["id"] for e in pool.map(lambda _: queue.next_entry(), range(20))}
    assert got == {a["id"]}                                              # its own unfinished entry comes back
    queue.update(a["id"], "failed", "closed")
    assert queue.next_entry()["id"] == b["id"]


def test_second_process_is_refused_until_the_first_exits(jobs):
    queue.add(job_id=JOB)
    code = ("import sys; from job_pilot import queue\n"
            "try: print(queue.next_entry()['id'], flush=True)\n"
            "except queue.QueueError as e: print('REFUSED', e, flush=True)\n"
            "sys.stdin.read()")
    p = subprocess.Popen([sys.executable, "-c", code], env=dict(os.environ), text=True,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    i = p.stdout.readline().strip()
    assert queue.view()["worker_alive"] and not entry(i)["orphaned"]
    with pytest.raises(queue.QueueError, match="another Claude Code session"):
        queue.next_entry()
    with pytest.raises(queue.QueueError, match="nothing to retry"):
        queue.retry(i)
    p.kill()                                                             # no clean exit: the OS frees the lock
    p.wait()
    assert not queue.view()["worker_alive"]
    assert entry(i)["orphaned"] and entry(i)["actions"] == ["retry", "remove"]
    queue.retry(i)
    assert queue.next_entry()["id"] == i


def test_orphan_after_the_click_asks_before_anything_else(jobs, monkeypatch):
    i = queue.add(job_id=JOB)[0]["id"]
    queue.next_entry()
    queue.update(i, "submitting")
    assert entry(i)["actions"] == []
    restart(monkeypatch)
    assert entry(i)["actions"] == ["sent", "not_sent", "remove"]
    with pytest.raises(queue.QueueError, match="was sent first"):
        queue.retry(i)
    assert queue.next_entry() is None                                    # never picked up by itself
    queue.sent(i, False)
    assert queue.next_entry()["id"] == i


def test_sent_logs_once_and_sets_the_status(jobs):
    i = queue.add(job_id=JOB)[0]["id"]
    queue.next_entry()
    queue.update(i, "filled")
    assert entry(i)["actions"] == ["sent", "reply", "remove"]
    queue.sent(i, True)
    assert tracker.get_row(JOB)["status"] == "submitted"
    assert gate.is_logged(gate.logged_entries({}), JOB)
    with pytest.raises(queue.QueueError):
        queue.sent(i, True)


def test_submitted_needs_the_log(jobs):
    i = queue.add(job_id=JOB)[0]["id"]
    queue.next_entry()
    with pytest.raises(queue.QueueError, match="submit_log"):
        queue.update(i, "submitted")
    gate.submit_log(JOB)
    assert queue.update(i, "submitted")["state"] == "submitted"


def test_questions_requeue_when_all_are_answered(jobs):
    i = queue.add(job_id=JOB)[0]["id"]
    queue.next_entry()
    with pytest.raises(queue.QueueError, match="question key"):
        queue.update(i, "needs_you", questions={"apply_policy.auto_submit": "On?"})
    queue.update(i, "needs_you", questions={"answers.notice_period": "Notice?", "company": "Which company?"})
    assert "retry" not in entry(i)["actions"]
    queue.answered(i, "company", "Example Corp")
    assert entry(i)["state"] == "needs_you"
    queue.answer_everywhere("answers.notice_period")
    e = queue.next_entry()
    assert e["id"] == i and e["company"] == "Example Corp"


def test_skip_offers_prepare_anyway(jobs):
    i = queue.add(job_id=JOB)[0]["id"]
    queue.next_entry()
    tracker.update(JOB, {"verdict": "skip"})
    queue.update(i, "needs_you", "Asks for 8 years")
    assert entry(i)["actions"] == ["prepare_anyway", "reply", "remove"]
    queue.retry(i, prepare_anyway=True)
    assert queue.next_entry()["prepare_anyway"] is True
    assert tracker.get_row(JOB)["verdict"] == "skip"                     # so submit_check still blocks it


def test_wake_is_not_lost(jobs):
    assert queue.next_entry() is None and not queue.wake_path().exists()
    queue.add(job_id=JOB)                                                # between queue_next and the wait
    assert queue.wake_path().exists()
    queue.next_entry()
    assert queue.wake_path().exists()                                    # kept until the queue is seen empty


def test_other_sessions_entries_are_read_only(jobs):
    i = queue.add(job_id=JOB)[0]["id"]
    with pytest.raises(queue.QueueError, match="not being worked"):
        queue.update(i, "failed")


def test_pasted_link_that_is_already_queued_under_its_job(jobs):
    queue.add(job_id=JOB)
    i = queue.add(url="https://example.com/other-link")[0]["id"]
    a = queue.next_entry()
    queue.update(a["id"], "filled")
    queue.next_entry()
    with pytest.raises(queue.QueueError, match="already in the queue"):
        queue.update(i, job_id=JOB)


def test_tools(jobs):
    out = server.queue_next()
    assert out.startswith("NONE") and "queue.wake" in out
    i = queue.add(job_id=JOB)[0]["id"]
    assert f"entry_id: {i}" in server.queue_next()
    assert server.queue_update(i, state="nonsense").startswith("ERROR")
    assert "needs_you" in server.queue_update(i, state="needs_you", message="CAPTCHA")
    assert server.add_job("https://www.linkedin.com/jobs/view/1").startswith("ERROR")
    assert server.add_job("https://example.com/careers").startswith("UNSUPPORTED")


# ---------------------------------------------------------------- tasks, replies and the one browser tab
def rated(home, **policy):
    (home / "facts.yaml").write_text(yaml.safe_dump({"apply_policy": {"auto_submit": True, **policy}}))
    tracker.append_new([make_row(f"co{i}__1", company=f"Company {i}", verdict="apply", status="triaged", fit_score=str(60 + i))
                        for i in range(4)]
                       + [make_row("co3__2", company="company  3", verdict="apply", status="triaged", fit_score="99"),
                          make_row("co9__1", company="Company 9", verdict="stretch", status="triaged", fit_score="98")])


def test_run_queues_the_best_jobs_without_the_session(home):
    rated(home, hold={"companies": ["company 2"]})
    queue.add_task("run", 2)
    e = queue.next_entry()
    assert (e["kind"], e["job_id"]) == ("job", "co3__2")                # best fit, and only one per company
    jobs = [x["job_id"] for x in queue.view()["entries"] if x["kind"] == "job"]
    assert jobs == ["co3__2", "co1__1"]                                 # not the held one, not the stretch
    assert queue.view()["entries"][0]["state"] == "done"


def test_run_searches_first_when_there_are_too_few(home):
    rated(home)
    i = queue.add_task("run", 10)[0]["id"]
    assert queue.next_entry()["kind"] == "run"
    queue.update(i, "done")
    assert len([e for e in queue.view()["entries"] if e["kind"] == "job"]) == 4


def test_run_stays_under_the_daily_cap(home):
    rated(home, daily_submit_cap=1)
    queue.add_task("run", 5)
    assert queue.next_entry()["job_id"] == "co3__2"
    gate.submit_log("co0__1")
    queue.remove(queue.add(job_id="co1__1")[0]["id"])
    queue.update(queue.next_entry()["id"], "failed", "closed")
    queue.add_task("run", 5)
    assert queue.next_entry() is None
    assert "limit" in queue.view()["entries"][-1]["message"]


def test_tasks_are_checked(jobs):
    for args, msg in [(("delete",), "task must be"), (("run", 0), "1 or more"), (("run", True), "1 or more"),
                      (("ask", None, "  "), "type what")]:
        with pytest.raises(queue.QueueError, match=msg):
            queue.add_task(*args)
    assert queue.add_task("find")[1] and not queue.add_task("find")[1]
    i = queue.next_entry()["id"]
    with pytest.raises(queue.QueueError, match="is a find task"):
        queue.update(i, "submitting")
    queue.update(i, "done", "Added 3 jobs.")
    assert entry(i)["actions"] == ["remove"]


def test_ask_keeps_its_lines_and_can_go_on(jobs):
    i = queue.add_task("ask", text="Skip\n  Example Corp ")[0]["id"]
    assert "the user asks: Skip\nExample Corp" in server.queue_next()
    queue.update(i, "done", "Done.\nAnything else?")
    assert entry(i)["message"] == "Done.\nAnything else?"
    queue.reply(i, "No, thanks")
    out = server.queue_next()
    assert "the user's reply: No, thanks" in out and "can't change apply_policy" in out


def test_a_choice_comes_back_as_the_reply(jobs):
    i = queue.add(job_id=JOB)[0]["id"]
    queue.next_entry()
    with pytest.raises(queue.QueueError, match="choices need"):
        queue.update(i, "working", choices=["A"])
    queue.update(i, "needs_you", "Which office?", choices=["Berlin", "Paris"])
    assert entry(i)["choices"] == ["Berlin", "Paris"] and "retry" not in entry(i)["actions"]
    queue.reply(i, "Paris")
    assert queue.next_entry()["reply"] == "Paris"
    assert [x["text"] for x in entry(i)["log"]] == ["Which office?", "You: Paris"]


def test_a_form_in_the_tab_parks_other_jobs(jobs):
    a, b = (queue.add(job_id=f"examplecorp__{n}")[0]["id"] for n in (1, 2))
    queue.next_entry()
    queue.update(a, "needs_you", "Solve the CAPTCHA", holds_tab=True)
    assert queue.next_entry()["browser_busy"] == a
    assert "browser: BUSY" in server.queue_next()
    queue.update(b, "parked", "Ready, waiting for the browser")
    assert queue.next_entry() is None and not queue.wake_path().exists()
    queue.retry(a)
    assert queue.next_entry()["id"] == a                                # the tab still holds its form: it goes first
    queue.update(a, "filled")
    assert queue.next_entry() is None
    queue.sent(a, True)
    assert queue.wake_path().exists()
    e = queue.next_entry()
    assert e["id"] == b and not e["browser_busy"]


def test_a_missing_fact_does_not_hold_the_tab(jobs):
    a, b = (queue.add(job_id=f"examplecorp__{n}")[0]["id"] for n in (1, 2))
    queue.next_entry()
    queue.update(a, "needs_you", questions={"answers.notice_period": "Notice period?"})
    assert queue.next_entry()["browser_busy"] == ""


def test_a_closed_sessions_form_can_be_filled_again(jobs, monkeypatch):
    i = queue.add(job_id=JOB)[0]["id"]
    queue.next_entry()
    queue.update(i, "filled")
    restart(monkeypatch)
    assert entry(i)["actions"][:2] == ["sent", "refill"]
    queue.add(job_id="examplecorp__2")
    assert queue.next_entry()["browser_busy"] == ""
    queue.sent(i, False)
    assert entry(i)["state"] == "queued"


def test_a_refused_submission_is_not_asked_about(jobs):
    i = queue.add(job_id=JOB)[0]["id"]
    queue.next_entry()
    with pytest.raises(queue.QueueError, match="not_sent needs"):
        queue.update(i, "needs_you", not_sent=True)
    queue.update(i, "submitting")
    queue.update(i, "needs_you", "It wants a transcript", not_sent=True)
    assert not entry(i)["clicked"] and "sent" not in entry(i)["actions"]


def test_failed_is_final_unless_it_may_work_later(jobs):
    i = queue.add(job_id=JOB)[0]["id"]
    queue.next_entry()
    queue.update(i, "failed", "The posting is closed")
    assert entry(i)["actions"] == ["remove"]
    j = queue.add(job_id="examplecorp__2")[0]["id"]
    queue.next_entry()
    queue.update(j, "failed", "Rate limited", can_retry=True)
    assert entry(j)["actions"] == ["retry", "remove"]


def test_reads_a_queue_from_an_older_version(jobs):
    old = {"id": "a1", "url": "https://jobs.lever.co/samplelabs/1", "job_id": JOB, "state": "needs_you", "message": "m",
           "questions": {}, "company": "", "prepare_anyway": False, "clicked": False, "worker": "x", "added": "", "updated": ""}
    queue.queue_path().write_text(json.dumps({"worker": "x", "entries": [old]}))
    assert entry("a1")["kind"] == "job" and entry("a1")["log"] == []


def test_run_does_not_pick_a_job_that_could_not_be_done(home):
    rated(home)
    queue.add(job_id="co3__2")
    queue.update(queue.next_entry()["id"], "failed", "It needs a transcript")
    assert "co3__2" not in [r["job_id"] for r in queue.best_jobs()]
    queue.add(job_id="co1__1")
    queue.update(queue.next_entry()["id"], "failed", "Rate limited", can_retry=True)
    assert "co1__1" in [r["job_id"] for r in queue.best_jobs()]


def test_jobs_that_need_the_user_go_last(jobs):
    a, b = (queue.add(job_id=f"examplecorp__{n}")[0]["id"] for n in (1, 2))
    queue.next_entry()
    queue.update(a, "parked", "Needs you at the end")
    assert queue.next_entry()["id"] == b
    queue.update(b, "failed", "closed")
    assert "parked before: yes" in server.queue_next()
