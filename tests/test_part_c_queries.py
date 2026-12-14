"""Part C queries: search parsing, search, open tickets and the two flags. No network, no API calls."""
import sqlite3
from datetime import datetime

import pytest

from part_c import build_db, config, queries
from part_c.generate_data import read_csv

AS_OF = datetime(2026, 11, 27, 0, 0, 0)
SAMPLE_ORDER_IDS = {"DB10231", "DB10232", "DB10233", "DB10234"}


def make_db(orders=(), tickets=()):
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    build_db.create_db(conn, orders, tickets)
    return conn


def order(order_id, status="shipped", **changes):
    """A valid order row. Shipping fields are filled in unless it is packed; any field can be changed."""
    shipped = status != "packed"
    row = {
        "order_id": order_id, "customer_phone": "9000000001", "customer_name": "Test T",
        "created_at": "2026-11-01T09:00:00", "status": status,
        "courier": "Delhivery" if shipped else "", "awb": f"DL{order_id}" if shipped else "",
        "pincode": "560034", "items": "Beans 250g x1", "total": "448",
        "shipped_at": "2026-11-10T09:00:00" if shipped else "", "source": "generated",
    }
    row.update(changes)
    return row


def ticket(ticket_id, phone, status="open", created_at="2026-11-26T10:00:00"):
    return {"ticket_id": ticket_id, "customer_phone": phone, "created_at": created_at,
            "channel": "whatsapp", "message": "where is my order?", "status": status, "source": "generated"}


def plan(conn, sql, params):
    """SQLite's query plan, as one string: shows whether an index is used."""
    return " | ".join(row[3] for row in conn.execute("EXPLAIN QUERY PLAN " + sql, params))


def delayed_ids(conn, as_of=AS_OF):
    return [row["order_id"] for row in queries.delayed_orders(conn, as_of)]


# --- search -----------------------------------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("DB10231", ("order_id", "DB10231")),
    (" db10231 ", ("order_id", "DB10231")),
    ("9876500011", ("phone", "9876500011")),
    ("+91 98765 00011", ("phone", "9876500011")),
    ("098765-00011", ("phone", "9876500011")),
    ("919876500011", ("phone", "9876500011")),
    ("DL883201", ("awb", "DL883201")),
    ("dl 883201", ("awb", "DL883201")),
    ("(+91) 98765-00011", ("phone", "9876500011")),
    ("\u202a+91 98765 00011\u202c", ("phone", "9876500011")),   # invisible direction marks from copied text
    ("९८७६५०००११", (None, None)),   # Devanagari digits: the database only has 0-9, so ask again
    ("Asha", (None, None)),    # names are not searchable
    ("98765", (None, None)),   # neither are partial numbers
    ("DB", (None, None)),
    ("", (None, None)),
])
def test_parse_search(text, expected):
    assert queries.parse_search(text) == expected


def test_find_phone_by_order_id_or_awb():
    conn = make_db([order("DB1"), order("DB2", customer_phone="9000000002")])
    assert queries.find_phone(conn, "order_id", "DB2") == "9000000002"
    assert queries.find_phone(conn, "awb", "DLDB1") == "9000000001"
    assert queries.find_phone(conn, "order_id", "DB404") is None
    assert queries.find_phone(conn, "phone", "9000000009") == "9000000009"   # used as typed


def test_customer_orders_come_newest_first_with_a_delayed_flag():
    conn = make_db([
        order("DB1", created_at="2026-11-01T09:00:00", shipped_at="2026-11-02T09:00:00"),   # delayed
        order("DB2", status="packed", created_at="2026-11-25T09:00:00"),
        order("DB3", status="delivered", created_at="2026-11-10T09:00:00", shipped_at="2026-11-11T09:00:00"),
        order("DB4", customer_phone="9000000002"),                                         # someone else's
        order("DB5", created_at="2026-11-24T09:00:00", shipped_at="2026-11-25T09:00:00"),   # shipped, on time
    ])
    rows = queries.customer_orders(conn, "9000000001", AS_OF)
    assert [(row["order_id"], row["delayed"]) for row in rows] == [("DB2", 0), ("DB5", 0), ("DB3", 0), ("DB1", 1)]


def test_open_tickets_oldest_first_for_everyone_or_one_customer():
    conn = make_db(tickets=[
        ticket("T1", "9000000001", created_at="2026-11-26T10:00:00"),
        ticket("T2", "9000000002", created_at="2026-11-25T10:00:00"),
        ticket("T3", "9000000001", created_at="2026-11-24T10:00:00", status="closed"),
        ticket("T4", "9000000001", created_at="2026-11-20T10:00:00"),
    ])
    assert [t["ticket_id"] for t in queries.open_tickets(conn)] == ["T4", "T2", "T1"]
    assert [t["ticket_id"] for t in queries.open_tickets(conn, "9000000001")] == ["T4", "T1"]


