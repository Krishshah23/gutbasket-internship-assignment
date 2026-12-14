"""Suggested replies for open tickets.

A fixed template for each order status (shipped has two: on time and delayed), plus one for a
phone number with no orders. They are filled in from the customer's latest order; there is no
LLM here. The support agent reads the text, edits it, and sends it themselves.
The facts in the templates come from the Part B knowledge base (kb/orders.yaml):
  kb-004  orders ship in 1–2 business days; delivery takes 3–7 business days; ask for the order number
  kb-017  the address can be changed, or the order cancelled, only before it ships
  kb-018  damaged, leaking or wrong items: photo within 48 hours, free replacement or refund
"""
from datetime import datetime


def first_name(full_name):
    """'Asha R' -> 'Asha'."""
    return full_name.split()[0]


def short_date(iso_text):
    """'2026-11-21T10:12:00' -> '21 Nov'."""
    moment = datetime.fromisoformat(iso_text)
    return f"{moment.day} {moment:%b}"


def suggested_reply(order):
    """The suggested reply for a ticket, based on the customer's latest order.

    `order` is a row from queries.customer_orders (it has a `delayed` column),
    or None when the ticket's phone number has no orders."""
    if order is None:
        return ("Hi, thanks for writing to Daily Brew! I couldn't find an order for this phone number. "
                "Could you share your order number (it starts with DB) so I can check it for you?")

    name = first_name(order["customer_name"])
    this_order = f"{order['order_id']} ({order['items']})"
    status = order["status"]

    if status == "packed":
        return (f"Hi {name}, thanks for writing to Daily Brew! Your order {this_order} is packed "
                "and should ship within 1–2 business days. If you need to change the delivery address "
                "or cancel the order, just reply before it ships.")
    if status == "shipped" and order["delayed"]:
        return (f"Hi {name}, I'm sorry your order {this_order} is taking longer than usual. "
                f"It shipped on {short_date(order['shipped_at'])} with {order['courier']} "
                f"(AWB {order['awb']}) and hasn't been delivered yet. "
                f"I'm checking with {order['courier']} now and will update you here.")
    if status == "shipped":
        return (f"Hi {name}, thanks for writing to Daily Brew! Your order {this_order} shipped on "
                f"{short_date(order['shipped_at'])} with {order['courier']}, tracking number (AWB) "
                f"{order['awb']}. Delivery usually takes 3–7 business days, depending on your pin code.")
    if status == "delivered":
        return (f"Hi {name}, thanks for writing to Daily Brew! Our records show your order {this_order} "
                f"was delivered by {order['courier']} (AWB {order['awb']}). If it hasn't reached you, "
                f"I'll check with {order['courier']} right away. If anything arrived damaged, leaking or "
                "wrong, please send us a photo: items reported within 48 hours of delivery get a free "
                "replacement or a refund.")
    if status == "returned":
        return (f"Hi {name}, I'm sorry for the trouble. Our records show your order {this_order} was "
                f"returned to our warehouse by {order['courier']} (AWB {order['awb']}). "
                "I'm checking on your refund and will update you here shortly.")
    raise ValueError(f"Unknown order status: {status}")
