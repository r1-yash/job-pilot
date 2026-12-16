# pilotfish vs Claude in Chrome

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

**How far to trust this.** It is two forms, filled once in each browser on 16 December 2026, so it shows a tendency and not a proof. The speed gap is large. The cost gap is small, and on Greenhouse nearly nothing. Both browsers ran with Claude Opus 5.5, and nothing was submitted. Token counts are approximate. Cost is our estimate from that model's API list prices per million tokens: $4 input, $20 output, $0.20 cache read, and $5 or $8 cache write (kept for 5 minutes or 1 hour). On a Claude subscription you don't pay per token. To check it on your own jobs, [run it yourself](#run-it-yourself).

## Run it yourself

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
