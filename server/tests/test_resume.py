from __future__ import annotations

import json
import os
import re
import shutil

from pathlib import Path

import pytest
import yaml

from job_pilot import paths, resume, versions

MASTER = (paths.TEMPLATES / "resume_template.tex").read_text()
FIXTURES = Path(__file__).parent / "fixtures"
# CI sets JOB_PILOT_REQUIRE_TECTONIC=1 so these tests fail there instead of being skipped.
if os.environ.get("JOB_PILOT_REQUIRE_TECTONIC") and not shutil.which("tectonic"):
    raise RuntimeError("JOB_PILOT_REQUIRE_TECTONIC is set but tectonic is not on PATH")
needs_tectonic = pytest.mark.skipif(not shutil.which("tectonic"), reason="tectonic not installed")

EXP_B1 = r"\item Built a REST API in Python and FastAPI that serves 12 internal dashboards."
EXP_B2 = r"\item Cut the nightly data job from 40 minutes to 9 minutes by batching database writes."
PROJ_B1 = r"\item Wrote a command-line tool in Go that syncs local notes to a self-hosted server."
PROJ_B2 = r"\item Added end-to-end tests with 85\% line coverage."


def sec(tex: str, name: str) -> str:
    tex = tex[tex.index(r"\begin{document}"):]
    m = re.search(rf"\\section\{{{name}\}}.*?(?=\\section\{{|\\end\{{document\}})", tex, re.S)
    return m.group(0)


def chk(tailored: str, facts: dict | None = None) -> resume.CheckResult:
    return resume.check(MASTER, tailored, resume.facts_dump(facts), ["EDUCATION"])


def test_master_against_itself_passes():
    r = chk(MASTER)
    assert r.ok and not r.warnings


def test_pure_reorder_passes():
    t = MASTER
    exp, proj = sec(t, "EXPERIENCE"), sec(t, "PROJECTS")
    t = t.replace(exp, "@@E@@").replace(proj, exp).replace("@@E@@", proj)        # swap sections
    t = t.replace(EXP_B1, "@@1@@").replace(EXP_B2, EXP_B1).replace("@@1@@", EXP_B2)  # swap bullets
    t = t.replace("Python, Go, SQL", "SQL, Go, Python")                            # reorder skills
    assert t != MASTER
    r = chk(t)
    assert r.ok, r.errors
    assert not r.warnings


def test_dropping_a_bullet_passes():
    r = chk(MASTER.replace(PROJ_B2, ""))
    assert r.ok, r.errors


def test_layout_change_in_preamble_passes():
    r = chk(MASTER.replace("margin=0.6in", "margin=0.5in"))
    assert r.ok, r.errors


def test_rejects_new_number():
    r = chk(MASTER.replace("12 internal dashboards", "15 internal dashboards"))
    assert any("Number '15'" in e for e in r.errors)


def test_rejects_new_term():
    r = chk(MASTER.replace("Git, Docker, PostgreSQL", "Git, Docker, Kubernetes, PostgreSQL"))
    assert any("Term 'Kubernetes'" in e for e in r.errors)


def test_new_term_allowed_when_in_facts():
    r = chk(MASTER.replace("Git, Docker, PostgreSQL", "Git, Docker, Kubernetes, PostgreSQL"),
            facts={"notes": ["Used Kubernetes for a class project (confirmed 2026-01-15)"]})
    assert r.ok, r.errors


def test_not_skills_never_widen_the_vocabulary():
    facts = {"not_skills": ["Kubernetes"], "target_levels": ["senior"], "not_roles": ["lead"],
             "apply_policy": {"daily_submit_cap": 77}, "max_years_required": 3}
    t = MASTER.replace("Git, Docker, PostgreSQL", "Git, Docker, Kubernetes, PostgreSQL")
    t = t.replace(r"\item Built a REST API", r"\item As a senior engineer, built a REST API")
    t = t.replace("12 internal dashboards", "77 internal dashboards")
    r = resume.check_against_master(MASTER, t, facts)
    assert any("not_skills" in e and "Kubernetes" in e for e in r.errors)
    assert any("Claim word 'senior'" in e for e in r.errors)
    assert any("Number '77'" in e for e in r.errors)


