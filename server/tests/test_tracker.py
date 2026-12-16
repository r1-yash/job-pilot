from __future__ import annotations

import csv
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import make_row
from job_pilot import tracker

N = 20


def seed(n: int = N) -> list[str]:
    ids = [f"examplecorp__{i:03d}" for i in range(n)]
    tracker.append_new([make_row(j) for j in ids])
    return ids


def assert_all_updated(ids: list[str]) -> None:
    rows = {r["job_id"]: r for r in tracker.read_rows()}
    assert len(rows) == len(ids), "rows were lost or duplicated"
    for i, j in enumerate(ids):
        assert rows[j]["notes"] == f"note {i}", f"update to {j} was lost"
        assert rows[j]["status"] == "triaged"
        assert rows[j]["fit_score"] == str(i)


def test_concurrent_updates_threads(home):
    ids = seed()

    def work(i: int) -> None:
        tracker.update(ids[i], {"status": "triaged", "fit_score": str(i), "notes": f"note {i}"})

    with ThreadPoolExecutor(max_workers=N) as pool:
        list(pool.map(work, range(N)))
    assert_all_updated(ids)


def test_concurrent_updates_processes(home):
    ids = seed()
    code = ("import sys; from job_pilot import tracker; i = int(sys.argv[1]); "
            "tracker.update(sys.argv[2], {'status': 'triaged', 'fit_score': str(i), 'notes': f'note {i}'})")
    env = dict(os.environ)
    procs = [subprocess.Popen([sys.executable, "-c", code, str(i), ids[i]], env=env) for i in range(N)]
    assert [p.wait(timeout=120) for p in procs] == [0] * N
    assert_all_updated(ids)


def test_append_races_with_updates(home):
    ids = seed()
    extra = [make_row(f"other__{i:03d}") for i in range(N)]

    def work(i: int) -> None:
        tracker.update(ids[i], {"status": "triaged", "fit_score": str(i), "notes": f"note {i}"})
        tracker.append_new([extra[i]])

    with ThreadPoolExecutor(max_workers=N) as pool:
        list(pool.map(work, range(N)))
    rows = {r["job_id"] for r in tracker.read_rows()}
    assert rows == set(ids) | {r["job_id"] for r in extra}


def test_no_temp_files_left(home):
    ids = seed(3)
    tracker.update(ids[0], {"notes": "x"})
    leftovers = [p.name for p in home.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []


def test_append_dedupes(home):
    seed(2)
    added = tracker.append_new([make_row("examplecorp__000"), make_row("new__1")])
    assert [r["job_id"] for r in added] == ["new__1"]
    assert len(tracker.read_rows()) == 3


@pytest.mark.parametrize("fields,msg", [
    ({"verdict": "maybe"}, "verdict"),
    ({"status": "done"}, "status"),
    ({"fit_score": "101"}, "fit_score"),
    ({"job_id": "x"}, "read-only"),
    ({"salary": "1"}, "Unknown"),
    ({"resume_version": "abc"}, "read-only"),
    ({"master_version": "abc"}, "read-only"),
])
def test_validation(home, fields, msg):
    ids = seed(1)
    with pytest.raises(tracker.TrackerError, match=msg):
        tracker.update(ids[0], fields)


def test_unknown_job(home):
    seed(1)
    with pytest.raises(tracker.TrackerError, match="not in tracker"):
        tracker.update("nope", {"notes": "x"})


def test_newlines_flattened(home):
    ids = seed(1)
    tracker.update(ids[0], {"notes": "a\nb"})
    assert tracker.get_row(ids[0])["notes"] == "a b"


def test_data_dir_from_env(home):
    from job_pilot import paths
    assert paths.tracker_path() == home / "tracker.csv"
    assert paths.upload_dir() == home / "upload"


def test_data_dir_default_when_unexpanded(monkeypatch, tmp_path):
    from job_pilot import paths
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("JOB_PILOT_HOME", "${user_config.job_pilot_home}")
    assert paths.home() == (tmp_path / "job-pilot").resolve()


# ---------------------------------------------------------------- a tracker from an older version
OLD = ["job_id", "company", "title", "location", "url", "ats", "found_date", "verdict", "fit_score", "status", "notes"]


def old_tracker(home, n: int = 3) -> list[str]:
    """A CSV without the newer columns, with one the user added and a value that needs quoting."""
    ids = [f"examplecorp__{i:03d}" for i in range(n)]
    with (home / "tracker.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, OLD + ["my_column"])
        w.writeheader()
        w.writerows({**make_row(j), "title": 'Engineer, "Platform"', "my_column": f"mine {j}"} for j in ids)
    return ids


def test_old_tracker_reads_without_the_new_columns(home):
    old_tracker(home)
    before = (home / "tracker.csv").read_text()
    assert [r["resume_version"] + r["master_version"] for r in tracker.read_rows()] == [""] * 3
    assert (home / "tracker.csv").read_text() == before                  # reading changes nothing


def test_old_tracker_gains_the_columns_on_the_next_write(home):
    ids = old_tracker(home)
    tracker.update(ids[0], {"notes": "x"})
    with (home / "tracker.csv").open(newline="") as f:
        r = csv.DictReader(f)
        rows = list(r)
        assert r.fieldnames == OLD + ["my_column", "resume_version", "master_version"]
    assert [x["my_column"] for x in rows] == [f"mine {j}" for j in ids]
    assert {x["title"] for x in rows} == {'Engineer, "Platform"'} and rows[0]["notes"] == "x"


def test_old_tracker_concurrent_upgrade_loses_nothing(home):
    ids = old_tracker(home, N)

    def work(i: int) -> None:
        tracker.update(ids[i], {"status": "triaged", "fit_score": str(i), "notes": f"note {i}"})
        tracker.set_versions(ids[i], f"r{i}", "m")

    with ThreadPoolExecutor(max_workers=N) as pool:
        list(pool.map(work, range(N)))
    assert_all_updated(ids)
    rows = tracker.read_rows()
    assert [(r["resume_version"], r["my_column"]) for r in rows] == [(f"r{i}", f"mine {j}") for i, j in enumerate(ids)]


# ---------------------------------------------------------------- status history
def changes() -> list[tuple[str, str, str]]:
    return [(h["job_id"], h["old_status"], h["new_status"]) for h in tracker.read_history()]


def test_history_has_one_line_per_status_change(home):
    import datetime as dt
    j = seed(1)[0]
    tracker.update(j, {"status": "submitted"})
    tracker.update(j, {"notes": "no status here"})
    tracker.update(j, {"status": "submitted"})          # unchanged
    tracker.update(j, {"status": "interview"})
    tracker.update(j, {"status": "rejected"})
    assert changes() == [(j, "", "found"), (j, "found", "submitted"),
                         (j, "submitted", "interview"), (j, "interview", "rejected")]
    assert {h["date"] for h in tracker.read_history()} == {dt.date.today().isoformat()}


def test_history_starts_late_for_an_existing_tracker(home):
    j = seed(1)[0]
    (home / "history.csv").unlink()                     # a data folder from before history existed
    assert tracker.read_history() == []
    tracker.update(j, {"status": "offer"})
    assert changes() == [(j, "found", "offer")]


def test_history_keeps_every_concurrent_change(home):
    ids = seed()
    with ThreadPoolExecutor(max_workers=N) as pool:
        list(pool.map(lambda j: tracker.update(j, {"status": "triaged"}), ids))
    assert sorted(c[0] for c in changes() if c[2] == "triaged") == ids
