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
