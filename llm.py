"""The one module that talks to the LLM provider (Groq).

Every version of Brew Buddy (baseline and ours) calls `call_llm` from here, so the
only differences between versions are the ones we make on purpose.
"""
import re
import time

import groq
from dotenv import load_dotenv

# override=True: values in .env win over variables already set in the shell.
load_dotenv(override=True)

BIG_MODEL = "openai/gpt-oss-120b"
SMALL_MODEL = "openai/gpt-oss-20b"

# Both models are reasoning models. Same effort for both so the comparison is fair.
REASONING_EFFORT = "low"
# Room for reasoning + a short reply. If a reply is ever cut off, finish_reason shows it.
MAX_TOKENS = 4000

# USD per 1M tokens, Groq's published on-demand prices (console.groq.com/docs/models).
# We run on the free tier, so real spend is 0; these prices give the cost a paying
# customer would see, which is what the cost column is about.
PRICES_CHECKED_ON = "2026-12-14"
PRICES_USD_PER_MTOK = {
    BIG_MODEL: {"input": 0.33, "output": 0.71},
    SMALL_MODEL: {"input": 0.17, "output": 0.36},
}

# --- Rate limits ---------------------------------------------------------------
# The free tier allows a fixed number of tokens per minute (TPM) per model. Groq
# reports the budget on every response:
#   x-ratelimit-remaining-tokens  tokens still available in the current window
#   x-ratelimit-reset-tokens      time until that budget is fully refilled ("7.66s", "1m2.5s")
# Pacing rule: before a call, if the tokens left are fewer than the tokens the previous
# call to this model actually used, wait until Groq says the budget resets. That uses
# real usage and Groq's own numbers, not a guessed delay. A 429 can still happen
# (e.g. a longer prompt than last time); we then wait the `retry-after` Groq sends.
MAX_RATE_LIMIT_RETRIES = 6
# Pulls e.g. "tokens per minute", "TPM", "Limit 8000", "Used 7412", "Requested 382" out of a 429 message.
_LIMIT_INFO = re.compile(r"on (\w+ per \w+) \((\w+)\): (Limit \d+), (Used \d+), (Requested \d+)")
_budget = {}  # model -> {"remaining": int, "reset_at": monotonic time, "last_used": int}

# Timing of the most recent call, in seconds:
#   api_latency_s      the successful request only (what the model/network took)
#   rate_limit_wait_s  everything else: pacing sleeps, 429 sleeps, rejected requests
#   wall_clock_s       the whole call_llm call = api_latency_s + rate_limit_wait_s
last_timing = {"api_latency_s": 0.0, "rate_limit_wait_s": 0.0, "wall_clock_s": 0.0}
last_wait_s = 0.0  # kept for baseline.py, which records it as rate_limit_wait_s

_client = None


def _get_client():
    global _client
    if _client is None:
        _client = groq.Groq(max_retries=0)  # reads GROQ_API_KEY; we handle 429s ourselves
    return _client


def _parse_duration(value):
    """Groq durations look like '7.66s', '1m2.5s' or '850ms'. Return seconds."""
    if not value:
        return 0.0
    seconds = 0.0
    for number, unit in re.findall(r"([\d.]+)(ms|h|m|s)", value):
        seconds += float(number) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
    return seconds


def _wait_for_budget(model):
    state = _budget.get(model)
    if not state:
        return
    wait = state["reset_at"] - time.monotonic()
    if state["remaining"] < state["last_used"] and wait > 0:
        print(f"  pacing: {state['remaining']} tokens left < {state['last_used']} needed, waiting {wait:.1f}s")
        time.sleep(wait)


def call_llm(system, user, model=BIG_MODEL):
    """Return (answer_text, input_tokens, output_tokens), as baseline.py expects.

    Timing details for this call are left in `last_timing`.
    """
    global last_wait_s
    call_start = time.perf_counter()
    _wait_for_budget(model)

    for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
        request_start = time.perf_counter()
        try:
            raw = _get_client().chat.completions.with_raw_response.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                max_completion_tokens=MAX_TOKENS,
                reasoning_effort=REASONING_EFFORT,
                include_reasoning=False,  # reasoning is still billed; just not returned
            )
            api_latency = time.perf_counter() - request_start
            break
        except groq.RateLimitError as e:
            if attempt == MAX_RATE_LIMIT_RETRIES:
                raise
            wait = float(e.response.headers.get("retry-after", 10))
            # Log which limit was hit and Groq's numbers (not the whole message: it contains the org id).
            info = _LIMIT_INFO.search(str(e))
            detail = ", ".join(info.groups()) if info else "no details in error"
            print(f"  429 rate limited ({detail}), waiting {wait:.0f}s")
            time.sleep(wait)

    response = raw.parse()
    used = response.usage.prompt_tokens + response.usage.completion_tokens
    _budget[model] = {
        "remaining": int(raw.headers.get("x-ratelimit-remaining-tokens", 10**9)),
        "reset_at": time.monotonic() + _parse_duration(raw.headers.get("x-ratelimit-reset-tokens")),
        "last_used": used,
    }
    print(f"  ok: {response.usage.prompt_tokens}+{response.usage.completion_tokens} tokens used; Groq reports "
          f"{_budget[model]['remaining']}/{raw.headers.get('x-ratelimit-limit-tokens')} tokens/min left, "
          f"{raw.headers.get('x-ratelimit-remaining-requests')}/{raw.headers.get('x-ratelimit-limit-requests')} requests/day left")

    wall_clock = time.perf_counter() - call_start
    last_timing.update(
        api_latency_s=round(api_latency, 3),
        rate_limit_wait_s=round(wall_clock - api_latency, 3),
        wall_clock_s=round(wall_clock, 3),
    )
    last_wait_s = last_timing["rate_limit_wait_s"]

    choice = response.choices[0]
    text = choice.message.content or ""
    if choice.finish_reason != "stop":
        # Make truncations and other odd endings visible in the results file.
        text += f"\n[finish_reason={choice.finish_reason}]"
    return text, response.usage.prompt_tokens, response.usage.completion_tokens
