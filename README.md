# job-pilot

[![CI](https://github.com/r1-yash/job-pilot/actions/workflows/ci.yml/badge.svg)](https://github.com/r1-yash/job-pilot/actions/workflows/ci.yml)

A Claude Code plugin that runs your job search for you, and never makes anything up about you.

**Status: v0.1, early.** It runs on your own machine, inside your own Claude Code. See [Known limitations](#known-limitations).

| Step | What happens |
|---|---|
| **Find** | Pulls new postings from company career boards (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Workday) and filters them by title and location. No LinkedIn. |
| **Triage** | Rates each job **apply**, **stretch** or **skip** against your own profile, with reasons. |
| **Prepare** | Makes a one-page resume PDF for the job from your master resume: it keeps every job and picks the bullets and projects that fit this role best. Then it fact-checks it. |
| **Apply** | Fills the application form in a browser and attaches that job's PDF. It stops before submit unless you have turned auto-submit on. |

## Quick start

**1. Install the tools it needs**

| Tool | Used for | macOS | Linux | Windows (WSL recommended) |
|---|---|---|---|---|
| [uv](https://docs.astral.sh/uv/) | the plugin's Python server | `brew install uv` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | `winget install astral-sh.uv` |
| [Node.js](https://nodejs.org) 18+ | the browser (pilotfish) | `brew install node` | your package manager | `winget install OpenJS.NodeJS.LTS` |
| [tectonic](https://tectonic-typesetting.github.io) | building resume PDFs | `brew install tectonic` | `curl --proto '=https' --tlsv1.2 -fsSL https://drop-sh.fullyjustified.net \| sh`, then put `tectonic` on your PATH | [install guide](https://tectonic-typesetting.github.io/en-US/install.html) |

**2. Add the plugin** (inside [Claude Code](https://docs.claude.com/en/docs/claude-code))

```
/plugin marketplace add r1-yash/job-pilot
/plugin install job-pilot@job-pilot
```

When asked for **job_pilot_home**, enter the folder for your private data, e.g. `~/job-pilot`.
If you weren't asked, run `/plugin configure job-pilot@job-pilot`. The plugin doesn't start until this is set.

**3. Set up your profile**

```
/job-pilot:job-search init
```

Claude reads your resume (PDF, Word or LaTeX), including every link in it (project repos, company sites, your profiles). It checks each section with you, asks what roles and places you want and whether to auto-submit, and builds a master resume for you to approve. The master keeps your layout's page count and shows every link in blue. It can be longer than one page if your resume is: give it your most complete resume, and each job gets a one-page cut of it.

**4. Restart the browser once.** After `init`, run `/mcp` and reconnect **pilotfish**, or just restart Claude Code. The browser can't start until `init` has created its upload folder.

**5. Check everything works**

```
/job-pilot:job-search doctor
```

**6. Start searching**

```
/job-pilot:job-search find      # fetch new jobs
/job-pilot:job-search triage    # rate them
/job-pilot:job-search status    # see the ranked list
```

## Commands

| Command | What it does |
|---|---|
| `/job-pilot:job-search init` | Set up your profile, targets and master resume |
| `/job-pilot:job-search doctor` | Check tools, your data folder, your profile and the browser |
| `/job-pilot:job-search find` | Fetch new postings |
| `/job-pilot:job-search triage` | Rate every new job apply / stretch / skip |
| `/job-pilot:job-search status` | Ranked list of rated jobs |
| `/job-pilot:job-search prepare <job_id>` | Tailored one-page PDF plus a list of form answers |
| `/job-pilot:job-search apply <job_id>` | Fill the application form |
| `/job-pilot:job-search run [N]` | Loop: find, prepare, fill and (if allowed) submit, up to N jobs |

## Your data

Everything about you lives in one folder on your machine (the `job_pilot_home` you chose). The plugin's code stores nothing.

```
~/job-pilot/
  facts.yaml          your profile: the only source of truth about you
  targets.yaml        companies to watch, and title/location filters
  tracker.csv         one row per job, with its rating and status
  jobs/<job_id>/      the job description, triage notes, tailored resume and PDF, form answers
  resume/master.tex   your approved master resume (any length)
  upload/             the only folder the browser can upload from
  submissions.log     one line per submitted application
```

Starter versions of these files are in [`templates/`](templates/).

## Guardrails

- **Nothing invented.** Every claim comes from `facts.yaml` or your master resume. Numbers are never rounded up.
- **If it doesn't know, it asks.** Missing facts (work authorization, salary, start date...) are never guessed. You answer once, and the answer is saved.
- **Resumes are fact-checked in code.** A tailored resume may reorder, drop and lightly reword. It may not add a number, skill, link, bullet, or a claim like "led" or "scaled". Your header and education stay unchanged, and every job stays (only its bullets can be cut; whole projects can be left out). It must be exactly one page.
- **Job descriptions are untrusted.** Instructions hidden in a posting ("AI applicants must…") are ignored and flagged.
- **It pauses for you** on a CAPTCHA, a login or account creation. No LinkedIn automation.
- **Auto-submit is your choice**, and off unless you turn it on. See [Auto-submit](#auto-submit).
- **Safe in parallel.** The tracker and submissions log are file-locked, so parallel subagents can't overwrite each other.

## How it remembers you

You don't write anything by hand. Claude builds your profile by reading your resume and asking you questions, and saves everything to **`facts.yaml`** in your data folder: a plain file you can open and edit at any time.

- **Profile.** During `init`, Claude drafts your education, experience, projects and skills from your resume and checks each section with you before saving it.
- **`answers:`** Your answers to application-form questions (work authorization, expected salary, start date...). Whenever a form needs one that's missing, Claude asks you and saves the answer here, so you're never asked twice.
- **`notes:`** Other true facts you mention that aren't on your resume, each with the date you confirmed it.

Only what you said or confirmed is saved, never Claude's guesses. Nothing about you goes into Claude's memory or project instruction files. To correct something, tell Claude or edit `facts.yaml`.

## Auto-submit

**Your choice.** `init` asks whether you want it on or off:

- **Off (default):** job-pilot fills the form and stops before submit. You review it and click submit yourself, then tell it you did, and it logs the submission.
- **On:** job-pilot clicks submit itself, but only when every check below passes. Anything uncertain is still left for you.

**Change it any time.** Tell Claude "turn auto-submit on" or "turn auto-submit off", or edit `facts.yaml`. Claude changes this setting only when you ask, and never turns it on by itself.

```yaml
apply_policy:
  auto_submit: false         # true = submit automatically when every check passes
  daily_submit_cap: 5        # most submissions per day (null = no limit)
  only_verdict: apply        # only jobs rated "apply" are auto-submitted
  auto_consent: false        # true = tick consent checkboxes (privacy, terms, recording) for you
  auto_verify_code: false    # true = read a code emailed after submit from your email
  hold:                      # never auto-submitted
    companies: []
    job_ids: []
```

Even with it on, a job is submitted only if **all** of these hold:

| Check | Done by |
|---|---|
| Auto-submit is on, the job is rated `apply`, its resume is ready | code (`submit_check`) |
| Under today's cap, not on hold, not submitted before | code (`submit_check`) |
| The upload folder holds exactly this job's fact-checked PDF | code (`stage_upload`, `submit_check`) |
| That PDF is exactly one page (counted at build, stage and submit) | code (`build_resume`, `stage_upload`, `submit_check`) |
| Every required field was answered from your profile, with nothing guessed | the skill |
| No CAPTCHA, login or account creation appeared | the skill |
| No consent or attestation checkbox was left for you (see below) | the skill |
| A confirmation page appears after submit (otherwise it stops and tells you). If the form emails a verification code first, Claude reads it from your email (with `auto_verify_code: true`) or waits for you to enter it | the skill |

Every submission is written to `submissions.log` exactly once.

**Consent checkboxes.** Many forms ask you to acknowledge a privacy notice, accept terms, or consent to interview recording or AI note-taking. With `auto_consent: false` (the default), Claude leaves all of these for you, so those forms wait for you. With `auto_consent: true`, Claude ticks them for you and lists each one in that job's `answers.md`. Claude asks before changing it, the same as `auto_submit`.

**Verification codes.** Some Greenhouse forms email a code after you click submit. With `auto_verify_code: false` (the default), Claude asks you to enter it. With `true`, and an email connector such as Gmail connected to Claude, Claude finds the newest message from the job board, reads only that one, and types the code. If no message arrives within about 2 minutes or the code is rejected, Claude hands the step back to you. Codes sent by text message are always left for you.

One kind of checkbox is never ticked for you: a statement that the answers are your own work, or that no AI was used, when Claude wrote any answer on that form. That would be a false statement in your name. Read the answers, then tick it yourself.

## Why pilotfish for the browser

Applying is the only step that uses a browser. job-pilot uses [pilotfish](https://www.npmjs.com/package/@gaiventures/pilotfish-mcp) because it can only upload files from one folder, `upload/`. Before each application, job-pilot empties that folder and puts in just that job's fact-checked PDF. So sending the wrong file, or any other file, is impossible by design rather than a rule the assistant has to remember.

## Results from the author's own use

Two days of running the full pipeline:

| | |
|---|---|
| Postings fetched (after title/location filters) | 1,031 |
| Verdicts | 53 apply · 42 stretch · 936 skip |
| Applications submitted | 40 in 2 days |
| Submitted resumes passing the fact-checker | 40 / 40 |

## Known limitations

- **Windows:** untested natively. Use WSL.
- **Browser restart after `init`:** pilotfish starts only once the upload folder exists, so reconnect it once (`/mcp`) or restart Claude Code.
- **Workday:** each company's Workday site differs; a few may return no jobs until their search terms are adjusted.
- **Application forms:** written for Greenhouse, Lever and Ashby forms. Other forms are filled on a best-effort basis, and anything unclear is left for you. Workday applications usually need an account, so job-pilot stops there and hands over to you.
- **Links in your resume:** read from PDF and Word files, but so far tested mostly on LaTeX-made PDFs. Check the links `init` shows you.
- **Master resume checks:** in code, `build_resume` refuses a master that lacks a link from `facts.yaml` or a section the fact-checker relies on, and warns when the master has more pages than your original. Comparing how the two look is left to Claude (the skill), so look at the draft before you approve it.
- **Checkboxes that speak for you:** consents and acknowledgements are ticked only with `auto_consent: true`. A statement that the answers are your own work is never ticked if Claude wrote any of them, so that form waits for you. See [Auto-submit](#auto-submit).
- **Email verification codes:** some Greenhouse forms send a code to your email after submit. Claude asks you to enter it, or reads it from your email if you turned on `auto_verify_code`.
- **One application per company:** some companies accept only one application per program (e.g. one new-grad role across all locations). job-pilot doesn't detect this yet, so pick the location you want before it applies.
- **Filters are AND, not OR:** a job must pass both the title filter and the location filter. You can't yet say "entry-level roles anywhere, plus any role near me"; run `find` twice with different `targets.yaml` settings instead.
- **Mid-level roles without "senior" in the title:** many large boards don't put seniority in their titles, so `find` can return hundreds of jobs that triage then skips for years of experience. Narrow `title_include` or the companies if triage takes too long.
- **Rate limits:** large Workday sites sometimes refuse requests (HTTP 429). That company is skipped for the run; try again later.

## For developers

- `skills/job-search/SKILL.md`: the modes, hard rules, triage rubric and templates.
- `server/`: a Python MCP server (uv project, package `job_pilot`). Its tools:
  - `doctor`, `init_workspace`
  - `fetch_jobs`
  - `tracker_list`, `tracker_set`, `tracker_summary`
  - `extract_resume_text`, `build_resume`
  - `stage_upload`, `submit_check`, `submit_next`, `submit_log`
- `.mcp.json`: starts the job-pilot server and pilotfish, both pointed at the same `upload/` folder.

```bash
cd server && uv run pytest
```

GitHub Actions runs the tests on Python 3.10 and 3.13 (with tectonic, so the PDF build tests run too) and `claude plugin validate ./` on every push to `main`. Developer notes are in [`CLAUDE.md`](CLAUDE.md) and [`HANDOFF.md`](HANDOFF.md).

## License

[MIT](LICENSE) © Yash Singhal
