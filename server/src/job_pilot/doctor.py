"""doctor: check that job-pilot can run, and what is still missing in the user's files.

The server can't see other MCP servers, so whether the pilotfish browser tools are reachable
is checked by the skill's doctor mode, not here.
"""
from __future__ import annotations

import importlib.metadata as md
import os
import platform
import shutil
import subprocess
import sys

from . import config, gate, outcomes, paths, resume, tracker

PLACEHOLDER_SLUGS = {"examplecorp", "samplelabs", "placeholderinc"}
PLACEHOLDER_VALUES = {"Your Name", "you@example.com", "+1 555 0100", "Example University", "Example Corp"}


def _version(cmd: list[str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return (r.stdout or r.stderr).strip().splitlines()[0] if (r.stdout or r.stderr) else ""
    except Exception:
        return ""


def tectonic_hint() -> str:
    s = platform.system()
    if s == "Darwin":
        return "brew install tectonic"
    if s == "Windows":
        return "see https://tectonic-typesetting.github.io/en-US/install.html (or use WSL)"
    return ("curl --proto '=https' --tlsv1.2 -fsSL https://drop-sh.fullyjustified.net | sh  "
            "(then move ./tectonic onto your PATH), or your distro/conda package")


def _nulls(d, prefix="") -> list[str]:
    out = []
    if isinstance(d, dict):
        for k, v in d.items():
            p = f"{prefix}.{k}" if prefix else str(k)
            if v is None:
                out.append(p)
            elif isinstance(v, dict):
                out += _nulls(v, p)
    return out


def _placeholders(d) -> list[str]:
    found = []

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str) and x in PLACEHOLDER_VALUES:
            found.append(x)

    walk(d)
    return sorted(set(found))


def _days_text(read, pol: dict) -> str:
    try:
        d = read(pol)
    except config.ConfigError as e:
        return f"invalid ({e})"
    return f"{d} days" if d else "off"


def run() -> str:
    ok, warn, fail = [], [], []

    # ---- Python and dependencies
    ok.append(f"Python {platform.python_version()} ({sys.executable})")
    for pkg in ("mcp", "pyyaml", "filelock", "python-docx", "ruamel.yaml"):
        try:
            ok.append(f"{pkg} {md.version(pkg)}")
        except md.PackageNotFoundError:
            fail.append(f"{pkg} not installed. Fix: cd <plugin>/server && uv sync")

    # ---- external tools
    tec = shutil.which("tectonic")
    if tec:
        ok.append(f"tectonic: {_version([tec, '--version']) or tec}")
    else:
        fail.append(f"tectonic not found (needed to build resume PDFs). Install: {tectonic_hint()}")
    node, npx = shutil.which("node"), shutil.which("npx")
    if node and npx:
        v = _version([node, "--version"])
        major = int(v.lstrip("v").split(".")[0]) if v.lstrip("v")[:1].isdigit() else 0
        (ok if major >= 18 else warn).append(
            f"node {v or '?'} and npx found" + ("" if major >= 18 else " (pilotfish needs Node 18+)"))
    else:
        fail.append("node/npx not found: the pilotfish browser can't start. Install Node.js 18+ from https://nodejs.org")
    if not shutil.which("uv"):
        warn.append("uv not on PATH for this process (the plugin launches the server with uv). "
                    "Install: https://docs.astral.sh/uv/getting-started/installation/")

    # ---- data folder
    raw = (os.environ.get("JOB_PILOT_HOME") or "").strip()
    home = paths.home()
    if not raw or "${" in raw:
        warn.append(f"JOB_PILOT_HOME is not set (plugin option job_pilot_home); using the default {home}")
    elif not (raw.startswith("~") or os.path.isabs(os.path.expandvars(raw))):
        warn.append(f"job_pilot_home is a relative path ({raw}); use an absolute path or ~/... so both "
                    "MCP servers resolve the same folder")
    if home.is_dir():
        ok.append(f"data folder: {home}")
    else:
        fail.append(f"data folder {home} does not exist. Fix: /job-pilot:job-search init")

    up = paths.upload_dir()
    pf = (os.environ.get("PILOTFISH_UPLOAD_DIR") or "").strip()
    if up.is_dir():
        ok.append(f"upload folder: {up}")
    else:
        fail.append(f"upload folder {up} missing: pilotfish refuses to start without it. "
                    "Fix: run init_workspace, then /mcp -> reconnect pilotfish (or restart Claude Code)")
    if pf and "${" not in pf and paths._expand(pf) != up:
        fail.append(f"PILOTFISH_UPLOAD_DIR ({pf}) is not the upload folder job-pilot stages into ({up})")
    if home not in up.parents:
        warn.append(f"upload folder {up} is outside the data folder")

    # ---- facts.yaml
    try:
        facts = config.facts()
    except config.ConfigError as e:
        facts = None
        fail.append(str(e))
    if facts is not None:
        ok.append(f"facts.yaml: {paths.facts_path()}")
        ph = _placeholders(facts)
        if ph:
            warn.append(f"facts.yaml still has template placeholders: {', '.join(ph)}")
        for key in ("target_roles", "target_levels"):
            if not facts.get(key):
                warn.append(f"facts.yaml {key} is empty: triage can't judge fit without it")
        nulls = _nulls(facts.get("answers") or {}, "answers")
        if nulls:
            warn.append(f"{len(nulls)} unanswered form answer(s) (asked when needed): {', '.join(nulls[:12])}"
                        + (" ..." if len(nulls) > 12 else ""))
        try:
            prof = config.experience_profile()
            pages = config.target_pages(facts)
        except config.ConfigError as e:
            prof, pages = None, None
            fail.append(str(e))
        if prof is not None:
            if prof["level"] is None:
                warn.append("targets.yaml profile has no years_experience or level: init asks for them "
                            "(they set the resume length and how triage reads years of experience)")
            rec = config.recommended_pages(prof["level"])
            years = prof["years_experience"]
            ok.append(f"level: {prof['level'] or 'not set'}"
                      + (f" ({years:g} years)" if years is not None else "")
                      + f", tailored resume: {pages} page{'s' if pages != 1 else ''}")
            lvl = prof["level"]
            if lvl in ("mid", "senior"):
                tl = [str(x).lower() for x in facts.get("target_levels") or []]
                if lvl not in tl:
                    warn.append(f"level is {lvl} but facts.yaml target_levels ({', '.join(tl) or 'empty'}) "
                                f"doesn't include it: triage will skip {lvl} roles")
                try:
                    excl = [str(x).lower() for x in
                            ((config.targets(required=False).get("filters") or {}).get("title_exclude") or [])]
                except config.ConfigError:
                    excl = []
                stale = [w for w in ("senior", "sr") if w in excl]
                if stale:
                    warn.append(f"level is {lvl} but targets.yaml title_exclude still drops "
                                f"{', '.join(stale)}: find will throw those jobs away")
            if pages > rec:
                warn.append(f"resume.pages is {pages}, more than the {rec} recommended for "
                            f"{prof['level'] or 'an unset level'} (allowed: the user chose it)")
        master = resume.master_path(facts)
        if master.exists():
            ok.append(f"master resume: {master}")
        else:
            fail.append(f"master resume {master} not found. Fix: /job-pilot:job-search init (resume step)")
        pol = facts.get("apply_policy") or {}
        ok.append(f"auto_submit: {pol.get('auto_submit') is True}, auto_consent: {pol.get('auto_consent') is True}, "
                  f"auto_verify_code: {pol.get('auto_verify_code') is True}, "
                  f"read_reply_emails: {pol.get('read_reply_emails') is True} "
                  f"(only you change these), "
                  f"daily cap: {pol.get('daily_submit_cap') if pol.get('daily_submit_cap') is not None else 'none'}, "
                  f"reapply cooldown: {_days_text(gate.cooldown_days, pol)}, "
                  f"no response after: {_days_text(outcomes.no_response_days, pol)}")

    # ---- targets.yaml
    try:
        targets = config.targets()
    except config.ConfigError as e:
        targets = None
        fail.append(str(e))
    if targets is not None:
        comps = targets.get("companies") or []
        ph = [c.get("slug") for c in comps if str(c.get("slug", "")).lower() in PLACEHOLDER_SLUGS]
        if not comps:
            fail.append("targets.yaml lists no companies")
        elif ph:
            warn.append(f"targets.yaml still lists placeholder companies: {', '.join(ph)}")
        else:
            ok.append(f"targets.yaml: {len(comps)} companies")
        f = targets.get("filters") or {}
        if not (f.get("home_country") or f.get("home_locations") or f.get("any_location")):
            warn.append("targets.yaml has no home_country/home_locations: only remote jobs will pass the location filter")

    # ---- tracker
    try:
        rows = tracker.read_rows()
        ok.append(f"tracker.csv: {len(rows)} job(s)")
    except Exception as e:
        fail.append(f"tracker.csv unreadable: {e}")

    out = ["job-pilot doctor", ""]
    out += [f"[ok]   {x}" for x in ok]
    out += [f"[warn] {x}" for x in warn]
    out += [f"[FAIL] {x}" for x in fail]
    out.append("")
    out.append(f"{len(fail)} problem(s), {len(warn)} warning(s).")
    out.append("Not checked here: whether the pilotfish browser tools are reachable. The skill's doctor "
               "mode checks that (look for mcp__plugin_job-pilot_pilotfish__browser_upload).")
    return "\n".join(out)
