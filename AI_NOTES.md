# AI notes

I built this project with Claude Code (one long session, exported in `ai-logs/`). These are real incidents from that session: where the AI got something wrong, and where I chose a different approach from its suggestion. Each one can be checked against the log and the files named.

This file was drafted by the AI from the session log at my request and then reviewed by me.

## AI mistakes

### 1. The benchmark loop made indexes look worse than they are (Part C)
- **What went wrong:** the first version of `part_c/benchmark.py` switched between the indexed and the non-indexed database on every single call. A full table scan on the non-indexed database slowed down the indexed query that ran right after it, so the "with indexes" times came out too high.
- **How it was found:** a review step the AI ran before finishing the checkpoint (separate AI agents reading the benchmark code) flagged it. It was then reproduced on a smaller copy of the data, comparing the old loop with the new one.
- **What was done:** each database now runs all its timings for a query in one block, and the two take turns going first. The benchmark was re-run once. The first run's results are kept unchanged in `part_c/benchmark_results_first_run.md`, and the README explains why they were replaced.
- **Lesson:** a benchmark's measurement loop can bias the result by itself, so it needs reviewing like any other code.

### 2. Committing changed the graded baseline file (Part B, Day 1)
- **What went wrong:** when making the Day 1 commit, the AI didn't check what Git does to line endings on Windows. My setting `core.autocrlf=input` stored `results_baseline.json` with converted line endings, so the committed file's checksum (`927b852b…`) no longer matched the original graded run (`b33b03fb…`).
- **How it was found:** I had asked for the baseline files and their checksums to be preserved, so the checksums were compared after committing.
- **What was done:** `.gitattributes` now stores `results_*.json` byte for byte, and the commit was amended. The checksum was checked again before the later commits.

### 3. A wrong guess about Groq's rate limits (Part B, Day 2)
- **What went wrong:** pacing didn't prevent some 429 (rate-limit) errors in the optimized run. The AI's first explanation was that Groq counts `max_completion_tokens` up front.
- **How it was found:** it was tested before anything was changed. Two test requests, and later Groq's own error message (`Requested 2159` for a 1,838-token prompt), showed the guess was wrong.
- **What was done:** the code was not changed on the guess. Logging of 429 details was added instead, and the README discloses that pacing reduces 429s but can't guarantee zero. Latency stays honest because API time and waiting time are recorded separately.

### 4. A wrong statement about line endings (Part C commit)
- **What went wrong:** before the Part C commit, the AI told me every file in the working copy used Windows (CRLF) line endings and that the committed README did too. That was false: its check (`grep` for `\r` in Git Bash) gave wrong results.
- **How it was found:** during the pre-commit checks, `git ls-files --eol` and a byte count in Python disagreed with the earlier claim.
- **What was done:** the AI corrected the statement before committing. Only three files had CRLF on disk, and Git stores all of them with LF, so the commit itself was not affected.

## Where I chose a different approach

### Measuring latency honestly instead of the AI's shortcuts (Part B, Day 2)
After the first baseline run hit rate limits on 10 of 15 calls, the AI proposed two things:
1. adding a fixed 8-second delay between questions, to avoid rate limits;
2. reporting the baseline's latency over only its 5 calls that were never rate-limited.

I rejected both. A fixed delay doesn't prove anything about rate limits, so I asked for pacing based on actual token usage and Groq's tokens-per-minute limit, with API latency, rate-limit wait and total time recorded separately. Comparing 5 hand-picked baseline calls against all optimized calls isn't a fair comparison, so I asked to keep all 15 and disclose the rate-limit problem instead. That is what `llm.py` and the README's "Problems found while measuring" section now do.

### Other choices I made
- **Groq's free tier instead of a paid API.** I first picked Claude (Haiku and Sonnet), then switched to Groq's free tier so the project costs nothing. The AI had listed both as options, so this wasn't against its advice. The trade-off is rate limits, which the README discloses.
- **Stopping at "good enough."** On Day 2 I decided to keep my manual grading as it was and run no more refinements or extra evaluations, so I could move on to Part C.
