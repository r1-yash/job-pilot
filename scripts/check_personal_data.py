#!/usr/bin/env python3
"""Fail if any personal-data term appears in this repo.

Reads a denylist that lives OUTSIDE the repo:
  $JOB_PILOT_DENYLIST, or ~/.config/job-pilot-denylist.txt

Denylist format (one entry per line, '#' comments allowed):
  some term            matched case-insensitively as a substring
  allow: Exact Text    removed (case-sensitive) before matching, for public attribution
  allow-author: Text   like allow:, but only for commit author/committer fields

Scans:
  - every tracked file (path and contents), plus untracked files that are not ignored
  - the staged diff
  - commit messages and author/committer names and emails on all branches

Also fails on AI-attribution lines: "Co-Authored-By", "Generated with", or an
anthropic.com address in any file or commit message, and "claude"/"anthropic" in
commit messages or author/committer fields.

Exit codes: 0 clean, 1 match found, 2 denylist missing or empty (never passes silently).
Matches are reported by file and line number only; the matched term is never printed.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

DEFAULT = Path.home() / ".config" / "job-pilot-denylist.txt"


def load_denylist() -> tuple[list[str], list[str], list[str]]:
    path = Path(os.environ.get("JOB_PILOT_DENYLIST") or DEFAULT).expanduser()
    if not path.is_file():
        print(f"FAIL: denylist not found at {path}. Refusing to pass without it.", file=sys.stderr)
        sys.exit(2)
    terms, allow, allow_author = [], [], []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("allow-author:"):
            allow_author.append(line.split(":", 1)[1].strip())
        elif line.lower().startswith("allow:"):
            allow.append(line.split(":", 1)[1].strip())
        else:
            terms.append(line.lower())
    if not terms:
        print(f"FAIL: denylist {path} has no terms.", file=sys.stderr)
        sys.exit(2)
    by_len = lambda xs: sorted(xs, key=len, reverse=True)
    return terms, by_len(allow), by_len(allow + allow_author)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False).stdout


def hits(text: str, terms: list[str], allow: list[str]) -> bool:
    for a in allow:
        text = text.replace(a, " ")
    low = text.lower()
    return any(t in low for t in terms)


ATTRIBUTION_ANY = ("co-authored-by", "generated with", "noreply@anthropic.com")
ATTRIBUTION_COMMIT = ATTRIBUTION_ANY + ("claude", "anthropic")


def attributed(text: str, needles: tuple[str, ...]) -> bool:
    low = text.lower()
    return any(n in low for n in needles)


def main() -> int:
    terms, allow, allow_author = load_denylist()
    root = Path(git("rev-parse", "--show-toplevel").strip() or ".")
    os.chdir(root)
    problems: list[str] = []

    files = set(git("ls-files", "-z").split("\0")) | set(
        git("ls-files", "-z", "--others", "--exclude-standard").split("\0"))
    for name in sorted(f for f in files if f):
        if hits(name, terms, allow):
            problems.append(f"file name: {name}")
        p = Path(name)
        if not p.is_file():
            continue
        try:
            content = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            content = p.read_bytes().decode("latin-1")
        for i, line in enumerate(content.splitlines(), 1):
            if hits(line, terms, allow):
                problems.append(f"{name}:{i}")
            if name != "scripts/check_personal_data.py" and attributed(line, ATTRIBUTION_ANY):
                problems.append(f"{name}:{i} (attribution line)")

    for i, line in enumerate(git("diff", "--cached").splitlines(), 1):
        if line.startswith("+") and hits(line, terms, allow):
            problems.append(f"staged diff line {i}")

    log = git("log", "--all", "--format=%H%x00%an%x00%ae%x00%cn%x00%ce%x00%B%x1e")
    for entry in log.split("\x1e"):
        parts = entry.strip().split("\x00")
        if len(parts) < 6:
            continue
        sha, an, ae, cn, ce, body = parts[0], *parts[1:6]
        for label, value in (("author", f"{an} {ae}"), ("committer", f"{cn} {ce}"), ("message", body)):
            if hits(value, terms, allow if label == "message" else allow_author):
                problems.append(f"commit {sha[:10]} {label}")
            if attributed(value, ATTRIBUTION_COMMIT):
                problems.append(f"commit {sha[:10]} {label} (attribution)")

    if problems:
        print(f"FAIL: denylist/attribution check matched {len(problems)} place(s):")
        for p in problems:
            print("  " + p)
        return 1
    print(f"OK: no denylist matches ({len(files)} files, {len(terms)} terms).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
