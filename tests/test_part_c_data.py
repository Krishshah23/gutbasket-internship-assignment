"""Part C data and database: the brief's sample is preserved, the generated data is consistent
and labelled, and build_db loads it correctly. No network, no API calls."""
import csv
import re
import sqlite3
from collections import Counter
from datetime import datetime

import pytest

from part_c import build_db, config, generate_data
from part_c.generate_data import read_csv

# The sample data exactly as printed in the assignment brief (Part C).
BRIEF_ORDER_COLUMNS = ["order_id", "customer_phone", "customer_name", "created_at", "status",
                       "courier", "awb", "pincode", "items", "total"]
BRIEF_ORDERS = [
    ["DB10231", "9876500011", "Asha R", "2026-11-20T10:12:00", "shipped", "Delhivery", "DL883201", "560034",
     "Cold Brew 6-pack x1", "540"],
    ["DB10232", "9876500022", "Rohit K", "2026-11-21T14:40:00", "delivered", "BlueDart", "BD772110", "400050",
     "Beans 250g x2", "798"],
    ["DB10233", "9876500011", "Asha R", "2026-11-25T09:05:00", "packed", "", "", "560034",
     "Instant Coffee x3", "747"],
    ["DB10234", "9876500033", "Meera S", "2026-11-18T18:22:00", "returned", "Delhivery", "DL883355", "110017",
     "Cold Brew 6-pack x1", "540"],
]
BRIEF_TICKET_COLUMNS = ["ticket_id", "customer_phone", "created_at", "channel", "message", "status"]
BRIEF_TICKETS = [
    ["T501", "9876500011", "2026-11-26T11:00:00", "whatsapp", "where is my order??", "open"],
    ["T502", "9876500033", "2026-11-26T12:30:00", "email", "I never got my coffee, refund please", "open"],
]
SAMPLE_PHONES = {"9876500011", "9876500022", "9876500033"}


def csv_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.reader(f))


@pytest.fixture(scope="module")
def orders():
    return read_csv(config.GENERATED_DIR / "orders.csv")


@pytest.fixture(scope="module")
def tickets():
    return read_csv(config.GENERATED_DIR / "tickets.csv")


# --- the brief's sample is preserved ------------------------------------------------------

def test_sample_files_are_exactly_the_brief():
    assert csv_rows(config.SAMPLE_DIR / "orders.csv") == [BRIEF_ORDER_COLUMNS] + BRIEF_ORDERS
    assert csv_rows(config.SAMPLE_DIR / "tickets.csv") == [BRIEF_TICKET_COLUMNS] + BRIEF_TICKETS


def test_sample_rows_are_copied_unchanged(orders, tickets):
    sample_orders = [o for o in orders if o["source"] == "sample"]
    assert [[o[column] for column in BRIEF_ORDER_COLUMNS] for o in sample_orders] == BRIEF_ORDERS
    sample_tickets = [t for t in tickets if t["source"] == "sample"]
    assert [[t[column] for column in BRIEF_TICKET_COLUMNS] for t in sample_tickets] == BRIEF_TICKETS


def test_sample_customers_get_no_generated_rows(orders, tickets):
    # Keeps T501 -> latest order DB10233 and T502 -> DB10234 exactly as in the brief.
    assert {o["order_id"] for o in orders if o["customer_phone"] in SAMPLE_PHONES} == {
        "DB10231", "DB10232", "DB10233", "DB10234"}
    assert {t["ticket_id"] for t in tickets if t["customer_phone"] in SAMPLE_PHONES} == {"T501", "T502"}


def test_assumed_shipped_at_for_sample_orders(orders):
    shipped_at = {o["order_id"]: o["shipped_at"] for o in orders if o["source"] == "sample"}
    assert shipped_at == {
        "DB10231": "2026-11-21T10:12:00",   # created_at + 1 day
        "DB10232": "2026-11-22T14:40:00",
        "DB10233": "",                      # packed: not shipped yet
        "DB10234": "2026-11-19T18:22:00",
    }


# --- generated data ---------------------------------------------------------------------------

def test_generated_files_are_exactly_what_the_generator_makes(orders, tickets):
    # Fails if someone edits the CSVs by hand, or if any randomness isn't from the fixed seed.
    assert generate_data.generate() == (orders, tickets)


def test_every_row_is_labelled_and_uses_dummy_phone_numbers(orders, tickets):
    assert Counter(o["source"] for o in orders) == {"sample": 4, "generated": 996}
    assert Counter(t["source"] for t in tickets)["sample"] == 2
    assert {t["source"] for t in tickets} == {"sample", "generated"}
    # The sample's own dummy pattern, 98765xxxxx, for every phone number.
    assert all(o["customer_phone"].startswith("98765") for o in orders)
    assert all(t["customer_phone"].startswith("98765") for t in tickets)


