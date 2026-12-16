from __future__ import annotations

import urllib.error

import pytest
import yaml

from conftest import make_row
from job_pilot import fetch, gate, tracker

UUID = "0a1b2c3d-0000-4000-8000-000000000001"
GH = {"id": 7, "title": "Senior Platform Engineer", "location": {"name": "Paris"},
      "absolute_url": "https://job-boards.greenhouse.io/examplecorp/jobs/7", "content": "Build things."}
GH_URL = "https://boards.greenhouse.io/examplecorp/jobs/7"


@pytest.mark.parametrize("url,want", [
    (GH_URL + "?gh_src=x", ("greenhouse", "examplecorp", "7")),
    ("https://job-boards.greenhouse.io/examplecorp/jobs/7#app", ("greenhouse", "examplecorp", "7")),
    ("https://boards.greenhouse.io/embed/job_app?for=examplecorp&token=7", ("greenhouse", "examplecorp", "7")),
    (f"https://jobs.lever.co/samplelabs/{UUID}/apply", ("lever", "samplelabs", UUID)),
    (f"https://jobs.ashbyhq.com/placeholderinc/{UUID}/application", ("ashby", "placeholderinc", UUID)),
    (f"https://jobs.ashbyhq.com/Placeholder%20Inc/{UUID}", ("ashby", "Placeholder Inc", UUID)),
    ("https://jobs.smartrecruiters.com/ExampleCorp/744000012345678-software-engineer",
     ("smartrecruiters", "ExampleCorp", "744000012345678")),
    ("https://apply.workable.com/examplecorp/j/ABC123DEF0/", ("workable", "examplecorp", "ABC123DEF0")),
    ("https://examplecorp.wd5.myworkdayjobs.com/en-US/Careers/job/Berlin/Engineer_R-12/apply",
     ("workday", "examplecorp|wd5|Careers", "/job/Berlin/Engineer_R-12")),
    ("https://examplecorp.wd5.myworkdayjobs.com/Careers/job/Berlin/Engineer_R-12",
     ("workday", "examplecorp|wd5|Careers", "/job/Berlin/Engineer_R-12")),
])
def test_parse(url, want):
    assert fetch.parse_job_url(url) == want


@pytest.mark.parametrize("url,msg", [
    ("https://www.linkedin.com/jobs/view/1", "LinkedIn"),
    ("https://lnkd.in/abc", "LinkedIn"),
    ("https://example.com/careers?gh_jid=7", "not a supported"),
    ("https://jobs.lever.co@example.com/samplelabs/1", "not a supported"),
    ("https://jobs.lever.co.example.com/samplelabs/1", "not a supported"),
    ("https://jobs.eu.lever.co/samplelabs/1", "not a supported"),
    ("https://job-boards.greenhouse.io/examplecorp", "one job posting"),
    ("https://jobs.lever.co/..%2Fx/1", "one job posting"),
    ("https://examplecorp.wd5.myworkdayjobs.com/Careers/job/%2e%2e/x", "one job posting"),
    ("javascript:alert(1)", "not a web link"),
    ("https://[bad", "not a web link"),
    ("examplecorp", "not a web link"),
])
def test_parse_refuses(url, msg):
    with pytest.raises(fetch.JobURLError, match=msg):
        fetch.parse_job_url(url)


def write_targets(home, **company):
    cfg = {"companies": [{"name": "Example Corp", "ats": "greenhouse", "slug": "examplecorp", **company}],
           "filters": {"home_locations": ["Berlin"], "title_exclude": ["senior"],
                       "home_country": {"code": "DE", "name": "Germany"}}}
    (home / "targets.yaml").write_text(yaml.safe_dump(cfg))
    return cfg


def test_same_job_as_fetch_jobs_and_no_filters(home, monkeypatch):
    cfg = write_targets(home)
    monkeypatch.setattr(fetch, "get_json", lambda url: {"jobs": [GH], "name": "Board Name"})
    assert fetch.add_by_url("https://boards.greenhouse.io/ExampleCorp/jobs/7") == ("examplecorp__7", True)
    row = tracker.get_row("examplecorp__7")
    assert (row["company"], row["status"]) == ("Example Corp", "found")       # targets.yaml's name wins
    assert fetch.UNTRUSTED_MARKER in (home / "jobs" / "examplecorp__7" / "jd.md").read_text()
    cfg["filters"] = {"any_location": True}
    (home / "targets.yaml").write_text(yaml.safe_dump(cfg))
    assert "Added 0 new" in fetch.run()                                        # same ID, so not added twice
    monkeypatch.setattr(fetch, "get_json", lambda url: pytest.fail("a tracked job needs no request"))
    assert fetch.add_by_url(GH_URL) == ("examplecorp__7", False)


