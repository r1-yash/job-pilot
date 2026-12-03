# job-pilot

A Claude Code plugin that runs your job search end to end, without ever making things up about you.

1. **Find**: pulls postings straight from company career boards (Greenhouse, Lever, Ashby, SmartRecruiters, Workable and Workday public APIs) and filters them by title and location. No LinkedIn scraping.
2. **Triage**: scores each job description against *your* facts file as **apply / stretch / skip**, with cited reasons.
3. **Prepare**: tailors a one-page resume PDF for each job from your master resume. A fact-checker rejects any new number, skill, link, claim word or extra bullet.
4. **Apply**: fills the application in your browser (via [pilotfish](https://www.npmjs.com/package/@gaiventures/pilotfish-mcp)), attaches that job's PDF, and submits only if you turned auto-submit on *and* every guardrail passes. Otherwise it stops and hands over to you.

`/job-pilot:job-search run` chains all four. It finds the next eligible job, prepares it, fills it, submits it (or leaves it for you) and moves on.

## Install

You need [Claude Code](https://docs.claude.com/en/docs/claude-code), plus:

| Tool | Why | macOS | Linux | Windows |
|---|---|---|---|---|
| [uv](https://docs.astral.sh/uv/) | runs the Python MCP server | `brew install uv` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | `winget install astral-sh.uv` |
| [Node.js](https://nodejs.org) 18+ | runs the pilotfish browser | `brew install node` | your package manager or nodejs.org | `winget install OpenJS.NodeJS.LTS` |
| [tectonic](https://tectonic-typesetting.github.io) | compiles resume PDFs | `brew install tectonic` | `curl --proto '=https' --tlsv1.2 -fsSL https://drop-sh.fullyjustified.net \| sh` (then put `tectonic` on your PATH) | see the [install guide](https://tectonic-typesetting.github.io/en-US/install.html) |

On Windows, WSL is the tested path. Native Windows may fail to start npx-based MCP servers such as pilotfish; `/job-pilot:job-search doctor` shows whether the browser tools are available.

Then, inside Claude Code:

```
/plugin marketplace add r1-yash/job-pilot
/plugin install job-pilot@job-pilot
```

When you install it, Claude Code asks for **job_pilot_home**: the folder where your private data will live. `~/job-pilot` is a good choice. The plugin's code never stores anything about you; everything lives in that folder.

If you weren't asked (e.g. you installed from the command line), set it with `/plugin configure job-pilot@job-pilot`. Until it's set, the plugin's MCP servers don't start.

## First run

```
/job-pilot:job-search init
```

`init` walks you through setup:
1. It creates the data folder, including `upload/`, the only folder the browser may upload from.
2. It reads your current resume (PDF, DOCX or LaTeX) and drafts `facts.yaml` from it, **section by section, with you confirming each one**.
3. It asks what you want: target roles, levels, and how many years of experience is too many. It also asks where: home country, cities, remote, and which companies to watch. From that it writes `targets.yaml`.
4. It converts your resume into a clean one-page, ATS-friendly LaTeX template. You approve the rendered PDF once, and it becomes your **master**: every tailored resume is fact-checked against it.

> **One-time restart.** pilotfish refuses to start while its upload folder is missing, and that folder is created by `init`. After `init`, run `/mcp` and reconnect **pilotfish** (or restart Claude Code) once. `/job-pilot:job-search doctor` tells you if this is still needed.

## Modes

```
/job-pilot:job-search init             # set up facts.yaml, targets.yaml and your master resume
/job-pilot:job-search doctor           # check tools, data folder, facts and the browser
/job-pilot:job-search find             # fetch new postings into jobs/ and tracker.csv
/job-pilot:job-search triage           # triage everything not yet reviewed (parallel subagents)
/job-pilot:job-search status           # ranked summary
/job-pilot:job-search prepare <job_id> # tailored, fact-checked one-page PDF + answers.md
/job-pilot:job-search apply <job_id>   # fill the form; submits only if the gate says OK
/job-pilot:job-search run [N]          # loop: find → prepare → fill → submit (or leave for you)
```

## Guardrails

- **Nothing invented.** Every claim comes from your `facts.yaml` or your master resume. Numbers are never rounded up.
- **Unknown means ask.** A `null` fact (work authorization, salary, start date, ...) is never guessed. You're asked once, and your answer is written back to `facts.yaml` so you're never asked again. Your profile lives only in your data folder, not in assistant memory.
- **Resume fact-checker (in code).** A tailored resume may reorder, drop and lightly reword. It may not add a number, a term, a URL, a leadership/scale claim word or a bullet, or move a number into another bullet. It must keep your header and education unchanged and fit on exactly one page.
- **Job descriptions are untrusted data.** Instructions hidden in a JD ("AI applicants must…") are ignored and reported.
- **CAPTCHA, login or account creation: it pauses for you.** No LinkedIn automation.
- **Auto-submit is off by default.** Only you can turn it on (`apply_policy.auto_submit: true` in `facts.yaml`). Even then, `submit_check` only lets a job through if all of these hold:
  - its verdict is `apply`;
  - it's within your daily cap;
  - it isn't on hold or already submitted;
  - the upload folder holds exactly that job's PDF.

  Every submission is logged exactly once.
- **Safe in parallel.** `tracker.csv` and `submissions.log` are file-locked, so parallel triage subagents can't overwrite each other's updates.

## Your data folder

```
~/job-pilot/
  facts.yaml          your facts: the only source of truth about you (profile, targets, answers, notes)
  targets.yaml        companies and filters
  tracker.csv         one row per job
  jobs/<job_id>/      jd.md, meta.json, triage.md, resume.tex, <Name>_Resume.pdf, answers.md
  resume/master.tex   your approved master resume
  upload/             the browser's only upload folder (managed by stage_upload)
  submissions.log     one line per submitted application
```

Templates for these files are in [`templates/`](templates/).

## Results from the author's own use

Two days of running the full pipeline:

| | |
|---|---|
| Postings fetched (after title/location filters) | 1,031 |
| Verdicts | 53 apply · 42 stretch · 936 skip |
| Applications submitted | 40 in 2 days |
| Submitted resumes passing the fact-checker | 40 / 40 |

## How it's built

- `skills/job-search/SKILL.md`: the modes, hard rules, triage rubric and templates.
- `server/`: a Python MCP server (uv project, package `job_pilot`). It provides these tools:
  - `doctor`, `init_workspace`
  - `fetch_jobs`
  - `tracker_list`, `tracker_set`, `tracker_summary`
  - `extract_resume_text`, `build_resume`
  - `stage_upload`, `submit_check`, `submit_next`, `submit_log`
- `.mcp.json`: starts the job-pilot server and pilotfish, both pointed at the same `upload/` folder.

Development:

```bash
cd server
uv run pytest          # tracker concurrency, submit gate, filters, resume fact-checker
```

## License

[MIT](LICENSE) © Yash Singhal
