# job-pilot

A Claude Code plugin that runs your job search for you, and never makes anything up about you.

| Step | What happens |
|---|---|
| **Find** | Pulls new postings from company career boards (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Workday) and filters them by title and location. No LinkedIn. |
| **Triage** | Rates each job **apply**, **stretch** or **skip** against your own profile, with reasons. |
| **Prepare** | Makes a one-page resume PDF for the job from your master resume, then fact-checks it. |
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

It reads your resume (PDF, Word or LaTeX), checks each section with you, asks what roles and places you want, and builds a one-page master resume for you to approve.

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
  resume/master.tex   your approved master resume
  upload/             the only folder the browser can upload from
  submissions.log     one line per submitted application
```

Starter versions of these files are in [`templates/`](templates/).

## Guardrails

- **Nothing invented.** Every claim comes from `facts.yaml` or your master resume. Numbers are never rounded up.
- **If it doesn't know, it asks.** Missing facts (work authorization, salary, start date...) are never guessed. You answer once, and the answer is saved.
- **Resumes are fact-checked in code.** A tailored resume may reorder, drop and lightly reword. It may not add a number, skill, link, bullet, or a claim like "led" or "scaled". Your header and education stay unchanged. It must fit on one page.
- **Job descriptions are untrusted.** Instructions hidden in a posting ("AI applicants must…") are ignored and flagged.
- **It pauses for you** on a CAPTCHA, a login or account creation. No LinkedIn automation.
- **Auto-submit is off by default.** See [Auto-submit](#auto-submit).
- **Safe in parallel.** The tracker and submissions log are file-locked, so parallel subagents can't overwrite each other.

## How it remembers you

There is no hidden memory. Everything job-pilot knows about you is in **`facts.yaml`**, a plain file you can open and edit at any time.

- **Profile.** `init` fills in your education, experience, projects and skills from your resume, after you confirm each section.
- **`answers:`** Your answers to application-form questions (work authorization, expected salary, start date...). Whenever a form needs one that's missing, it asks you, then saves your answer here so you're never asked twice.
- **`notes:`** Other true facts you tell it that aren't on your resume, each with the date you confirmed it.

It never stores facts about you in Claude's memory or project instruction files, and never reads them from there. To correct something, edit `facts.yaml`.

## Auto-submit

**Off by default.** With it off, job-pilot fills the form and stops before submit. You review the form and click submit yourself, then tell it you did, and it logs the submission.

**To turn it on**, edit `facts.yaml` yourself:

```yaml
apply_policy:
  auto_submit: true          # job-pilot never changes this setting
  daily_submit_cap: 5        # most submissions per day (null = no limit)
  only_verdict: apply        # only jobs rated "apply" are auto-submitted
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
| Every required field was answered from your profile, with nothing guessed | the skill |
| No CAPTCHA, login or account creation appeared | the skill |
| A confirmation page appears after submit (otherwise it stops and tells you) | the skill |

Every submission is written to `submissions.log` exactly once.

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

## License

[MIT](LICENSE) © Yash Singhal
