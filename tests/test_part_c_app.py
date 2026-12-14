"""Part C web pages, through Flask's test client: no server, no network. The real
part_c/orders.db is never touched; every test uses a database in a temp folder."""
import html
import re
import sqlite3

import pytest

from part_c import build_db, config, queries
from part_c.app import app, get_db
from part_c.generate_data import read_csv

ORDERS = read_csv(config.GENERATED_DIR / "orders.csv")
TICKETS = read_csv(config.GENERATED_DIR / "tickets.csv")


def build(path, orders, tickets):
    conn = sqlite3.connect(path)
    build_db.create_db(conn, orders, tickets)
    conn.close()
    return path


@pytest.fixture(scope="module")
def real_db_path(tmp_path_factory):
    return build(tmp_path_factory.mktemp("part_c") / "orders.db", ORDERS, TICKETS)


@pytest.fixture
def client(real_db_path, monkeypatch):
    monkeypatch.setitem(app.config, "DB_PATH", real_db_path)
    monkeypatch.setitem(app.config, "TESTING", True)
    return app.test_client()


def get(client, url):
    response = client.get(url)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def table_order_ids(page):
    """Order IDs in the search page's orders table, top to bottom."""
    return re.findall(r"<td>(DB\d+)", page.split("Orders, newest first", 1)[1])


def replies_on(page):
    """The text in every reply box on the page."""
    return [html.unescape(text) for text in re.findall(r"<textarea[^>]*>(.*?)</textarea>", page, re.S)]


def test_every_page_says_the_data_is_made_up_and_when_now_is(client):
    for url in ("/", "/tickets", "/flags"):
        page = get(client, url)
        assert "Demo data, all made up" in page
        assert "As of 27 Nov 2026, 00:00" in page


# --- search -----------------------------------------------------------------------------------

def test_search_by_phone_shows_all_orders_newest_first(client):
    page = get(client, "/?q=9876500011")
    assert "Asha R · 9876500011" in page
    assert table_order_ids(page) == ["DB10233", "DB10231"]
    assert 'class="match"' not in page   # every row matches the phone: nothing to highlight


def test_search_by_order_id_shows_the_whole_customer_and_highlights_the_match(client):
    page = get(client, "/?q=db10231")
    assert "Matched order ID DB10231" in page
    assert table_order_ids(page) == ["DB10233", "DB10231"]
    assert page.count('class="match"') == 1
    assert re.search(r'<tr class="match">\s*<td>DB10231', page)


def test_search_by_awb(client):
    page = get(client, "/?q=DL883355")
    assert table_order_ids(page) == ["DB10234"]
    assert page.count('class="match"') == 1
    assert re.search(r'<tr class="match">\s*<td>DB10234', page)
    assert "T502" in page


def test_search_shows_open_tickets_with_an_editable_suggested_reply(client):
    page = get(client, "/?q=9876500011")
    assert "T501" in page and "where is my order??" in page
    assert re.search(r'Latest order: <strong>DB10233</strong> <span class="badge tag">sample</span>\s*· packed', page)
    [reply] = replies_on(page)
    assert "DB10233 (Instant Coffee x3) is packed" in reply
    assert not re.search(r"<textarea[^>]*\b(readonly|disabled)\b", page)   # support can edit it


@pytest.mark.parametrize("phone, delayed_badges, reply_says", [
    ("9876544522", 2, "taking longer than usual"),     # DB11082 shipped 14 Nov: 12 days before 27 Nov
    ("9876589131", 0, "Delivery usually takes 3–7"),   # DB11158 shipped 22 Nov: still on time on 27 Nov
])
def test_delayed_badge_and_reply_use_the_fixed_as_of(client, phone, delayed_badges, reply_says):
    page = get(client, f"/?q={phone}")
    assert page.count('badge alert">delayed') == delayed_badges   # on the ticket card and in the orders table
    [reply] = replies_on(page)
    assert reply_says in reply


def test_sample_rows_and_assumed_dates_are_labelled(client):
    # Asha (from the brief): the banner, ticket T501, its latest order DB10233, and both table rows.
    page = get(client, "/?q=9876500011")
    assert re.findall(r'<td>(DB\d+) <span class="badge tag">sample</span>', page) == ["DB10233", "DB10231"]
    assert page.count('class="badge tag"') == 5
    assert page.count("(assumed)") == 1   # DB10231's shipped_at; DB10233 hasn't shipped
    # Meera (from the brief): DB10234's assumed ship date, on the ticket card and in the table.
    assert get(client, "/?q=DL883355").count("(assumed)") == 2
    # A generated customer: only the banner's tag, and no assumed dates.
    generated = get(client, "/?q=DB10235")
    assert generated.count('class="badge tag"') == 1
    assert "(assumed)" not in generated