def test_not_skills_whole_word_only():
    facts = {"not_skills": ["Java"]}
    t = MASTER.replace("Python, Go, SQL", "Python, Go, SQL, JavaScript")
    r = resume.check_against_master(MASTER, t, {**facts, "skills": {"languages": ["JavaScript"]}})
    assert r.ok, r.errors


def test_not_skill_already_in_master_is_a_warning():
    r = resume.check_against_master(MASTER, MASTER, {"not_skills": ["Docker"]})
    assert r.ok and any("not_skills" in w for w in r.warnings)


def test_notes_do_widen_the_vocabulary():
    t = MASTER.replace("Git, Docker, PostgreSQL", "Git, Docker, Redis, PostgreSQL")
    assert not resume.check_against_master(MASTER, t, {}).ok
    assert resume.check_against_master(MASTER, t, {"notes": ["Used Redis at Example Corp (confirmed 2026-01-15)"]}).ok


def test_rejects_claim_word():
    r = chk(MASTER.replace(r"\item Built a REST API", r"\item Led a team that built a REST API"))
    assert any("Claim word 'Led'" in e for e in r.errors)


@pytest.mark.parametrize("word", ["managed", "million", "improved", "award"])
def test_rejects_other_claim_words(word):
    r = chk(MASTER.replace("by batching database writes", f"by batching database writes ({word})"))
    assert any(f"Claim word '{word}'" in e for e in r.errors)


def test_rejects_extra_bullet():
    r = chk(MASTER.replace(PROJ_B1, PROJ_B1 + "\n  " + PROJ_B1))
    assert any("bullets" in e and "never added" in e for e in r.errors)


def test_rejects_moved_number():
    # 85 exists in the master, but not in this bullet.
    r = chk(MASTER.replace("syncs local notes to a self-hosted server.",
                           "syncs local notes to a self-hosted server with 85\\% coverage."))
    assert any("not in the matching master bullet" in e for e in r.errors)


def test_rejects_new_url():
    r = chk(MASTER.replace("https://github.com/your-handle/sample-project", "https://example.org/other"))
    assert any("New URL" in e for e in r.errors)


def test_rejects_header_change():
    r = chk(MASTER.replace("+1 555 0100", "+1 555 0199"))
    assert any("Header" in e for e in r.errors)


def test_rejects_education_change():
    r = chk(MASTER.replace("GPA: 3.7/4.0", "GPA: 3.7/4.0, Dean's list"))
    assert any("EDUCATION" in e for e in r.errors)


def test_rejects_missing_education():
    r = chk(MASTER.replace(sec(MASTER, "EDUCATION"), ""))
    assert any("EDUCATION" in e for e in r.errors)


def test_new_lowercase_wording_is_a_warning():
    r = chk(MASTER.replace("syncs local notes", "mirrors local notes"))
    assert r.ok, r.errors
    assert r.warnings and "mirrors" in r.warnings[0]


# ---------------------------------------------------------------- jobs stay, bullets and projects may go
JOB_A = r"\entry{Software Engineering Intern}{Jun 2025 -- Aug 2025}{\href{https://example.com}{Example Corp}}{City, Country}"
JOB_B = r"\entry{Data Intern}{Jan 2025 -- May 2025}{Sample Labs}{City, Country}"
TWO_JOBS = MASTER.replace(r"\section{PROJECTS}", JOB_B + "\n\\begin{itemize}\n  \\item Cleaned survey data in SQL.\n"
                          "\\end{itemize}\n\n\\section{PROJECTS}")


def test_template_job_entry_is_found():
    assert resume.entries(resume.section(MASTER, "EXPERIENCE")) == [
        "Software Engineering Intern | Jun 2025 -- Aug 2025 | \\href{https://example.com}{Example Corp} | City, Country"]


