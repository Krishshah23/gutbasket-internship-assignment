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
llm.py              the one place that calls the LLM (Groq); returns (text, in_tokens, out_tokens)
baseline.py         the given starter code — keep it as close to the original as possible
part_c/             (Day 3) order tool
ai-logs/            exported AI session transcripts
```

## How to run

```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env   # then add GROQ_API_KEY
.venv\Scripts\python baseline.py
```

On this machine `python` is not on PATH; use `py` or `.venv\Scripts\python`.

## Conventions

- Python 3.11+, standard library first. Ask before adding a dependency.
- Provider: Groq free tier. Models: `openai/gpt-oss-120b` (big / baseline) and `openai/gpt-oss-20b` (small), both with `reasoning_effort="low"` so the comparison is fair. Model IDs and prices live in `llm.py` only. (Groq's Llama models are enterprise-only, so they're not an option.)
- Free tier is ~8K tokens/minute: `llm.py` waits out 429s itself and records the wait in `rate_limit_wait_s`. Latency in the README = `latency_s - rate_limit_wait_s`.
- Token counts come from `response.usage`, never estimates. Reasoning tokens are billed, so they stay in the counts.
- Phone numbers, order IDs, AWBs and pincodes are **strings**. Parse CSVs with the `csv` module (the `items` column has quoted commas).
- Part C uses a fixed `AS_OF_DATE` for "now" so flags are reproducible.
- Random data generators use a fixed seed.

## Do not

- Do not rewrite `baseline.py`'s logic. Only `call_llm` is filled in (delegating to `llm.py`).
- Do not change KB content after the baseline is measured without re-running every version.
- Do not invent or round numbers in the README. Every number must come from a results file in the repo.
- Do not commit `.env`, API keys, or `docs/*.pdf`.
- Do not write entries in `AI_NOTES.md` — the author writes those from real incidents.
