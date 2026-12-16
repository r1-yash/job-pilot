# job-pilot

[![CI](https://github.com/r1-yash/job-pilot/actions/workflows/ci.yml/badge.svg)](https://github.com/r1-yash/job-pilot/actions/workflows/ci.yml)

A Claude Code plugin that runs your job search for you, and never makes anything up about you.

**Status: v0.4, early.** It runs on your own machine, inside your own Claude Code. See [Known limitations](#known-limitations).

![The job-pilot dashboard: a box for job links and requests, a question from Claude, a grid of applications per day, and a job in progress](docs/dashboard.png)

*The [dashboard](#dashboard), shown with made-up jobs.*

| Step | What happens |
|---|---|
| **Find** | Pulls new postings from company career boards (Greenhouse, Lever, Ashby, SmartRecruiters, Workable, Workday) and filters them by title and location. No LinkedIn. |
| **Triage** | Rates each job **apply**, **stretch** or **skip** against your own profile and years of experience, with reasons. |
| **Prepare** | Makes a resume PDF for the job from your master resume, at the length you chose (1 to 3 pages): it keeps every job and picks the bullets and projects that fit this role best. Then it fact-checks it. |
| **Apply** | Fills the application form in a browser and attaches that job's PDF. It stops before submit unless you have turned auto-submit on. |

**New in 0.4:**

- **[What's working](#whats-working):** see which roles, job boards, fit scores and resumes get replies. Triage uses it to put better jobs first.
- **The exact resume you sent** is kept with each application, and opens from the dashboard.
- **Replies:** a new "Replied" outcome. Claude can also look for replies in your email, if you turn that on.
- **[Benchmark](#benchmark):** compare two browsers on your own applications. See [our result](#pilotfish-vs-claude-in-chrome).

## Setup

**1. Install three tools.**

| | macOS | Linux or WSL |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | `brew install uv` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [Node.js](https://nodejs.org) 18+ | `brew install node` | your package manager |
| [tectonic](https://tectonic-typesetting.github.io) | `brew install tectonic` | `curl --proto '=https' --tlsv1.2 -fsSL https://drop-sh.fullyjustified.net \| sh` |

**2. Add the plugin** in [Claude Code](https://docs.claude.com/en/docs/claude-code):

```
/plugin marketplace add r1-yash/job-pilot
/plugin install job-pilot@job-pilot
```

When it asks for **job_pilot_home**, enter a folder for your data, such as `~/job-pilot`. (Missed it? Run `/plugin configure job-pilot@job-pilot`.)

**3. Set up your profile:**

```
/job-pilot:job-search init
```

Have your resume file ready (PDF, Word or LaTeX). Claude reads it, checks each section with you, asks your years of experience and what roles and places you want, and builds a master resume for you to approve.

**4. Restart Claude Code** once, so the browser can start.

**5. Go:**

```
/job-pilot:job-search dashboard
```

A page opens in your browser. There you find jobs, have them rated, and apply to the ones you like (see [Dashboard](#dashboard)).

Prefer the chat? `/job-pilot:job-search run` does the whole loop there, and `find`, `triage`, `prepare` and `apply` go step by step (see [Commands](#commands)). If anything looks wrong, run `/job-pilot:job-search doctor`.

## Commands

| Command | What it does |
|---|---|
| `/job-pilot:job-search init` | Set up your profile, targets and master resume |
| `/job-pilot:job-search doctor` | Check tools, your data folder, your profile and the browser |
| `/job-pilot:job-search find` | Fetch new postings |
| `/job-pilot:job-search triage` | Rate every new job apply / stretch / skip |
| `/job-pilot:job-search status` | Ranked list of rated jobs, how long each application has waited, and which kinds get replies |
| `/job-pilot:job-search prepare <job_id>` | Tailored PDF plus a list of form answers |
| `/job-pilot:job-search apply <job_id>` | Fill the application form |
| `/job-pilot:job-search run [N]` | Loop: find, prepare, fill and (if allowed) submit, up to N jobs |
| `/job-pilot:job-search dashboard` | Open a page in your browser to do all of this with buttons, and to track applications |
| `/job-pilot:job-search benchmark <job_id> ...` | Compare two browsers on the same forms, without submitting (see [Benchmark](#benchmark)) |

## Dashboard

```
/job-pilot:job-search dashboard
```

A page on your own computer opens in your browser. Press a button, paste a job link or type a request there, and the open Claude Code session does the work.

| Page | What you can do |
|---|---|
| **Home** | Paste job links or type any request. Find new jobs, rate them, or apply to the best few with one button. Watch progress, answer what Claude asks, and see how many applications went out each day of the last year (point at a day for its count) |
| **Jobs** | Search and filter your jobs, read why each got its rating, open its resume and form answers, and apply to one or several |
| **Applications** | Record replies, interviews, offers and rejections, each with its date. Open the exact resume you sent. See which roles, job boards, fit scores and resumes get replies. Add applications you made yourself |
| **Profile** | Fill in facts that forms ask for and your profile lacks |
| **Usage** | See roughly how many tokens each job and each day used |

**Jobs**, in the light theme. The page follows your system's setting.

![The Jobs page: a searchable list of jobs with a rating, a fit score, progress and an Apply button for each](docs/jobs.png)

**Why a job got its rating.** Click a job to see what matches, what is missing, its form answers and its posting.

![A job's rating: the reasons, the must-haves with a tick or a cross and the evidence for each, and the risks](docs/rating.png)

Good to know:

- **Queueing a job doesn't submit it.** The [auto-submit](#auto-submit) checks still decide. With auto-submit off, the filled form waits in the browser window. Submit it, then choose **I submitted it**. The browser has one tab, so other jobs are prepared meanwhile and filled in after that.
- **One command for everything.** From your terminal, `claude "/job-pilot:job-search dashboard"` starts Claude Code and opens the page.
- **It needs an open session.** The page stops when Claude Code closes. Your data and the queue are kept. Run the command again to reopen it. An old tab won't work, because each session has its own link.
- **Permission prompts stay in the terminal.** The page tells you when one is waiting. See [Fewer interruptions](#fewer-interruptions).
- **Only one session works the queue**, because all sessions share one `upload/` folder.
- **If a session closes just as it was submitting**, the page asks you whether the application was sent before anything is tried again.
- **It is private.** The page is reachable only from your computer, with the key in its link, and loads nothing from the internet. It can't change your auto-submit settings: say those in Claude Code.

### What's working

job-pilot compares the replies you record by role, job board, fit score and resume.

![The Applications page: a grid of applications per day, and reply rates by role, job board, fit score and master resume](docs/applications.png)

*Made-up numbers, like all the pictures here.*

- **Reply rates** leave out applications still waiting. A group with fewer than 5 settled ones is greyed out, because it is too few to judge.
- **Silent** means no answer for 30 days (`no_response_days` in `facts.yaml`). It is only shown, never recorded as an outcome.
- **Triage uses it a little.** It may move a fit score by up to 5 points, to put better jobs first. It never changes a job's rating, so it can't make a job eligible for auto-submit.
- **Resumes** appear as short codes: one for the PDF you sent, and one for the master it came from. Compare masters, since almost every tailored PDF is different.

### Token counts

![The Usage page: a bar chart of new tokens per day, and a table of tokens per job](docs/usage.png)

They come from the session logs Claude Code keeps on your computer (`~/.claude/projects`). job-pilot looks through them for its own work and saves only dates, model names, job IDs and totals. They are approximate: if one message asks for job-pilot work and something else, all of it counts, and some setup replies are missed. "Re-read" is earlier chat that Claude goes over again, so it stays lower if the dashboard has its own session.

### Fewer interruptions

Two things decide how often you are asked:

1. **Your settings.** Tell Claude "turn auto-submit on", "tick the consent boxes for me" or "read the email codes for me". See [Auto-submit](#auto-submit).
2. **Permission prompts.** To stop them for job-pilot, add this to `.claude/settings.local.json` in the folder where you run it:

```json
{ "permissions": { "allow": ["mcp__plugin_job-pilot_job-pilot", "mcp__plugin_job-pilot_pilotfish"] } }
```

Claude then uses job-pilot and clicks in its browser without asking. The submit checks still apply. The short command that waits for your next click on the page may still ask.

You are still asked about a fact your profile lacks, a CAPTCHA or login, and a statement that you wrote the answers yourself when Claude wrote some.

## Experience level

`init` asks how many years of full-time experience you have and sets your level. You can override it.

| Years | Level | Resume length | Section order |
|---|---|---|---|
| 0 to under 2 | fresher | 1 page | education first |
| 2 to under 6 | mid | 1 page | experience first |
| 6 or more | senior | 2 pages | experience first |

- **Resume length** is `resume.pages` in `facts.yaml`, 1 to 3. You can pick more pages than your level's default; Claude warns you once, then does what you say.
- **Exact length.** Each tailored resume fills exactly that many pages, using only content from your master. With 2 or more pages, the last page is at least half full. If your relevant content can't fill it, the resume is one page shorter and Claude tells you.
- **Triage** compares the years a job asks for with yours. Meeting it is fine. One year short (two for mid and senior) is a stretch. More than that is a skip.
- **Mid and senior** users are also asked for their work history, notice period, current and expected pay, and management experience. Anything you skip is asked later, when a form needs it.
- Your years and level are stored in `targets.yaml` under `profile`, not in `facts.yaml`, so a tailored resume can never claim them.

## Your data

Everything about you lives in one folder on your machine (the `job_pilot_home` you chose). The plugin's code stores nothing.

```
~/job-pilot/
  facts.yaml          your profile: the only source of truth about you
  targets.yaml        your experience level, companies to watch, title/location filters
  tracker.csv         one row per job, with its rating and status
  jobs/<job_id>/      the job description, triage notes, tailored resume and PDF, form answers; sent/ keeps the PDF you applied with
  resume/master.tex   your approved master resume (any length)
  upload/             the only folder the browser can upload from
  submissions.log     one line per submitted application
  history.csv         every status change, with its date
  queue.json          what you asked for on the dashboard
  usage.json          token totals
  benchmarks/         benchmark runs and reports
```

Starter versions of these files are in [`templates/`](templates/).

## Guardrails

- **Nothing invented.** Every claim comes from `facts.yaml` or your master resume. Numbers are never rounded up.
- **If it doesn't know, it asks.** Missing facts (work authorization, salary, start date...) are never guessed. You answer once, and the answer is saved.
- **Resumes are fact-checked in code.** A tailored resume may reorder, drop and lightly reword. It may not add a number, skill, link, bullet, or a claim like "led" or "scaled". Your header and education stay unchanged, and every job stays (only its bullets can be cut; whole projects can be left out). It must be exactly as long as you chose.
- **Job descriptions are untrusted.** Instructions hidden in a posting ("AI applicants must…") are ignored and flagged.
- **It pauses for you** on a CAPTCHA, a login or account creation. No LinkedIn automation.
- **Checkboxes and email codes are your choice.** Claude ticks consent boxes and reads emailed codes only if you turn those on. See [Auto-submit](#auto-submit).
- **Auto-submit is your choice**, and off unless you turn it on. See [Auto-submit](#auto-submit).
- **Safe in parallel.** The tracker and submissions log are file-locked, so parallel subagents can't overwrite each other.

## How it remembers you

You don't write anything by hand. Claude builds your profile by reading your resume and asking you questions, and saves everything to **`facts.yaml`** in your data folder: a plain file you can open and edit at any time.

- **Profile.** During `init`, Claude drafts your education, experience, projects and skills from your resume and checks each section with you before saving it.
- **`answers:`** Your answers to application-form questions (work authorization, expected salary, start date...). Whenever a form needs one that's missing, Claude asks you and saves the answer here, so you're never asked twice.
- **`notes:`** Other true facts you mention that aren't on your resume, each with the date you confirmed it.
- **Your applications.** Every application is kept in `tracker.csv` and `submissions.log`, including ones you made yourself: just tell Claude "I applied to Example Corp for the backend role". Triage shows your past applications to each company, and `status` asks whether you've heard back and records replies, interviews, offers and rejections. With `read_reply_emails: true` and an email connector, it first looks in your email for messages from those companies, and asks you before recording anything. It saves no email. It is off by default. Each change is dated in `history.csv`. There is no backup, so copy the folder if you move to a new computer.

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
  read_reply_emails: false   # true = look in your email for replies to your applications (not about submitting)
  reapply_cooldown_days: 90  # no auto-submit to a company you applied to this recently (null = off)
  hold:                      # never auto-submitted
    companies: []
    job_ids: []
```

Even with it on, a job is submitted only if **all** of these hold:

| Check | Done by |
|---|---|
| Auto-submit is on, the job is rated `apply`, its resume is ready | code (`submit_check`) |
| Under today's cap, not on hold, not submitted before | code (`submit_check`) |
| No application to the same company in the last `reapply_cooldown_days` (90 by default), including ones you made yourself | code (`submit_check`) |
| The job was never used in a [benchmark](#benchmark) | code (`submit_check`) |
| The upload folder holds exactly this job's fact-checked PDF | code (`stage_upload`, `submit_check`) |
| That PDF has your chosen page count, or one fewer as a fallback, with a last page at least half full (checked at build, stage and submit) | code (`build_resume`, `stage_upload`, `submit_check`) |
| Every required field was answered from your profile, with nothing guessed | the skill |
| No CAPTCHA, login or account creation appeared | the skill |
| No consent or attestation checkbox was left for you (see below) | the skill |
| A confirmation page appears after submit (otherwise it stops and tells you). If the form emails a verification code first, Claude reads it from your email (with `auto_verify_code: true`) or waits for you to enter it | the skill |

Every submission is written to `submissions.log` exactly once.

**Consent checkboxes.** Many forms ask you to acknowledge a privacy notice, accept terms, or consent to interview recording or AI note-taking. With `auto_consent: false` (the default), Claude leaves all of these for you, so those forms wait for you. With `auto_consent: true`, Claude ticks them for you and lists each one in that job's `answers.md`. Claude asks before changing it, the same as `auto_submit`.

**Verification codes.** Some Greenhouse forms email a code after you click submit. With `auto_verify_code: false` (the default), Claude asks you to enter it. With `true`, and an email connector such as Gmail connected to Claude, Claude finds the newest message from the job board, reads only that one, and types the code. If no message arrives within about 2 minutes or the code is rejected, Claude hands the step back to you. Codes sent by text message are always left for you.

One kind of checkbox is never ticked for you: a statement that the answers are your own work, or that no AI was used, when Claude wrote any answer on that form. That would be a false statement in your name. Read the answers, then tick it yourself.

## pilotfish vs Claude in Chrome

Applying is the only step that uses a browser. job-pilot uses [pilotfish](https://www.npmjs.com/package/@gaiventures/pilotfish-mcp), for two reasons.

**It is safer with your files.** pilotfish can only upload from one folder, `upload/`. Before each application, job-pilot empties that folder and puts in just that job's fact-checked PDF. So sending the wrong file, or any other file, is impossible by design rather than a rule the assistant has to remember. Claude in Chrome can upload any file it can read.

**It was faster and cheaper in our benchmark.** Both browsers filled the same two prepared applications completely, one on Greenhouse and one on Lever. pilotfish finished sooner and cost less on both.

| Both forms together | pilotfish | Claude in Chrome | pilotfish compared |
|---|---|---|---|
| Total time | **2m 22s** | 3m 35s | 34% less |
| Time spent in the browser | **37s** | 1m 42s | 64% less |
| Estimated cost | **$1.30** | $1.47 | 12% less |
| Output tokens | **9,399** | 13,285 | 29% less |
| Cache write tokens | **123,587** | 156,248 | 21% less |
| Cache read tokens | 2,375,976 | **2,015,235** | 18% more |
| Browser calls | 30 | **17** | 76% more |

| Each form | pilotfish | Claude in Chrome | pilotfish compared |
|---|---|---|---|
| Greenhouse | **1m 26s, $0.72** | 2m 03s, $0.75 | 30% less time, 4% less cost |
| Lever | **57s, $0.58** | 1m 32s, $0.71 | 39% less time, 19% less cost |

pilotfish makes more calls, but each one is much quicker. It also re-reads more of the earlier chat, so it uses more tokens in total. Those are the cheapest kind, and it saves more on the expensive ones: output and cache writes.

**How far to trust this.** It is two forms, filled once in each browser on 16 December 2026, so it shows a tendency and not a proof. The speed gap is large. The cost gap is small, and on Greenhouse nearly nothing. Both browsers ran with Claude Opus 5.5, and nothing was submitted. Token counts are approximate. Cost is our estimate from that model's API list prices per million tokens: $4 input, $20 output, $0.20 cache read, and $5 or $8 cache write (kept for 5 minutes or 1 hour). On a Claude subscription you don't pay per token. To check it on your own jobs, run the [benchmark](#benchmark).

## Benchmark

```
/job-pilot:job-search benchmark <job_id> <job_id> <job_id>
```

Fills the same application once with pilotfish and once with Claude in Chrome, and compares tokens, browser calls and time. It stops before submit every time.

1. Prepare at least 3 jobs, across Greenhouse, Lever and Ashby.
2. Allow both browsers' tools, since waiting for a permission prompt counts as time.
3. Run the command. It does one form in one browser. Close the form, type `/clear`, and run the same command again until it says it is done.

The report is saved in `benchmarks/`. It names job boards, not companies, so you can share it.

- **A benchmarked job is never auto-submitted**, not even later. You can still submit it yourself. The code enforces this.
- **Claude in Chrome is used only here.** It can upload any file it can read, so in this mode the right file is a rule Claude follows, not a limit in code.

## Known limitations

- **Windows:** untested natively. Use WSL.
- **Browser restart after `init`:** pilotfish starts only once the upload folder exists, so reconnect it once (`/mcp`) or restart Claude Code.
- **Workday:** each company's Workday site differs; a few may return no jobs until their search terms are adjusted.
- **Application forms:** written for Greenhouse, Lever and Ashby forms. Other forms are filled on a best-effort basis, and anything unclear is left for you. Workday applications usually need an account, so job-pilot stops there and hands over to you.
- **Links in your resume:** read from PDF and Word files, but so far tested mostly on LaTeX-made PDFs. Check the links `init` shows you.
- **Master resume checks:** in code, `build_resume` refuses a master that lacks a link from `facts.yaml` or a section the fact-checker relies on, and warns when the master has more pages than your original. Comparing how the two look is left to Claude (the skill), so look at the draft before you approve it.
- **Checkboxes that speak for you:** consents and acknowledgements are ticked only with `auto_consent: true`. A statement that the answers are your own work is never ticked if Claude wrote any of them, so that form waits for you. See [Auto-submit](#auto-submit).
- **Email verification codes:** some Greenhouse forms send a code to your email after submit. Claude asks you to enter it, or reads it from your email if you turned on `auto_verify_code`.
- **One application per company:** some companies accept only one application per program (e.g. one new-grad role across all locations). When Claude sees such a rule, it applies to your best match there and skips the rest. If you care which location it is, apply to that one yourself from the list.
- **Other documents:** only your resume can be attached. If a form requires a transcript or another file, job-pilot skips the job and tells you.
- **Filters are AND, not OR:** a job must pass both the title filter and the location filter. You can't yet say "entry-level roles anywhere, plus any role near me"; run `find` twice with different `targets.yaml` settings instead.
- **Mid-level roles without "senior" in the title:** many large boards don't put seniority in their titles, so `find` can return hundreds of jobs that triage then skips for years of experience. Triage drops the clear mismatches quickly, but narrow `title_include` or the companies if it still takes too long.
- **Dashboard links:** only Greenhouse, Lever, Ashby, SmartRecruiters, Workable and Workday postings can be added. For a company's own careers page, Claude looks for one of those behind it. EU-hosted Lever and Greenhouse boards and LinkedIn aren't supported. Lever, Ashby and Workday don't state the company's name, so you may be asked for it.
- **Days to reply** are counted to the day you recorded the reply, not the day it arrived.
- **Rate limits:** large Workday sites sometimes refuse requests (HTTP 429). That company is skipped for the run; try again later.

## For developers

- `skills/job-search/SKILL.md`: the modes, hard rules, triage rubric and templates.
- `server/`: a Python MCP server (uv project, package `job_pilot`). Its tools:
  - `doctor`, `init_workspace`
  - `fetch_jobs`, `add_job`
  - `tracker_list`, `tracker_set`, `tracker_summary`, `outcomes_summary`
  - `extract_resume_text`, `build_resume`
  - `stage_upload`, `submit_check`, `submit_next`, `submit_log`
  - `open_dashboard`, `queue_next`, `queue_update`
  - `benchmark_report`
- `hooks/`: tells the dashboard when Claude Code is waiting for your permission. It only observes.
- `.mcp.json`: starts the job-pilot server and pilotfish, both pointed at the same `upload/` folder.

```bash
cd server && uv run pytest
```

GitHub Actions runs the tests on Python 3.10 and 3.13 (with tectonic, so the PDF build tests run too) and `claude plugin validate ./` on every push to `main`. Developer notes are in [`CLAUDE.md`](CLAUDE.md) and [`HANDOFF.md`](HANDOFF.md).

## License

[MIT](LICENSE) © Yash Singhal
