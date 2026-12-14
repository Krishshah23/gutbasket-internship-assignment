# Part C benchmark: 100,000 orders, with and without indexes

Written by `python -m part_c.benchmark` on 2026-12-14 20:04 UTC. Re-run the script to update it; don't edit it by hand.
**All data is made up:** generate_data.py's recipe at 100x scale, held in memory and in two temporary database files.

## Machine
- Described by whoever ran it: AMD Ryzen 7 5800HS (8 cores, 16 threads), 15.4 GB RAM as Windows reports it, NVMe SSD; Windows 11 laptop on battery power, Balanced power plan
- Windows-11-10.0.26300-SP0, Python 3.14.6, SQLite 3.50.4, 16 logical CPUs (AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD)

## Data
- Orders: 100,000 (4 from the brief, 99,996 generated), from 35,003 phone numbers
- Tickets: 13,256 (4,567 open)
- Database file: 28.0 MB with indexes, 16.6 MB without (both compacted with VACUUM)
- Indexes in the indexed database: idx_orders_phone_created, idx_orders_status_shipped, idx_tickets_status_phone, sqlite_autoindex_orders_1, sqlite_autoindex_orders_2, sqlite_autoindex_tickets_1. The other database has none.

## Method
- 100 orders picked at random (seed 42) are looked up by order ID, AWB and phone number. Every query runs once per picked order on each database, for 3 rounds: 300 timings per query and database. The two databases take turns going first.
- Timed: the app's own function for each query (part_c/queries.py), including fetching the rows into Python. Not timed: building the web pages.
- Each query is its own read of the database file, as in the app. The database files are in a temporary folder inside part_c/, next to the app's database.
- Before timing, every query ran once per picked order on both databases (the warm-up), and the two databases gave the same answers every time.
- "Now" is AS_OF_DATE, 2026-11-27 00:00, as in the app.

## Results

Milliseconds per query: the median of 300 timings, with the middle 50% in brackets. "Rows returned" is the median over the picked orders.

| Query | Rows returned | With indexes (ms) | Without indexes (ms) | Without ÷ with |
|---|---|---|---|---|
| Smallest read (for comparison, not an app query) | 1 | 0.047 (0.046-0.074) | 0.047 (0.046-0.074) | 1.0× |
| Search: order ID -> phone | 1 | 0.177 (0.113-0.215) | 36.365 (33.779-39.756) | 206.0× |
| Search: AWB -> phone | 1 | 0.166 (0.104-0.208) | 38.561 (36.591-41.287) | 232.6× |
| Search: customer's orders, newest first | 3 | 0.270 (0.207-0.341) | 38.664 (35.440-47.774) | 143.2× |
| Search: customer's open tickets | 0 | 0.106 (0.075-0.141) | 1.891 (1.701-2.785) | 17.9× |
| Tickets page: all open tickets | 4,567 | 20.396 (18.841-25.562) | 18.258 (16.796-23.182) | 0.9× |
| Flag: delayed orders | 1,065 | 10.531 (9.306-12.557) | 46.353 (42.700-53.671) | 4.4× |
| Flag: customers with more than 1 open ticket | 725 | 2.969 (2.546-3.944) | 6.788 (5.938-8.530) | 2.3× |

## Query plans

From `EXPLAIN QUERY PLAN`. SEARCH uses an index to jump to the matching rows; SCAN reads the whole table; TEMP B-TREE means SQLite sorts or groups the rows itself.

| Query | With indexes | Without indexes |
|---|---|---|
| Smallest read (for comparison, not an app query) | `SCAN orders USING COVERING INDEX sqlite_autoindex_orders_2` | `SCAN orders` |
| Search: order ID -> phone | `SEARCH orders USING INDEX sqlite_autoindex_orders_1 (order_id=?)` | `SCAN orders` |
| Search: AWB -> phone | `SEARCH orders USING INDEX sqlite_autoindex_orders_2 (awb=?)` | `SCAN orders` |
| Search: customer's orders, newest first | `SEARCH orders USING INDEX idx_orders_phone_created (customer_phone=?)` | `SCAN orders; USE TEMP B-TREE FOR ORDER BY` |
| Search: customer's open tickets | `SEARCH tickets USING INDEX idx_tickets_status_phone (status=? AND customer_phone=?); USE TEMP B-TREE FOR ORDER BY` | `SCAN tickets; USE TEMP B-TREE FOR ORDER BY` |
| Tickets page: all open tickets | `SEARCH tickets USING INDEX idx_tickets_status_phone (status=?); USE TEMP B-TREE FOR ORDER BY` | `SCAN tickets; USE TEMP B-TREE FOR ORDER BY` |
| Flag: delayed orders | `SEARCH orders USING INDEX idx_orders_status_shipped (status=? AND shipped_at<?)` | `SCAN orders; USE TEMP B-TREE FOR ORDER BY` |
| Flag: customers with more than 1 open ticket | `SEARCH tickets USING COVERING INDEX idx_tickets_status_phone (status=?); USE TEMP B-TREE FOR ORDER BY` | `SCAN tickets; USE TEMP B-TREE FOR GROUP BY; USE TEMP B-TREE FOR ORDER BY` |
