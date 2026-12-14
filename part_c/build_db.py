"""Load the generated CSVs into SQLite: part_c/orders.db.

Run from the repo root:   .venv/Scripts/python -m part_c.build_db
It deletes and rebuilds the database every time, so the database always matches the CSVs.
"""
import sqlite3

from part_c import config, queries
from part_c.generate_data import read_csv

# Empty in the CSV until the order ships. Stored as NULL, because UNIQUE(awb) allows any
# number of NULLs but only one empty string.
EMPTY_MEANS_NULL = ["courier", "awb", "shipped_at"]


def insert_sql(table, columns):
    """INSERT INTO table (a, b) VALUES (:a, :b): values are taken from a dict, by column name."""
    names = ", ".join(columns)
    placeholders = ", ".join(":" + column for column in columns)
    return f"INSERT INTO {table} ({names}) VALUES ({placeholders})"


def clean_order(row):
    """CSV values are all text: empty courier/AWB/shipped_at become NULL, total becomes a number."""
    row = dict(row)
    for column in EMPTY_MEANS_NULL:
        row[column] = row[column] or None
    row["total"] = int(row["total"])
    return row


def create_db(conn, orders, tickets):
    """Create the tables and indexes in an empty database, then insert the rows (dicts, as read from the CSVs)."""
    conn.executescript(config.SCHEMA_PATH.read_text(encoding="utf-8"))
    conn.executemany(insert_sql("orders", config.ORDER_COLUMNS), [clean_order(row) for row in orders])
    conn.executemany(insert_sql("tickets", config.TICKET_COLUMNS), tickets)
    conn.commit()


def main():
    orders = read_csv(config.GENERATED_DIR / "orders.csv")
    tickets = read_csv(config.GENERATED_DIR / "tickets.csv")
    config.DB_PATH.unlink(missing_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    create_db(conn, orders, tickets)

    print(f"Built {config.DB_PATH}")
    for table in ("orders", "tickets"):
        total = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        by_status = conn.execute(f"SELECT status, COUNT(*) FROM {table} GROUP BY status ORDER BY status").fetchall()
        by_source = conn.execute(f"SELECT source, COUNT(*) FROM {table} GROUP BY source ORDER BY source").fetchall()
        print(f"  {table}: {total} | " + ", ".join(f"{s} {n}" for s, n in by_status)
              + " | " + ", ".join(f"{s} {n}" for s, n in by_source))
    as_of = config.AS_OF_DATE
    print(f"Flags as of {as_of:%d %b %Y %H:%M}:")
    print(f"  delayed orders (shipped more than {config.DELAY_DAYS} days ago, still in transit):",
          len(queries.delayed_orders(conn, as_of)))
    print("  customers with more than 1 open ticket:", len(queries.customers_with_multiple_open_tickets(conn)))
    conn.close()


if __name__ == "__main__":
    main()
