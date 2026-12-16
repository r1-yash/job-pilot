# job-pilot guide

The details behind the [README](../README.md). All pictures use made-up jobs.

- [Dashboard](#dashboard)
- [What's working](#whats-working)
- [Token counts](#token-counts)
- [Fewer interruptions](#fewer-interruptions)
- [Auto-submit](#auto-submit)
- [Experience level](#experience-level)
- [Guardrails](#guardrails)
- [Your data](#your-data)
- [How it remembers you](#how-it-remembers-you)
- [Known limitations](#known-limitations)
- [Browser benchmark](benchmark.md)

## Dashboard

```
/job-pilot:job-search dashboard
```

This opens a page on your own computer in your browser. `/job-pilot:job-search` alone asks first whether you want the terminal or the page, and the terminal is the default. Press a button, paste a job link or type a request there, and the open Claude Code session does the work.

| Page | What you can do |
|---|---|
| **Home** | Paste job links or type any request. Find new jobs, rate them, or apply to the best few with one button. Watch progress, answer what Claude asks, and see how many applications went out each day of the last year (point at a day for its count) |
| **Jobs** | Search and filter your jobs, read why each got its rating, open its resume and form answers, and apply to one or several |
| **Applications** | Record replies, interviews, offers and rejections, each with its date. Open the exact resume you sent. See which roles, job boards, fit scores and resumes get replies. Add applications you made yourself |
| **Profile** | Fill in facts that forms ask for and your profile lacks |
| **Usage** | See roughly how many tokens each job and each day used |

**Jobs**, in the light theme. The page follows your system's setting.

![The Jobs page: a searchable list of jobs with a rating, a fit score, progress and an Apply button for each](jobs.png)

**Why a job got its rating.** Click a job to see what matches, what is missing, its form answers and its posting.

![A job's rating: the reasons, the must-haves with a tick or a cross and the evidence for each, and the risks](rating.png)

Good to know:

- **Queueing a job doesn't submit it.** The [auto-submit](#auto-submit) checks still decide. With auto-submit off, the filled form waits in the browser window. Submit it, then choose **I submitted it**. The browser has one tab, so other jobs are prepared meanwhile and filled in after that.
- **One command for everything.** From your terminal, `claude "/job-pilot:job-search dashboard"` starts Claude Code and opens the page.
- **It needs an open session.** The page stops when Claude Code closes. Your data and the queue are kept. Run the command again to reopen it. An old tab won't work, because each session has its own link.
- **Permission prompts stay in the terminal.** The page tells you when one is waiting. See [Fewer interruptions](#fewer-interruptions).
- **Only one session works the queue**, because all sessions share one `upload/` folder.
- **If a session closes just as it was submitting**, the page asks you whether the application was sent before anything is tried again.
- **It is private.** The page is reachable only from your computer, with the key in its link, and loads nothing from the internet. It can't change your auto-submit settings: say those in Claude Code.

## What's working

job-pilot compares the replies you record by role, job board, fit score and resume.

![The Applications page: a grid of applications per day, and reply rates by role, job board, fit score and master resume](applications.png)

*Made-up numbers, like all the pictures here.*

- **Reply rates** leave out applications still waiting. A group with fewer than 5 settled ones is greyed out, because it is too few to judge.
- **Silent** means no answer for 30 days (`no_response_days` in `facts.yaml`). It is only shown, never recorded as an outcome.
- **Triage uses it a little.** It may move a fit score by up to 5 points, to put better jobs first. It never changes a job's rating, so it can't make a job eligible for auto-submit.
- **Resumes** appear as short codes: one for the PDF you sent, and one for the master it came from. Compare masters, since almost every tailored PDF is different.

## Token counts

![The Usage page: a bar chart of new tokens per day, and a table of tokens per job](usage.png)

They come from the session logs Claude Code keeps on your computer (`~/.claude/projects`). job-pilot looks through them for its own work and saves only dates, model names, job IDs and totals. They are approximate: if one message asks for job-pilot work and something else, all of it counts, and some setup replies are missed. "Re-read" is earlier chat that Claude goes over again, so it stays lower if the dashboard has its own session.

## Fewer interruptions

Two things decide how often you are asked:

1. **Your settings.** Tell Claude "turn auto-submit on", "tick the consent boxes for me" or "read the email codes for me". See [Auto-submit](#auto-submit).
2. **Permission prompts.** To stop them for job-pilot, add this to `.claude/settings.local.json` in the folder where you run it:

```json
{ "permissions": { "allow": ["mcp__plugin_job-pilot_job-pilot", "mcp__plugin_job-pilot_pilotfish"] } }
```

Claude then uses job-pilot and clicks in its browser without asking. The submit checks still apply. The short command that waits for your next click on the page may still ask.

You are still asked about a fact your profile lacks, a CAPTCHA or login, and a statement that you wrote the answers yourself when Claude wrote some.

## Auto-submit

**Your choice.** `init` asks whether you want it on or off:

- **Off (default):** job-pilot fills the form and stops before submit. You review it and click submit yourself, then tell it you did, and it logs the submission.
- **On:** job-pilot clicks submit itself, but only when every check passes. Anything uncertain is still left for you.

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

Even with it on, a job is submitted only if every check in the [README's table](../README.md#auto-submit) passes.

Every submission is written to `submissions.log` exactly once.

**Consent checkboxes.** Many forms ask you to acknowledge a privacy notice, accept terms, or consent to interview recording or AI note-taking. With `auto_consent: false` (the default), Claude leaves all of these for you, so those forms wait for you. With `auto_consent: true`, Claude ticks them for you and lists each one in that job's `answers.md`. Claude asks before changing it, the same as `auto_submit`.

**Verification codes.** Some Greenhouse forms email a code after you click submit. With `auto_verify_code: false` (the default), Claude asks you to enter it. With `true`, and an email connector such as Gmail connected to Claude, Claude finds the newest message from the job board, reads only that one, and types the code. If no message arrives within about 2 minutes or the code is rejected, Claude hands the step back to you. Codes sent by text message are always left for you.

One kind of checkbox is never ticked for you: a statement that the answers are your own work, or that no AI was used, when Claude wrote any answer on that form. That would be a false statement in your name. Read the answers, then tick it yourself.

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

## Guardrails

- **Nothing invented.** Every claim comes from `facts.yaml` or your master resume. Numbers are never rounded up.
- **If it doesn't know, it asks.** Missing facts (work authorization, salary, start date...) are never guessed. You answer once, and the answer is saved.
- **Resumes are fact-checked in code.** A tailored resume may reorder, drop and lightly reword. It may not add a number, skill, link, bullet, or a claim like "led" or "scaled". Your header and education stay unchanged, and every job stays (only its bullets can be cut; whole projects can be left out). It must be exactly as long as you chose.
- **Job descriptions are untrusted.** Instructions hidden in a posting ("AI applicants must…") are ignored and flagged.
- **It pauses for you** on a CAPTCHA, a login or account creation. No LinkedIn automation.
- **Checkboxes and email codes are your choice.** Claude ticks consent boxes and reads emailed codes only if you turn those on. See [Auto-submit](#auto-submit).
- **Auto-submit is your choice**, and off unless you turn it on. See [Auto-submit](#auto-submit).
- **Safe in parallel.** The tracker and submissions log are file-locked, so parallel subagents can't overwrite each other.

## Your data

Everything about you lives in one folder on your machine (`~/job-pilot`, unless you choose another with `/plugin configure job-pilot@job-pilot`). The plugin's code stores nothing.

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

Starter versions of these files are in [`templates/`](../templates/).

## How it remembers you

You don't write anything by hand. Claude builds your profile by reading your resume and asking you questions, and saves everything to **`facts.yaml`** in your data folder: a plain file you can open and edit at any time.

- **Profile.** During `init`, Claude drafts your education, experience, projects and skills from your resume and checks each section with you before saving it.
- **`answers:`** Your answers to application-form questions (work authorization, expected salary, start date...). Whenever a form needs one that's missing, Claude asks you and saves the answer here, so you're never asked twice.
- **`notes:`** Other true facts you mention that aren't on your resume, each with the date you confirmed it.
- **Your applications.** Every application is kept in `tracker.csv` and `submissions.log`, including ones you made yourself: just tell Claude "I applied to Example Corp for the backend role". Triage shows your past applications to each company, and `status` asks whether you've heard back and records replies, interviews, offers and rejections. With `read_reply_emails: true` and an email connector, it first looks in your email for messages from those companies, and asks you before recording anything. It saves no email. It is off by default. Each change is dated in `history.csv`. There is no backup, so copy the folder if you move to a new computer.

Only what you said or confirmed is saved, never Claude's guesses. Nothing about you goes into Claude's memory or project instruction files. To correct something, tell Claude or edit `facts.yaml`.

## Known limitations

- **Windows:** untested natively. Use WSL.
- **First start:** if uv or Node.js was missing, restart Claude Code once after they are installed. On a Mac without Homebrew, you run the Node.js installer yourself.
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
