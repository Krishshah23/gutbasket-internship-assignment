"""Tests for how evaluate.py counts things. No API calls."""
import pytest

import evaluate


def llm_row(tokens_in=100, tokens_out=10, api=0.5, wait=0.0):
    return {"question": "q", "answer": "a", "route": "llm", "input_tokens": tokens_in,
            "output_tokens": tokens_out, "api_latency_s": api, "rate_limit_wait_s": wait,
            "wall_clock_s": api + wait}


SKIPPED_ROW = {"question": "q", "answer": "a", "route": "skipped_llm", "input_tokens": 0, "output_tokens": 0,
               "api_latency_s": 0.0, "rate_limit_wait_s": 0.0, "wall_clock_s": 0.001}


def test_skipped_question_counts_as_zero_tokens_in_overall_average_only():
    s = evaluate.summarize([llm_row(tokens_in=200, tokens_out=20), SKIPPED_ROW])
    assert s["avg_in"] == 100 and s["avg_out"] == 10          # all questions: skip counts as 0
    assert s["llm_avg_in"] == 200 and s["llm_avg_out"] == 20  # LLM calls only
    assert s["llm_calls"] == 1 and s["skipped"] == [2]


def test_latency_excluding_waits_uses_real_time_of_skipped_question():
    s = evaluate.summarize([llm_row(api=0.8, wait=6.0), SKIPPED_ROW])
    assert s["avg_answer_time"] == pytest.approx((0.8 + 0.001) / 2)
    assert s["avg_api_latency"] == pytest.approx(0.8)          # LLM calls only


def test_few_milliseconds_of_overhead_is_not_counted_as_a_rate_limit_wait():
    s = evaluate.summarize([llm_row(wait=0.007), llm_row(wait=6.0), llm_row(wait=0.0)])
    assert s["rate_limited_calls"] == 1


def test_first_baseline_run_rows_have_no_api_latency():
    # baseline.py rows only have latency_s (total) and rate_limit_wait_s
    row = {"question": "q", "answer": "a", "input_tokens": 10, "output_tokens": 1,
           "latency_s": 3.0, "rate_limit_wait_s": 2.0}
    s = evaluate.summarize([row])
    assert s["avg_api_latency"] is None
    assert s["avg_answer_time"] == pytest.approx(1.0)
    assert s["avg_wall_clock"] == pytest.approx(3.0)


def test_cost_formula_uses_per_million_prices():
    usd = evaluate.cost_usd({"input_tokens": 1_000_000, "output_tokens": 1_000_000})
    assert usd == pytest.approx(0.33 + 0.71)


def test_refuses_to_overwrite_first_baseline_run(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # even if the guard broke, the real file is never touched
    with pytest.raises(AssertionError):
        evaluate.save("results_baseline.json", [])
    assert not (tmp_path / "results_baseline.json").exists()