def test_dropping_a_job_is_an_error():
    assert JOB_B in TWO_JOBS
    r = resume.check(TWO_JOBS, TWO_JOBS.replace(JOB_B, ""))
    assert any("EXPERIENCE entry" in e and "Data Intern" in e for e in r.errors)


def test_changing_a_job_entry_is_an_error():
    r = resume.check(TWO_JOBS, TWO_JOBS.replace("Data Intern", "Data Engineer"))
    assert any("EXPERIENCE entry" in e for e in r.errors)


def test_reordering_jobs_and_dropping_their_bullets_is_ok():
    block_b = JOB_B + "\n\\begin{itemize}\n  \\item Cleaned survey data in SQL.\n\\end{itemize}\n"
    t = TWO_JOBS.replace(block_b, "").replace(r"\section{EXPERIENCE}", "\\section{EXPERIENCE}\n" + JOB_B + "\n")
    t = t.replace(EXP_B2, "")
    r = resume.check(TWO_JOBS, t)
    assert r.ok, r.errors


def test_dropping_a_whole_project_is_ok():
    start = MASTER.index(r"\projhead{Sample Project}")
    end = MASTER.index(r"\end{itemize}", start) + len(r"\end{itemize}")
    r = resume.check(MASTER, MASTER[:start] + MASTER[end:])
    assert r.ok, r.errors


def test_master_without_job_entries_is_refused():
    no_entry = MASTER.replace(JOB_A, r"\textbf{Software Engineering Intern}, Example Corp")
    assert any("EXPERIENCE section has no" in e for e in resume.validate_master_source(no_entry))
    assert resume.validate_master_source(MASTER) == []
    assert resume.validate_master_source(no_entry, keep=[]) == []


def test_pdf_link_reader_skips_a_broken_annotation():
    assert resume._pdf_link({"/Subtype": "/Link", "/A": {"/URI": "https://example.com"}, "/Rect": [0, 0, 1, 1]},
                            []) == [("", "https://example.com", "")]
    assert resume._pdf_link({"/Subtype": "/Widget"}, []) == []
    with pytest.raises(Exception):
        resume._pdf_link({"/Subtype": "/Link", "/A": {"/URI": "https://example.com"}}, [])   # no /Rect


def test_keep_entries_setting_from_facts():
    facts = {"resume_keep_entries": []}
    r = resume.check_against_master(TWO_JOBS, TWO_JOBS.replace(JOB_B, ""), facts)
    assert not any("EXPERIENCE entry" in e for e in r.errors)



def test_keep_entries_alias_work_experience():
    """The default [EXPERIENCE] setting still guards a master titled WORK EXPERIENCE."""
    master = TWO_JOBS.replace(r"\section{EXPERIENCE}", r"\section{WORK EXPERIENCE}")
    assert resume.validate_master_source(master) == []
    r = resume.check(master, master.replace(JOB_B, ""))
    assert any("WORK EXPERIENCE entry" in e and "Data Intern" in e for e in r.errors)
    assert resume.check(master, master).ok


def test_protected_alias_academics():
    master = MASTER.replace(r"\section{EDUCATION}", r"\section{Academics}")
    r = resume.check(master, master.replace("GPA: 3.7/4.0", "GPA: 3.9/4.0"))
    assert any("Academics section differs" in e for e in r.errors)


def test_keep_section_missing_is_error():
    master = MASTER.replace(r"\section{EXPERIENCE}", r"\section{JOBS}")
    errs = resume.validate_master_source(master)
    assert any("resume_keep_entries" in e and "no such section" in e and "JOBS" in e for e in errs)
    assert resume.validate_master_source(master, keep=["JOBS"]) == []
    assert resume.validate_master_source(master, keep=[]) == []
    # the check of a tailored copy says so too, instead of skipping the keep-every-job rule
    r = resume.check(master, master)
    assert any("resume_keep_entries" in e and "no such section" in e for e in r.errors)


