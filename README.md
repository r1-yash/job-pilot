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

This takes about 15 minutes. It reads your resume (PDF, Word or LaTeX), checks each section with you, asks what roles and places you want, and builds a one-page master resume for you to approve.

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
- **Auto-submit is off by default.** See below.
- **Safe in parallel.** The tracker and submissions log are file-locked, so parallel subagents can't overwrite each other.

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
