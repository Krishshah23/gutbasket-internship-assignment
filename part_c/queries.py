"""The SQL the order tool runs, plus the parsing of the search box.

Each query function takes an open sqlite3 connection whose row_factory is sqlite3.Row, so
columns can be read by name: row["order_id"]. The SQL text lives in constants, so the tests
run exactly the same queries as the app.
"""
import re
from datetime import timedelta

from part_c import config

# The ONE definition of "delayed", reused by every query that needs it: still in transit
# (status 'shipped') and shipped more than DELAY_DAYS before "now".
# Returned orders are left out on purpose: "still not delivered" means the delivery is still
# pending, and a returned parcel needs a refund, not a chase with the courier.
# Dates are ISO text, which compares correctly as text; a NULL shipped_at never matches.
DELAYED = "(status = 'shipped' AND shipped_at < :cutoff)"

# --- search -------------------------------------------------------------------------------
PHONE_FOR_ORDER_ID_SQL = "SELECT customer_phone FROM orders WHERE order_id = :value"
PHONE_FOR_AWB_SQL = "SELECT customer_phone FROM orders WHERE awb = :value"
CUSTOMER_ORDERS_SQL = f"""
    SELECT *, {DELAYED} AS delayed
    FROM orders
    WHERE customer_phone = :phone
    ORDER BY created_at DESC
"""

# --- tickets ------------------------------------------------------------------------------
OPEN_TICKETS_SQL = "SELECT * FROM tickets WHERE status = 'open' ORDER BY created_at"
CUSTOMER_OPEN_TICKETS_SQL = """
    SELECT * FROM tickets
    WHERE status = 'open' AND customer_phone = :phone
    ORDER BY created_at
"""

# --- flags --------------------------------------------------------------------------------
DELAYED_ORDERS_SQL = f"SELECT * FROM orders WHERE {DELAYED} ORDER BY shipped_at"
MULTIPLE_OPEN_TICKETS_SQL = """
    SELECT customer_phone, COUNT(*) AS open_tickets
    FROM tickets
    WHERE status = 'open'
    GROUP BY customer_phone
    HAVING COUNT(*) > 1
    ORDER BY open_tickets DESC, customer_phone
"""

# What the search box accepts, once parse_search has cleaned the text.
ORDER_ID = re.compile(r"DB\d+")                 # DB10231
PHONE = re.compile(r"(?:\+?91|0)?(\d{10})")     # 9876500011, +919876500011, 919876500011, 09876500011
AWB = re.compile(r"[A-Z]{2}\d+")                # DL883201, BD772110


def parse_search(text):
    """Work out what the support agent typed.
    Returns ("order_id" | "phone" | "awb", value), or (None, None) if it is none of them."""
    # Keep only ASCII letters, digits and "+". Spaces, dashes, brackets and invisible formatting
    # marks (copied text can carry them) disappear. Digits from other scripts (e.g. Devanagari)
    # are dropped too, so they get the "type a phone number..." hint instead of a search that
    # can never match (in Python, \d would otherwise accept them).
    query = re.sub(r"[^0-9A-Za-z+]", "", text or "").upper()
    if ORDER_ID.fullmatch(query):
        return "order_id", query
    phone = PHONE.fullmatch(query)
    if phone:
        return "phone", phone.group(1)
    if AWB.fullmatch(query):
        return "awb", query
    return None, None


def find_phone(conn, kind, value):
    """The customer's phone number for a parsed search, or None if no order matches.
    A phone number is used as it is: that customer may have open tickets but no orders."""
    if kind == "phone":
        return value
    sql = PHONE_FOR_ORDER_ID_SQL if kind == "order_id" else PHONE_FOR_AWB_SQL
    row = conn.execute(sql, {"value": value}).fetchone()
    return row["customer_phone"] if row else None


def delay_cutoff(as_of):
    """Orders still in transit that shipped before this moment are delayed."""
    return (as_of - timedelta(days=config.DELAY_DAYS)).isoformat(timespec="seconds")


def customer_orders(conn, phone, as_of):
    """All of a customer's orders, newest first. Each row has an extra `delayed` column (1 or 0)."""
    return conn.execute(CUSTOMER_ORDERS_SQL, {"phone": phone, "cutoff": delay_cutoff(as_of)}).fetchall()


def open_tickets(conn, phone=None):
    """Open tickets, oldest first (the longest-waiting customer comes first):
    every open ticket, or only one customer's if a phone number is given."""
    if phone is None:
        return conn.execute(OPEN_TICKETS_SQL).fetchall()
    return conn.execute(CUSTOMER_OPEN_TICKETS_SQL, {"phone": phone}).fetchall()


def delayed_orders(conn, as_of):
    """Orders shipped more than DELAY_DAYS before as_of and still in transit, longest-waiting first."""
    return conn.execute(DELAYED_ORDERS_SQL, {"cutoff": delay_cutoff(as_of)}).fetchall()


def customers_with_multiple_open_tickets(conn):
    """Rows of (customer_phone, open_tickets) for every phone with more than 1 open ticket, most first."""
    return conn.execute(MULTIPLE_OPEN_TICKETS_SQL).fetchall()
