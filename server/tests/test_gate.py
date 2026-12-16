from __future__ import annotations

import hashlib
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import yaml

from conftest import make_row
from job_pilot import config, gate, paths, tracker, versions

# Pre-made blank PDFs (made with pypdf), so the page checks run without tectonic.
FIXTURES = Path(__file__).parent / "fixtures"
ONE_PAGE = (FIXTURES / "one_page.pdf").read_bytes()
ONE_PAGE_B = (FIXTURES / "one_page_b.pdf").read_bytes()   # also one page, different bytes
TWO_PAGES = (FIXTURES / "two_pages.pdf").read_bytes()

MASTER = (paths.TEMPLATES / "resume_template.tex").read_text()
JOB = "examplecorp__1"


def write_policy(home, **policy):
    base = {"auto_submit": True, "daily_submit_cap": 5, "only_verdict": "apply",
            "submission_log": "submissions.log", "hold": {"companies": [], "job_ids": []}}
    base.update(policy)
    facts = {"profile": {"name": "Your Name"}, "apply_policy": base}
    (home / "facts.yaml").write_text(yaml.safe_dump(facts))


def prepared_job(home, job_id=JOB, pdf_bytes=ONE_PAGE, **row):
    (home / "resume").mkdir(exist_ok=True)
    (home / "resume" / "master.tex").write_text(MASTER)
    d = home / "jobs" / job_id
    d.mkdir(parents=True, exist_ok=True)
    (d / "resume.tex").write_text(MASTER)
    pdf = d / "Resume.pdf"
    pdf.write_bytes(pdf_bytes)
    later = time.time() + 5
    os.utime(pdf, (later, later))
    tracker.append_new([make_row(job_id, **{"verdict": "apply", "fit_score": "80", "status": "prepared", **row})])
    (home / "upload").mkdir(exist_ok=True)
    return d


@pytest.fixture
def ready(home):
    write_policy(home)
    prepared_job(home)
    assert gate.stage_upload(JOB).startswith("Staged")
    return home


# ---------------------------------------------------------------- submit_check rules
def test_ok_when_everything_passes(ready):
    assert gate.submit_check(JOB).startswith("OK")


def test_auto_submit_defaults_to_blocked(ready):
    write_policy(ready, auto_submit=False)
    assert "auto_submit is not true" in gate.submit_check(JOB)
    write_policy(ready)
    facts = yaml.safe_load((ready / "facts.yaml").read_text())
    del facts["apply_policy"]["auto_submit"]
    (ready / "facts.yaml").write_text(yaml.safe_dump(facts))
    assert "auto_submit is not true" in gate.submit_check(JOB)


def test_template_policy_is_off():
    facts = yaml.safe_load((paths.TEMPLATES / "facts.example.yaml").read_text())
    assert facts["apply_policy"]["auto_submit"] is False


@pytest.mark.parametrize("fields,msg", [
    ({"verdict": "stretch"}, "verdict is 'stretch'"),
    ({"status": "triaged"}, "status is 'triaged'"),
    ({"status": "submitted"}, "status is 'submitted'"),
])
def test_row_rules(ready, fields, msg):
    tracker.update(JOB, fields)
    out = gate.submit_check(JOB)
    assert out.startswith("BLOCK") and msg in out


def test_unknown_job_blocked(ready):
    assert "not in tracker.csv" in gate.submit_check("nope__1")


def test_daily_cap(ready):
    write_policy(ready, daily_submit_cap=2)
    log = ready / "submissions.log"
    log.write_text(f"{gate.today()}\ta__1\tA\tT\tu\n{gate.today()}\tb__1\tB\tT\tu\n")
    assert "daily cap reached (2/2 today)" in gate.submit_check(JOB)
    log.write_text(f"2000-01-01\ta__1\tA\tT\tu\n{gate.today()}\tb__1\tB\tT\tu\n")
    assert gate.submit_check(JOB).startswith("OK")
    write_policy(ready, daily_submit_cap=None)
    log.write_text("".join(f"{gate.today()}\tx__{i}\tX\tT\tu\n" for i in range(50)))
    assert gate.submit_check(JOB).startswith("OK")


def test_already_submitted(ready):
    assert gate.submit_log(JOB) == f"logged {JOB}"
    assert "already in submissions.log" in gate.submit_check(JOB)


