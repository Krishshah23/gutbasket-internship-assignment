"""Order router tests. No API calls."""
import pytest

import order_router as router

# --- should skip the LLM: clear, calm status questions -----------------------------

@pytest.mark.parametrize("message", [
    "My order hasn't arrived.",                       # eval question 4
    "Where is my order?",
    "where's my order DB10231",
    "What is the status of my order DB10232?",
    "Can you track my order please",
    "My coffee still not arrived",
    "I haven't received my order yet",
    "When will my order arrive?",
    "My order hasn’t arrived",                        # curly apostrophe
    "mera order kab aayega?",                         # Hinglish
    "order abhi tak nahi aaya",                       # Hinglish
])
def test_detects_plain_status_questions(message):
    assert router.is_order_status_question(message)


# --- must NOT skip the LLM -----------------------------------------------------------

@pytest.mark.parametrize("message", [
    # eval question 7: angry complaint that mentions an order ID
    "This is the THIRD time I'm writing!! Order DB10231 should have come last week and nobody replies. Worst service ever.",
    # status words, but the customer wants more than a status check
    "My order hasn't arrived, I want a refund",
    "Where is my order?? This is the worst service",
    "Order DB10233 hasn't arrived, please cancel it",
    "WHERE IS MY ORDER",                               # shouting
    "My order arrived broken and leaking",
    "I received the wrong item in my order DB10232",
    "mera order nahi aaya, paisa wapas chahiye",
    # order ID or order words alone, no status question
    "DB10231",
    "I want to return order DB10231",
    "Can I change the address on order DB10233?",
    # general questions that only mention orders/delivery
    "How long does delivery take?",
    "Do you deliver to Pune?",
    "Can I pay cash on delivery for my order?",
    "How do I make cold brew at home?",
])
def test_does_not_skip_complaints_or_other_questions(message):
    assert not router.is_order_status_question(message)


# --- reply text -------------------------------------------------------------------

def test_reply_uses_order_id_and_does_not_ask_for_it_again():
    reply = router.handover_reply("where's my order db10231")
    assert "DB10231" in reply
    assert "share your order number" not in reply


def test_reply_asks_for_order_id_when_missing():
    assert "share your order number" in router.handover_reply("Where is my order?")


def test_reply_never_invents_a_status():
    for msg in ["Where is my order?", "where's my order DB10231"]:
        reply = router.handover_reply(msg).lower()
        for invented in ["shipped", "out for delivery", "has been delivered", "will arrive today"]:
            assert invented not in reply
