from __future__ import annotations

import yaml

from job_pilot import fetch, paths, resume


def test_targets_template_parses_and_filters():
    cfg = yaml.safe_load((paths.TEMPLATES / "targets.example.yaml").read_text())
    assert all({"name", "ats", "slug"} <= set(c) for c in cfg["companies"])
    assert all(c["ats"] in fetch.FETCHERS for c in cfg["companies"])
    keep = fetch.make_filter(cfg)
    assert keep({"title": "Software Engineer", "location": "Austin, TX", "location_blob": "Austin, TX", "remote": False})
    assert not keep({"title": "Senior Software Engineer", "location": "Austin", "location_blob": "Austin", "remote": False})


def test_resume_template_links_are_visible():
    tex = (paths.TEMPLATES / "resume_template.tex").read_text()
    preamble = resume.strip_comments(tex).split(r"\begin{document}")[0]
    assert "hidelinks" not in preamble and "colorlinks=true" in preamble
    assert r"{\small link}" not in tex      # no URL hidden on a tiny "link" word
