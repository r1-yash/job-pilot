"""Experience level, resume length (resume.pages) and the page-fit rules at 1, 2 and 3 pages."""
from __future__ import annotations

import os
import shutil
import time

import pytest
import yaml

from conftest import make_row
from job_pilot import config, gate, paths, resume, tracker

TEMPLATE = (paths.TEMPLATES / "resume_template.tex").read_text()
JOB = "examplecorp__1"
needs_tectonic = pytest.mark.skipif(not shutil.which("tectonic"), reason="tectonic not installed")


# ---------------------------------------------------------------- level
@pytest.mark.parametrize("years,level", [(0, "fresher"), (1, "fresher"), (1.9, "fresher"), (2, "mid"),
                                         (5, "mid"), (5.9, "mid"), (6, "senior"), (15, "senior")])
def test_level_for_years(years, level):
    assert config.level_for_years(years) == level


def test_experience_profile_override_and_errors():
    assert config.experience_profile({}) == {"years_experience": None, "level": None}
    assert config.experience_profile({"profile": {"years_experience": 3}})["level"] == "mid"
    # the user's override wins over the derived level
    assert config.experience_profile({"profile": {"years_experience": 3, "level": "Senior"}})["level"] == "senior"
    with pytest.raises(config.ConfigError):
        config.experience_profile({"profile": {"level": "staff"}})
    with pytest.raises(config.ConfigError):
        config.experience_profile({"profile": {"years_experience": "a few"}})


def test_target_pages_defaults_and_override():
    def t(years):
        return {"profile": {"years_experience": years}}

    assert config.target_pages({}, {}) == 1                     # no level yet: one page, as before
    assert config.target_pages({}, t(0)) == 1
    assert config.target_pages({}, t(4)) == 1
    assert config.target_pages({}, t(8)) == 2
    assert config.target_pages({"resume": {"pages": None}}, t(8)) == 2
    assert config.target_pages({"resume": {"pages": 3}}, t(0)) == 3   # more than recommended: allowed
    for bad in (0, 4, "2", True, 1.5):
        with pytest.raises(config.ConfigError):
            config.target_pages({"resume": {"pages": bad}}, {})


def test_templates_leave_level_and_pages_unset():
    targets = yaml.safe_load((paths.TEMPLATES / "targets.example.yaml").read_text())
    facts = yaml.safe_load((paths.TEMPLATES / "facts.example.yaml").read_text())
    assert targets["profile"] == {"years_experience": None, "level": None}
    assert facts["resume"] == {"pages": None}
    for key in ("notice_period", "current_compensation", "management_experience"):
        assert key in facts["answers"]
    # level, years and management stay out of the fact-checker's vocabulary
    assert "resume" not in resume.RESUME_FACT_KEYS and "answers" not in resume.RESUME_FACT_KEYS


# ---------------------------------------------------------------- page_fit (pure)
FULL, SPARSE = 0.8, 0.3


@pytest.mark.parametrize("n,pages,fill,fallback,ok", [
    # 1 page: exactly one, fill doesn't matter, no fallback
    (1, 1, SPARSE, False, True),
    (1, 2, FULL, False, False),
    (1, 1, FULL, True, False),
    # 2 pages
    (2, 2, FULL, False, True),
    (2, 2, SPARSE, False, False),     # last page under half full
    (2, 3, FULL, False, False),
    (2, 1, FULL, False, False),       # too short without fallback
    (2, 1, SPARSE, True, True),       # fallback to 1 page: fill doesn't matter on a 1-page resume
    (2, 2, FULL, True, False),        # asked for the fallback but built the full length
    # 3 pages
    (3, 3, FULL, False, True),
    (3, 3, SPARSE, False, False),
    (3, 4, FULL, False, False),
    (3, 2, FULL, False, False),
    (3, 2, FULL, True, True),
    (3, 2, SPARSE, True, False),      # the fallback still needs a half-full last page
    (3, 1, FULL, True, False),        # only one page of fallback
])
def test_page_fit(n, pages, fill, fallback, ok):
    got, msg = resume.page_fit(pages, n, fill, fallback)
    assert got is ok, msg
    if ok and fallback:
        assert msg.startswith("FALLBACK") and "Tell the user" in msg
    if not ok:
        assert msg


def test_page_fit_messages_say_what_to_do():
    assert "fallback=true" in resume.page_fit(1, 2, FULL)[1]
    assert "30% full" in resume.page_fit(2, 2, SPARSE)[1] and "never padding" in resume.page_fit(2, 2, SPARSE)[1]
    assert "Resume is 2 pages" in resume.page_fit(2, 1, FULL)[1]
    assert "fallback" not in resume.page_fit(2, 1, FULL)[1]           # no fallback below 1 page
    assert resume.allowed_pages(1) == [1] and resume.allowed_pages(3) == [2, 3]


def test_section_order_warning():
    exp_first = TEMPLATE.replace(r"\section{EDUCATION}", r"\section{XEDU}").replace(
        r"\section{EXPERIENCE}", r"\section{EDUCATION}").replace(r"\section{XEDU}", r"\section{EXPERIENCE}")
    assert resume.section_order_warning(TEMPLATE, "fresher") is None
    assert resume.section_order_warning(TEMPLATE, None) is None
    assert "EXPERIENCE usually comes before" in resume.section_order_warning(TEMPLATE, "senior")
    assert resume.section_order_warning(exp_first, "mid") is None
    assert "EDUCATION usually comes before" in resume.section_order_warning(exp_first, "fresher")


