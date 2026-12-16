# HANDOFF

Where job-pilot stands, for the next person (or session) picking it up. Last updated 2026-12-17.

## State

- `main` at https://github.com/r1-yash/job-pilot is at 0.7.0 (`plugin.json`, `pyproject.toml`, `uv.lock` and `job_pilot.__version__`). There is no git tag or GitHub release yet.
- 384 server tests pass locally (`cd server && uv run pytest`), with tectonic, so none is skipped. CI runs them on Python 3.10 and 3.13, and passed for 0.7.0, with the new check of the built page.
- **New in 0.7.0:** the whole dashboard is redesigned and rebuilt in React and Tailwind CSS (`web/`). What it can do, its API and its protections are the same.
- **New in 0.6.0:** the start asks terminal (default) or dashboard, and the welcome and setup screens were redesigned (replaced in 0.7.0).
- **New in 0.5.0:** one command to start, setup on the dashboard, offers to install missing tools, a default data folder, no restart, and a short README. How far it is tested is under [Start and setup](#start-and-setup-050).
- `claude plugin validate ./` passes with two warnings: no plugin icon, and the root `CLAUDE.md` isn't loaded as plugin context (it's a developer file).
- `scripts/check_personal_data.py` is clean.
- Workflow: commit on `main` by topic, run the tests and the scan, push directly. No pull requests.

## Done

**Packaging**
- Plugin manifest and marketplace: `.claude-plugin/`.
- `userConfig.job_pilot_home` sets the data folder (optional, default `~/job-pilot`).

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
- The master resume may be longer than a tailored one, for more content only. It holds everything. `build_resume(master=True)` drafts it; it is saved as `resume/master.tex` only after the user approves. A master whose EXPERIENCE jobs aren't written as `\entry` is refused, and so is one that lacks a section named in `resume_keep_entries` or `resume_protected_sections` (an exact title, or exactly one alias such as WORK EXPERIENCE). The fact-checker reports the same as an error instead of skipping the check.
- `build_resume(master=True)` also checks the PDF: every `facts.yaml` URL must be a link in it (an ERROR refuses approval), and it warns on a link only on a tiny or generic word, on `hidelinks`, and on more pages than `resume_source` (the resume `init` started from). The template uses blue `colorlinks` and links each project's name.
- Fact-checker (`check_against_master`): a tailored resume may reorder, drop and lightly reword. It may not add numbers, skills, links, bullets or claim words, change the header or EDUCATION, or drop or change a job's `\entry` (`resume_keep_entries`, default EXPERIENCE). Whole projects may be dropped.
- Experience level: `targets.yaml` `profile` holds `years_experience` and `level` (fresher under 2 years, mid under 6, senior; the user may override). It lives there rather than in `facts.yaml` `profile`, because that is fact-checker vocabulary and "senior" is a claim word. `config.experience_profile` and `config.target_pages` read it.
- Resume length: `facts.yaml` `resume.pages` (1-3), else the level default (1, 1, 2), else 1. Enforced in code three times, with page counts and last-page fill read from the PDF itself with pypdf (`resume.last_page_fill`: lowest text line within a text area from the top margin to a bottom margin of the same size).
  - `build_resume` writes `<Name>_Resume.pdf` only for exactly N pages with a last page at least 50% full (when N ≥ 2). `fallback=true` accepts N-1 instead, and prints `FALLBACK` so the skill tells the user. Otherwise it reports the build failed and leaves `<Name>_Resume_DRAFT_<n>pages.pdf`. The rules are the pure function `resume.page_fit`.
  - `stage_upload` counts the pages and fill again and accepts N or N-1 (`resume.allowed_pages`).
  - `submit_check` does the same for the file in `upload/`.
