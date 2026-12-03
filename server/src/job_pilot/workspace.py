"""Creating the data folder (init_workspace)."""
from __future__ import annotations

import shutil

from . import paths, tracker


def init_workspace() -> str:
    """Create the data folder and starter files. Never overwrites an existing file."""
    home = paths.home()
    created, kept = [], []
    upload = paths.upload_dir()
    upload_was_missing = not upload.is_dir()

    for d in (home, paths.jobs_dir(), paths.resume_dir(), upload):
        if not d.is_dir():
            d.mkdir(parents=True, exist_ok=True)
            created.append(f"{d}/")

    for src_name, dest in (("facts.example.yaml", paths.facts_path()),
                           ("targets.example.yaml", paths.targets_path())):
        if dest.exists():
            kept.append(str(dest))
        else:
            shutil.copyfile(paths.TEMPLATES / src_name, dest)
            created.append(str(dest))

    with tracker.locked(paths.tracker_path()):
        if not paths.tracker_path().exists():
            tracker.atomic_write_text(paths.tracker_path(), ",".join(tracker.FIELDS) + "\n")
            created.append(str(paths.tracker_path()))

    out = [f"Data folder: {home}"]
    if created:
        out.append("Created:\n  " + "\n  ".join(created))
    if kept:
        out.append("Already present (left untouched):\n  " + "\n  ".join(kept))
    out.append(f"Resume template: {paths.TEMPLATES / 'resume_template.tex'}")
    out.append(f"Write the converted resume to: {paths.resume_dir() / 'master.draft.tex'}")
    if upload_was_missing:
        out.append(
            f"\nACTION NEEDED: the browser upload folder {upload} was just created. The pilotfish "
            "MCP server refuses to start while it is missing, so it is probably not running yet. "
            "Ask the user to run /mcp and reconnect pilotfish (or restart Claude Code) once.")
    return "\n".join(out)
