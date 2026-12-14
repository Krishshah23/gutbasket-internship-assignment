# CLAUDE.md

Context for AI coding tools working in this repo.

## What this is

A take-home assignment for a made-up D2C coffee brand, "Daily Brew". Two parts:

- **Part B — Brew Buddy:** a customer-support bot. `baseline.py` is the given starter (whole KB in every prompt, big model). We build a cheaper version and prove it with measured numbers.
- **Part C — "Where is my order?" tool:** an internal Flask + SQLite app for the support team (search, suggested replies, flags).

Graders care most about: honest, reproducible numbers; code the author can explain; and how well AI output was checked. Prefer small and obvious over clever.

## Layout

```
kb/                 YAML knowledge base, one file per topic (list of {id, topic, keywords, text})
eval/questions.txt  15 test questions, one per line
eval/expected.md    what a good answer to each question must contain
eval/scoring_sheet*.md   hand-graded answers (the author grades; never fill scores in)
eval/run_logs/      console logs of API runs
llm.py              the one place that calls the LLM (Groq); returns (text, in_tokens, out_tokens); paces to the TPM limit
baseline.py         the given starter code — keep it as close to the original as possible
retrieval.py        hand-written BM25 over KB text + keywords; kb-003 forced in for medical questions
order_router.py     regex rules: clear order-status question with no escalation signs -> fixed reply, no LLM
brewbuddy.py        optimized version: order_router -> retrieval -> same model as baseline
evaluate.py         `run optimized|baseline` (API) and `report` (no API) -> results_summary.md
results_*.json      raw results per run; results_baseline.json is the first run and must never be rewritten
tests/              pytest, no API calls (the LLM is faked); test_part_c_*.py cover Part C
ai-logs/            exported AI session transcripts

part_c/                    Part C, the order tool (Flask + SQLite)
  config.py                AS_OF_DATE (2026-11-27 00:00, "now" everywhere), DELAY_DAYS, paths, column lists
  data/sample/             the brief's 4 orders + 2 tickets, copied verbatim
  data/generated/          1,000 orders + 147 tickets written by generate_data.py (seed 42), sample rows included
  data/README.md           what is made up, assumed or copied, and the generated counts
  generate_data.py         the data generator; generate(scale=100) gives the benchmark's 100,000 orders, in memory only
  schema.sql, build_db.py  2 tables; 3 CREATE INDEX + 3 automatic (PRIMARY KEY/UNIQUE) indexes; build_db loads the CSVs into part_c/orders.db (gitignored)
  queries.py               all the SQL; DELAYED is the only definition of "delayed"
  replies.py               suggested-reply templates (facts from kb-004/017/018), no LLM
  app.py, templates/       the 3 read-only pages: / (search), /tickets, /flags
  benchmark.py             indexed vs no-index timing on 100,000 orders -> benchmark_results.md
  benchmark_results_first_run.md   the first run, replaced (README says why); kept as is, never rewritten
```

## How to run

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env   # then add GROQ_API_KEY
.venv\Scripts\python -m pytest              # no API calls
.venv\Scripts\python evaluate.py report     # no API calls
.venv\Scripts\python evaluate.py run optimized   # API: 14 calls
.venv\Scripts\python -m part_c.build_db      # Part C (no API): build part_c/orders.db from the CSVs
.venv\Scripts\python -m part_c.app           # Part C: http://127.0.0.1:5000
.venv\Scripts\python -m part_c.generate_data # Part C: rewrite the CSVs (identical output)
.venv\Scripts\python -m part_c.benchmark --machine "..."   # Part C: a minute or two; rewrites part_c/benchmark_results.md
```

The free tier allows 100 requests/day for `gpt-oss-120b`; a full run uses 14–15. Don't re-run casually.

On this machine `python` is not on PATH; use `py` or `.venv\Scripts\python`.

## Conventions

- Python 3.11+, standard library first. Ask before adding a dependency.
- Provider: Groq free tier. Models: `openai/gpt-oss-120b` (big / baseline) and `openai/gpt-oss-20b` (small), both with `reasoning_effort="low"` so the comparison is fair. Model IDs and prices live in `llm.py` only. (Groq's Llama models are enterprise-only, so they're not an option.)
- Free tier is ~8K tokens/minute: `llm.py` waits out 429s itself and records the wait in `rate_limit_wait_s`. Latency in the README = `latency_s - rate_limit_wait_s`.
- Token counts come from `response.usage`, never estimates. Reasoning tokens are billed, so they stay in the counts.
- Phone numbers, order IDs, AWBs and pincodes are **strings**. Parse CSVs with the `csv` module (the `items` column has quoted commas).
- Part C uses a fixed `AS_OF_DATE` for "now" so flags are reproducible: use `config.AS_OF_DATE`, never `datetime.now()`.
- Random data generators use a fixed seed.
- Part C data is all made up and must stay labelled: every row has `source` (`sample` = copied from the brief, `generated` = invented), the pages tag sample rows and show assumed values (the sample orders' `shipped_at`) as "(assumed)".
- Part C "delayed" = status `shipped` and shipped more than `DELAY_DAYS` before `AS_OF_DATE`. Returned orders are deliberately not delayed (README explains why). Change the rule only in `queries.DELAYED`, then update the returned-orders note in `part_c/templates/flags.html` and the tests that pin the rule.
- The Part C app only reads: read-only connection, GET routes, no LLM.

## Do not

- Do not rewrite `baseline.py`'s logic. Only `call_llm` is filled in (delegating to `llm.py`).
- Do not run `baseline.py` directly: it overwrites `results_baseline.json` (the graded first run). Use `evaluate.py run baseline`, which writes `results_baseline_paced.json`.
- Do not change KB content after the baseline is measured without re-running every version.
- Do not invent or round numbers in the README. Every number must come from a results file in the repo.
- Do not edit `part_c/data/sample/` (verbatim from the brief), or hand-edit `part_c/data/generated/` or `part_c/benchmark_results.md`: re-run the script that writes them. After re-running the benchmark, copy its new table rows into the README and re-check every number quoted in the README's benchmark section (two tests check both against the results file).
- Do not commit `.env`, API keys, or `docs/*.pdf`.
- Do not write entries in `AI_NOTES.md` — the author writes those from real incidents.