def test_search_queries_use_indexes():
    conn = make_db()
    assert "USING INDEX" in plan(conn, queries.PHONE_FOR_ORDER_ID_SQL, {"value": "x"})
    assert "(order_id=?)" in plan(conn, queries.PHONE_FOR_ORDER_ID_SQL, {"value": "x"})
    assert "(awb=?)" in plan(conn, queries.PHONE_FOR_AWB_SQL, {"value": "x"})
    by_phone = plan(conn, queries.CUSTOMER_ORDERS_SQL, {"phone": "x", "cutoff": "x"})
    assert "USING INDEX idx_orders_phone_created" in by_phone
    assert "TEMP B-TREE" not in by_phone   # newest-first comes straight from the index: no sorting
    assert "idx_tickets_status_phone (status=? AND customer_phone=?)" in plan(
        conn, queries.CUSTOMER_OPEN_TICKETS_SQL, {"phone": "x"})


# --- delayed orders ---------------------------------------------------------------------------

def test_cutoff_is_seven_days_before_as_of():
    assert queries.delay_cutoff(AS_OF) == "2026-11-20T00:00:00"


def test_more_than_seven_days_is_delayed_exactly_seven_is_not():
    conn = make_db([
        order("DB1", shipped_at="2026-11-19T23:59:00"),   # 7 days and 1 minute before AS_OF
        order("DB2", shipped_at="2026-11-20T00:00:00"),   # exactly 7 days
        order("DB3", shipped_at="2026-11-25T12:00:00"),   # 1.5 days
    ])
    assert delayed_ids(conn) == ["DB1"]


def test_only_orders_still_in_transit_can_be_delayed():
    conn = make_db([
        order("DB1", status="shipped"),
        order("DB2", status="delivered"),
        order("DB3", status="returned"),   # left out on purpose (see queries.DELAYED)
        order("DB4", status="packed"),     # never shipped: shipped_at is NULL
    ])
    assert delayed_ids(conn) == ["DB1"]


def test_delayed_orders_come_longest_waiting_first():
    conn = make_db([
        order("DB1", shipped_at="2026-11-15T09:00:00"),
        order("DB2", shipped_at="2026-11-05T09:00:00"),
        order("DB3", shipped_at="2026-11-10T09:00:00"),
    ])
    assert delayed_ids(conn) == ["DB2", "DB3", "DB1"]


# --- customers with more than one open ticket ---------------------------------------------------

def test_customers_with_more_than_one_open_ticket():
    conn = make_db(tickets=[
        ticket("T1", "9000000001"), ticket("T2", "9000000001"),                     # 2 open: flagged
        ticket("T3", "9000000002"), ticket("T4", "9000000002", status="closed"),    # 1 open + 1 closed: not
        ticket("T5", "9000000003"), ticket("T6", "9000000003"), ticket("T7", "9000000003"),  # 3 open: first
        ticket("T8", "9000000004"),                                                 # 1 open: not
    ])
    rows = queries.customers_with_multiple_open_tickets(conn)
    assert [(row["customer_phone"], row["open_tickets"]) for row in rows] == [("9000000003", 3), ("9000000001", 2)]


def test_flag_queries_use_their_indexes():
    conn = make_db()
    assert "USING INDEX idx_orders_status_shipped" in plan(conn, queries.DELAYED_ORDERS_SQL, {"cutoff": "x"})
    assert "USING COVERING INDEX idx_tickets_status_phone" in plan(conn, queries.MULTIPLE_OPEN_TICKETS_SQL, {})


# --- on the real generated data -----------------------------------------------------------------

@pytest.fixture(scope="module")
def real_db():
    conn = make_db(read_csv(config.GENERATED_DIR / "orders.csv"), read_csv(config.GENERATED_DIR / "tickets.csv"))
    yield conn
    conn.close()


def test_search_finds_the_brief_s_customers(real_db):
    assert queries.find_phone(real_db, "order_id", "DB10231") == "9876500011"
    assert queries.find_phone(real_db, "awb", "DL883355") == "9876500033"
    assert [row["order_id"] for row in queries.customer_orders(real_db, "9876500011", AS_OF)] == [
        "DB10233", "DB10231"]
    assert [row["ticket_id"] for row in queries.open_tickets(real_db, "9876500011")] == ["T501"]


def test_no_sample_order_is_delayed_on_27_november(real_db):
    # DB10231 shipped 21 Nov 10:12 (assumed): on 27 Nov it has been in transit for 5.6 days.
    assert not SAMPLE_ORDER_IDS & set(delayed_ids(real_db))


def test_db10231_is_delayed_once_seven_full_days_have_passed(real_db):
    assert "DB10231" not in delayed_ids(real_db, datetime(2026, 11, 28, 10, 12))   # exactly 7 days
    assert "DB10231" in delayed_ids(real_db, datetime(2026, 11, 28, 10, 13))


def test_returned_sample_order_is_never_flagged(real_db):
    # DB10234 shipped 19 Nov (assumed), 7.2 days before AS_OF, but it was returned, not stuck in transit.
    assert "DB10234" not in delayed_ids(real_db, AS_OF)
    assert "DB10234" not in delayed_ids(real_db, datetime(2026, 12, 31))


def test_real_data_has_both_kinds_of_flag(real_db):
    assert delayed_ids(real_db)
    assert queries.customers_with_multiple_open_tickets(real_db)
