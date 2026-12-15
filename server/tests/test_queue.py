from __future__ import annotations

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
    tracker.update(JOB, {"status": "interview"})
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
    assert entry(i)["actions"] == ["sent", "remove"]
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
    assert entry(i)["actions"] == ["prepare_anyway", "remove"]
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
