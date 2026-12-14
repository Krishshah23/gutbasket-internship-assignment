-- Part C database: two tables, loaded from part_c/data/generated/*.csv by build_db.py.
-- Dates are ISO-8601 text ("2026-11-20T10:12:00"): that format sorts and compares correctly as text.
-- IDs, phone numbers, AWBs and pincodes are TEXT: they are labels, not numbers.
-- There is no customers table: as in the brief's data, the phone number identifies the customer.

CREATE TABLE orders (
    order_id       TEXT PRIMARY KEY,   -- PRIMARY KEY gives an automatic unique index (search by order ID)
    customer_phone TEXT NOT NULL,
    customer_name  TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('packed', 'shipped', 'delivered', 'returned')),
    courier        TEXT,               -- NULL until the order ships
    awb            TEXT UNIQUE,        -- courier tracking number; UNIQUE gives an automatic index (search by AWB)
    pincode        TEXT NOT NULL,
    items          TEXT NOT NULL,
    total          INTEGER NOT NULL,   -- rupees
    shipped_at     TEXT,               -- NULL until the order ships; ASSUMED for the brief's sample orders
    source         TEXT NOT NULL CHECK (source IN ('sample', 'generated'))  -- copied from the brief, or made up
);

CREATE TABLE tickets (
    ticket_id      TEXT PRIMARY KEY,
    customer_phone TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    channel        TEXT NOT NULL,
    message        TEXT NOT NULL,
    status         TEXT NOT NULL CHECK (status IN ('open', 'closed')),
    source         TEXT NOT NULL CHECK (source IN ('sample', 'generated'))
);

-- Search by phone: finds a customer's orders already sorted by date (read backwards = newest first).
CREATE INDEX idx_orders_phone_created ON orders (customer_phone, created_at);

-- Delayed-orders flag: status = 'shipped' AND shipped_at < cutoff.
CREATE INDEX idx_orders_status_shipped ON orders (status, shipped_at);

-- A customer's open tickets, and customers with more than one open ticket.
CREATE INDEX idx_tickets_status_phone ON tickets (status, customer_phone);
