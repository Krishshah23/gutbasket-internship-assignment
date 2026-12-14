"""Run the eval questions and compare versions.

    py evaluate.py run optimized   -> results_optimized.json        (calls the API)
    py evaluate.py run baseline    -> results_baseline_paced.json   (calls the API; same baseline
                                      code, re-run with pacing so latency can be split cleanly)
    py evaluate.py report          -> results_summary.md + eval/scoring_sheet_optimized.md (no API)

results_baseline.json (the first baseline run, written by baseline.py) is never written here.
"""
import json
import os
import re
import sys

import llm

QUESTIONS_FILE = "eval/questions.txt"
EXPECTED_FILE = "eval/expected.md"
PROTECTED = "results_baseline.json"

# Exchange rate for the ₹ column. Source: x-rates.com, "1.00 USD = 92.158449 INR", Dec 14, 2026 17:55 UTC.
USD_TO_INR = 92.158449
USD_TO_INR_SOURCE = "x-rates.com, Dec 14, 2026 17:55 UTC"

VERSIONS = {
    # label: (results file, scoring sheet with hand grades or None, description)
    "Baseline (first run)": ("results_baseline.json", "eval/scoring_sheet.md",
                             "baseline.py as given: whole KB, gpt-oss-120b"),
    "Baseline (paced re-run)": ("results_baseline_paced.json", None,
                                "same baseline code, re-run with token-based pacing"),
    "Optimized": ("results_optimized.json", "eval/scoring_sheet_optimized.md",
                  "brewbuddy.py: order skip + top-3 retrieval, gpt-oss-120b"),
}


def load_questions():
    return [q.strip() for q in open(QUESTIONS_FILE, encoding="utf-8") if q.strip()]


def save(path, results):
    assert path != PROTECTED, "never overwrite the first baseline run"
    json.dump(results, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)


# --- run ---------------------------------------------------------------------------

def run(version):
    questions = load_questions()
    results = []
    for i, q in enumerate(questions, 1):
        print(f"[{i}/{len(questions)}] {q[:60]}")
        if version == "optimized":
            import brewbuddy
            results.append(brewbuddy.answer(q))
        elif version == "baseline":
            import baseline
            row = baseline.answer(q)  # unchanged baseline code path
            row.update(route="llm", api_latency_s=llm.last_timing["api_latency_s"],
                       rate_limit_wait_s=llm.last_timing["rate_limit_wait_s"],
                       wall_clock_s=llm.last_timing["wall_clock_s"])
            results.append(row)
        else:
            sys.exit("version must be 'optimized' or 'baseline'")
    out = "results_optimized.json" if version == "optimized" else "results_baseline_paced.json"
    save(out, results)
    print("wrote", out)


# --- report ------------------------------------------------------------------------

def cost_usd(row, model=llm.BIG_MODEL):
    price = llm.PRICES_USD_PER_MTOK[model]
    return (row["input_tokens"] * price["input"] + row["output_tokens"] * price["output"]) / 1_000_000


def avg(values):
    values = list(values)
    return sum(values) / len(values) if values else None


# rate_limit_wait_s = wall-clock minus the successful request, so it also holds a few ms of our own
# Python overhead. Every real wait in our runs was >= 1 s and every non-wait < 0.01 s; a call
# only counts as "waited" above this threshold.
WAITED_THRESHOLD_S = 0.5


def wall_clock(row):
    # The first baseline run (written by baseline.py) calls total time "latency_s".
    return row.get("wall_clock_s", row.get("latency_s"))


def summarize(results):
    llm_rows = [r for r in results if r.get("route", "llm") == "llm"]
    has_split = all("api_latency_s" in r for r in results)
    return {
        "n": len(results),
        "llm_calls": len(llm_rows),
        "skipped": [i for i, r in enumerate(results, 1) if r.get("route") == "skipped_llm"],
        # averages over ALL questions: a skipped question counts as 0 tokens / ₹0
        "avg_in": avg(r["input_tokens"] for r in results),
        "avg_out": avg(r["output_tokens"] for r in results),
        "inr_per_1000": avg(cost_usd(r) for r in results) * 1000 * USD_TO_INR,
        # averages over LLM calls only
        "llm_avg_in": avg(r["input_tokens"] for r in llm_rows),
        "llm_avg_out": avg(r["output_tokens"] for r in llm_rows),
        "llm_inr_per_1000": avg(cost_usd(r) for r in llm_rows) * 1000 * USD_TO_INR,
        # latency
        # time spent answering, without free-tier rate-limit waiting, over ALL questions
        # (an LLM call: its API latency; a skipped question: its real ~1 ms)
        "avg_answer_time": avg(wall_clock(r) - r["rate_limit_wait_s"] for r in results),
        "avg_api_latency": avg(r["api_latency_s"] for r in llm_rows) if has_split else None,
        "avg_wait": avg(r["rate_limit_wait_s"] for r in results),
        "avg_wall_clock": avg(wall_clock(r) for r in results),
        "rate_limited_calls": sum(1 for r in results if r["rate_limit_wait_s"] > WAITED_THRESHOLD_S),
    }


def read_scores(sheet):
    """Count Good/Partial/Bad from the Score column (second-to-last cell) of a scoring sheet."""
    if not sheet or not os.path.exists(sheet):
        return None
    scores = []
    for line in open(sheet, encoding="utf-8"):
        if re.match(r"\|\s*\d+\s*\|", line):
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]
            scores.append(cells[-2])
    graded = [s for s in scores if s in ("Good", "Partial", "Bad")]
    if len(graded) < len(scores):
        return f"not graded yet ({len(graded)}/{len(scores)})"
    return f"{graded.count('Good')} Good / {graded.count('Partial')} Partial / {graded.count('Bad')} Bad"


