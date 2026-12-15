"""Saving one form answer to facts.yaml from the dashboard.

Only keys under `answers:` can be written, so nothing else in the file (the profile, apply_policy) can be
changed this way. ruamel.yaml keeps the user's comments. Before the file is replaced, the new text is read
back with PyYAML, which is what the rest of job-pilot uses, and must differ only in that one answer.
"""
from __future__ import annotations

import copy
import io
import re

import yaml
from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap
from ruamel.yaml.error import YAMLError
from ruamel.yaml.scalarstring import DoubleQuotedScalarString

from . import config, paths, tracker

KEY = re.compile(r"answers(\.[A-Za-z0-9_]+)+")
KINDS = {"needs_visa_sponsorship": "yes_no", "willing_to_relocate": "yes_no", "eeo_decline": "yes_no",
         "management_experience.has_managed": "yes_no", "management_experience.team_size": "number",
         "internship_duration_months": "number"}
LABELS = {
    "needs_visa_sponsorship": "Do you need visa sponsorship?",
    "willing_to_relocate": "Are you willing to relocate?",
    "open_to": "Open to (remote, hybrid, on-site)",
    "available_from": "Available from",
    "internship_duration_months": "Internship length, in months",
    "expected_compensation.amount": "Expected pay",
    "expected_compensation.currency": "Expected pay: currency",
    "expected_compensation.period": "Expected pay: per year, month or hour",
    "current_compensation.amount": "Current pay",
    "current_compensation.currency": "Current pay: currency",
    "current_compensation.period": "Current pay: per year, month or hour",
    "management_experience.has_managed": "Have you managed people?",
    "management_experience.team_size": "Most people you managed directly",
    "management_experience.details": "Your management experience, in one line",
    "eeo_decline": "Decline voluntary equal-opportunity questions?",
    "how_did_you_hear": "How did you hear about the job?",
}


def kind(key: str) -> str:
    return KINDS.get(key.removeprefix("answers."), "text")


def label(key: str) -> str:
    k = key.removeprefix("answers.")
    return LABELS.get(k) or k.replace(".", ": ").replace("_", " ").capitalize()


def _value(key: str, text: str):
    text = " ".join(str(text).split())
    if not text:
        raise config.ConfigError("type an answer first")
    if len(text) > 2000:
        raise config.ConfigError("that answer is too long")
    if kind(key) == "yes_no":
        if text.lower() not in ("yes", "no"):
            raise config.ConfigError("answer yes or no")
        return text.lower() == "yes"
    if kind(key) == "number":
        if not re.fullmatch(r"\d{1,6}(\.\d{1,3})?", text):
            raise config.ConfigError("type a number, such as 3")
        return float(text) if "." in text else int(text)
    return text


def _put(tree: dict, keys: list[str], value, new_map) -> None:
    for k in keys[:-1]:
        if tree.get(k) is None:
            _add(tree, k, new_map())
        tree = tree[k]
        if not isinstance(tree, dict):
            raise config.ConfigError(f"facts.yaml already has a single value at {k}; edit the file instead")
    _add(tree, keys[-1], value)


def _add(tree: dict, k: str, value) -> None:
    if k not in tree and isinstance(tree, CommentedMap):
        tree.insert(0, k, value)           # at the end it would land below the next section's comments
    else:
        tree[k] = value


def save(key: str, text: str, replace: bool = False) -> None:
    """Write one answer. An existing answer is replaced only with replace=True (the session asked again)."""
    if not KEY.fullmatch(key):
        raise config.ConfigError("only form answers can be saved here")
    value, keys = _value(key, text), key.split(".")
    path = paths.facts_path().resolve()
    with tracker.locked(paths.facts_path()):
        want = config.facts()
        old = want
        for k in keys:
            old = old.get(k) if isinstance(old, dict) else None
        if old is not None and not replace:
            raise config.ConfigError("that one is already answered. Tell Claude, or edit facts.yaml, to change it.")
        want = copy.deepcopy(want)
        _put(want, keys, value, dict)
        rt = YAML()
        rt.preserve_quotes, rt.width = True, 4096
        rt.indent(mapping=2, sequence=4, offset=2)
        try:
            doc = rt.load(path.read_text(encoding="utf-8"))
            _put(doc, keys, DoubleQuotedScalarString(value) if isinstance(value, str) else value, CommentedMap)
            buf = io.StringIO()
            rt.dump(doc, buf)
            if yaml.safe_load(buf.getvalue()) != want:
                raise config.ConfigError("couldn't save that without changing something else in facts.yaml. "
                                         "Edit the file instead.")
        except YAMLError as e:
            raise config.ConfigError(f"facts.yaml can't be edited here ({e.__class__.__name__}). Edit the file instead.") from e
        tracker.atomic_write_text(path, buf.getvalue())
