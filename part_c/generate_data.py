"""Grow the brief's sample data to 1,000 orders for the Part C demo.

ALL OF THIS IS MADE-UP DEMO DATA. Daily Brew is a fictional brand; no name or phone
number here belongs to a real customer.
  - The 4 orders and 2 tickets in data/sample/ are the assignment brief's sample. They are
    copied unchanged, plus one ASSUMED value per order: shipped_at (the brief has no such column).
  - Every other row is invented by this script, from a fixed random seed.
  - Every row's `source` column says which it is: "sample" or "generated".

Run from the repo root:   .venv/Scripts/python -m part_c.generate_data
Same seed, same output: running it again rewrites identical files.
The benchmark (benchmark.py) uses the same recipe at 100x scale, in memory only: those 100,000
orders are never written to the CSVs.
"""
import csv
import random
from collections import Counter
from datetime import datetime, timedelta

from part_c import config

SEED = 42
TOTAL_ORDERS = 1000          # including the 4 sample orders
N_CUSTOMERS = 350            # generated customers (the sample has 3 more)
N_CLOSED_TICKETS = 90        # older questions that support has already answered
HISTORY_DAYS = 90            # generated orders are spread over the 90 days before AS_OF_DATE
FIRST_ORDER_NUMBER = 10235   # the sample's order IDs end at DB10234
FIRST_TICKET_NUMBER = 503    # the sample's ticket IDs end at T502

# ASSUMPTION for the sample orders: shipped one day after they were placed (the knowledge
# base says orders ship in 1-2 business days). The packed order DB10233 has not shipped.
SAMPLE_SHIPPING_DELAY = timedelta(days=1)

# Products and prices from the Part B knowledge base (kb/products.yaml), named the way
# the sample's items column names them ("Beans 250g x2").
PRICES = {
    "Cold Brew 6-pack": 540,
    "Hazelnut Cold Brew 6-pack": 570,
    "Beans 250g": 399,
    "Instant Coffee": 249,
}
FREE_DELIVERY_ABOVE = 499    # kb-016: orders of Rs 499 or less pay a Rs 49 delivery fee
DELIVERY_FEE = 49

COURIERS = {"Delhivery": "DL", "BlueDart": "BD"}   # courier -> AWB prefix, as in the sample
SLOW_SHIPMENT_CHANCE = 0.10  # 1 in 10 parcels takes 8-25 days instead of 3-7
RETURN_CHANCE = 0.04         # 1 in 25 finished shipments comes back instead of being delivered

FIRST_NAMES = [  # no Asha, Rohit or Meera, so generated customers can't be confused with the sample's
    "Aarav", "Aditi", "Akash", "Ananya", "Anjali", "Arjun", "Arvind", "Ayesha", "Deepak", "Divya",
    "Farhan", "Fatima", "Gaurav", "Gurpreet", "Harsh", "Isha", "Joseph", "Kabir", "Karan", "Kavya",
    "Lakshmi", "Manish", "Nandini", "Neha", "Nikhil", "Pooja", "Pranav", "Priya", "Rahul", "Riya",
    "Sanjay", "Shreya", "Siddharth", "Simran", "Sneha", "Suresh", "Tanvi", "Varun", "Vikram", "Zoya",
]
PINCODES = [  # city pincodes, including the sample's 560034, 400050 and 110017
    "110017", "110085", "122002", "160022", "201301", "302017", "380015", "400050", "400076", "411038",
    "452010", "500032", "500081", "560034", "560076", "560102", "600020", "600040", "682020", "700091",
]

CHANNELS = ["whatsapp", "whatsapp", "email"]   # about 2 in 3 tickets arrive on WhatsApp
# Ticket messages, picked to fit the status of the order the customer is asking about.
MESSAGES = {
    "packed": ["When will my order ship?", "Can I still change my delivery address?", "order kab ship hoga?"],
    "shipped": ["Where is my order?", "Tracking has not updated for 3 days", "mera order kab aayega?",
                "The AWB number shows nothing on the courier website"],
    "delivered": ["It says delivered but I didn't get anything", "One bottle was leaking, please replace it",
                  "Got the wrong item in my box"],
    "returned": ["Why was my order sent back?", "refund kab milega?", "I never received my order, please refund"],
}
FOLLOW_UPS = ["any update??", "This is my third message. Where is my order?"]
FOLLOW_UP_WEIGHTS = [80, 12, 8]   # % of open-ticket customers who write 0, 1 or 2 more times
UNKNOWN_PHONE_MESSAGES = [        # one open ticket each, from a phone number that has no orders
    "I ordered from my other number, where is my order?",
    "Placed an order last week, still no update",
]
# Chance that a customer whose latest order is recent (last 30 days) has an open ticket,
# by that order's status. People whose parcel hasn't arrived write in the most.
OPEN_TICKET_CHANCE = {"packed": 0.3, "shipped": 0.4, "delivered": 0.05, "returned": 0.5}


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def to_minute(moment):
    """Drop the seconds, like the sample's timestamps (2026-11-20T10:12:00)."""
    return moment.replace(second=0, microsecond=0)