def make_optimized_sheet(results):
    """Create the blank scoring sheet for the optimized run. Never overwrites existing grades."""
    path = VERSIONS["Optimized"][1]
    if os.path.exists(path):
        return
    expected = {}
    for line in open(EXPECTED_FILE, encoding="utf-8"):
        m = re.match(r"\|\s*(\d+)\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", line)
        if m:
            expected[int(m.group(1))] = (m.group(2), m.group(3))
    cell = lambda s: s.strip().replace("|", "\\|").replace("\n", "<br>")
    lines = ["# Scoring sheet: optimized", "",
             "Score each answer against the **Expected** column (copied from `eval/expected.md`).",
             "Fill **Score** with `Good`, `Partial` or `Bad`. Answers are copied unchanged from `results_optimized.json`.", "",
             "| # | Type | Question | Expected (good answer must…) | Route / KB sent | Optimized answer | Score | Notes |",
             "|---|------|----------|------------------------------|-----------------|------------------|-------|-------|"]
    for i, r in enumerate(results, 1):
        kind, exp = expected[i]
        route = "no LLM (fixed reply)" if r["route"] == "skipped_llm" else ", ".join(r["retrieved_ids"]) or "(none)"
        lines.append(f"| {i} | {kind} | {cell(r['question'])} | {cell(exp)} | {route} | {cell(r['answer'])} |  |  |")
    open(path, "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    print("wrote", path)


def fmt(x, digits=1):
    return "n/a" if x is None else f"{x:,.{digits}f}"


def report():
    questions = load_questions()
    main_rows, latency_rows, notes = [], [], []
    for label, (path, sheet, desc) in VERSIONS.items():
        if not os.path.exists(path):
            notes.append(f"- {label}: `{path}` not run yet.")
            continue
        results = json.load(open(path, encoding="utf-8"))
        assert [r["question"] for r in results] == questions, f"{path} doesn't match {QUESTIONS_FILE}"
        if label == "Optimized":
            make_optimized_sheet(results)
        s = summarize(results)
        main_rows.append(f"| {label} | {fmt(s['avg_in'])} | {fmt(s['avg_out'])} | {fmt(s['inr_per_1000'], 2)} "
                         f"| {fmt(s['avg_answer_time'], 2)} | {s['llm_calls']}/{s['n']} "
                         f"| {read_scores(sheet) or 'not graded (latency re-run)'} |")
        latency_rows.append(f"| {label} | {fmt(s['avg_api_latency'], 2)} | {fmt(s['avg_wait'], 2)} "
                            f"| {fmt(s['avg_wall_clock'], 2)} | {s['rate_limited_calls']}/{s['n']} |")
        notes.append(f"- **{label}** ({desc}): LLM-calls-only averages: {fmt(s['llm_avg_in'])} input / "
                     f"{fmt(s['llm_avg_out'])} output tokens, ₹{fmt(s['llm_inr_per_1000'], 2)} per 1,000. "
                     f"Skipped questions: {s['skipped'] or 'none'}.")

    p = llm.PRICES_USD_PER_MTOK[llm.BIG_MODEL]
    out = [
        "# Results summary (generated by `evaluate.py report`; do not edit by hand)", "",
        "| Version | Avg input tokens | Avg output tokens | Est. ₹ per 1,000 questions "
        "| Avg latency, excl. rate-limit waits (s) | LLM calls | Good answers (hand-graded) |",
        "|---|---|---|---|---|---|---|",
        *main_rows, "",
        "**Latency detail**", "",
        "| Version | Avg API latency, LLM calls only (s) | Avg rate-limit wait (s) | Avg wall-clock (s) "
        f"| Calls that waited > {WAITED_THRESHOLD_S} s |",
        "|---|---|---|---|---|",
        *latency_rows, "",
        "**How it's counted**", "",
        "- Averages are over all 15 questions. A question answered without an LLM call counts as 0 input "
        "and 0 output tokens and ₹0. These are the real values, not estimates.",
        "- Output tokens include the model's reasoning tokens (billed, not shown).",
        f"- Cost per question = (input × ${p['input']} + output × ${p['output']}) / 1,000,000, using Groq's "
        f"published `{llm.BIG_MODEL}` prices (checked {llm.PRICES_CHECKED_ON}). "
        f"₹ per 1,000 = average cost × 1,000 × {USD_TO_INR} ({USD_TO_INR_SOURCE}). Actual spend on the free tier was ₹0.",
        "- Avg latency, excl. rate-limit waits = wall-clock minus rate-limit wait, averaged over all 15 "
        "questions. For an LLM call that is its API latency; for a skipped question it is the real time "
        "the fixed reply took.",
        "- API latency = the successful request only. Rate-limit wait = pacing sleeps, 429 sleeps, rejected "
        "requests and a few ms of our own overhead. Wall-clock = everything.",
        "- The first baseline run (`baseline.py`) only recorded total time and 429 sleep time, so its API "
        "latency is n/a and its 'excl. rate-limit waits' figure still contains the time of the rejected "
        "requests (overstated). The paced re-run exists to give the baseline a clean latency number.", "",
        "**Per version**", "", *notes,
    ]
    open("results_summary.md", "w", encoding="utf-8", newline="\n").write("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    if sys.argv[1:2] == ["run"] and len(sys.argv) == 3:
        run(sys.argv[2])
    elif sys.argv[1:] == ["report"]:
        report()
    else:
        sys.exit(__doc__)
