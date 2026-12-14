# baseline.py: the naive version. Sends the WHOLE knowledge base every time.
# Kept as given. Only these changes, each marked "CHANGED":
#   1. call_llm is plugged in (delegates to llm.py, big model).
#   2. each result also records time spent waiting on rate limits.
#   3. the results file is opened with encoding="utf-8" (see comment at the bottom).
import glob, time, json

import llm  # CHANGED: provider code lives in llm.py so every version shares it


def load_kb():
    text = ""
    for path in sorted(glob.glob("kb/*")):
        text += open(path, encoding="utf-8").read() + "\n"
    return text


SYSTEM_PROMPT = """You are Brew Buddy, the friendly assistant for Daily Brew coffee.
Answer ONLY using the knowledge base below. If the answer is not in it, say you
are not sure and offer to connect the customer to the support team.
Never give medical advice.

KNOWLEDGE BASE:
{kb}
"""


def call_llm(system, user):
    """Plug in your provider here (Claude, OpenAI, Gemini, Groq...).
    Must return: (answer_text, input_tokens, output_tokens).
    Most provider responses include token usage; use those numbers."""
    return llm.call_llm(system, user, model=llm.BIG_MODEL)  # CHANGED


def answer(question):
    kb = load_kb()
    start = time.time()
    text, tok_in, tok_out = call_llm(SYSTEM_PROMPT.format(kb=kb), question)
    return {"question": question, "answer": text,
            "input_tokens": tok_in, "output_tokens": tok_out,
            "latency_s": round(time.time() - start, 2),
            # CHANGED: seconds of latency_s spent waiting on free-tier rate limits
            "rate_limit_wait_s": llm.last_wait_s}


if __name__ == "__main__":
    questions = [q.strip() for q in open("eval/questions.txt", encoding="utf-8") if q.strip()]
    results = [answer(q) for q in questions]
    # CHANGED: added encoding="utf-8". On Windows the default encoding is cp1252, which
    # can't write "₹" or Hindi text, so json.dump with ensure_ascii=False would crash.
    json.dump(results, open("results_baseline.json", "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print("done:", len(results), "questions")