def test_one_thousand_orders_with_unique_ids_and_awbs(orders):
    assert len(orders) == 1000
    assert len({o["order_id"] for o in orders}) == 1000
    awbs = [o["awb"] for o in orders if o["awb"]]
    assert len(awbs) == len(set(awbs))


def test_order_fields_have_the_right_format(orders):
    for o in orders:
        assert re.fullmatch(r"DB\d{5}", o["order_id"])
        assert re.fullmatch(r"\d{10}", o["customer_phone"])
        assert re.fullmatch(r"\d{6}", o["pincode"])
        assert re.fullmatch(r"[A-Z][a-z]+ [A-Z]", o["customer_name"])
        assert o["status"] in {"packed", "shipped", "delivered", "returned"}


def test_shipping_fields_match_the_status(orders):
    for o in orders:
        placed = datetime.fromisoformat(o["created_at"])
        assert placed < config.AS_OF_DATE
        if o["status"] == "packed":
            assert o["courier"] == o["awb"] == o["shipped_at"] == ""
        else:
            assert placed < datetime.fromisoformat(o["shipped_at"]) <= config.AS_OF_DATE
            assert re.fullmatch(r"[A-Z]{2}\d{6}", o["awb"])
            assert o["awb"][:2] == generate_data.COURIERS[o["courier"]]   # DL = Delhivery, BD = BlueDart


def test_totals_use_kb_prices_and_delivery_fee(orders):
    # Also true for the brief's 4 orders, which shows the price list matches the sample.
    for o in orders:
        subtotal = 0
        for line in o["items"].split(", "):
            product, quantity = line.rsplit(" x", 1)
            subtotal += generate_data.PRICES[product] * int(quantity)
        fee = 0 if subtotal > 499 else 49
        assert int(o["total"]) == subtotal + fee, o["order_id"]


def test_tickets_have_the_right_format(tickets):
    assert len({t["ticket_id"] for t in tickets}) == len(tickets)
    for t in tickets:
        assert re.fullmatch(r"T\d+", t["ticket_id"])
        assert re.fullmatch(r"\d{10}", t["customer_phone"])
        assert t["channel"] in {"whatsapp", "email"}
        assert t["status"] in {"open", "closed"}
        assert t["message"]
        assert datetime.fromisoformat(t["created_at"]) < config.AS_OF_DATE


def test_tickets_come_after_the_customers_first_order(orders, tickets):
    first_order = {}
    for o in orders:
        phone = o["customer_phone"]
        first_order[phone] = min(first_order.get(phone, o["created_at"]), o["created_at"])
    for t in tickets:
        if t["customer_phone"] in first_order:
            assert t["created_at"] > first_order[t["customer_phone"]], t["ticket_id"]


def test_tickets_cover_the_cases_the_tool_must_handle(orders, tickets):
    open_per_phone = Counter(t["customer_phone"] for t in tickets if t["status"] == "open")
    closed_phones = {t["customer_phone"] for t in tickets if t["status"] == "closed"}
    phones_with_orders = {o["customer_phone"] for o in orders}
    assert any(n > 1 for n in open_per_phone.values())                              # flagged customers
    assert any(n == 1 and p in closed_phones for p, n in open_per_phone.items())    # 1 open + closed: not flagged
    assert any(p not in phones_with_orders for p in open_per_phone)                 # no order to reply about


# --- database -------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def db(orders, tickets):
    conn = sqlite3.connect(":memory:")
    build_db.create_db(conn, orders, tickets)
    yield conn
    conn.close()


def test_database_has_every_row(db, orders, tickets):
    assert db.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == len(orders)
    assert db.execute("SELECT COUNT(*) FROM tickets").fetchone()[0] == len(tickets)


def test_database_stores_ids_and_phones_as_text_and_totals_as_numbers(db):
    types = db.execute("SELECT DISTINCT typeof(order_id), typeof(customer_phone), typeof(pincode),"
                       " typeof(total) FROM orders").fetchall()
    assert types == [("text", "text", "text", "integer")]


def test_unshipped_orders_get_null_not_empty_text(db):
    assert db.execute("SELECT courier, awb, shipped_at FROM orders WHERE order_id = 'DB10233'").fetchone() == (
        None, None, None)
    assert db.execute("SELECT COUNT(*) FROM orders WHERE courier = '' OR awb = '' OR shipped_at = ''"
                      ).fetchone()[0] == 0


def test_database_has_the_indexes(db):
    names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
    assert {"idx_orders_phone_created", "idx_orders_status_shipped", "idx_tickets_status_phone"} <= names


def test_schema_rejects_an_unknown_status():
    conn = sqlite3.connect(":memory:")
    build_db.create_db(conn, [], [])
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO orders (order_id, customer_phone, customer_name, created_at, status,"
                     " pincode, items, total, source) VALUES ('DB1', '9000000001', 'Test T',"
                     " '2026-11-01T09:00:00', 'lost', '560034', 'Beans 250g x1', 448, 'generated')")
