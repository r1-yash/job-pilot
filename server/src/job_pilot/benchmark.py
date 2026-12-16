"""The same form filled once with pilotfish and once with Claude in Chrome, to compare tokens and time.

benchmarks/runs.json lists the runs: job, browser, result. The tokens and times come from Claude Code's session
logs (usage.py), between the two benchmark_report calls that start and end a run.

A benchmark never submits. Every job in runs.json is blocked by gate.problems and by the queue's `submitting`
step, for good: the user can still submit it. A damaged file blocks every job, rather than none.

The report (benchmarks/<date>.md) is meant to be shared, so a job appears only as its board and a number. Job IDs
hold the company's name, so they stay out, and so do titles, links and free text.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path

from . import config, gate, paths, tracker, usage

BROWSERS = tuple(usage.BROWSERS)                        # pilotfish, claude-in-chrome
NAMES = {"pilotfish": "pilotfish", "claude-in-chrome": "Claude in Chrome"}
RESULTS = ("filled", "needs_user")
REASONS = {"captcha": "CAPTCHA", "login": "login or account", "consent": "consent or attestation", "missing_fact": "missing fact",
           "missing_file": "missing file", "form_error": "the form didn't work", "other": "other"}
COUNTS = (("input", "Input"), ("output", "Output"), ("cache_write", "Cache write"), ("cache_read", "Cache read"),
          ("calls", "Browser calls"), ("browser_s", "Browser time"), ("wall_s", "Wall time"))


class BenchmarkError(Exception):
    pass


def _runs_path() -> Path:
    return paths.home() / "benchmarks" / "runs.json"


def _load() -> list[dict]:
    path = _runs_path()
    if not path.exists():
        return []
    try:
        runs = json.loads(path.read_text(encoding="utf-8"))["runs"]
        return [{"id": str(r["id"]), "job": str(r["job"]), "browser": str(r["browser"]), "result": str(r.get("result") or ""),
                 "reason": str(r.get("reason") or "")} for r in runs]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise config.ConfigError(f"{path} is damaged, so it can't be told which jobs were only a benchmark. "
                                 "Fix it or move it away.") from e


def _save(runs: list[dict]) -> None:
    tracker.atomic_write_text(_runs_path(), json.dumps({"runs": runs}, indent=1) + "\n")


def _runs() -> list[dict]:
    if not _runs_path().exists():                       # don't make the folder just to look
        return []
    with tracker.locked(_runs_path()):
        return _load()


def jobs() -> set[str]:
    """Every job that was ever in a benchmark. None of them may be submitted automatically."""
    return {r["job"] for r in _runs()}


# ---------------------------------------------------------------- running one
def _check_browser(browser: str | None) -> None:
    if browser not in BROWSERS:
        raise BenchmarkError(f"browser must be one of {', '.join(BROWSERS)}")


def _check_job(job_id: str) -> None:
    row = tracker.get_row(job_id)
    if row is None:
        raise BenchmarkError(f"{job_id} is not in the tracker")
    if row["status"] != "prepared":
        raise BenchmarkError(f"{job_id} is {row['status']}, and a benchmark needs a prepared job")
    if gate.is_logged(gate.logged_entries(config.policy()), job_id):
        raise BenchmarkError(f"{job_id} was already submitted")
    if not (paths.job_dir(job_id) / "answers.md").is_file() or gate.job_pdf(job_id, config.facts()) is None:
        raise BenchmarkError(f"{job_id} needs its resume PDF and answers.md first. Run prepare.")


def start(job_id: str, browser: str | None) -> str:
    from . import queue                                 # queue imports gate, which imports this module

    _check_browser(browser)
    _check_job(job_id)
    busy = queue.benchmark_problem(job_id)
    if busy:
        raise BenchmarkError(busy)
    run = {"id": uuid.uuid4().hex[:10], "job": job_id, "browser": browser, "result": "", "reason": ""}
    with tracker.locked(_runs_path()):
        # A run that was never ended is replaced by this one.
        runs = [r for r in _load() if r["result"] or (r["job"], r["browser"]) != (job_id, browser)]
        _save(runs + [run])
    return (f"run {run['id']} started: {job_id} with {browser}\n"
            "Fill the form with this browser only. NEVER submit it: this job is now blocked from auto-submit. "
            "End the run with benchmark_report (same job_id and browser, plus result) as soon as the form is filled or needs the user.")


def end(job_id: str, browser: str | None, result: str, reason: str | None) -> str:
    _check_browser(browser)
    if result not in RESULTS:
        raise BenchmarkError(f"result must be one of {', '.join(RESULTS)}")
    if result == "needs_user" and reason not in REASONS:
        raise BenchmarkError(f"needs_user needs a reason: {', '.join(REASONS)}")
    if result == "filled" and reason:
        raise BenchmarkError("a filled form has no reason. If something was left for the user, the result is needs_user")
    with tracker.locked(_runs_path()):
        runs = _load()
        run = next((r for r in reversed(runs) if (r["job"], r["browser"]) == (job_id, browser) and not r["result"]), None)
        if run is None:
            raise BenchmarkError(f"no run of {job_id} with {browser} is open. Start it first.")
        run.update(result=result, reason=reason or "")
        _save(runs)
    return f"run {run['id']} ended: {result}" + (f" ({REASONS[reason]})" if reason else "")


def _finished(runs: list[dict]) -> dict[tuple[str, str], dict]:
    """The latest finished run of each job and browser."""
    return {(r["job"], r["browser"]): r for r in runs if r["result"]}


def next_run(job_ids: list[str]) -> str:
    """The next run to do. The browser that goes first alternates from job to job."""
    job_ids = list(dict.fromkeys(job_ids))
    done = _finished(_runs())
    plan = [(j, b) for i, j in enumerate(job_ids) for b in (BROWSERS if i % 2 == 0 else BROWSERS[::-1])]
    left = [p for p in plan if p not in done]
    if not left:
        return "NONE: every run is done. Call benchmark_report without arguments for the result."
    for j in {j for j, _ in left}:
        _check_job(j)
    return f"NEXT: {left[0][0]} with {left[0][1]} ({len(left)} of {len(plan)} runs left)"


# ---------------------------------------------------------------- the report
def _show(key: str, n: float) -> str:
    if not key.endswith("_s"):
        return f"{n:,}"
    m, s = divmod(round(n), 60)
    return f"{m}m {s:02}s" if m else f"{s}s"


def _change(a: float, b: float) -> str:
    return f"{100 * (b - a) / a:+.0f}%" if a else "n/a"


def _table(rows: list[list[str]], head: list[str]) -> list[str]:
    return ["| " + " | ".join(r) + " |" for r in (head, ["---"] * len(head), *rows)]


def report() -> str:
    runs = _runs()
    done = _finished(runs)
    if not done:
        return "No finished benchmark runs yet."
    counted = usage.benchmark_runs()
    tracked = {r["job_id"]: r for r in tracker.read_rows()}
    labels, used = {}, {}
    for job in dict.fromkeys(j for j, _ in done):
        board = (tracked.get(job) or {}).get("ats") or "unknown"
        board = board if board.isalpha() else "unknown"
        used[board] = used.get(board, 0) + 1
        labels[job] = f"{board} {used[board]}"

    head = [title for _, title in COUNTS]
    rows, pairs = [], []
    for job, label in labels.items():
        have = {}
        for b in BROWSERS:
            run = done.get((job, b))
            if run is None:
                rows.append([label, NAMES[b], "not run", *["-"] * len(COUNTS)])
                continue
            c = counted.get(run["id"])
            if c and run["result"] == "filled":
                have[b] = c
            result = "filled" if run["result"] == "filled" else f"needed the user: {REASONS.get(run['reason'], 'other')}"
            rows.append([label, NAMES[b], result, *([_show(k, c[k]) for k, _ in COUNTS] if c else ["not counted"] * len(COUNTS))])
        if len(have) == 2:
            a, b = (have[x] for x in BROWSERS)
            pairs.append((a, b))
            rows.append([label, "difference", "", *(_change(a[k], b[k]) for k, _ in COUNTS)])

    out = ["# Browser benchmark", "", f"{gate.today()}. The same prepared applications, filled with each browser. Nothing was submitted.", "",
           "## Each job", "", *_table(rows, ["Job", "Browser", "Result", *head]), "", "## Totals", ""]
    finished = [[NAMES[b], f"{sum(r['result'] == 'filled' for (_, x), r in done.items() if x == b)} of "
                           f"{sum(x == b for _, x in done)}"] for b in BROWSERS]
    if pairs:
        sums = [{k: sum(p[i][k] for p in pairs) for k, _ in COUNTS} for i in range(2)]
        total = [[*finished[i], *(_show(k, sums[i][k]) for k, _ in COUNTS)] for i in range(2)]
        total.append(["difference", "", *(_change(sums[0][k], sums[1][k]) for k, _ in COUNTS)])
        out += [f"Over the {len(pairs)} job(s) that both browsers filled completely.", "", *_table(total, ["Browser", "Filled", *head])]
    else:
        out += ["No job was filled completely by both browsers and counted, so there is nothing to add up.", "",
                *_table(finished, ["Browser", "Filled"])]
    out += ["", "Difference is Claude in Chrome compared with pilotfish: -10% means it used less. Browser time runs from each browser "
            "call to its result. Both times include any wait for a permission prompt or the user. Token counts are approximate."]
    text = "\n".join(out) + "\n"
    path = _runs_path().parent / f"{gate.today()}.md"
    with tracker.locked(_runs_path()):
        tracker.atomic_write_text(path, text)
    names = "\n".join(f"- {label}: {job}" for job, label in labels.items())
    missing = [f"{labels[j]} with {b}" for (j, b), r in done.items() if r["id"] not in counted]
    note = (f"\nNot counted yet: {', '.join(missing)}. The session log wasn't found or isn't complete; try again in a moment."
            if missing else "")
    return f"{text}\nSaved to {path}\nFor the user only, not in the file:\n{names}{note}"
