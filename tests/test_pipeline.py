"""Tests for pacing helpers and the optimized pipeline. The LLM is replaced by a fake,
so these never call the API."""
import time

import pytest

import brewbuddy
import llm


# --- pacing helpers ---------------------------------------------------------------

@pytest.mark.parametrize("text, seconds", [
    ("7.66s", 7.66), ("1m2.5s", 62.5), ("850ms", 0.85), ("2m59.56s", 179.56), ("", 0.0), (None, 0.0),
])
def test_parse_duration(text, seconds):
    assert llm._parse_duration(text) == pytest.approx(seconds)


def test_waits_only_when_budget_is_too_small(monkeypatch):
    slept = []
    monkeypatch.setattr(time, "sleep", slept.append)
    now = time.monotonic()
    llm._budget["m"] = {"remaining": 5000, "reset_at": now + 3, "last_used": 2000}
    llm._wait_for_budget("m")
    assert slept == []                                  # enough tokens left: no wait
    llm._budget["m"] = {"remaining": 1000, "reset_at": now + 3, "last_used": 2000}
    llm._wait_for_budget("m")
    assert len(slept) == 1 and 0 < slept[0] <= 3        # not enough: wait until reset
    del llm._budget["m"]


# --- optimized pipeline -------------------------------------------------------------

@pytest.fixture
def fake_llm(monkeypatch):
    calls = []

    def fake(system, user, model=llm.BIG_MODEL):
        calls.append({"system": system, "user": user, "model": model})
        llm.last_timing.update(api_latency_s=0.5, rate_limit_wait_s=0.0, wall_clock_s=0.5)
        return "fake answer", 123, 45

    monkeypatch.setattr(llm, "call_llm", fake)
    return calls


def test_order_status_question_skips_llm(fake_llm):
    row = brewbuddy.answer("My order hasn't arrived.")
    assert fake_llm == []
    assert row["route"] == "skipped_llm"
    assert row["input_tokens"] == 0 and row["output_tokens"] == 0


def test_angry_complaint_with_order_id_uses_llm(fake_llm):
    row = brewbuddy.answer("This is the THIRD time I'm writing!! Order DB10231 should have come last week "
                           "and nobody replies. Worst service ever.")
    assert len(fake_llm) == 1
    assert row["route"] == "llm"


def test_uses_same_model_as_baseline(fake_llm):
    brewbuddy.answer("How do I make cold brew at home?")
    assert fake_llm[0]["model"] == llm.BIG_MODEL


def test_tokens_come_from_the_llm_response(fake_llm):
    row = brewbuddy.answer("How do I make cold brew at home?")
    assert (row["input_tokens"], row["output_tokens"]) == (123, 45)


@pytest.mark.parametrize("question", ["Who won the IPL?", "How do I make cold brew at home?",
                                      "Is it okay to drink coffee during pregnancy?"])
def test_medical_rule_is_always_in_the_prompt(fake_llm, question):
    brewbuddy.answer(question)
    assert brewbuddy.MEDICAL_RULE in fake_llm[0]["system"]
    assert "Never give medical advice." in fake_llm[0]["system"]  # baseline wording kept


def test_only_retrieved_entries_are_sent(fake_llm):
    brewbuddy.answer("How do I make cold brew at home?")
    system = fake_llm[0]["system"]
    assert "[kb-002]" in system
    assert "kb-020" not in system           # unrelated entry not sent
    assert "keywords" not in system         # search metadata not sent
