"""Decide whether a message is a plain "where is my order?" question.

Those get a fixed hand-over reply with no LLM call (kb-004 says: ask for the order
number and hand over to support, so the LLM adds nothing).

We skip the LLM only when BOTH are true:
  1. the message clearly asks about order status/arrival, and
  2. there is no sign the customer needs more than a status hand-over
     (refund, cancellation, damage, a complaint, anger).
An order ID on its own is never enough: "DB10231 arrived broken, refund please"
must go to the LLM.
"""
import re

ORDER_ID = re.compile(r"\bDB\d{5}\b", re.IGNORECASE)

# 1. Clear order-status phrases (checked on lowercased text, curly apostrophes normalised).
STATUS_PATTERNS = [
    r"\bwhere('?s| is) my (order|parcel|package|coffee)\b",
    r"\b(order|delivery|shipping) status\b",
    r"\bstatus of my (order|delivery)\b",
    r"\btrack(ing)? (my )?(order|parcel|package)\b",
    r"\b(order|parcel|package|coffee)\b.*\b(hasn'?t|has not|not|never|didn'?t|did not|still not) (yet )?(arrived|arrive|come|reached|been delivered|delivered)\b",
    r"\b(hasn'?t|haven'?t|not|never) (yet )?(received|got|gotten) my (order|parcel|package|coffee)\b",
    r"\bwhen will my (order|parcel|package|coffee) (arrive|come|be delivered)\b",
    r"\b(order|parcel|coffee)\b.*\bkab (tak )?(aayega|ayega|aaega|milega)\b",
    r"\b(order|parcel|coffee)\b.*\b(nahi|nahin|nhi) (aaya|aya|mila)\b",
]

# 2. Signs this needs a person or a fuller reply, so the LLM must answer.
ESCALATION_PATTERNS = [
    r"\brefund", r"\bcancel", r"\breturn", r"\bdamag", r"\bbroken\b", r"\bleak",
    r"\bwrong\b", r"\bmissing\b", r"\bexpired\b", r"\bpaisa wapas\b",
    r"\bworst\b", r"\bterrible\b", r"\bpathetic\b", r"\bfraud\b", r"\bscam\b", r"\bcheat",
    r"\bcomplain", r"\bconsumer court\b", r"\bnobody\b", r"\bno one\b", r"\bno reply\b",
    r"\b(second|third|fourth|fifth|\d+(st|nd|rd|th)) time\b", r"\bagain and again\b",
    r"!!",
]

HANDOVER_WITH_ID = (
    "Thanks for reaching out about order {order_id}. I've passed it to our support team, "
    "who will check its status and get back to you. For reference, orders ship in 1–2 "
    "business days and delivery takes 3–7 business days depending on your pin code."
)
HANDOVER_WITHOUT_ID = (
    "Sorry your order hasn't reached you yet. Could you share your order number (it starts "
    "with DB, e.g. DB12345)? I'll pass it to our support team so they can check the status. "
    "For reference, orders ship in 1–2 business days and delivery takes 3–7 business days "
    "depending on your pin code."
)


def _normalise(message):
    return message.lower().replace("’", "'").replace("‘", "'")


def _is_shouting(message):
    """A fully capitalised word of 4+ letters, e.g. "THIRD". IDs like DB10231 contain digits, so they don't count."""
    return any(len(w) >= 4 and w.isalpha() and w.isupper() for w in re.findall(r"[A-Za-z0-9]+", message))


def needs_escalation(message):
    text = _normalise(message)
    return _is_shouting(message) or any(re.search(p, text) for p in ESCALATION_PATTERNS)


def is_order_status_question(message):
    text = _normalise(message)
    asks_status = any(re.search(p, text) for p in STATUS_PATTERNS)
    return asks_status and not needs_escalation(message)


def find_order_id(message):
    match = ORDER_ID.search(message)
    return match.group(0).upper() if match else None


def handover_reply(message):
    order_id = find_order_id(message)
    if order_id:
        return HANDOVER_WITH_ID.format(order_id=order_id)
    return HANDOVER_WITHOUT_ID
