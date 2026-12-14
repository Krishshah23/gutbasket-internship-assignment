"""Retrieval tests. No API calls. Most queries are NOT from eval/questions.txt,
so these check general behaviour rather than the 15 questions we measured on."""
import pytest

import retrieval


@pytest.fixture(scope="module")
def r():
    return retrieval.Retriever(retrieval.load_kb())


def ids(entries):
    return [e["id"] for e in entries]


# --- relevant queries: the right entry comes first ---------------------------------

@pytest.mark.parametrize("question, best", [
    ("How do I make cold brew at home?", "kb-002"),
    ("What is the price of the hazelnut cold brew?", "kb-013"),
    ("Do you accept cash on delivery?", "kb-019"),
    ("Is shipping free?", "kb-016"),
    ("Can I cancel my order?", "kb-017"),
    ("What grind should I use for a French press?", "kb-008"),
    ("Can I use BREW15 with Subscribe & Save?", "kb-015"),
])
def test_relevant_entry_ranks_first(r, question, best):
    assert ids(r.retrieve(question))[0] == best


def test_never_more_than_top_k(r):
    for q in ["cold brew coffee beans instant price order delivery storage caffeine",
              "How do I make cold brew at home?"]:
        assert len(r.retrieve(q)) <= retrieval.TOP_K


def test_offer_question_gets_both_offer_and_subscription_entries(r):
    # The answer needs both rules: BREW15 terms (kb-015) and Subscribe & Save (kb-014).
    assert {"kb-015", "kb-014"} <= set(ids(r.retrieve("Can I use BREW15 with Subscribe & Save?")))


# --- irrelevant queries: nothing is sent -------------------------------------------

@pytest.mark.parametrize("question", [
    "Who won the IPL?",
    "Tell me a joke",
    "What is the weather in Mumbai today?",
    "Who is the prime minister?",
])
def test_off_topic_returns_nothing(r, question):
    assert r.retrieve(question) == []


# --- Hinglish: matched through the KB keywords --------------------------------------

@pytest.mark.parametrize("question, best", [
    ("cold brew kitne din chalega fridge mein?", "kb-001"),
    ("cold brew ghar pe kaise banaye?", "kb-002"),
    ("paisa wapas kab milega? bottle toot gaya", "kb-018"),
    ("hazelnut wala kitne ka hai?", "kb-013"),
])
def test_hinglish(r, question, best):
    assert ids(r.retrieve(question))[0] == best


# --- medical: kb-003 is always included ---------------------------------------------

@pytest.mark.parametrize("question", [
    "Is it okay to drink coffee during pregnancy?",
    "Can I drink cold brew while pregnant?",
    "I have high blood pressure. How many bottles can I drink?",
    "I take medication for my heart, is instant coffee ok?",
    "Is coffee okay for kids?",
])
def test_medical_always_includes_health_rule(r, question):
    assert r.is_medical(question)
    assert retrieval.MEDICAL_ENTRY_ID in ids(r.retrieve(question))


@pytest.mark.parametrize("question", [
    "How should I store coffee beans?",
    "How much caffeine is in one bottle?",
    "What grind should I use for a French press?",
])
def test_non_medical_is_not_flagged(r, question):
    assert not r.is_medical(question)
    assert retrieval.MEDICAL_ENTRY_ID not in ids(r.retrieve(question))


def test_tokenize_drops_stopwords_and_punctuation():
    assert retrieval.tokenize("Cold brew kitne din chalega fridge mein??") == \
        ["cold", "brew", "kitne", "din", "chalega", "fridge"]