def random_time(rng, start, end):
    """A random moment between start and end, rounded down to the minute; None if end <= start."""
    if end <= start:
        return None
    return to_minute(start + (end - start) * rng.random())


def load_sample():
    """The brief's rows, unchanged, plus the assumed shipped_at and source = "sample"."""
    orders = read_csv(config.SAMPLE_DIR / "orders.csv")
    for order in orders:
        if order["status"] == "packed":
            order["shipped_at"] = ""
        else:
            placed = datetime.fromisoformat(order["created_at"])
            order["shipped_at"] = (placed + SAMPLE_SHIPPING_DELAY).isoformat()
        order["source"] = "sample"
    tickets = read_csv(config.SAMPLE_DIR / "tickets.csv")
    for ticket in tickets:
        ticket["source"] = "sample"
    return orders, tickets


def make_customer(rng, phone):
    return {
        "phone": phone,
        "name": f"{rng.choice(FIRST_NAMES)} {rng.choice('ABCDGHJKMNPRSTV')}",   # "Priya S", like "Asha R"
        "pincode": rng.choice(PINCODES),
        "weight": rng.choice([1, 1, 1, 2, 3, 5]),   # how often they reorder
    }


def make_items(rng):
    """One or two different products. Returns the items text and the order total (Rs)."""
    lines, subtotal = [], 0
    for product in rng.sample(list(PRICES), k=rng.choice([1, 1, 1, 2])):
        quantity = rng.choice([1, 1, 1, 2, 2, 3])
        lines.append(f"{product} x{quantity}")
        subtotal += PRICES[product] * quantity
    fee = 0 if subtotal > FREE_DELIVERY_ABOVE else DELIVERY_FEE
    return ", ".join(lines), subtotal + fee


def simulate(rng, placed, as_of):
    """Follow one order through packed -> shipped -> delivered (or returned).
    Returns (status, shipped_at) as they stand at as_of; shipped_at is None while still packed."""
    shipped = to_minute(placed + timedelta(days=rng.uniform(1, 2)))   # kb-004: ships in 1-2 days
    if shipped > as_of:
        return "packed", None
    if rng.random() < SLOW_SHIPMENT_CHANCE:
        transit = timedelta(days=rng.uniform(8, 25))                  # a stuck parcel
    else:
        transit = timedelta(days=rng.uniform(3, 7))                   # kb-004: delivery in 3-7 days
    if shipped + transit > as_of:
        return "shipped", shipped
    if rng.random() < RETURN_CHANCE:
        return "returned", shipped
    return "delivered", shipped


def new_awb(rng, courier, used):
    """A tracking number in the sample's format (DL/BD + 6 digits) that no other order has."""
    while True:
        awb = f"{COURIERS[courier]}{rng.randint(100000, 999999)}"
        if awb not in used:
            used.add(awb)
            return awb


def make_orders(rng, customers, n_orders, used_awbs, as_of):
    """Invent n_orders orders spread over the HISTORY_DAYS before as_of. Order numbers go up with time."""
    # Every customer orders at least once; repeat buyers (higher weight) get the remaining orders.
    weights = [customer["weight"] for customer in customers]
    buyers = customers + rng.choices(customers, weights=weights, k=n_orders - len(customers))
    rng.shuffle(buyers)
    start = as_of - timedelta(days=HISTORY_DAYS)
    placed_times = sorted(random_time(rng, start, as_of) for _ in range(n_orders))

    orders = []
    for number, (customer, placed) in enumerate(zip(buyers, placed_times), start=FIRST_ORDER_NUMBER):
        status, shipped = simulate(rng, placed, as_of)
        courier = rng.choice(list(COURIERS)) if shipped else ""
        awb = new_awb(rng, courier, used_awbs) if shipped else ""
        items, total = make_items(rng)
        orders.append({
            "order_id": f"DB{number}",
            "customer_phone": customer["phone"],
            "customer_name": customer["name"],
            "created_at": placed.isoformat(),
            "status": status,
            "courier": courier,
            "awb": awb,
            "pincode": customer["pincode"],
            "items": items,
            "total": str(total),
            "shipped_at": shipped.isoformat() if shipped else "",
            "source": "generated",
        })
    return orders


