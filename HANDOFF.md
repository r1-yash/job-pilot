# HANDOFF

Where job-pilot stands, for the next person (or session) picking it up. Last updated 2026-12-14.

## State

- `main` at https://github.com/r1-yash/job-pilot is the release candidate for v0.1.1. The version in `plugin.json`, `pyproject.toml` and `job_pilot.__version__` is 0.1.1. v0.1.0 was never tagged. There is no git tag or GitHub release yet.
- 132 server tests pass (`cd server && uv run pytest`), locally and in CI on Python 3.10 and 3.13, with tectonic, so no test is skipped.
- `claude plugin validate ./` passes with two warnings: no plugin icon, and the root `CLAUDE.md` isn't loaded as plugin context (it's a developer file).
- `scripts/check_personal_data.py` is clean.
- Workflow: commit on `main` by topic, run the tests and the scan, push directly. No pull requests.

## Done

**Packaging**
- Plugin manifest and marketplace: `.claude-plugin/`.
- The required `userConfig.job_pilot_home` sets the data folder.

**Find** (`fetch.py`)
- Greenhouse, Lever, Ashby, SmartRecruiters, Workable and Workday public APIs. No LinkedIn.
- Title and location filters come from `targets.yaml` (`home_country`, `home_locations`, `any_location`, remote).
- Every `jd.md` gets a marker: the text below it is untrusted third-party data.

**Triage** (skill only, by design)
- Rubric with hard blockers and a 0–100 fit score. Verdicts go to the tracker via `tracker_set`.
- Tracker CSV with file locking and atomic writes, safe for parallel subagents (`tracker.py`).

**Resume** (`resume.py`)
- `extract_resume_text` reads PDF, DOCX and `.tex`. For PDF and DOCX it lists every hyperlink with the text it sits on (pypdf link annotations; python-docx hyperlinks). The Read tool doesn't show PDF link targets, so `init` takes URLs from this tool. One unreadable link is skipped without losing the rest.
- `facts.yaml` holds links in `profile`, `experience[].url` and `projects[].url`.
- The master resume may be longer than one page, for more content only. It holds everything. `build_resume(master=True)` drafts it; it is saved as `resume/master.tex` only after the user approves. A master whose EXPERIENCE jobs aren't written as `\entry` is refused, and so is one that lacks a section named in `resume_keep_entries` or `resume_protected_sections` (an exact title, or exactly one alias such as WORK EXPERIENCE). The fact-checker reports the same as an error instead of skipping the check.
- `build_resume(master=True)` also checks the PDF: every `facts.yaml` URL must be a link in it (an ERROR refuses approval), and it warns on a link only on a tiny or generic word, on `hidelinks`, and on more pages than `resume_source` (the resume `init` started from). The template uses blue `colorlinks` and links each project's name.
- Fact-checker (`check_against_master`): a tailored resume may reorder, drop and lightly reword. It may not add numbers, skills, links, bullets or claim words, change the header or EDUCATION, or drop or change a job's `\entry` (`resume_keep_entries`, default EXPERIENCE). Whole projects may be dropped.
- One page is enforced in code three times. Page counts are read from the PDF itself with pypdf.
  - `build_resume` writes `<Name>_Resume.pdf` only for a one-page build. Otherwise it reports the build failed and leaves `<Name>_Resume_DRAFT_<n>pages.pdf`.
  - `stage_upload` counts the pages again and refuses anything but one page.
  - `submit_check` counts the pages of the file in `upload/` and blocks anything but one page.

**Apply** (`gate.py` + skill)
- `stage_upload` empties `upload/` and copies in just this job's re-checked, one-page PDF. pilotfish can upload only from that folder.
- `submit_check` enforces `apply_policy` (auto_submit, verdict, status, daily cap, hold list, not already submitted) and the upload folder.
- `submit_next` picks the next eligible job; `submit_log` writes each submission once.

