"""The one module that talks to the LLM provider (Groq).

Every version of Brew Buddy (baseline and ours) calls `call_llm` from here, so the
only differences between versions are the ones we make on purpose: the prompt and
the model.
"""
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

# The free tier allows ~8K tokens/minute, so 429s are expected. We wait them out
# ourselves (instead of letting the SDK retry silently) so we can record the waiting
# time and keep it out of the latency numbers.
MAX_RATE_LIMIT_RETRIES = 6
last_wait_s = 0.0  # seconds spent waiting on 429s during the most recent call

_client = None


def _get_client():
    global _client
    if _client is None:
        _client = groq.Groq(max_retries=0)  # reads GROQ_API_KEY
    return _client


def call_llm(system, user, model=BIG_MODEL):
    """Return (answer_text, input_tokens, output_tokens), as baseline.py expects."""
    global last_wait_s
    last_wait_s = 0.0
    for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
        try:
            response = _get_client().chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                max_completion_tokens=MAX_TOKENS,
                reasoning_effort=REASONING_EFFORT,
                include_reasoning=False,  # still billed; just not returned
            )
            break
        except groq.RateLimitError as e:
            if attempt == MAX_RATE_LIMIT_RETRIES:
                raise
            wait = float(e.response.headers.get("retry-after", 10))
            print(f"  rate limited, waiting {wait:.0f}s")
            time.sleep(wait)
            last_wait_s += wait

    choice = response.choices[0]
    text = choice.message.content or ""
    if choice.finish_reason != "stop":
        # Make truncations and other odd endings visible in the results file.
        text += f"\n[finish_reason={choice.finish_reason}]"
    return text, response.usage.prompt_tokens, response.usage.completion_tokens