def test_hold_job_and_company(ready):
    write_policy(ready, hold={"job_ids": [JOB], "companies": []})
    assert "hold.job_ids" in gate.submit_check(JOB)
    write_policy(ready, hold={"job_ids": [], "companies": ["Example Corp"]})
    assert "hold.companies" in gate.submit_check(JOB)


def test_upload_must_hold_exactly_this_pdf(ready):
    (ready / "upload" / "other.pdf").write_bytes(b"x")
    assert "exactly this job's PDF" in gate.submit_check(JOB)
    (ready / "upload" / "other.pdf").unlink()
    (ready / "upload" / "Resume.pdf").write_bytes(ONE_PAGE_B)
    assert "not this job's PDF" in gate.submit_check(JOB)


def test_another_jobs_pdf_is_rejected(ready):
    prepared_job(ready, "othercorp__2", pdf_bytes=ONE_PAGE_B)
    assert gate.stage_upload("othercorp__2").startswith("Staged")
    assert "not this job's PDF" in gate.submit_check(JOB)


# ---------------------------------------------------------------- submit_next
def test_next_prefers_filled_then_fit(home):
    write_policy(home)
    for jid, status, fit in [("a__1", "prepared", "90"), ("b__1", "filled", "60"), ("c__1", "prepared", "70")]:
        tracker.append_new([make_row(jid, verdict="apply", status=status, fit_score=fit)])
    tracker.append_new([make_row("d__1", verdict="stretch", status="prepared", fit_score="99")])
    assert gate.submit_next().startswith("b__1")
    tracker.update("b__1", {"status": "submitted"})
    assert gate.submit_next().startswith("a__1")


def test_next_none_when_auto_submit_off(home):
    write_policy(home, auto_submit=False)
    tracker.append_new([make_row("a__1", verdict="apply", status="prepared")])
    assert gate.submit_next().startswith("NONE")


# ---------------------------------------------------------------- submit_log
def test_log_exactly_once_under_concurrency(ready):
    with ThreadPoolExecutor(max_workers=20) as pool:
        outs = list(pool.map(lambda _: gate.submit_log(JOB), range(20)))
    assert outs.count(f"logged {JOB}") == 1
    assert len((ready / "submissions.log").read_text().splitlines()) == 1


def test_concurrent_distinct_logs_all_kept(home):
    write_policy(home)
    ids = [f"examplecorp__{i}" for i in range(20)]
    tracker.append_new([make_row(j) for j in ids])
    with ThreadPoolExecutor(max_workers=20) as pool:
        list(pool.map(gate.submit_log, ids))
    lines = (home / "submissions.log").read_text().splitlines()
    assert sorted(l.split("\t")[1] for l in lines) == sorted(ids)


# ---------------------------------------------------------------- stage_upload
def test_stage_upload_empties_folder_and_copies_only_this_pdf(home):
    write_policy(home)
    d = prepared_job(home)
    (home / "upload" / "old_resume.pdf").write_bytes(b"old")
    (home / "upload" / "notes.txt").write_text("x")
    out = gate.stage_upload(JOB)
    assert "Removed" in out and "Resume.pdf" in out
    assert sorted(p.name for p in (home / "upload").iterdir()) == ["Resume.pdf"]
    assert (home / "upload" / "Resume.pdf").read_bytes() == (d / "Resume.pdf").read_bytes()


def test_stage_upload_refuses_stale_pdf(home):
    write_policy(home)
    d = prepared_job(home)
    later = time.time() + 60
    os.utime(d / "resume.tex", (later, later))
    assert "changed after" in gate.stage_upload(JOB)


def test_stage_upload_refuses_failed_fact_check(home):
    write_policy(home)
    d = prepared_job(home)
    (d / "resume.tex").write_text(MASTER.replace("12 internal", "99 internal"))
    later = time.time() + 60
    os.utime(d / "Resume.pdf", (later, later))
    out = gate.stage_upload(JOB)
    assert "fact-check" in out and "99" in out


def test_stage_upload_needs_folder_and_pdf(home):
    write_policy(home)
    tracker.append_new([make_row(JOB)])
    (home / "upload").mkdir()
    assert "no tailored" in gate.stage_upload(JOB)
    (home / "upload").rmdir()
    assert "missing" in gate.stage_upload(JOB)


def test_stage_upload_refuses_dangerous_upload_dir(home, monkeypatch):
    write_policy(home)
    prepared_job(home)
    monkeypatch.setenv("PILOTFISH_UPLOAD_DIR", str(home))
    assert "refusing" in gate.stage_upload(JOB)
    assert (home / "facts.yaml").exists()


