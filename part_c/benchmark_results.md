# Part C benchmark: 100,000 orders, with and without indexes

Written by `python -m part_c.benchmark` on 2026-12-14 20:57 UTC. Re-run the script to update it; don't edit it by hand.
**All data is made up:** generate_data.py's recipe at 100x scale, held in memory and in two temporary database files.

## Machine
- Described by whoever ran it: AMD Ryzen 7 5800HS (8 cores, 16 threads), 15.4 GB RAM as Windows reports it, NVMe SSD; Windows 11 laptop plugged in and charging (battery at 11% at the start), Balanced power plan
- Windows-11-10.0.26300-SP0, Python 3.14.6, SQLite 3.50.4, 16 logical CPUs (AMD64 Family 25 Model 80 Stepping 0, AuthenticAMD)
- The whole run took 0.9 minutes.

## Data
- Orders: 100,000 (4 from the brief, 99,996 generated), from 35,003 phone numbers, placed over the 90 days before AS_OF_DATE. The generator's time window is not scaled up, so this is 100 times the demo data's daily volume.
- Tickets: 13,256 (4,567 open)
- Database file: 28.0 MB with indexes, 16.6 MB without (both compacted with VACUUM, which build_db doesn't do for the app's database)
- Indexes in the indexed database: idx_orders_phone_created, idx_orders_status_shipped, idx_tickets_status_phone, sqlite_autoindex_orders_1, sqlite_autoindex_orders_2, sqlite_autoindex_tickets_1. The other database has none.

## Method
- 100 orders picked at random (seed 42) from those that have an AWB (packed orders have none yet) are looked up by order ID, AWB and phone number. For each query, each database runs all 100 in one block, and the two take turns going first: 4 rounds, 400 timings per query and database.
- Timed: the app's own function for each query (part_c/queries.py), including fetching the rows into Python. Each query is its own read of the database file, as in the app.
- Not timed: opening a connection (the app opens one per request; the benchmark keeps one open per database, and the cost is the same with or without indexes) and building the web pages.
- The database files are in a temporary folder inside part_c/, next to the app's database.
- Before timing, every query ran once per picked order on both databases (the warm-up), and both returned the same rows every time (rows that tie on the ORDER BY column may come back in a different order). After the warm-up both files are in the operating system's cache, so the timings measure SQLite's work, not reading from the disk.
- "Now" is AS_OF_DATE, 2026-11-27 00:00, as in the app.

## Results

Milliseconds per query: the median of 400 timings, with the middle 50% in brackets. "Rows returned" is the median over the picked orders.

| Query | Rows returned | With indexes (ms) | Without indexes (ms) | Without ÷ with |
|---|---|---|---|---|
| Smallest read (for comparison, not an app query) | 1 | 0.020 (0.020-0.021) | 0.021 (0.021-0.021) | 1.0× |
| Search: order ID -> phone | 1 | 0.035 (0.033-0.039) | 14.447 (14.223-14.754) | 415.1× |
| Search: AWB -> phone | 1 | 0.032 (0.030-0.044) | 15.711 (15.401-16.686) | 496.4× |
| Search: customer's orders, newest first | 3 | 0.070 (0.056-0.086) | 14.869 (14.600-15.272) | 213.5× |
| Search: customer's open tickets | 0 | 0.025 (0.024-0.029) | 0.745 (0.727-0.792) | 29.7× |
| Tickets page: all open tickets | 4,567 | 7.778 (7.456-8.678) | 6.957 (6.726-7.374) | 0.9× |
| Flag: delayed orders | 1,065 | 4.019 (3.718-5.645) | 18.212 (17.956-18.609) | 4.5× |
| Flag: customers with more than 1 open ticket | 725 | 1.132 (1.020-1.759) | 2.418 (2.378-2.519) | 2.1× |

## Query plans

From `EXPLAIN QUERY PLAN`. SEARCH: SQLite uses an index to jump to the matching rows. SCAN: it reads the table (or, with COVERING INDEX, a whole index) row by row; here that means every row, except for the smallest read, which stops after 1 row. TEMP B-TREE: SQLite sorts or groups the rows itself.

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