def make_tickets(rng, customers, orders, unknown_phones, as_of, n_closed):
    """Invent tickets: open ones about recent orders, up to n_closed older closed ones (none about
    an order placed in the last 3 days), and a few open ones from phone numbers with no orders.
    Ticket numbers go up with time."""
    orders_by_phone = {}
    for order in orders:
        orders_by_phone.setdefault(order["customer_phone"], []).append(order)

    tickets = []

    def add(phone, when, channel, message, status):
        tickets.append({"customer_phone": phone, "created_at": when.isoformat(), "channel": channel,
                        "message": message, "status": status, "source": "generated"})

    # 1. Open tickets from customers whose latest order is recent, most often when it hasn't arrived.
    for customer in customers:
        latest = max(orders_by_phone[customer["phone"]], key=lambda order: order["created_at"])
        placed = datetime.fromisoformat(latest["created_at"])
        if placed < as_of - timedelta(days=30):
            continue
        if rng.random() >= OPEN_TICKET_CHANCE[latest["status"]]:
            continue
        when = random_time(rng, max(placed + timedelta(hours=1), as_of - timedelta(days=3)),
                           as_of - timedelta(minutes=30))
        if when is None:   # ordered in the last hour or so: too soon to complain
            continue
        channel = rng.choice(CHANNELS)
        add(customer["phone"], when, channel, rng.choice(MESSAGES[latest["status"]]), "open")
        # Some customers write again before anyone has replied.
        follow_ups = rng.choices([0, 1, 2], weights=FOLLOW_UP_WEIGHTS)[0]
        for message in FOLLOW_UPS[:follow_ups]:
            when = random_time(rng, when + timedelta(hours=2), as_of)
            if when is None:
                break
            add(customer["phone"], when, channel, message, "open")

    # 2. Closed tickets: older questions about one of a customer's orders, already answered.
    for customer in rng.sample(customers, n_closed):
        order = rng.choice(orders_by_phone[customer["phone"]])
        placed = datetime.fromisoformat(order["created_at"])
        when = random_time(rng, placed + timedelta(days=1),
                           min(placed + timedelta(days=10), as_of - timedelta(days=2)))
        if when:
            add(customer["phone"], when, rng.choice(CHANNELS), rng.choice(MESSAGES[order["status"]]), "closed")

    # 3. Open tickets from phone numbers that have no orders (the customer wrote from another number).
    for phone, message in zip(unknown_phones, UNKNOWN_PHONE_MESSAGES):
        when = random_time(rng, as_of - timedelta(days=2), as_of)
        add(phone, when, rng.choice(CHANNELS), message, "open")

    # Number the tickets in time order, after the sample's T502.
    tickets.sort(key=lambda ticket: ticket["created_at"])
    for number, ticket in enumerate(tickets, start=FIRST_TICKET_NUMBER):
        ticket["ticket_id"] = f"T{number}"
    return tickets


def generate(as_of=config.AS_OF_DATE, scale=1):
    """Make every row in memory. Same seed -> same rows. All values are strings, as in the CSVs.
    `scale` multiplies the number of orders, customers and closed tickets: 1 gives the demo
    data (1,000 orders), 100 gives the benchmark's 100,000 orders."""
    rng = random.Random(SEED)
    orders, tickets = load_sample()
    used_awbs = {order["awb"] for order in orders if order["awb"]}
    n_customers = N_CUSTOMERS * scale
    # Fake numbers in the sample's own 98765xxxxx pattern. The sample's are 98765000xx, so
    # drawing the last five digits from 10000-99999 can never clash with them.
    n_unknown = len(UNKNOWN_PHONE_MESSAGES)
    phones = [f"98765{n}" for n in rng.sample(range(10000, 100000), n_customers + n_unknown)]
    customers = [make_customer(rng, phone) for phone in phones[:n_customers]]
    new_orders = make_orders(rng, customers, TOTAL_ORDERS * scale - len(orders), used_awbs, as_of)
    new_tickets = make_tickets(rng, customers, new_orders, phones[n_customers:], as_of,
                               N_CLOSED_TICKETS * scale)
    return orders + new_orders, tickets + new_tickets


def main():
    orders, tickets = generate()
    write_csv(config.GENERATED_DIR / "orders.csv", orders, config.ORDER_COLUMNS)
    write_csv(config.GENERATED_DIR / "tickets.csv", tickets, config.TICKET_COLUMNS)

    open_per_phone = Counter(t["customer_phone"] for t in tickets if t["status"] == "open")
    phones_with_orders = {o["customer_phone"] for o in orders}
    print(f"Wrote {len(orders)} orders and {len(tickets)} tickets to {config.GENERATED_DIR}")
    print("  orders by source :", dict(Counter(o["source"] for o in orders)))
    print("  orders by status :", dict(Counter(o["status"] for o in orders)))
    print("  customers        :", len(phones_with_orders))
    print("  tickets by source:", dict(Counter(t["source"] for t in tickets)))
    print("  tickets by status:", dict(Counter(t["status"] for t in tickets)))
    print("  customers with more than 1 open ticket:", sum(1 for n in open_per_phone.values() if n > 1))
    print("  open tickets from phones with no orders:",
          sum(n for phone, n in open_per_phone.items() if phone not in phones_with_orders))


if __name__ == "__main__":
    main()
