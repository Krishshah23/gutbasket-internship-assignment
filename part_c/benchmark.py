"""Benchmark: the order tool's queries on 100,000 orders, with and without indexes.

Run from the repo root (takes a minute or two):
    .venv/Scripts/python -m part_c.benchmark --machine "CPU, RAM, plugged in or on battery"
It rewrites part_c/benchmark_results.md. The README's benchmark numbers are copied from that file.

ALL DATA IS MADE UP: generate_data.py's recipe at 100x scale (the brief's 4 sample orders plus
99,996 generated ones, placed within the same 90 days as the demo data). It exists only in memory
and in two temporary database files, which are deleted at the end. The files go in a temporary
folder inside part_c/, next to the app's own database: the fixed cost of each query depends on
the folder (in a quick check it was higher in the Windows temp folder).

How the comparison is kept fair:
  - Same data. Both databases are built by build_db.create_db, like the app's. In the one without
    indexes, each table is then rebuilt with CREATE TABLE ... AS SELECT, which copies the rows but
    no indexes, not even the automatic ones that PRIMARY KEY and UNIQUE create. The script checks
    that both databases hold the same rows and that only one of them has indexes.
  - Same queries. The timed calls are the app's own functions from part_c/queries.py.
  - Same inputs. 100 orders picked at random (fixed seed) from those that have an AWB are looked
    up by order ID, AWB and phone number. For each query, each database runs all 100 in one block,
    and the two take turns going first, for 4 rounds: 400 timings per query and database.
    (The first version switched database on every call. A full scan on one database then slowed
    down the next call on the other, so the times with indexes came out too high.)
  - Warm-up. Before any timing, every query runs once per picked order on both databases, and
    the answers are compared: they must hold the same rows. After that the database files are in
    the operating system's cache, so the timings measure SQLite's work rather than the disk.
"""
import argparse
import os
import platform
import random
import sqlite3
import statistics
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from part_c import build_db, config, queries
from part_c.generate_data import HISTORY_DAYS, generate

SCALE = 100          # 100 x the demo data's 1,000 orders
N_TARGETS = 100      # orders picked at random to search for
ROUNDS = 4           # even, so each database goes first equally often
SEED = 42
AS_OF = config.AS_OF_DATE
RESULTS_PATH = config.PART_C_DIR / "benchmark_results.md"

# The queries the app runs: a name, the SQL (for EXPLAIN QUERY PLAN), and the app's own function
# call for one picked order `t`. The queries behind the tickets page and the flags take no input,
# so they ignore `t`. The first entry is not an app query: it is the smallest read there is, to
# show the fixed cost that every query pays for reading the database file.
SMALLEST_READ_SQL = "SELECT 1 FROM orders LIMIT 1"
QUERIES = [
    ("Smallest read (for comparison, not an app query)", SMALLEST_READ_SQL,
     lambda conn, t: conn.execute(SMALLEST_READ_SQL).fetchall()),
    ("Search: order ID -> phone", queries.PHONE_FOR_ORDER_ID_SQL,
     lambda conn, t: queries.find_phone(conn, "order_id", t["order_id"])),
    ("Search: AWB -> phone", queries.PHONE_FOR_AWB_SQL,
     lambda conn, t: queries.find_phone(conn, "awb", t["awb"])),
    ("Search: customer's orders, newest first", queries.CUSTOMER_ORDERS_SQL,
     lambda conn, t: queries.customer_orders(conn, t["customer_phone"], AS_OF)),
    ("Search: customer's open tickets", queries.CUSTOMER_OPEN_TICKETS_SQL,
     lambda conn, t: queries.open_tickets(conn, t["customer_phone"])),
    ("Tickets page: all open tickets", queries.OPEN_TICKETS_SQL,
     lambda conn, t: queries.open_tickets(conn)),
    ("Flag: delayed orders", queries.DELAYED_ORDERS_SQL,
     lambda conn, t: queries.delayed_orders(conn, AS_OF)),
    ("Flag: customers with more than 1 open ticket", queries.MULTIPLE_OPEN_TICKETS_SQL,
     lambda conn, t: queries.customers_with_multiple_open_tickets(conn)),
]


def build(path, orders, tickets, indexes):
    """Build a database file with build_db.create_db, like the app's, then compact it with VACUUM
    (build_db doesn't). With indexes=False, every index is stripped before compacting."""
    conn = sqlite3.connect(path)
    build_db.create_db(conn, orders, tickets)
    if not indexes:
        for table in ("orders", "tickets"):
            # Copies the rows, in the same order, but no indexes and no constraints.
            conn.execute(f"CREATE TABLE {table}_copy AS SELECT * FROM {table} ORDER BY rowid")
            conn.execute(f"DROP TABLE {table}")   # its indexes go with it
            conn.execute(f"ALTER TABLE {table}_copy RENAME TO {table}")
    conn.execute("VACUUM")   # both files compacted the same way, so their sizes compare fairly
    conn.close()