def test_protected_section_missing_is_error():
    master = MASTER.replace(r"\section{EDUCATION}", r"\section{STUDIES}")
    assert any("resume_protected_sections" in e for e in resume.validate_master_source(master))
    assert any("resume_protected_sections" in e for e in resume.check(master, master).errors)
    assert resume.check(master, master, protected=["STUDIES"]).ok


def test_two_alias_sections_are_ambiguous():
    master = MASTER.replace(r"\section{EXPERIENCE}", r"\section{WORK EXPERIENCE}").replace(
        r"\section{PROJECTS}", "\\section{INTERNSHIPS}\n" + JOB_B + "\n\\section{PROJECTS}")
    errs = resume.validate_master_source(master)
    assert any("could be any of" in e and "WORK EXPERIENCE" in e and "INTERNSHIPS" in e for e in errs)
    assert resume.validate_master_source(master, keep=["WORK EXPERIENCE", "INTERNSHIPS"]) == []



def test_fact_urls_and_normalizing():
    facts = {"profile": {"github": "github.com/your-handle", "email": "you@example.com", "name": "Your Name"},
             "projects": [{"name": "Node.js tool", "url": None, "stack": ["Node.js"],
                           "inline_links": ["https://example.com/demo"],
                           "bullets": ["See https://example.com/paper."]}],
             "coding_profiles": {"leetcode": "leetcode.com/u/your-handle"},
             "notes": ["Blog at https://example.com/blog (confirmed 2026-01-15)"]}
    assert resume.fact_urls(facts) == ["github.com/your-handle", "https://example.com/demo",
                                       "https://example.com/paper", "leetcode.com/u/your-handle"]
    # names that merely look like domains are not URLs
    facts = {"projects": [{"inline_links": [{"text": "Vue.js", "url": "https://example.com/vue-demo"},
                                            {"text": "Socket.IO", "url": "example.com/socket"}],
                           "links": ["Next.js", "example.com/docs"]}],
             "coding_profiles": {"leetcode": {"username": "your.handle", "url": "leetcode.com/u/your-handle"},
                                 "codeforces": "your.handle"},
             "profile": {"website": "example.com", "headline": "Builds with ASP.NET"}}
    assert sorted(resume.fact_urls(facts)) == sorted(["https://example.com/vue-demo", "example.com/socket",
                                                      "example.com/docs", "leetcode.com/u/your-handle",
                                                      "example.com"])
    assert resume.norm_url("https://www.GitHub.com/your-handle/") == resume.norm_url("github.com/your-handle")


def test_link_report():
    facts = {"profile": {"github": "github.com/your-handle"},
             "projects": [{"url": "https://github.com/your-handle/sample-project"}]}
    links = [("github.com/your-handle", "https://github.com/your-handle", ""),
             ("link", "https://github.com/your-handle/sample-project", "")]
    errors, warnings, table = resume.link_report(facts, links, MASTER)
    assert errors == [] and len(warnings) == 1 and "sits only on \"link\"" in warnings[0]
    assert '  "link" -> https://github.com/your-handle/sample-project' in table
    # the same URL also on a project name: visible enough
    errors, warnings, _ = resume.link_report(facts, links + [("Sample Project", links[1][1], "")], MASTER)
    assert warnings == []
    errors, warnings, _ = resume.link_report(facts, links[:1], MASTER.replace("{hyperref}", "[hidelinks]{hyperref}"))
    assert len(errors) == 1 and "sample-project" in errors[0]
    assert any("hidelinks" in w for w in warnings)


# ---------------------------------------------------------------- build (needs tectonic)
def write_facts(home, **kw):
    f = yaml.safe_load((paths.TEMPLATES / "facts.example.yaml").read_text())
    f.update(kw)
    (home / "facts.yaml").write_text(yaml.safe_dump(f))