def test_board_name_when_not_in_targets(home, monkeypatch):
    monkeypatch.setattr(fetch, "get_json", lambda url: {"jobs": [GH]} if "/jobs" in url else {"name": "Example  Corp"})
    fetch.add_by_url(GH_URL)
    assert tracker.get_row("examplecorp__7")["company"] == "Example Corp"


def test_asks_for_the_company_when_the_board_has_no_name(home, monkeypatch):
    monkeypatch.setattr(fetch, "get_json", lambda url: [{"id": UUID, "text": "Engineer", "categories": {}}])
    url = f"https://jobs.lever.co/samplelabs/{UUID}"
    with pytest.raises(fetch.CompanyNameNeeded, match="samplelabs"):
        fetch.add_by_url(url)
    assert tracker.read_rows() == []
    job_id, added = fetch.add_by_url(url, company="Sample Labs")
    assert added and tracker.get_row(job_id)["company"] == "Sample Labs"


def test_smartrecruiters_reads_one_posting_without_country(home, monkeypatch):
    write_targets(home)
    urls = []

    def fake(url):
        urls.append(url)
        return {"id": "744", "name": "Engineer", "company": {"name": "Sample Labs"}, "location": {"city": "Paris"},
                "jobAd": {"sections": {"jobDescription": {"title": "Job", "text": "<p>Build</p>"}}}}

    monkeypatch.setattr(fetch, "get_json", fake)
    assert fetch.add_by_url("https://jobs.smartrecruiters.com/SampleLabs/744-engineer") == ("SampleLabs__744", True)
    assert set(urls) == {"https://api.smartrecruiters.com/v1/companies/SampleLabs/postings/744"}
    assert "Build" in (home / "jobs" / "SampleLabs__744" / "jd.md").read_text()


def test_workday_reads_the_posting_and_matches_the_list_id(home, monkeypatch):
    write_targets(home, ats="workday", slug="examplecorp|wd5|Careers")
    path = "/job/Berlin/Engineer_R-12"
    monkeypatch.setattr(fetch, "post_json", lambda url, body: {
        "jobPostings": [{"externalPath": path, "title": "Engineer", "locationsText": "Berlin"}], "total": 1})
    listed = fetch.fetch_workday("examplecorp|wd5|Careers", fetch.Settings({}))[0]
    monkeypatch.setattr(fetch, "get_json", lambda url: {"jobPostingInfo": {
        "title": "Engineer", "location": "Berlin", "jobDescription": "<p>Build</p>"}})
    job_id, added = fetch.add_by_url("https://examplecorp.wd5.myworkdayjobs.com/en-US/Careers" + path)
    assert added and job_id == fetch._job_id("examplecorp|wd5|Careers", listed["id"])
    assert tracker.get_row(job_id)["url"] == listed["url"]


def test_closed_posting_and_board_errors(home, monkeypatch):
    monkeypatch.setattr(fetch, "get_json", lambda url: {"jobs": []})
    with pytest.raises(fetch.JobURLError, match="closed"):
        fetch.add_by_url(GH_URL)

    def fail(code):
        def get(url):
            raise urllib.error.HTTPError(url, code, "x", None, None)
        return get

    monkeypatch.setattr(fetch, "get_json", fail(404))
    with pytest.raises(fetch.JobURLError, match="closed"):
        fetch.add_by_url(GH_URL)
    monkeypatch.setattr(fetch, "get_json", fail(500))
    with pytest.raises(fetch.JobURLError, match="error"):
        fetch.add_by_url(GH_URL)


def test_hold_list_and_cooldown_ignore_case_and_spacing():
    row = make_row("examplecorp__7", company="Example Corp", verdict="apply", status="prepared")
    policy = {"auto_submit": True, "hold": {"companies": ["example  corp"]}}
    assert any("hold.companies" in p for p in gate.problems(policy, row, row["job_id"], [], set()))
    entries = [[gate.today(), "other__1", "EXAMPLE CORP", "Engineer", "u"]]
    assert any("already applied" in p for p in gate.problems({"auto_submit": True}, row, row["job_id"], entries, set()))