@pytest.mark.parametrize("query, problem", [
    ("DB99999", "No order with order ID DB99999."),
    ("XX123456", "No order with AWB XX123456."),
    ("hello", "Type a phone number, an order ID (DB…) or an AWB (tracking number)."),
    ("9999999999", "No orders or open tickets for phone number 9999999999."),
])
def test_search_explains_what_went_wrong(client, query, problem):
    assert problem in html.unescape(get(client, f"/?q={query}"))


def test_ticket_from_a_phone_with_no_orders_asks_for_the_order_number(client):
    phones_with_orders = {o["customer_phone"] for o in ORDERS}
    phone = next(t["customer_phone"] for t in TICKETS
                 if t["status"] == "open" and t["customer_phone"] not in phones_with_orders)
    page = get(client, f"/?q={phone}")
    assert "Unknown customer" in page and "No orders found for this phone number." in page
    [reply] = replies_on(page)
    assert "starts with DB" in reply


# --- tickets and flags --------------------------------------------------------------------------

def test_tickets_page_lists_every_open_ticket_oldest_first(client):
    page = get(client, "/tickets")
    open_tickets = sorted((t for t in TICKETS if t["status"] == "open"), key=lambda t: t["created_at"])
    assert re.findall(r"<strong>(T\d+)</strong>", page) == [t["ticket_id"] for t in open_tickets]
    assert len(replies_on(page)) == len(open_tickets)


def test_customers_with_more_than_one_open_ticket_are_marked(client):
    page = get(client, "/tickets")
    assert "3 open tickets" in page and "2 open tickets" in page
    assert ">1 open tickets<" not in page   # one open ticket is normal: no badge
    busy = get(client, "/?q=9876510942")    # 3 open tickets
    assert "more than 1 open ticket" in busy
    assert busy.count("3 open tickets") == 3   # each of the 3 cards counts all 3
    asha = get(client, "/?q=9876500011")    # Asha: 1 open ticket
    assert "more than 1 open ticket" not in asha
    assert "open tickets</span>" not in asha


def test_flags_page_lists_exactly_the_flagged_orders_and_customers(client, real_db_path):
    conn = sqlite3.connect(real_db_path)
    conn.row_factory = sqlite3.Row
    delayed = [row["order_id"] for row in queries.delayed_orders(conn, config.AS_OF_DATE)]
    busy = [(row["customer_phone"], str(row["open_tickets"]))
            for row in queries.customers_with_multiple_open_tickets(conn)]
    conn.close()
    page = get(client, "/flags")
    delayed_part, busy_part = page.split("Customers with more than 1 open ticket")
    assert f"Delayed orders ({len(delayed)})" in page
    assert re.findall(r">(DB\d+)</a>", delayed_part) == delayed
    assert re.findall(r'q=(\d{10})">\d{10}</a></td>\s*<td>(\d+)</td>', busy_part) == busy
    assert "DB10234" not in page   # returned: never flagged as delayed


# --- safety ---------------------------------------------------------------------------------------

def test_text_from_the_database_is_shown_as_text_not_run_as_html(tmp_path, monkeypatch):
    # A customer's message is untrusted input. Order fields are treated the same way: they reach
    # the page directly and inside the suggested reply.
    script = "<script>alert(1)</script>"
    order = {"order_id": "DB1", "customer_phone": "9000000001", "customer_name": script,
             "created_at": "2026-11-25T10:00:00", "status": "packed", "courier": "", "awb": "",
             "pincode": "560034", "items": script, "total": "448", "shipped_at": "", "source": "generated"}
    ticket = {"ticket_id": "T1", "customer_phone": "9000000001", "created_at": "2026-11-26T10:00:00",
              "channel": "email", "message": script, "status": "open", "source": "generated"}
    monkeypatch.setitem(app.config, "DB_PATH", build(tmp_path / "orders.db", [order], [ticket]))
    page = get(app.test_client(), "/?q=9000000001")
    assert "<script>" not in page
    assert html.escape(script) in page
    [reply] = replies_on(page)
    assert script in reply   # shown in the reply box as text


def test_the_app_cannot_write_to_the_database(client):
    with app.app_context():
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            get_db().execute("DELETE FROM orders")


def test_missing_database_is_a_clear_error_and_is_not_created(tmp_path, monkeypatch):
    missing = tmp_path / "missing.db"
    monkeypatch.setitem(app.config, "DB_PATH", missing)
    monkeypatch.setitem(app.config, "TESTING", True)
    with pytest.raises(RuntimeError, match="build_db"):
        app.test_client().get("/flags")
    assert not missing.exists()
