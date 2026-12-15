from __future__ import annotations

import shutil

import pytest
import yaml

from job_pilot import answers, config, doctor, paths


@pytest.fixture
def facts(home):
    shutil.copy(paths.TEMPLATES / "facts.example.yaml", home / "facts.yaml")
    return home / "facts.yaml"


def comments(text: str) -> list[str]:
    return [l.split("#", 1)[1].strip() for l in text.splitlines() if "#" in l]


def test_answer_keeps_comments_and_everything_else(facts):
    before = facts.read_text()
    answers.save("answers.notice_period", "30 days")
    answers.save("answers.expected_compensation.amount", "80000-95000")
    after = facts.read_text()
    assert comments(after) == comments(before)
    want = yaml.safe_load(before)
    want["answers"]["notice_period"] = "30 days"
    want["answers"]["expected_compensation"]["amount"] = "80000-95000"
    assert yaml.safe_load(after) == want


@pytest.mark.parametrize("key,text,want", [
    ("answers.pronouns", "no", "no"), ("answers.notice_period", "on", "on"), ("answers.available_from", "2026-06-01", "2026-06-01"),
    ("answers.notice_period", "30", "30"), ("answers.how_did_you_hear", 'a "friend": #1', 'a "friend": #1'),
    ("answers.needs_visa_sponsorship", "No", False), ("answers.eeo_decline", "yes", True),
    ("answers.management_experience.team_size", "4", 4), ("answers.new_field", "x", "x"), ("answers.other.deep", "x", "x"),
])
def test_types_survive(facts, key, text, want):
    answers.save(key, text)
    got = config.facts()
    for k in key.split("."):
        got = got[k]
    assert got == want and type(got) is type(want)


@pytest.mark.parametrize("key", ["apply_policy.auto_submit", "answers", "profile.name", "answers.", "answers.a b", "answers.__x-y"])
def test_only_answers_can_be_written(facts, key):
    before = facts.read_text()
    with pytest.raises(config.ConfigError):
        answers.save(key, "true")
    assert facts.read_text() == before


def test_refuses_bad_values_and_overwrites(facts):
    for key, text, msg in [("answers.eeo_decline", "maybe", "yes or no"), ("answers.internship_duration_months", "six", "number"),
                           ("answers.pronouns", "  ", "type an answer")]:
        with pytest.raises(config.ConfigError, match=msg):
            answers.save(key, text)
    answers.save("answers.pronouns", "they/them")
    with pytest.raises(config.ConfigError, match="already answered"):
        answers.save("answers.pronouns", "x")
    answers.save("answers.pronouns", "she/her", replace=True)
    assert config.facts()["answers"]["pronouns"] == "she/her"
    with pytest.raises(config.ConfigError, match="single value"):
        answers.save("answers.pronouns.formal", "x")


def test_labels_cover_the_template(facts):
    for k in doctor._nulls(config.facts()["answers"], "answers"):
        assert answers.KEY.fullmatch(k) and answers.label(k)
