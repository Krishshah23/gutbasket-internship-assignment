"""Settings for the Part C order tool, all in one place."""
from datetime import datetime
from pathlib import Path

# "Now" for every date calculation. It is fixed, so the flags come out the same on every run.
# It is the morning after the newest record in the brief's sample data (ticket T502, 26 Nov 2026 12:30).
AS_OF_DATE = datetime(2026, 11, 27, 0, 0, 0)

# "Delayed" = still in transit and shipped more than this many days before AS_OF_DATE.
DELAY_DAYS = 7

PART_C_DIR = Path(__file__).parent
SAMPLE_DIR = PART_C_DIR / "data" / "sample"        # the brief's sample data, copied by hand; no code writes here
GENERATED_DIR = PART_C_DIR / "data" / "generated"  # written by generate_data.py
SCHEMA_PATH = PART_C_DIR / "schema.sql"
DB_PATH = PART_C_DIR / "orders.db"                 # built by build_db.py; not committed (*.db is gitignored)

# Columns of the generated CSVs and of the database tables, in file order.
# The first 10 order columns and the first 6 ticket columns are the brief's. Added by us:
#   shipped_at - when the order was handed to the courier (ASSUMED for the sample orders)
#   source     - "sample" (row copied from the brief) or "generated" (made up by generate_data.py)
ORDER_COLUMNS = ["order_id", "customer_phone", "customer_name", "created_at", "status",
                 "courier", "awb", "pincode", "items", "total", "shipped_at", "source"]
TICKET_COLUMNS = ["ticket_id", "customer_phone", "created_at", "channel", "message", "status", "source"]