def connect(path):
    """Open a database read-only, the way the app does."""
    conn = sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def index_names(conn):
    return [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index' ORDER BY name")]


def all_rows(conn):
    """Every row of both tables, to check that two databases hold the same data."""
    return [[tuple(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY {key}")]
            for table, key in (("orders", "order_id"), ("tickets", "ticket_id"))]


def comparable(answer):
    """A query's answer in a form that can be compared between the two databases. Lists of rows
    are sorted: rows that tie in the ORDER BY column may come back in either order."""
    if isinstance(answer, list):
        return sorted(tuple(row) for row in answer)
    return answer


def check_same_answers(indexed, plain, targets):
    """Run every query once per target on both databases (this is also the warm-up) and stop if
    any answer differs. Returns the number of rows each query returned (median over the targets)."""
    rows_returned = {}
    for name, _, run in QUERIES:
        counts = []
        for target in targets:
            answer = run(indexed, target)
            if comparable(answer) != comparable(run(plain, target)):
                raise RuntimeError(f"{name}: the two databases answered differently for {target['order_id']}")
            counts.append(len(answer) if isinstance(answer, list) else int(answer is not None))
        rows_returned[name] = statistics.median(counts)
    return rows_returned


def measure(indexed, plain, targets, rounds):
    """Time every query once per target on each database, `rounds` times over. For each query, each
    database runs all the targets in one block, so a full scan on one database can't slow down the
    next call on the other; which database goes first alternates between queries and rounds.
    Returns {query name: {"indexed": [seconds, ...], "plain": [seconds, ...]}}."""
    times = {name: {"indexed": [], "plain": []} for name, _, _ in QUERIES}
    databases = [("indexed", indexed), ("plain", plain)]
    for round_number in range(rounds):
        for number, (name, _, run) in enumerate(QUERIES):
            turn = databases if (number + round_number) % 2 == 0 else databases[::-1]
            for label, conn in turn:
                for target in targets:
                    start = time.perf_counter()
                    run(conn, target)
                    times[name][label].append(time.perf_counter() - start)
    return times


def query_plan(conn, sql):
    """SQLite's plan for a query, e.g. 'SEARCH orders USING INDEX ... (customer_phone=?)'."""
    values = {"value": "", "phone": "", "cutoff": ""}   # the plan doesn't depend on the values
    return "; ".join(row["detail"] for row in conn.execute("EXPLAIN QUERY PLAN " + sql, values))


def in_ms(seconds):
    """'0.012 (0.011-0.014)': the median, and the middle 50% of the timings, in milliseconds."""
    q1, _, q3 = statistics.quantiles(seconds, n=4)
    return f"{statistics.median(seconds) * 1000:.3f} ({q1 * 1000:.3f}-{q3 * 1000:.3f})"


def results_markdown(machine, minutes, orders, tickets, indexes, sizes, rows_returned, times, plans):
    sample = sum(1 for order in orders if order["source"] == "sample")
    phones = len({order["customer_phone"] for order in orders})
    open_tickets = sum(1 for ticket in tickets if ticket["status"] == "open")
    timings = N_TARGETS * ROUNDS
    lines = [
        "# Part C benchmark: 100,000 orders, with and without indexes",
        "",
        f"Written by `python -m part_c.benchmark` on {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC. "
        "Re-run the script to update it; don't edit it by hand.",
        f"**All data is made up:** generate_data.py's recipe at {SCALE}x scale, held in memory and in "
        "two temporary database files.",
        "",
        "## Machine",
        f"- Described by whoever ran it: {machine}",
        f"- {platform.platform()}, Python {platform.python_version()}, SQLite {sqlite3.sqlite_version}, "
        f"{os.cpu_count()} logical CPUs ({platform.processor()})",
        f"- The whole run took {minutes:.1f} minutes.",
        "",
        "## Data",
        f"- Orders: {len(orders):,} ({sample} from the brief, {len(orders) - sample:,} generated), "
        f"from {phones:,} phone numbers, placed over the {HISTORY_DAYS} days before AS_OF_DATE. The "
        f"generator's time window is not scaled up, so this is {SCALE} times the demo data's daily volume.",
        f"- Tickets: {len(tickets):,} ({open_tickets:,} open)",
        f"- Database file: {sizes['indexed'] / 1e6:.1f} MB with indexes, {sizes['plain'] / 1e6:.1f} MB "
        "without (both compacted with VACUUM, which build_db doesn't do for the app's database)",
        f"- Indexes in the indexed database: {', '.join(indexes)}. The other database has none.",
        "",
        "## Method",
        f"- {N_TARGETS} orders picked at random (seed {SEED}) from those that have an AWB (packed orders "
        "have none yet) are looked up by order ID, AWB and phone number. For each query, each database "
        f"runs all {N_TARGETS} in one block, and the two take turns going first: {ROUNDS} rounds, "
        f"{timings} timings per query and database.",
        "- Timed: the app's own function for each query (part_c/queries.py), including fetching the "
        "rows into Python. Each query is its own read of the database file, as in the app.",
        "- Not timed: opening a connection (the app opens one per request; the benchmark keeps one open "
        "per database, and the cost is the same with or without indexes) and building the web pages.",
        "- The database files are in a temporary folder inside part_c/, next to the app's database.",
        "- Before timing, every query ran once per picked order on both databases (the warm-up), and "
        "both returned the same rows every time (rows that tie on the ORDER BY column may come back in "
        "a different order). After the warm-up both files are in the operating system's cache, so "
        "the timings measure SQLite's work, not reading from the disk.",
        f"- \"Now\" is AS_OF_DATE, {AS_OF:%Y-%m-%d %H:%M}, as in the app.",
        "",
        "## Results",
        "",
        f"Milliseconds per query: the median of {timings} timings, with the middle 50% in brackets. "
        "\"Rows returned\" is the median over the picked orders.",
        "",
        "| Query | Rows returned | With indexes (ms) | Without indexes (ms) | Without ÷ with |",
        "|---|---|---|---|---|",
    ]
    for name, _, _ in QUERIES:
        with_index, without = times[name]["indexed"], times[name]["plain"]
        ratio = statistics.median(without) / statistics.median(with_index)
        lines.append(f"| {name} | {rows_returned[name]:,g} | {in_ms(with_index)} | {in_ms(without)} "
                     f"| {ratio:,.1f}× |")
    lines += [
        "",
        "## Query plans",
        "",
        "From `EXPLAIN QUERY PLAN`. SEARCH: SQLite uses an index to jump to the matching rows. SCAN: it "
        "reads the table (or, with COVERING INDEX, a whole index) row by row; here that means every "
        "row, except for the smallest read, which stops after 1 row. TEMP B-TREE: SQLite sorts or "
        "groups the rows itself.",
        "",
        "| Query | With indexes | Without indexes |",
        "|---|---|---|",
    ]
    for name, (with_index, without) in plans.items():
        lines.append(f"| {name} | `{with_index}` | `{without}` |")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--machine", default="(not given)",
                        help='recorded in the results, e.g. "Ryzen 7 5800HS, 16 GB RAM, on battery"')
    machine = parser.parse_args().machine
    started = time.perf_counter()

    print(f"Generating {SCALE * 1000:,} orders (made up, in memory)...")
    orders, tickets = generate(scale=SCALE)
    targets = random.Random(SEED).sample([order for order in orders if order["awb"]], N_TARGETS)

    with tempfile.TemporaryDirectory(dir=config.PART_C_DIR) as folder:   # next to the app's database
        paths = {"indexed": Path(folder) / "indexed.db", "plain": Path(folder) / "plain.db"}
        print("Building the database with indexes and the one without...")
        build(paths["indexed"], orders, tickets, indexes=True)
        build(paths["plain"], orders, tickets, indexes=False)
        indexed, plain = connect(paths["indexed"]), connect(paths["plain"])
        try:
            indexes = index_names(indexed)
            if not indexes or index_names(plain):
                raise RuntimeError("expected indexes in one database and none in the other")
            if all_rows(indexed) != all_rows(plain):
                raise RuntimeError("the two databases hold different rows")
            print("Checking that both give the same answers (this is also the warm-up)...")
            rows_returned = check_same_answers(indexed, plain, targets)
            print(f"Timing every query {N_TARGETS * ROUNDS} times on each database...")
            times = measure(indexed, plain, targets, ROUNDS)
            plans = {name: (query_plan(indexed, sql), query_plan(plain, sql)) for name, sql, _ in QUERIES}
        finally:
            indexed.close()
            plain.close()
        sizes = {label: path.stat().st_size for label, path in paths.items()}

    minutes = (time.perf_counter() - started) / 60
    RESULTS_PATH.write_text(results_markdown(machine, minutes, orders, tickets, indexes, sizes,
                                             rows_returned, times, plans), encoding="utf-8")
    print(f"Wrote {RESULTS_PATH} ({minutes:.1f} minutes)")
    for name, _, _ in QUERIES:
        with_index = statistics.median(times[name]["indexed"]) * 1000
        without = statistics.median(times[name]["plain"]) * 1000
        print(f"  {name:<46} {with_index:9.3f} ms with indexes {without:9.3f} ms without")


if __name__ == "__main__":
    main()