def test_stage_upload_refuses_subfolders(home):
    write_policy(home)
    prepared_job(home)
    (home / "upload" / "keep").mkdir()
    assert "contains folders" in gate.stage_upload(JOB)


# ---------------------------------------------------------------- one page, checked independently
def test_stage_upload_refuses_two_page_pdf(home):
    write_policy(home)
    prepared_job(home, pdf_bytes=TWO_PAGES)
    (home / "upload" / "old.pdf").write_bytes(ONE_PAGE_B)
    out = gate.stage_upload(JOB)
    assert out.startswith("ERROR") and "2 pages" in out and "exactly 1 page" in out
    assert [p.name for p in (home / "upload").iterdir()] == ["old.pdf"]   # nothing staged or removed


def test_stage_upload_refuses_unreadable_pdf(home):
    write_policy(home)
    prepared_job(home, pdf_bytes=b"not a pdf")
    out = gate.stage_upload(JOB)
    assert out.startswith("ERROR") and "can't read" in out


def test_submit_check_refuses_two_page_pdf(ready):
    # Swap a 2-page file into both the job folder and upload/, bypassing stage_upload.
    for p in (ready / "jobs" / JOB / "Resume.pdf", ready / "upload" / "Resume.pdf"):
        p.write_bytes(TWO_PAGES)
    out = gate.submit_check(JOB)
    assert "BLOCK: Resume.pdf is 2 pages" in out and "Do NOT click submit" in out
    assert not out.startswith("OK")


# ---------------------------------------------------------------- reapply cooldown
def days_ago(n: int) -> str:
    import datetime as dt
    return (dt.date.today() - dt.timedelta(days=n)).isoformat()


def test_cooldown_blocks_a_recent_application_to_the_same_company(ready):
    log = ready / "submissions.log"
    log.write_text(f"{days_ago(30)}\texamplecorp__9\texample corp\tData Engineer\tu\n")
    out = gate.submit_check(JOB)                      # company match ignores case and spacing
    assert f"already applied to Example Corp on {days_ago(30)} (Data Engineer)" in out
    assert "reapply_cooldown_days (90)" in out and not out.startswith("OK")
    assert gate.submit_next().startswith("NONE")

    log.write_text(f"{days_ago(91)}\texamplecorp__9\tExample Corp\tData Engineer\tu\n")
    assert gate.submit_check(JOB).startswith("OK")     # older than the cooldown
    log.write_text(f"{days_ago(1)}\tsamplelabs__9\tSample Labs\tData Engineer\tu\n")
    assert gate.submit_check(JOB).startswith("OK")     # another company


def test_cooldown_setting(ready):
    (ready / "submissions.log").write_text(f"{days_ago(30)}\texamplecorp__9\tExample Corp\tT\tu\n")
    write_policy(ready, reapply_cooldown_days=14)
    assert gate.submit_check(JOB).startswith("OK")
    write_policy(ready, reapply_cooldown_days=None)
    assert gate.submit_check(JOB).startswith("OK")
    write_policy(ready, reapply_cooldown_days=0)
    assert gate.submit_check(JOB).startswith("OK")
    write_policy(ready, reapply_cooldown_days="soon")
    with pytest.raises(config.ConfigError):            # the submit_check tool turns this into BLOCK
        gate.submit_check(JOB)


def test_template_cooldown_default():
    facts = yaml.safe_load((paths.TEMPLATES / "facts.example.yaml").read_text())
    assert facts["apply_policy"]["reapply_cooldown_days"] == gate.DEFAULT_COOLDOWN_DAYS == 90


# ---------------------------------------------------------------- applications made outside job-pilot
def test_log_outside_application_feeds_tracker_and_cooldown(ready):
    out = gate.submit_log(company="Example Corp", title="Platform Engineer", url="https://example.com/j/7")
    assert out == "logged manual__example-corp__platform-engineer"
    row = tracker.get_row("manual__example-corp__platform-engineer")
    assert row["status"] == "submitted" and row["ats"] == "manual" and row["url"] == "https://example.com/j/7"
    assert gate.submit_log(company="Example Corp", title="Platform Engineer").startswith("already logged")
    assert "already applied to Example Corp" in gate.submit_check(JOB)
    # its outcome can be tracked like any other job
    tracker.update(row["job_id"], {"status": "interview"})


