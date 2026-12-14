"""The support team's "Where is my order?" tool: three read-only pages.

  /         search by phone number, order ID or AWB: all of that customer's orders, newest first,
            and their open tickets with suggested replies
  /tickets  every open ticket, with the customer's latest order and a suggested reply
  /flags    delayed orders, and customers with more than one open ticket

Run from the repo root, after building the database (python -m part_c.build_db):
    .venv/Scripts/python -m part_c.app        then open http://127.0.0.1:5000
"""
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path

from flask import Flask, g, render_template, request

from part_c import config, queries, replies

app = Flask(__name__)
app.config["DB_PATH"] = config.DB_PATH
app.config["AS_OF"] = config.AS_OF_DATE   # "now" for every page; fixed so the flags never change

SEARCH_LABELS = {"order_id": "order ID", "phone": "phone number", "awb": "AWB"}


def get_db():
    """This request's database connection, opened on first use. Read-only ("mode=ro"): the tool
    never writes, and a missing file is an error instead of a new, empty database."""
    if "db" not in g:
        path = Path(app.config["DB_PATH"])
        if not path.exists():
            raise RuntimeError(f"{path} not found. Build it first: python -m part_c.build_db")
        g.db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(error):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@app.context_processor
def values_for_every_page():
    return {"as_of": app.config["AS_OF"], "delay_days": config.DELAY_DAYS}


@app.template_filter("when")
def when(iso_text):
    """'2026-11-21T10:12:00' -> '21 Nov 2026, 10:12'."""
    moment = datetime.fromisoformat(iso_text)
    return f"{moment.day} {moment:%b %Y, %H:%M}"


def ticket_cards(conn, tickets):
    """For each open ticket: the ticket, the customer's latest order, a suggested reply based on
    that order, and how many open tickets the customer has. Both pages pass in every open ticket
    of each customer shown, so counting them here gives each customer's total."""
    open_counts = Counter(ticket["customer_phone"] for ticket in tickets)
    cards = []
    for ticket in tickets:
        orders = queries.customer_orders(conn, ticket["customer_phone"], app.config["AS_OF"])
        latest = orders[0] if orders else None
        cards.append({
            "ticket": ticket,
            "latest": latest,
            "reply": replies.suggested_reply(latest),
            "open_tickets": open_counts[ticket["customer_phone"]],
        })
    return cards


@app.route("/")
def search():
    text = request.args.get("q", "").strip()
    if not text:
        return render_template("search.html", text="")
    kind, value = queries.parse_search(text)
    if kind is None:
        return render_template("search.html", text=text,
                               problem="Type a phone number, an order ID (DB…) or an AWB (tracking number).")
    conn = get_db()
    phone = queries.find_phone(conn, kind, value)
    if phone is None:
        return render_template("search.html", text=text, problem=f"No order with {SEARCH_LABELS[kind]} {value}.")
    orders = queries.customer_orders(conn, phone, app.config["AS_OF"])
    tickets = queries.open_tickets(conn, phone)
    if not orders and not tickets:
        return render_template("search.html", text=text,
                               problem=f"No orders or open tickets for phone number {phone}.")
    return render_template("search.html", text=text, kind=kind, value=value, phone=phone,
                           matched=f"{SEARCH_LABELS[kind]} {value}", orders=orders,
                           cards=ticket_cards(conn, tickets))


@app.route("/tickets")
def tickets():
    conn = get_db()
    return render_template("tickets.html", cards=ticket_cards(conn, queries.open_tickets(conn)))


@app.route("/flags")
def flags():
    conn = get_db()
    return render_template("flags.html",
                           delayed=queries.delayed_orders(conn, app.config["AS_OF"]),
                           busy_customers=queries.customers_with_multiple_open_tickets(conn))


if __name__ == "__main__":
    if not Path(app.config["DB_PATH"]).exists():
        raise SystemExit(f"{app.config['DB_PATH']} not found. Build it first: python -m part_c.build_db")
    app.run(port=5000)