- Builds warn (don't block) when the section order doesn't match the level: EDUCATION first for a fresher, EXPERIENCE first otherwise.

**Apply** (`gate.py` + skill)
- `stage_upload` empties `upload/` and copies in just this job's re-checked PDF of the right length. pilotfish can upload only from that folder.
- `submit_check` enforces `apply_policy` (auto_submit, verdict, status, daily cap, hold list, not already submitted) and the upload folder.
- `submit_next` picks the next eligible job; `submit_log` writes each submission once.
- `submit_check` also blocks a job at a company applied to within `apply_policy.reapply_cooldown_days` (default 90 when the key is missing, `null` or 0 = off). Companies match by name, case and spacing ignored (`gate.recent_at_company`).
- `submit_log(company=, title=, url=)` without a `job_id` records an application made outside job-pilot: a tracker row `manual__<company>__<title>` with `ats=manual`, `status=submitted`, plus a log line. The skill's `status` mode asks about replies and sets `rejected`, `interview` or `offer`.

**Dashboard** (`dashboard.py`, `static/`, `web/`, `queue.py`, `answers.py`, `permission.py`, `usage.py`, `hooks/`)
- `open_dashboard` serves one page from a daemon thread in the MCP server, on 127.0.0.1 and a random port. The key travels in the URL fragment, then in a header. The tool also opens the page in the default browser (`dashboard.show`), unless an open page asked for data in the last 10 seconds.
- **Why the session works a queue:** the page never starts Claude. `queue_next` claims an entry; with none, the session waits on `queue.wake` with a background shell loop, which uses no tokens. `queue.wake` is removed only under the queue lock and only when nothing is queued, so an entry added just before the wait isn't missed.
- **One worker:** the session's server process holds `queue.worker.lock` until it exits. Two sessions would overwrite each other's resume in `upload/`. The lock also shows which entries a closed session left behind.
- **`clicked`:** set with state `submitting`, right before the click. From then on the page asks "was it sent?" and never offers a plain retry. `not_sent` clears it, only when the page visibly refused the form.
- **Company names:** `add_by_url` takes the name from `targets.yaml`, then the board, then the user. It never falls back to the slug, because the hold list and the cooldown match on the name. Both ignore case and spacing.
- **`answers.save`:** ruamel.yaml keeps comments; the result is read back with PyYAML and must differ only in that answer. Text is quoted, so "no" stays text.
- **History:** `tracker.update` and `append_new` add a line to `history.csv` when the status changes.
- **Tokens:** Claude Code logs each message once per content block with the same usage (2,372 repeated IDs in a local check, none differing), so each ID counts once. Subagent logs carry the parent's `sessionId`. A message belongs to the queue entry being worked, else to the next job or step acted on in that turn. In two real sessions, about 70% of output tokens were job-pilot turns. A session forked from another repeats its earlier messages, so those count twice.
- **Permission notice:** a `PermissionRequest` hook writes `permission.json`; `PostToolUse`, `PostToolUseFailure`, `UserPromptSubmit`, `Stop` and `SessionEnd` remove it. `PostToolUse` on `queue_next` records which session works the queue.
- **Tasks:** an entry's `kind` is job, find, triage, run or ask. `run` is turned into one entry per job by the server (`_expand`), and reaches the session only when too few good matches exist.
- **One tab:** pilotfish's `browser_tabs` lists and switches tabs but can't open one. In the first live run a second form wiped the first. So a form waiting for the user holds the tab, and other jobs are prepared and `parked`. A form known to need the user is parked too, and done last.
- **`best_jobs`** (for `run` and the page's Best matches) asks `gate.problems` about everything but auto-submit, the cap and the status. It takes one job per company and leaves out jobs that failed for good.
- **Design:** a cockpit instrument panel, in solid colors with one amber accent (the rules are in `CLAUDE.md`, the source in `web/`, see [Frontend](#frontend)). The welcome page has four boarding passes, one per answer, and a flight path for the three steps. Both are our own, and so is the grid of applications per day. The grid counts the dates in the submissions log. Pointing at or tapping a day shows its count (`data-tip`). A first version with a purple and blue sky, gradients and glows was rejected by the author.

**Feedback loop** (`outcomes.py`, `versions.py`)
- `outcomes_summary` puts each application in one bucket: responded, rejected, silent or waiting. An interview followed by a rejection counts as responded. Setting a job back to `submitted` undoes a mistaken outcome.
- The `replied` status means they heard back, but it isn't an interview yet.
- Triage may move `fit_score` by 5 points at most, after the verdict is set. Otherwise past outcomes could turn a stretch into an `apply` that auto-submit may send. This is a rule in the skill, not in code.
- Each application keeps `resume_version` and `master_version` hashes, and its PDF in `sent/`. Nearly every tailored PDF is unique, so `master_version` is the one worth comparing.
- Old trackers gain the new columns on their next write.

**Benchmark** (`benchmark.py`, `usage.py`)
- `benchmark_report` picks the next run, marks its start and end, and writes the report. The run ID in its reply shows up in the session log, which gives `usage.py` the exact window to count.
- Totals cover only jobs that both browsers filled completely, since a run that stops early looks cheap.
- `benchmarks/runs.json` is also the list of jobs blocked from auto-submit. Deleting it lifts the block.

**Setup**
- See [Start and setup](#start-and-setup-050). `init` does the same in the chat.
- `init_workspace` creates the data folder from `templates/`.
- `doctor` checks tools, the data folder, the upload folder, the profile, targets and the tracker.

**Skill** (`skills/job-search/SKILL.md`)
- Modes: init, doctor, find, triage, status, prepare, apply, run, dashboard and benchmark. With no mode it asks: terminal (default) or dashboard.
- Hard rules 1–7.
- `init` asks about four `apply_policy` settings. Claude changes each only when the user asks, and each defaults to `false`:
  - `auto_submit`: Claude clicks submit when every check passes.
  - `auto_consent`: Claude ticks consent and acknowledgement items (privacy, terms, recording) and records them in `answers.md`. A statement that the answers are the user's own work is never ticked if Claude wrote any of them.
  - `auto_verify_code`: Claude reads the one code message the job board emails after submit, through an email connector, and types the code. SMS codes stay with the user.
  - `read_reply_emails`: `status` looks for replies from companies the user applied to, and asks before recording one.

**CI** (`.github/workflows/ci.yml`)
- Runs on pushes and pull requests to `main`.
- Server tests on Python 3.10 and 3.13, with tectonic installed (`wtfjoke/setup-tectonic`). `JOB_PILOT_REQUIRE_TECTONIC=1` makes the PDF build tests fail instead of skip if tectonic is missing.
- `claude plugin validate ./`.
- Builds `web/` and fails if the committed page differs (new in 0.7.0).
- The personal-data scan is not in CI, because the denylist is local by design.

**Docs**
- README: kept short. Hero picture, what it does, pilotfish vs Claude in Chrome, getting started, pictures, commands, guardrails, the auto-submit checks. The rest is in `docs/guide.md` (dashboard, outcomes, token counts, fewer interruptions, auto-submit settings, experience level, data layout, how memory works, known limitations) and `docs/benchmark.md` (full browser results and how to run one). By the author's choice the only run statistics are that browser comparison (two forms, 2026-12-16). Add an Ashby form and more runs when there are some.

## Frontend

- **Where:** `web/src/`. `views/` has one file per page, `components/` our own parts, `components/ui/` the copied shadcn/ui parts, `lib/` the state, the API calls and the wording of statuses. Colors are tokens in `index.css`.
- **Build:** `cd web && npm ci && npm run build` (Node.js 22). It writes `server/src/job_pilot/static/`. Commit that with the source. `npm run watch` rebuilds on every save, and reloading the page shows the change. There is no dev server, because the page needs the server's token and nonce.
- **Add a shadcn/ui component:** `cd web && npx shadcn@latest add <name>`. It lands in `components/ui/` (`components.json`). Then read the code: remove what isn't used, and replace anything that loads from outside, adds its own `<style>` without the nonce, or sets HTML from a string. Add new packages and sources to `THIRD_PARTY_NOTICES.md`.
- **Magic UI and Aceternity UI aren't used.** Their effects don't fit the design. Aceternity UI's license also forbids passing on its source files, and this repo is public.
- **Security:** fixed file names served by exact match, a new nonce per request, no `unsafe-*`, and trusted types, so the browser refuses any string turned into HTML. The tests check the headers and search the source.

## Start and setup (0.5.0)

The aim: someone who doesn't code can start, then use the dashboard, or commands and plain requests in the chat. Both must keep doing everything.

**How it works**
1. The user adds the plugin and types `/job-pilot:job-search`. Claude Code can't run anything when a plugin is installed, so one command is the least possible. The page isn't opened at every session start on purpose: it would pop up during other work.
2. The skill checks uv, Node.js and tectonic with the shell, and offers to install what is missing. It loads even when both servers fail to start.
3. `init_workspace`, then the question: stay in the terminal (default) or switch to the dashboard. Terminal goes to `init`, or to a short summary for someone already set up. Dashboard calls `open_dashboard`. Without a master resume, jobs or applications, Home shows the welcome page (`web/src/views/welcome.tsx`).
4. The form goes to `do_setup`, which saves the resume as `resume/original.<ext>` (8 MB at most) and queues a `setup` task.
5. The session follows "Setup from the page" in SKILL.md: it confirms the profile in two messages, builds the master, and waits for approval on the page. **Open the draft resume** opens the PDF (`do_draft`).
6. `apply_policy` stays off. The chat tells the user how to change it.

**Tested on 2026-12-16**
- With the tools hidden, the skill loads, names what is missing and asks first.
- A whole setup in a real session (`claude -p`, Sonnet), with a script as the user and a made-up resume: from the queued form to an approved master. The first try failed, because the session asked its question and ended its turn without waiting for the answer. Step 7 of `dashboard` mode now says to always go back to `queue_next`.
- The welcome page in a browser: light, dark, phone width, and its error messages. Again for the 0.6.0 redesign, with sending the form and leaving the page and coming back. For 0.7.0, every page was checked the same way, with made-up data and a script clicking through it.
- The author's own install from GitHub, as a new user, after removing 0.4.0. On the first try the install line didn't finish, so the command was unknown. The cause isn't known. If others trip there, make that README step clearer.

**Not tested:** the 0.7.0 page in a live session or in Firefox (it was checked in Chromium and WebKit), the terminal or dashboard question in a live session (0.6.0), installing the tools for real, the welcome form in a live session (the script queued it directly), and Word files there.

## First live run (2026-12-14)

The author ran the whole pipeline once with a fresh data folder: `init` on 0.1.0, everything after on 0.1.1, with a real one-page PDF resume.

- **What went well:**
  - `extract_resume_text` found every link, including ones hidden behind the word "GitHub" and inline links in bullets.
  - The fact-checker passed both tailored resumes, and both builds were one page.
  - `submit_check`, `stage_upload` and `submit_log` behaved as designed.
- **What it led to in 0.1.1:**
  - On 0.1.0 the template turned a one-page resume into two pages and hid the project links (`hidelinks` on a tiny "link" word).
  - Renaming a section to WORK EXPERIENCE silently disabled the keep-every-job check.
  - Fixed by blue `colorlinks`, the `resume_source` page comparison, the master link check, section aliases, and a missing section now being an error.
- **Results:**
  - 38 company boards; 37 answered.
  - 166 jobs were fetched in two passes (see the filter gap below), and 10 were triaged by hand: 2 apply, 8 skip.
  - One application was submitted on a Greenhouse board embedded in a company's own careers site. Auto-submit was on, the `submit_check` was OK, and the confirmation page appeared.
  - One application was filled on Ashby and handed to the user, because the form had attestation and consent items (see below).
- **Findings** (1, 2, 5 and 6 are handled in the skill since, and 4 in part; 3, 7 and 8 are open):
  1. **Attestation and consent checkboxes.** Some forms require "I confirm the answers reflect my own experience and thinking", consent to AI note-taking in interviews, or a privacy acknowledgement. When Claude wrote the free text, Claude must not tick these. **Fixed:** hard rule 6 and `apply_policy.auto_consent` (default `false`). When it's off, every consent item is left for the user. When it's on, Claude ticks consents and acknowledgements and records them in `answers.md`. Either way, a statement that the answers are the user's own work is never ticked if Claude wrote any of them.
  2. **Email verification codes.** After submit, an embedded Greenhouse form asked for an 8-character code sent to the candidate's email. pilotfish handed the step to the user. **Fixed:** hard rule 6 names it next to CAPTCHA, login and account creation; apply step 5 and `run` wait for the user to enter the code, then confirm and log. With `apply_policy.auto_verify_code` (default `false`) and an email connector, Claude reads that one code message itself. This is not yet tested live.
  3. **The filters can't OR entry-level titles anywhere with any title at home or remote.** `make_filter` ANDs title and location, so the run used two fetches with a temporary `targets.yaml`. Suggested: `filters.entry_level_anywhere: [intern, new grad, ...]`, where a title matching one of these skips the location check.
  4. **Titles without seniority flood triage.** (The skill now screens large batches first; the code filter is still open.) Several large boards name mid-level roles without "senior": the first filter kept about 1,500 jobs, and tightening it still left about 1,100. Suggested: in `fetch`, drop a posting whose JD states `N+ years` with N > `max_years_required` before it reaches the tracker.
  5. **One application per company.** (Now in the skill, apply step 3.) One Ashby board allows a single new-grad application across all its locations. Triage should flag such limits, and `prepare` should look for other tracked roles at the same company first.
  6. **Pay fields.** (Now in the skill, apply step 4.) When a JD states a pay range, a required pay field should use that range, never a lower stored or delegated figure.
  7. **Workday HTTP 429.** One large Workday tenant rate-limited every fetch. `fetch.py` needs backoff and retry for Workday.
  8. **Board slugs.** 12 of 40 first-guess slugs were wrong. Several companies use an unexpected slug (a dotted one such as `name.ai`), another ATS than the guess (Workday, SmartRecruiters), or an unsupported one (Darwinbox, their own ATS). Checking the company's own careers page in the browser found the right board. `init` could do this lookup in the browser when `fetch_jobs dry_run` returns 404.

## Second live run: the dashboard (2026-12-15)

The author ran 0.2.0's dashboard on real postings, with auto-submit on. The queue, the background wait, questions on the page and "I submitted it" worked. One application was sent, by the user from a filled form. What went wrong, and what 0.3.0 does about it (tested with made-up data, not yet live):

| Problem | Change |
|---|---|
| The skill asked for a tab per form, which pilotfish can't do. One form wiped another. | The `tab` holder and `parked` |
| `auto_consent` was missing from a profile made before it existed, so every consent item was left for the user | `open_dashboard` replies `ASK ONCE` for missing settings |
| A required transcript came to light only after clicking submit, and the page then asked whether it was sent | List every field and file before filling; `not_sent` |
| A failed job offered Try again, and came back twice | Only with `can_retry` |
| The author's earlier private version needed less help | "Keep the user out of it" and the form tips in the skill |
| The page looked plain and could only queue jobs | Rebuilt: tasks, requests, replies, job files, applications per day |

## Known gaps

- **The dashboard is only partly tested in a live Claude Code session.** Finding jobs, rating a large batch, Apply to the best (it queued one job per company, up to the daily limit) and skipping a job on request have worked live since 0.3.0. Still to check with the plugin installed:
  1. The terminal's permission prompt still appears normally with the hook active.
  2. The hook fires for pilotfish tools and inside subagents.
  3. The banner clears after a denial. If the turn just stops, it may stay until the user's next message. Fallback: a `Notification` hook with the `permission_prompt` matcher.
  4. Parking and `not_sent`.
  5. A whole Apply to the best run, through to the last job.
- **0.4.0 is mostly untested live.** To check by hand:
  1. The Applications page: "What's working" in light and at phone width (dark is checked), and the Resume column in all three.
  2. `replied` from the page, and **Open resume** after a real submission.
  3. `status` with waiting and silent jobs, and the reply check with an email connector.
  4. Triage's "Past outcomes" section, also with subagents.
  5. A benchmark with an Ashby form. Greenhouse and Lever forms were filled completely by both browsers on 2026-12-16.
- **Days to reply** run to the day the user recorded the reply.
- **Years required** are read from the posting by a simple pattern, which takes the first requirement it finds.
- **Other documents** (a transcript, a cover letter file) can't be attached: `stage_upload` and `submit_check` allow only the resume. Such jobs end as failed.
- **`add_job` on Workday and Workable** is tested only with made-up responses. Greenhouse, Lever, Ashby and SmartRecruiters were checked against real postings.
- **Never tested on a clean machine.** The author installed 0.5.0 from GitHub as a new user, but with uv, Node.js and tectonic already there. On a Mac without Homebrew, the user must run the Node.js installer themselves.
- **Filters can't combine** "entry-level anywhere" with "anything at home or remote" (finding 3).
- **PDF link reading** is tested only on PDFs made by tectonic and pypdf. Resumes exported from Word, Google Docs or Canva may place links differently.
- **`auto_submit` can't be code-enforced against an edit to `facts.yaml`.** The skill forbids Claude from turning it on, but the setting is a plain file.
- **`auto_verify_code` is untested live.** It depends on an email connector in the user's session and on the board's email reaching the inbox quickly.
- **Four submit checks are enforced only by the skill**, not code:
  1. Every required field was answered from facts.
  2. No CAPTCHA, login or account creation appeared.
  3. No consent or attestation item was left for the user (`auto_consent`, hard rule 6).
  4. A confirmation page appeared after submit.
- **Skill-only master check:** comparing the master's look with the user's original (layout, link styling, entry order). The code checks only page count, links and section titles.
- **Skill-only resume rules:** setting a job to `prepared` only after a successful build, filling pages with master content rather than spacing, (the stage and submit checks back this up), and keeping at least one bullet per job.
- **Native Windows is untested** (npx and pilotfish). The README recommends WSL.
- **pilotfish refuses to start until `upload/` exists.** `server/pilotfish.sh` makes it first, so no restart is needed unless Node.js was missing.
- **Workday** fetching depends on each tenant's search endpoint and facets. Some tenants may need their own search terms. Workday applications usually need an account, so `apply` stops there.
- **CI's tectonic cache doesn't save.** `~/.cache/Tectonic` isn't where tectonic writes on the runner, so each run downloads about 43 MB again (about a minute). Harmless. Fix if wanted: set `TECTONIC_CACHE_DIR: ${{ runner.temp }}/tectonic-cache` on the job and cache that path (tectonic 0.17 honors it; checked locally).
- **`check_personal_data.py` crashes on non-UTF-8 diff text.** `.gitattributes` marks `*.pdf` binary, which covers the PDF fixtures; other binary types would need the same.

## Decided, not doing

- **Claude in Chrome as the browser for applying.** (The benchmark uses it, and never submits.) It can upload any readable file, so the guarantee that only this job's PDF can be uploaded would become a rule in the skill instead of a limit in code. We keep pilotfish. A draft plan exists if this is revisited: make it an opt-in `apply_policy.browser` setting.

## Next steps, in order

1. **Finish the new-user test, now on 0.7.0**: the welcome form, setup, then find and rate jobs. Fix what confuses, then have someone who doesn't code follow the README on their own computer.
2. **Test what 0.4.0 added by hand** (the list under Known gaps).
3. **More benchmark runs.** The README comparison rests on one Greenhouse and one Lever form. Add an Ashby form and repeat runs, then update its table and the ones in `docs/benchmark.md`.
4. **A live dashboard run**: rate a batch, apply to one job, then Apply to the best. Check the list under Known gaps.
5. **Workday 429 backoff** in `fetch.py` (finding 7), with a test.
6. **Clean-machine run-through**, without uv, Node.js and tectonic. Follow only the README, with real resumes (a PDF from Word or Google Docs, and a DOCX), up to `apply`. Do it once with every `apply_policy` setting off, and once with `auto_submit`, `auto_consent` and `auto_verify_code` on, to test the email code step live. Fix what breaks.
7. **README demo:** pictures of the dashboard's home, Jobs, rating, Applications and Usage pages are in (`docs/`, made-up jobs). Still useful: a short GIF, or pictures of a tailored PDF and a filled form.
8. **Plugin icon:** a square PNG at `.claude-plugin/icon.png` (512–2048 px).
9. **Tag the release** and publish a GitHub release with short notes.

Later:
- `filters.entry_level_anywhere` (finding 3)
- the pre-triage years filter (finding 4)
- attaching other documents, such as a transcript (needs `stage_upload` and `submit_check` to allow named files)
- a browser fallback for board lookup in `init` (finding 8)
- more ATS boards (iCIMS, Recruitee, Darwinbox)
- the CI cache fix
- native Windows
