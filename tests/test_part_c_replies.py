"""Part C suggested replies: a template per order status, using only knowledge-base facts.
No network, no API calls."""
import sqlite3

import pytest

from part_c import build_db, config, queries
from part_c.generate_data import read_csv
from part_c.replies import first_name, short_date, suggested_reply


def order(status, delayed=0):
    """A latest-order row like queries.customer_orders returns (shipping fields are None while packed)."""
    shipped = status != "packed"
    return {
        "order_id": "DB10231", "customer_name": "Asha R", "status": status, "items": "Cold Brew 6-pack x1",
        "courier": "Delhivery" if shipped else None, "awb": "DL883201" if shipped else None,
        "shipped_at": "2026-11-21T10:12:00" if shipped else None, "delayed": delayed,
    }


def test_first_name_and_short_date():
    assert first_name("Asha R") == "Asha"
    assert short_date("2026-11-21T10:12:00") == "21 Nov"
    assert short_date("2026-11-05T10:12:00") == "5 Nov"   # no leading zero


def test_packed_says_when_it_ships_and_that_it_can_still_be_changed():
    reply = suggested_reply(order("packed"))
    assert "DB10231 (Cold Brew 6-pack x1) is packed" in reply
    assert "1–2 business days" in reply           # kb-004
    assert "change the delivery address" in reply  # kb-017: only possible before it ships


def test_shipped_gives_courier_awb_and_delivery_time():
    reply = suggested_reply(order("shipped"))
    assert "shipped on 21 Nov with Delhivery, tracking number (AWB) DL883201" in reply
    assert "3–7 business days" in reply           # kb-004


def test_delayed_shipment_apologises_instead_of_promising_3_to_7_days():
    reply = suggested_reply(order("shipped", delayed=1))
    assert "sorry" in reply and "longer than usual" in reply
    assert "shipped on 21 Nov with Delhivery (AWB DL883201)" in reply
    assert "3–7" not in reply


def test_delivered_explains_what_to_do_if_missing_or_damaged():
    reply = suggested_reply(order("delivered"))
    assert "was delivered by Delhivery (AWB DL883201)" in reply
    assert "If it hasn't reached you, I'll check with Delhivery" in reply   # no "write again": they just did
    assert "within 48 hours of delivery" in reply and "replacement or a refund" in reply   # kb-018


def test_returned_promises_no_refund_timeline():
    reply = suggested_reply(order("returned"))
    assert "returned to our warehouse by Delhivery (AWB DL883201)" in reply
    assert "refund" in reply
    assert "days" not in reply   # the knowledge base gives no timeline for this case


def test_no_order_asks_for_the_order_number():
    reply = suggested_reply(None)
    assert "couldn't find an order" in reply and "starts with DB" in reply   # kb-004: ask for the order number


@pytest.mark.parametrize("status, delayed", [
    ("packed", 0), ("shipped", 0), ("shipped", 1), ("delivered", 0), ("returned", 0)])
def test_every_reply_greets_the_customer_and_names_the_order(status, delayed):
    reply = suggested_reply(order(status, delayed))
    assert reply.startswith("Hi Asha,")
    assert "DB10231 (Cold Brew 6-pack x1)" in reply


def test_unknown_status_is_an_error_not_a_wrong_reply():
    with pytest.raises(ValueError):
        suggested_reply({**order("shipped"), "status": "lost"})


# --- on the real generated data -----------------------------------------------------------------

@pytest.fixture(scope="module")
def real_db():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    build_db.create_db(conn, read_csv(config.GENERATED_DIR / "orders.csv"),
                       read_csv(config.GENERATED_DIR / "tickets.csv"))
    yield conn
    conn.close()


def latest_order(conn, phone):
    orders = queries.customer_orders(conn, phone, config.AS_OF_DATE)
    return orders[0] if orders else None


def test_replies_for_the_brief_s_two_tickets(real_db):
    # T501 (Asha): her latest order is DB10233, packed.
    assert suggested_reply(latest_order(real_db, "9876500011")) == (
        "Hi Asha, thanks for writing to Daily Brew! Your order DB10233 (Instant Coffee x3) is packed and "
        "should ship within 1–2 business days. If you need to change the delivery address or cancel the "
        "order, just reply before it ships.")
    # T502 (Meera): her only order is DB10234, returned.
    assert suggested_reply(latest_order(real_db, "9876500033")) == (
        "Hi Meera, I'm sorry for the trouble. Our records show your order DB10234 (Cold Brew 6-pack x1) was "
        "returned to our warehouse by Delhivery (AWB DL883355). I'm checking on your refund and will update "
        "you here shortly.")


def test_every_open_ticket_in_the_data_gets_a_reply(real_db):
    for ticket in queries.open_tickets(real_db):
        assert suggested_reply(latest_order(real_db, ticket["customer_phone"]))
