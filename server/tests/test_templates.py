from __future__ import annotations

import yaml

from job_pilot import fetch, paths


def test_targets_template_parses_and_filters():
    cfg = yaml.safe_load((paths.TEMPLATES / "targets.example.yaml").read_text())
    assert all({"name", "ats", "slug"} <= set(c) for c in cfg["companies"])
    assert all(c["ats"] in fetch.FETCHERS for c in cfg["companies"])
    keep = fetch.make_filter(cfg)
    assert keep({"title": "Software Engineer", "location": "Austin, TX", "location_blob": "Austin, TX", "remote": False})
    assert not keep({"title": "Senior Software Engineer", "location": "Austin", "location_blob": "Austin", "remote": False})
