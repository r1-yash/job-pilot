# job-pilot

A Claude Code plugin that runs your job search for you, and never makes anything up about you.

[![CI](https://github.com/r1-yash/job-pilot/actions/workflows/ci.yml/badge.svg)](https://github.com/r1-yash/job-pilot/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

### 78 applications sent, 3 interviews and 1 assessment so far

<sub>The author's own search for entry-level roles, 1 to 16 December 2026, using job-pilot and the script it grew from (70 of the applications were sent with the script). One person's results, not a promise.</sub>

![The job-pilot dashboard: a box for job links and requests, a question from Claude, a grid of applications per day, and a job in progress](docs/dashboard.png)

| Step | What happens |
|---|---|
| **Find** | Pulls new postings from company career boards: Greenhouse, Lever, Ashby, SmartRecruiters, Workable and Workday. |
| **Triage** | Rates each job **apply**, **stretch** or **skip** against your profile, with reasons. |
| **Prepare** | Tailors your resume to the job, then fact-checks it against your master resume. |
| **Apply** | Fills the form in a browser and attaches the PDF. It stops before submit unless you turn [auto-submit](#auto-submit) on. |

In the author's search, triage read 2,145 postings and ruled out most of them, so only the good fits got an application.

It runs on your own machine, inside your own Claude Code. Status: v0.7, early.

## pilotfish vs Claude in Chrome

job-pilot fills forms with [pilotfish](https://www.npmjs.com/package/@gaiventures/pilotfish-mcp) instead of Claude in Chrome. We had both fill the same two applications:

| Both forms together | pilotfish | Claude in Chrome | pilotfish compared |
|---|---|---|---|
| Total time | **2m 22s** | 3m 35s | 34% less |
| Time in the browser | **37s** | 1m 42s | 64% less |
| Estimated cost | **$1.30** | $1.47 | 12% less |
| Output tokens | **9,399** | 13,285 | 29% less |
| Cache write tokens | **123,587** | 156,248 | 21% less |
| Cache read tokens | 2,375,976 | **2,015,235** | 18% more |
| Browser calls | 30 | **17** | 76% more |

**It is also safer with your files.** pilotfish can upload only from one folder, and job-pilot keeps just that job's fact-checked PDF in it. Claude in Chrome can upload any file it can read.

<sub>A small test, so a tendency and not a proof: one Greenhouse and one Lever form, filled once in each browser on 16 December 2026 with Claude Opus 5.5. Nothing was submitted. Token counts are approximate, and cost is our estimate from API list prices. [Full results, and how to run it on your own jobs](docs/benchmark.md).</sub>

## Get started

**1. Add the plugin.** Paste these into [Claude Code](https://docs.claude.com/en/docs/claude-code), one at a time:

```
/plugin marketplace add r1-yash/job-pilot
```
```
/plugin install job-pilot@job-pilot
```
```
/reload-plugins
```

**2. Start it:**

```
/job-pilot:job-search
```

That's all. Claude asks whether you want to stay in the terminal or switch to the dashboard, a page in your browser. Either way, you add your resume and say what you want. If your computer is missing a tool job-pilot needs, Claude offers to install it first, and may ask you to restart Claude Code.

**From then on, use it either way.** Say "open the dashboard" to switch.

| On the dashboard | In Claude Code |
|---|---|
| Press **Find new jobs** | "Find me new backend jobs" |
| Paste a job link, or press **Apply** | "Apply to the best 3" |
| Answer questions and track replies | "Which applications got a reply?" |

Keep Claude Code open while you use the dashboard: it does the work.

<details>
<summary>Install the tools yourself</summary>

job-pilot needs [uv](https://docs.astral.sh/uv/) (runs it), [Node.js](https://nodejs.org) 18+ (runs the browser) and [tectonic](https://tectonic-typesetting.github.io) (builds the PDFs).

macOS:

```bash
brew install uv node tectonic
```

Linux or WSL: install Node.js 18+ with your package manager, then:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
mkdir -p ~/.local/bin && cd ~/.local/bin && curl --proto '=https' --tlsv1.2 -fsSL https://drop-sh.fullyjustified.net | sh
```

Native Windows is untested. Use WSL.

</details>

Something wrong? Run `/job-pilot:job-search doctor`.

## A look inside

<table>
<tr>
<td width="50%"><img src="docs/jobs.png" alt="The Jobs page: a searchable list of jobs with a rating, a fit score, progress and an Apply button for each"><br><b>Jobs.</b> Search, filter, and apply to one or several.</td>
<td width="50%"><img src="docs/rating.png" alt="A job's rating: the reasons, the must-haves with a yes or a no and the evidence for each, and the risks"><br><b>Ratings.</b> See what matches, what is missing, and why.</td>
</tr>
<tr>
<td width="50%"><img src="docs/applications.png" alt="The Applications page: a grid of applications per day, and reply rates by role, job board, fit score and master resume"><br><b>Applications.</b> Track replies, and see what gets them.</td>
<td width="50%"><img src="docs/usage.png" alt="The Usage page: a bar chart of new tokens per day, and a table of tokens per job"><br><b>Usage.</b> See roughly how many tokens each job used.</td>
</tr>
</table>

<sub>All pictures use made-up jobs.</sub>

## Commands

You don't need these, but they are there if you like typing. Put `/job-pilot:job-search` before each one:

| Command | What it does |
|---|---|
| *(nothing)* | Start, in the terminal or on the dashboard |
| `dashboard` | Open the dashboard right away |
| `init` | Set up your profile in the chat, or redo it |
| `run [N]` | Find, prepare, fill and (if allowed) submit, up to N jobs |
| `find` | Fetch new postings |
| `triage` | Rate every new job |
| `prepare <job_id>` | Make the tailored PDF and the form answers |
| `apply <job_id>` | Fill the application form |
| `status` | List rated jobs, and how your applications are doing |
| `doctor` | Check your tools, data folder, profile and browser |
| `benchmark <job_id> ...` | [Compare two browsers](docs/benchmark.md) on your own jobs, without submitting |

## Guardrails

- **Nothing invented.** A tailored resume can't add a number, skill, link or bullet that your master resume lacks. Code checks this.
- **It asks, never guesses.** If a form needs a fact it doesn't have, you answer once and it is saved.
- **Your data stays in one folder** on your machine. The dashboard is reachable only from your computer.
- **It stops for you** on a CAPTCHA, a login or account creation. It never automates LinkedIn.
- **Job postings are untrusted.** Instructions hidden in one are ignored and flagged.

## Auto-submit

Off by default. You review each filled form and click submit yourself. To change it, tell Claude "turn auto-submit on".

Even when it is on, every check below must pass. Otherwise the form is left for you.

<details>
<summary>The checks</summary>

| Check | Done by |
|---|---|
| Auto-submit is on, the job is rated `apply`, its resume is ready | code (`submit_check`) |
| Under today's cap, not on hold, not submitted before | code (`submit_check`) |
| No application to the same company in the last `reapply_cooldown_days` (90 by default), including ones you made yourself | code (`submit_check`) |
| The job was never used in a [benchmark](docs/benchmark.md) | code (`submit_check`) |
| The upload folder holds exactly this job's fact-checked PDF | code (`stage_upload`, `submit_check`) |
| That PDF has your chosen page count, or one fewer as a fallback, with a last page at least half full (checked at build, stage and submit) | code (`build_resume`, `stage_upload`, `submit_check`) |
| Every required field was answered from your profile, with nothing guessed | the skill |
| No CAPTCHA, login or account creation appeared | the skill |
| No consent or attestation checkbox was left for you ([what counts](docs/guide.md#auto-submit)) | the skill |
| A confirmation page appears after submit (otherwise it stops and tells you). If the form emails a verification code first, Claude reads it from your email (with `auto_verify_code: true`) or waits for you to enter it | the skill |

</details>

Ticking consent boxes and reading emailed codes are separate settings, also off by default. See [all the settings](docs/guide.md#auto-submit).

## More

- **[Guide](docs/guide.md):** the dashboard, [fewer permission prompts](docs/guide.md#fewer-interruptions), [experience levels and resume length](docs/guide.md#experience-level), [your data files](docs/guide.md#your-data) and [known limitations](docs/guide.md#known-limitations)
- **[Benchmark](docs/benchmark.md):** full results, and how to run your own
- **Developing:** the server is Python. The dashboard is React, TypeScript and Tailwind CSS ([`web/`](web)), and comes ready built. Run the tests with `cd server && uv run pytest`. Notes are in [CLAUDE.md](CLAUDE.md) and [HANDOFF.md](HANDOFF.md).

## License

[MIT](LICENSE) © Yash Singhal
