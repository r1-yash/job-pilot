# HANDOFF

Where job-pilot stands, for the next person (or session) picking it up. Last updated 2026-12-14.

## State

- Version 0.1.0 is pushed to `main` at https://github.com/r1-yash/job-pilot.
- All server tests pass (`cd server && uv run pytest`, 111 tests).
- `scripts/check_personal_data.py` is clean.

## Done

**Packaging**
- Plugin manifest and marketplace: `.claude-plugin/`.
- The required `userConfig.job_pilot_home` sets the data folder.

**Server**
- Fetches jobs from Greenhouse, Lever, Ashby, SmartRecruiters, Workable and Workday.
- Location filtering is generalized through `targets.yaml` (`home_country`, `home_locations`, `any_location`, remote).
- Tracker CSV with file locking and atomic writes, safe for parallel subagents.
- Resume tools:
  - Builds resumes with tectonic. One page is enforced in code three times:
    - `build_resume` writes `<Name>_Resume.pdf` only for a one-page build. Otherwise it reports the build failed and leaves `<Name>_Resume_DRAFT_<n>pages.pdf`.
    - `stage_upload` counts the pages again and refuses anything but one page.
    - `submit_check` counts the pages of the file in `upload/` and blocks anything but one page.
  - Page counts are read from the PDF itself with pypdf.
  - Fact-checks a tailored resume against the master resume and `facts.yaml`. Every job (`\entry` in EXPERIENCE) must stay unchanged; bullets and whole projects may be dropped.
  - The master may be longer than one page. It holds everything; each tailored resume picks what fits one page for its job.
  - `build_resume(master=True)` drafts the master; it is only saved as `resume/master.tex` after the user approves.
  - `extract_resume_text` reads PDF, DOCX and `.tex`. For PDF and DOCX it lists every hyperlink with the text it sits on (pypdf link annotations; python-docx hyperlinks). The Read tool doesn't show PDF link targets, so `init` takes URLs from this tool.
- Submitting:
  - `stage_upload` empties `upload/` and copies in just this job's re-checked, one-page PDF.
  - `submit_check` and `submit_next` enforce `apply_policy`.
  - `submit_log` writes each submission once.
- `doctor` checks tools, the data folder, the upload folder, the profile, targets and the tracker.

**Skill**
- Modes: init, doctor, find, triage, status, prepare, apply and run.
- Hard rules 1–7.
- `init` asks whether the user wants auto-submit on or off. Claude changes that setting only when the user asks.

**CI**
- `.github/workflows/ci.yml` runs on pushes and pull requests to `main`.
- It runs the server tests on Python 3.10 and 3.13, with tectonic installed (`wtfjoke/setup-tectonic`, TeX bundle cached). `JOB_PILOT_REQUIRE_TECTONIC=1` makes the resume build tests fail instead of skip if tectonic is missing.
- It runs `claude plugin validate ./`.
- The personal-data scan is not in CI, because the denylist is local by design.

**Docs**
- README: quick start, commands, data layout, guardrails, how memory works, auto-submit, why pilotfish.

## Known gaps

- **`auto_submit` can't be code-enforced against an edit to `facts.yaml`.** The skill forbids Claude from turning it on, but the setting is a plain file.
- **Three submit checks are enforced only by the skill**, not code:
  1. Every required field was answered from facts.
  2. No CAPTCHA, login or account creation appeared.
  3. A confirmation page appeared after submit.
- **Marking a job `prepared` is the skill's step.** `build_resume` doesn't touch the tracker. The skill sets `prepared` only after a one-page build; the stage and submit checks back this up.
- **Native Windows is untested** (npx and pilotfish). The README recommends WSL.
- **pilotfish needs a restart after `init`.** It refuses to start until `upload/` exists, so after `init` the user must reconnect it in `/mcp` or restart Claude Code.
- **Workday** fetching depends on each tenant's search endpoint and facets. Some tenants may need their own search terms.

## Decided, not doing

- **Claude in Chrome as the browser.** It can upload any readable file, so the guarantee that only this job's PDF can be uploaded would become a rule in the skill instead of a limit in code. We keep pilotfish. A draft plan exists if this is revisited: make it an opt-in `apply_policy.browser` setting.

## Possible next steps

- Try a fresh install from GitHub on a clean machine and run `init` → `doctor` → `find` → `triage`.
- Add more ATS boards, for example iCIMS or Recruitee.