**Setup**
- `init_workspace` creates the data folder from `templates/`.
- `doctor` checks tools, the data folder, the upload folder, the profile, targets and the tracker.

**Skill** (`skills/job-search/SKILL.md`)
- Modes: init, doctor, find, triage, status, prepare, apply and run.
- Hard rules 1–7.
- `init` asks whether the user wants auto-submit on or off. Claude changes that setting only when the user asks.

**CI** (`.github/workflows/ci.yml`)
- Runs on pushes and pull requests to `main`.
- Server tests on Python 3.10 and 3.13, with tectonic installed (`wtfjoke/setup-tectonic`). `JOB_PILOT_REQUIRE_TECTONIC=1` makes the PDF build tests fail instead of skip if tectonic is missing.
- `claude plugin validate ./`.
- The personal-data scan is not in CI, because the denylist is local by design.

**Docs**
- README: CI badge, status, quick start, commands, data layout, guardrails, how memory works, auto-submit, why pilotfish, known limitations, developer notes.

## Known gaps

- **Never tested as a stranger would install it.** Nobody has run `/plugin marketplace add r1-yash/job-pilot` on a clean machine and gone through `init` → `doctor` → `find` → `triage` → `prepare` → `apply`.
- **PDF link reading** is tested only on PDFs made by tectonic and pypdf. Resumes exported from Word, Google Docs or Canva may place links differently.
- **`auto_submit` can't be code-enforced against an edit to `facts.yaml`.** The skill forbids Claude from turning it on, but the setting is a plain file.
- **Three submit checks are enforced only by the skill**, not code:
  1. Every required field was answered from facts.
  2. No CAPTCHA, login or account creation appeared.
  3. A confirmation page appeared after submit.
- **Skill-only master check:** comparing the master's look with the user's original (layout, link styling, entry order). The code checks only page count, links and section titles.
- **Skill-only resume rules:** setting a job to `prepared` only after a one-page build (the stage and submit checks back this up), and keeping at least one bullet per job.
- **Native Windows is untested** (npx and pilotfish). The README recommends WSL.
- **pilotfish needs a restart after `init`.** It refuses to start until `upload/` exists, so after `init` the user must reconnect it in `/mcp` or restart Claude Code.
- **Workday** fetching depends on each tenant's search endpoint and facets. Some tenants may need their own search terms. Workday applications usually need an account, so `apply` stops there.
- **CI's tectonic cache doesn't save.** `~/.cache/Tectonic` isn't where tectonic writes on the runner, so each run downloads about 43 MB again (about a minute). Harmless. Fix if wanted: set `TECTONIC_CACHE_DIR: ${{ runner.temp }}/tectonic-cache` on the job and cache that path (tectonic 0.17 honors it; checked locally).
- **`check_personal_data.py` crashes on non-UTF-8 diff text.** `.gitattributes` marks `*.pdf` binary, which covers the PDF fixtures; other binary types would need the same.
- **README "Results from the author's own use"** comes from the author's private setup and can't be checked from this repo.

## Decided, not doing

- **Claude in Chrome as the browser.** It can upload any readable file, so the guarantee that only this job's PDF can be uploaded would become a rule in the skill instead of a limit in code. We keep pilotfish. A draft plan exists if this is revisited: make it an opt-in `apply_policy.browser` setting.

## Next steps to v0.1.1, in order

1. **Fresh-install run-through** on a clean machine or user account: install from GitHub, then `init` with real resumes (PDF from Word or Google Docs, and DOCX) → `doctor` → `find` → `triage` → `prepare` → `apply` with auto-submit off. Fix what breaks.
2. **README demo:** a short GIF or screenshots of triage output, a tailored PDF and a filled form.
3. **Plugin icon:** a square PNG at `.claude-plugin/icon.png` (512–2048 px).
4. **Tag `v0.1.1`** and publish a GitHub release with short notes.

Later: more ATS boards (iCIMS, Recruitee), the CI cache fix, native Windows.