@needs_tectonic
def test_build_master_requires_approval_then_saves(home):
    write_facts(home)
    (home / "resume").mkdir()
    draft = home / "resume" / resume.DRAFT_NAME
    draft.write_text(MASTER)
    out = resume.build_master()
    assert "(1 page)" in out and "approve" in out
    assert not (home / "resume" / "master.tex").exists()

    out = resume.build_master(approved=True)
    assert "Saved as master" in out
    assert (home / "resume" / "master.tex").read_text() == MASTER
    assert not draft.exists()

    # a second approved draft keeps a backup of the first master
    draft.write_text(MASTER.replace("GPA: 3.7/4.0", "GPA: 3.8/4.0"))
    out = resume.build_master(approved=True)
    assert "kept as" in out
    assert list((home / "resume").glob("master.*.bak.tex"))


@needs_tectonic
def test_build_master_accepts_a_longer_master(home):
    write_facts(home)
    (home / "resume").mkdir()
    long = MASTER.replace(r"\end{document}", "\\newpage\\mbox{}\n\\end{document}")
    (home / "resume" / resume.DRAFT_NAME).write_text(long)
    out = resume.build_master()
    assert "(2 pages)" in out and "approve" in out and "That's fine" not in out
    assert "Compare it with the user's original resume" in out and "resume_source" in out
    assert not (home / "resume" / "master.tex").exists()     # still needs the user's approval
    assert "Saved as master" in resume.build_master(approved=True)
    assert (home / "resume" / "master.tex").read_text() == long



@needs_tectonic
def test_master_page_regression(home):
    """A 1-page source that became a 2-page master is a layout problem, and the build says so."""
    write_facts(home, resume_source=str(FIXTURES / "links.pdf"))     # a 1-page PDF
    (home / "resume").mkdir()
    long = MASTER.replace(r"\end{document}", "\\newpage\\mbox{}\n\\end{document}")
    (home / "resume" / resume.DRAFT_NAME).write_text(long)
    out = resume.build_master()
    assert "WARN  The master is 2 pages but the source resume was 1" in out
    assert "That's fine" not in out and "approve" in out


@needs_tectonic
def test_template_with_example_facts_has_no_link_errors(home):
    write_facts(home)
    (home / "resume").mkdir()
    (home / "resume" / resume.DRAFT_NAME).write_text(MASTER)
    out = resume.build_master()
    assert "ERROR" not in out and "WARN" not in out, out
    assert '"Sample Project" -> https://github.com/your-handle/sample-project' in out


@needs_tectonic
def test_master_link_check(home):
    f = yaml.safe_load((paths.TEMPLATES / "facts.example.yaml").read_text())
    f["projects"][0]["url"] = "https://github.com/your-handle/other-project"
    (home / "facts.yaml").write_text(yaml.safe_dump(f))
    (home / "resume").mkdir()
    draft = home / "resume" / resume.DRAFT_NAME
    draft.write_text(MASTER)
    out = resume.build_master()
    assert "ERROR facts.yaml URL https://github.com/your-handle/other-project is not a link" in out
    assert "Don't show this draft" in out
    out = resume.build_master(approved=True)
    assert "Not saved as the master" in out and not (home / "resume" / "master.tex").exists()

    # the URL is there now, but only on the word "link"
    draft.write_text(MASTER.replace(r"\section{SKILLS}",
                                    "\\href{https://github.com/your-handle/other-project}{link}\n\\section{SKILLS}"))
    out = resume.build_master()
    assert "ERROR" not in out
    assert "WARN  The link to github.com/your-handle/other-project sits only on \"link\"" in out


@needs_tectonic
def test_build_job_end_to_end(home):
    write_facts(home)
    (home / "resume").mkdir()
    (home / "resume" / "master.tex").write_text(MASTER)
    jd = home / "jobs" / "examplecorp__1"
    jd.mkdir(parents=True)
    (jd / "resume.tex").write_text(MASTER.replace(PROJ_B2, ""))
    out = resume.build_job("examplecorp__1")
    assert "Fact-check passed" in out and "(1 page)" in out
    assert (jd / "Your_Name_Resume.pdf").exists() is False   # placeholder name -> generic file name
    assert (jd / "Resume.pdf").exists()
    built = json.loads((jd / "versions.json").read_text())["built"]
    assert built == {"pdf": versions.digest(jd / "Resume.pdf"), "master": versions.digest(home / "resume" / "master.tex")}

    (jd / "resume.tex").write_text(MASTER.replace("12 internal", "120 internal"))
    out = resume.build_job("examplecorp__1")
    assert "FAILED" in out and "No PDF built" in out