# ---------------------------------------------------------------- builds at 1, 2 and 3 pages (tectonic)
def doc(*extra_fills: float) -> str:
    """The template plus one page per value, each with a line of text that far down the text area."""
    pages = "".join(f"\\newpage\\vspace*{{{f}\\textheight}}\nFiller line {i}.\n"
                    for i, f in enumerate(extra_fills, 2))
    return TEMPLATE.replace(r"\end{document}", pages + r"\end{document}")


def setup(home, master: str, pages: int | None, years: float | None = None):
    f = yaml.safe_load((paths.TEMPLATES / "facts.example.yaml").read_text())
    f["resume"] = {"pages": pages}
    (home / "facts.yaml").write_text(yaml.safe_dump(f))
    (home / "targets.yaml").write_text(yaml.safe_dump({"profile": {"years_experience": years, "level": None}}))
    (home / "resume").mkdir(exist_ok=True)
    (home / "resume" / "master.tex").write_text(master)
    d = home / "jobs" / JOB
    d.mkdir(parents=True, exist_ok=True)
    return d


def build(d, tex: str, **kw) -> str:
    (d / "resume.tex").write_text(tex)
    return resume.build_job(JOB, **kw)


@needs_tectonic
def test_fill_is_measured_from_the_pdf(home):
    d = setup(home, doc(0.6, 0.2), pages=3)
    build(d, doc(0.6, 0.2))
    pdf = d / "Resume_DRAFT_3pages.pdf"
    assert resume.pdf_pages(pdf) == 3
    assert 0.1 < resume.last_page_fill(pdf) < 0.4
    build(d, doc(0.6))
    assert 0.5 < resume.last_page_fill(d / "Resume_DRAFT_2pages.pdf") < 0.8


@needs_tectonic
def test_build_one_page(home):
    d = setup(home, doc(0.6), pages=1)
    assert "(1 page)" in build(d, TEMPLATE)                 # a short single page is fine
    out = build(d, doc(0.6))
    assert "ERROR Resume is 2 pages. It must be exactly 1 page" in out and "Build FAILED" in out
    assert "no fallback below 1 page" in build(d, TEMPLATE, fallback=True).lower()
    assert not (d / "Resume.pdf").exists()


@needs_tectonic
def test_build_two_pages_with_level_default_and_fallback(home):
    d = setup(home, doc(0.6), pages=None, years=8)           # senior -> 2 pages by default
    out = build(d, doc(0.6))
    assert "(2 pages)" in out and "Built" in out and "FALLBACK" not in out
    assert (d / "Resume.pdf").exists()

    out = build(d, doc(0.15))
    assert "last page is only" in out and "Build FAILED" in out
    assert not (d / "Resume.pdf").exists() and (d / "Resume_DRAFT_2pages.pdf").exists()

    out = build(d, TEMPLATE)                                 # too short, no fallback asked
    assert "must be 2" in out and "fallback=true" in out and "Build FAILED" in out
    out = build(d, TEMPLATE, fallback=True)
    assert "(1 page)" in out and "FALLBACK: 1 page instead of the target 2" in out
    assert (d / "Resume.pdf").exists() and not list(d.glob("*DRAFT*"))


@needs_tectonic
def test_build_three_pages(home):
    d = setup(home, doc(1.0, 0.6, 0.6), pages=3)
    assert "(3 pages)" in build(d, doc(0.6, 0.6))
    assert "Resume is 4 pages" in build(d, doc(0.6, 0.6, 0.6))
    assert "must be 3" in build(d, doc(0.6))
    out = build(d, doc(0.6), fallback=True)
    assert "(2 pages)" in out and "FALLBACK: 2 pages instead of the target 3" in out
    assert "last page is only" in build(d, doc(0.6, 0.15))


# ---------------------------------------------------------------- the gate counts pages again
@needs_tectonic
def test_stage_and_submit_follow_resume_pages(home):
    d = setup(home, doc(0.6), pages=2)
    assert "(2 pages)" in build(d, doc(0.6))
    f = yaml.safe_load((home / "facts.yaml").read_text())
    f["apply_policy"]["auto_submit"] = True
    (home / "facts.yaml").write_text(yaml.safe_dump(f))
    tracker.append_new([make_row(JOB, verdict="apply", fit_score="80", status="prepared")])
    (home / "upload").mkdir()
    assert gate.stage_upload(JOB).startswith("Staged")
    assert gate.submit_check(JOB).startswith("OK")

    # The same 2-page PDF is refused once the target is 1 page.
    f["resume"]["pages"] = 1
    (home / "facts.yaml").write_text(yaml.safe_dump(f))
    assert "exactly 1 page" in gate.submit_check(JOB)
    assert "exactly 1 page" in gate.stage_upload(JOB)

    # A 1-page fallback is accepted for a 2-page target; a sparse 2-page one is not.
    f["resume"]["pages"] = 2
    (home / "facts.yaml").write_text(yaml.safe_dump(f))
    assert "FALLBACK" in build(d, TEMPLATE, fallback=True)
    assert gate.stage_upload(JOB).startswith("Staged")
    build(d, doc(0.15))
    sparse = d / "Resume_DRAFT_2pages.pdf"
    sparse.replace(d / "Resume.pdf")
    later = time.time() + 5
    os.utime(d / "Resume.pdf", (later, later))
    out = gate.stage_upload(JOB)
    assert out.startswith("ERROR") and "last page is only" in out
