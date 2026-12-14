"""Part C benchmark: the checks that make its comparison fair, run on 2,000 orders (about a second).
The real 100,000-order run is `python -m part_c.benchmark`, which writes part_c/benchmark_results.md;
these tests never write that file."""
import random
import re
from pathlib import Path

import pytest

from part_c import benchmark
from part_c.generate_data import N_CUSTOMERS, generate

README = Path(__file__).parent.parent / "README.md"


@pytest.fixture(scope="module")
def small(tmp_path_factory):
    """The benchmark's two databases, built from the same 2,000 orders, plus 10 picked orders."""
    orders, tickets = generate(scale=2)
    folder = tmp_path_factory.mktemp("benchmark")
    benchmark.build(folder / "indexed.db", orders, tickets, indexes=True)
    benchmark.build(folder / "plain.db", orders, tickets, indexes=False)
    indexed, plain = benchmark.connect(folder / "indexed.db"), benchmark.connect(folder / "plain.db")
    targets = random.Random(0).sample([order for order in orders if order["awb"]], 10)
    yield indexed, plain, targets
    indexed.close()
    plain.close()


def test_scaled_up_data_keeps_the_sample_and_has_unique_ids():
    orders, tickets = generate(scale=2)
    assert len(orders) == 2000
    assert len({order["customer_phone"] for order in orders}) == 2 * N_CUSTOMERS + 3   # the sample has 3
    assert [order["order_id"] for order in orders[:4]] == ["DB10231", "DB10232", "DB10233", "DB10234"]
    assert [order["source"] for order in orders].count("sample") == 4
    assert len({order["order_id"] for order in orders}) == 2000
    awbs = [order["awb"] for order in orders if order["awb"]]
    assert len(set(awbs)) == len(awbs)
    assert len({ticket["ticket_id"] for ticket in tickets}) == len(tickets)


def test_only_one_database_has_indexes(small):
    indexed, plain, _ = small
    assert benchmark.index_names(indexed) == [
        "idx_orders_phone_created", "idx_orders_status_shipped", "idx_tickets_status_phone",
        "sqlite_autoindex_orders_1", "sqlite_autoindex_orders_2", "sqlite_autoindex_tickets_1"]
    assert benchmark.index_names(plain) == []   # not even the automatic PRIMARY KEY / UNIQUE ones


def test_both_databases_hold_the_same_rows(small):
    indexed, plain, _ = small
    orders, tickets = benchmark.all_rows(indexed)
    assert len(orders) == 2000 and tickets
    assert benchmark.all_rows(plain) == [orders, tickets]


def test_both_databases_give_the_same_answers(small):
    indexed, plain, targets = small
    rows_returned = benchmark.check_same_answers(indexed, plain, targets)   # raises if any answer differs
    assert list(rows_returned) == [name for name, _, _ in benchmark.QUERIES]
    assert rows_returned["Search: order ID -> phone"] == 1
    assert rows_returned["Search: AWB -> phone"] == 1


def test_the_answer_check_catches_a_difference(small, tmp_path):
    indexed, _, targets = small
    orders, tickets = generate(scale=2)   # the same data as `small`...
    edited = next(ticket for ticket in tickets if ticket["status"] == "open")
    edited["message"] += " (edited)"      # ...except for one open ticket's message
    benchmark.build(tmp_path / "edited.db", orders, tickets, indexes=False)
    other = benchmark.connect(tmp_path / "edited.db")
    try:
        with pytest.raises(RuntimeError, match="answered differently"):
            benchmark.check_same_answers(indexed, other, targets)
    finally:
        other.close()


def test_app_queries_use_an_index_only_in_the_indexed_database(small):
    indexed, plain, _ = small
    for name, sql, _ in benchmark.QUERIES:
        if sql == benchmark.SMALLEST_READ_SQL:
            continue   # not an app query (it reads 1 row either way; the indexed database reads it through the AWB index)
        assert "INDEX" in benchmark.query_plan(indexed, sql), name
        assert "INDEX" not in benchmark.query_plan(plain, sql), name
        assert benchmark.query_plan(plain, sql).startswith("SCAN"), name


def test_each_query_is_timed_once_per_target_round_and_database(small):
    indexed, plain, targets = small
    times = benchmark.measure(indexed, plain, targets[:3], rounds=2)
    assert list(times) == [name for name, _, _ in benchmark.QUERIES]
    for timings in times.values():
        assert len(timings["indexed"]) == len(timings["plain"]) == 6
        assert all(seconds > 0 for seconds in timings["indexed"] + timings["plain"])


def test_each_database_runs_in_its_own_block_and_they_take_turns_going_first(monkeypatch):
    # Two fake queries that only record each call: (query, database, target).
    calls = []
    fake_queries = [(name, "", lambda conn, target, name=name: calls.append((name, conn, target)))
                    for name in ("A", "B")]
    monkeypatch.setattr(benchmark, "QUERIES", fake_queries)
    benchmark.measure("indexed", "plain", targets=[1, 2], rounds=2)
    assert calls == [
        ("A", "indexed", 1), ("A", "indexed", 2), ("A", "plain", 1), ("A", "plain", 2),     # round 1
        ("B", "plain", 1), ("B", "plain", 2), ("B", "indexed", 1), ("B", "indexed", 2),
        ("A", "plain", 1), ("A", "plain", 2), ("A", "indexed", 1), ("A", "indexed", 2),     # round 2
        ("B", "indexed", 1), ("B", "indexed", 2), ("B", "plain", 1), ("B", "plain", 2),
    ]
    assert benchmark.ROUNDS % 2 == 0   # so for every query, each database goes first equally often


def test_timings_are_shown_as_median_and_middle_half():
    assert benchmark.in_ms([0.001, 0.002, 0.003, 0.004, 0.005]) == "3.000 (1.500-4.500)"
    assert benchmark.in_ms([0.001, 0.002, 0.003, 0.004, 0.100]) == "3.000 (1.500-52.000)"   # median, not mean


# CLAUDE.md: every number in the README must come from a results file in the repo.

def test_readme_benchmark_rows_are_copied_from_the_results_file():
    names = [name for name, _, _ in benchmark.QUERIES]
    readme_rows = [line for line in README.read_text(encoding="utf-8").splitlines()
                   if line.startswith("|") and line.split("|")[1].strip() in names]
    assert sorted(row.split("|")[1].strip() for row in readme_rows) == sorted(names)   # each row once
    results = benchmark.RESULTS_PATH.read_text(encoding="utf-8").splitlines()
    assert [row for row in readme_rows if row not in results] == []


def test_every_number_in_the_readme_benchmark_section_is_in_the_results_file():
    number = r"\d[\d,.]*\d"   # numbers of 2 or more characters, like 100,000 or 0.270
    readme = README.read_text(encoding="utf-8")
    section = readme.split("### Scaling to 1 lakh")[1].split("### Limitations")[0]
    results = set(re.findall(number, benchmark.RESULTS_PATH.read_text(encoding="utf-8")))
    assert sorted(set(re.findall(number, section)) - results) == []