@needs_tectonic
def test_build_job_over_one_page_fails_without_final_pdf(home):
    write_facts(home)
    (home / "resume").mkdir()
    (home / "resume" / "master.tex").write_text(MASTER)
    jd = home / "jobs" / "examplecorp__1"
    jd.mkdir(parents=True)
    (jd / "resume.tex").write_text(MASTER)
    assert "(1 page)" in resume.build_job("examplecorp__1")
    assert (jd / "Resume.pdf").exists()

    # Same content plus a forced second page: passes the fact-check, fails the page rule.
    (jd / "resume.tex").write_text(MASTER.replace(r"\end{document}", "\\newpage\\mbox{}\n\\end{document}"))
    out = resume.build_job("examplecorp__1")
    assert "Fact-check passed" in out
    assert "ERROR Resume is 2 pages" in out and "Build FAILED" in out and "Do not mark the job prepared" in out
    assert not (jd / "Resume.pdf").exists()            # the earlier good PDF is removed too
    assert (jd / "Resume_DRAFT_2pages.pdf").exists()
    assert resume.pdf_pages(jd / "Resume_DRAFT_2pages.pdf") == 2
    assert not list(jd.glob("*Resume.pdf"))            # the gate's fallback glob can't pick the draft

    # Fixing it builds the final PDF again and clears the draft.
    (jd / "resume.tex").write_text(MASTER)
    assert "(1 page)" in resume.build_job("examplecorp__1")
    assert (jd / "Resume.pdf").exists() and not list(jd.glob("*DRAFT*"))


def test_build_job_without_master(home):
    write_facts(home)
    assert "init" in resume.build_job("examplecorp__1")


# ---------------------------------------------------------------- extraction
def test_extract_docx(home):
    import docx

    d = docx.Document()
    d.add_heading("Experience", level=1)
    d.add_paragraph("Built a thing", style="List Bullet")
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Python", "Go"
    p = home / "cv.docx"
    d.save(p)
    out = resume.extract_text(str(p))
    assert "## Experience" in out and "- Built a thing" in out and "Python | Go" in out


def test_extract_docx_pairs_links_with_their_text(home):
    import docx
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    d = docx.Document()
    para = d.add_paragraph("Sample Project | ")
    rid = d.part.relate_to("https://github.com/your-handle/sample-project", RT.HYPERLINK, is_external=True)
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), rid)
    run = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "GitHub"
    run.append(t)
    h.append(run)
    para._p.append(h)
    p = home / "cv.docx"
    d.save(p)
    out = resume.extract_text(str(p))
    assert '- "GitHub" -> https://github.com/your-handle/sample-project' in out
    assert 'on the line: "Sample Project | GitHub"' in out


def test_extract_pdf_pairs_hidden_links_with_their_text():
    out = resume.extract_text(str(FIXTURES / "links.pdf"))
    assert "Sample Project | link" in out and "Wrote a tool in Go." in out
    assert '- "link" -> https://github.com/your-handle/sample-project' in out
    assert 'on the line: "Sample Project | link"' in out


def test_extract_unreadable_pdf_points_to_read_tool(home):
    (home / "cv.pdf").write_bytes(b"%PDF-1.4")
    assert "Read tool" in resume.extract_text(str(home / "cv.pdf"))


def test_extract_tex_and_missing(home):
    (home / "cv.tex").write_text("hello")
    assert resume.extract_text("cv.tex") == "hello"
    assert resume.extract_text("nope.docx").startswith("ERROR")