def test_log_needs_job_id_or_company_and_title(ready):
    assert "company and title" in gate.submit_log()
    assert "company and title" in gate.submit_log(company="Example Corp")
    assert "company and title" in gate.submit_log("nope__1")


def test_log_fields_stay_on_one_line(home):
    write_policy(home)
    gate.submit_log(company="Example\tCorp", title="Platform\r\nEngineer\u2028II", url=" https://example.com/j/8\t")
    entries = gate.logged_entries(config.policy())
    assert [e[2:] for e in entries] == [["Example Corp", "Platform Engineer II", "https://example.com/j/8"]]


# ---------------------------------------------------------------- which resume was sent
def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]


def sent(home, job_id=JOB) -> list[bytes]:
    return [p.read_bytes() for p in sorted((home / "jobs" / job_id / "sent").glob("*"))]


def test_log_records_the_resume_version_and_keeps_the_pdf(ready):
    gate.submit_log(JOB)
    row = tracker.get_row(JOB)
    assert row["resume_version"] == sha(ONE_PAGE) and row["master_version"] == sha(MASTER.encode())
    assert row["fit_score"] == "80" and sent(ready) == [ONE_PAGE]


def test_version_is_right_when_another_job_was_staged_since(ready):
    prepared_job(ready, "othercorp__2", pdf_bytes=ONE_PAGE_B)
    assert gate.stage_upload("othercorp__2").startswith("Staged")      # same file name, another resume
    gate.submit_log(JOB)
    assert tracker.get_row(JOB)["resume_version"] == sha(ONE_PAGE) and sent(ready) == [ONE_PAGE]


def test_version_follows_the_staged_pdf_not_a_rebuild(ready):
    pdf = ready / "jobs" / JOB / "Resume.pdf"
    pdf.write_bytes(ONE_PAGE_B)                                        # rebuilt after the form was filled
    gate.submit_log(JOB)
    assert tracker.get_row(JOB)["resume_version"] == sha(ONE_PAGE) and sent(ready) == [ONE_PAGE]


def test_no_copy_is_kept_when_the_sent_pdf_is_gone(ready):
    (ready / "jobs" / JOB / "Resume.pdf").write_bytes(ONE_PAGE_B)
    (ready / "upload" / "Resume.pdf").write_bytes(TWO_PAGES)
    assert gate.submit_log(JOB) == f"logged {JOB}"
    assert tracker.get_row(JOB)["resume_version"] == sha(ONE_PAGE) and sent(ready) == []


def test_sent_copy_outlives_a_rebuild_and_a_second_log(ready):
    gate.submit_log(JOB)
    (ready / "jobs" / JOB / "Resume.pdf").write_bytes(ONE_PAGE_B)
    assert gate.submit_log(JOB).startswith("already logged")
    assert tracker.get_row(JOB)["resume_version"] == sha(ONE_PAGE) and sent(ready) == [ONE_PAGE]


def test_master_version_comes_from_the_build(home):
    write_policy(home)
    d = prepared_job(home)
    versions.note(JOB, "built", d / "Resume.pdf", "oldmaster123")
    gate.submit_log(JOB)                                               # never staged: the user attached it
    assert tracker.get_row(JOB)["master_version"] == "oldmaster123"


def test_master_version_is_blank_when_unknown(home):
    write_policy(home)
    prepared_job(home)
    later = time.time() + 600
    os.utime(home / "resume" / "master.tex", (later, later))           # changed after this old PDF was built
    gate.submit_log(JOB)
    row = tracker.get_row(JOB)
    assert row["resume_version"] == sha(ONE_PAGE) and row["master_version"] == ""


def test_outside_applications_and_missing_pdfs_have_no_version(home):
    write_policy(home)
    tracker.append_new([make_row(JOB)])
    assert gate.submit_log(JOB) == f"logged {JOB}"
    gate.submit_log(company="Sample Labs", title="Engineer")
    assert {r["resume_version"] for r in tracker.read_rows()} == {""}


def test_a_version_problem_never_loses_the_log(ready, monkeypatch):
    def fail(*a):
        raise OSError("disk full")
    monkeypatch.setattr(versions, "record_sent", fail)
    assert gate.submit_log(JOB).startswith(f"logged {JOB}")
    assert gate.is_logged(gate.logged_entries({}), JOB)
