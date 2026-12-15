"""Loading facts.yaml and targets.yaml from the data folder."""
from __future__ import annotations

from pathlib import Path

import yaml

from . import paths


class ConfigError(Exception):
    pass


def load_yaml(path: Path, required: bool = True) -> dict:
    if not path.exists():
        if required:
            raise ConfigError(f"{path} not found. Run /job-pilot:job-search init first.")
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"{path} is not valid YAML: {e}") from e
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must be a YAML mapping at the top level")
    return data


def facts(required: bool = True) -> dict:
    return load_yaml(paths.facts_path(), required)


def targets(required: bool = True) -> dict:
    return load_yaml(paths.targets_path(), required)


def policy(f: dict | None = None) -> dict:
    f = facts() if f is None else f
    return f.get("apply_policy") or {}


# ---------------------------------------------------------------- experience level and resume length
# targets.yaml `profile:` holds the user's years of experience and level. They live there, not in
# facts.yaml `profile`, so the fact-checker never treats "senior" or the years as resume vocabulary.
LEVELS = ("fresher", "mid", "senior")
RECOMMENDED_PAGES = {"fresher": 1, "mid": 1, "senior": 2}
MAX_PAGES = 3


def level_for_years(years) -> str:
    """fresher (under 2 years), mid (2 to under 6), senior (6+). Partial years count down, never up."""
    y = float(years)
    if y < 0:
        raise ConfigError(f"years_experience can't be negative ({years})")
    return "fresher" if y < 2 else "mid" if y < 6 else "senior"


def experience_profile(t: dict | None = None) -> dict:
    """targets.yaml `profile` as {"years_experience": float | None, "level": str | None}.
    An explicit valid level (the user's override) wins; otherwise it is derived from the years."""
    t = targets(required=False) if t is None else t
    p = t.get("profile") or {}
    years = p.get("years_experience")
    if years is not None:
        try:
            years = float(years)
        except (TypeError, ValueError):
            raise ConfigError(f"targets.yaml profile.years_experience must be a number, not {years!r}")
    level = str(p.get("level") or "").strip().lower() or None
    if level is not None and level not in LEVELS:
        raise ConfigError(f"targets.yaml profile.level must be one of {', '.join(LEVELS)}, not {level!r}")
    if level is None and years is not None:
        level = level_for_years(years)
    return {"years_experience": years, "level": level}


def recommended_pages(level: str | None) -> int:
    return RECOMMENDED_PAGES.get(level or "", 1)


def target_pages(f: dict | None = None, t: dict | None = None) -> int:
    """How many pages a tailored resume has: facts.yaml `resume.pages` (1-3), else the level's
    recommendation, else 1."""
    f = facts(required=False) if f is None else f
    v = (f.get("resume") or {}).get("pages") if isinstance(f.get("resume"), dict) else None
    if v is None:
        return recommended_pages(experience_profile(t)["level"])
    if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= MAX_PAGES:
        raise ConfigError(f"facts.yaml resume.pages must be 1, 2 or 3, not {v!r}")
    return v
