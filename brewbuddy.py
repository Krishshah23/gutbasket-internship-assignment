"""Brew Buddy, optimized version.

Two changes from baseline.py, nothing else:
  1. Order-status questions get a fixed hand-over reply, with no LLM call (order_router.py).
  2. Every other question gets only the 2–3 most relevant KB entries (retrieval.py)
     instead of the whole KB.
Same model and settings as the baseline (llm.BIG_MODEL), so savings come from these two
changes only.
"""
import time

import baseline
import llm
import order_router
import retrieval

# The medical rule (kb-003) is always in the system prompt, so safety never depends
# on retrieval picking kb-003. This is the one wording difference from the baseline prompt.
MEDICAL_RULE = (
    "For pregnancy, heart conditions, medication or any other health question, do not "
    "give advice or a safe amount; tell the customer to consult their doctor."
)
_ANCHOR = "KNOWLEDGE BASE:"
assert _ANCHOR in baseline.SYSTEM_PROMPT  # fail loudly if the baseline prompt ever changes
SYSTEM_PROMPT = baseline.SYSTEM_PROMPT.replace(_ANCHOR, MEDICAL_RULE + "\n\n" + _ANCHOR)

_retriever = retrieval.Retriever(retrieval.load_kb())


def format_entries(entries):
    """Only id + text go to the model; keywords are search metadata."""
    if not entries:
        return "(no relevant entries found)"
    return "\n".join(f"- [{e['id']}] {e['text']}" for e in entries)


def answer(question):
    start = time.perf_counter()

    if order_router.is_order_status_question(question):
        text = order_router.handover_reply(question)
        elapsed = round(time.perf_counter() - start, 3)
        # No LLM call: 0 tokens and ₹0 are the real values, not estimates.
        return {"question": question, "answer": text, "route": "skipped_llm", "retrieved_ids": [],
                "input_tokens": 0, "output_tokens": 0,
                "api_latency_s": 0.0, "rate_limit_wait_s": 0.0, "wall_clock_s": elapsed}

    entries = _retriever.retrieve(question)
    system = SYSTEM_PROMPT.format(kb=format_entries(entries))
    text, tok_in, tok_out = llm.call_llm(system, question, model=llm.BIG_MODEL)
    return {"question": question, "answer": text, "route": "llm",
            "retrieved_ids": [e["id"] for e in entries],
            "input_tokens": tok_in, "output_tokens": tok_out,
            "api_latency_s": llm.last_timing["api_latency_s"],
            "rate_limit_wait_s": llm.last_timing["rate_limit_wait_s"],
            "wall_clock_s": round(time.perf_counter() - start, 3)}


if __name__ == "__main__":
    import sys
    # Ask one question from the command line: python brewbuddy.py "How do I make cold brew?"
    print(answer(" ".join(sys.argv[1:]) or "How do I make cold brew at home?")["answer"])
