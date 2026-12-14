# Part C data: all of it is made up

**Nothing in this folder is real customer data.** Daily Brew is a fictional brand from the
assignment brief, and every name, phone number, order and ticket here is invented.

| Folder | What it is | Written by |
|---|---|---|
| `sample/` | The 4 orders and 2 tickets printed in the assignment brief, copied exactly. | By hand, once. No code writes here. |
| `generated/` | The sample rows plus made-up rows: 1,000 orders and 147 tickets. The app uses these. | `python -m part_c.generate_data` (fixed seed, so the output is identical every run) |

## Telling the rows apart

Every row in `generated/` has a `source` column:

- `sample`: copied unchanged from the brief (4 orders, 2 tickets);
- `generated`: invented by `part_c/generate_data.py` (996 orders, 145 tickets).

## Assumed values (not in the brief)

- **`shipped_at`** is not in the brief's data. For the sample orders it is assumed to be
  `created_at` + 1 day, because the knowledge base says orders ship in 1–2 business days:
  DB10231 → 21 Nov 10:12, DB10232 → 22 Nov 14:40, DB10234 → 19 Nov 18:22.
  DB10233 is still packed, so it has no `shipped_at`.
- **"Now"** is fixed at 27 Nov 2026 00:00 (`AS_OF_DATE` in `part_c/config.py`), the morning after
  the newest sample record. Every generated status, and every flag in the app, is as of that moment.

## How the generated rows are made

- Phone numbers use the brief's own dummy pattern, `98765xxxxx`. Names are a first name and an
  initial ("Priya S"), and pincodes are city pincodes. The brief's three customers get no generated
  orders or tickets, so the sample tickets still point at the sample orders.
- Products and prices come from the Part B knowledge base. Orders of ₹499 or less include the
  ₹49 delivery fee (kb-016).
- Each order's status is simulated from its dates. An order ships 1–2 days after it is placed and
  arrives 3–7 days after that. A parcel has a 1-in-10 chance of being slow (8–25 days) and a
  1-in-25 chance of being returned. Business days are treated as calendar days.
- Tickets: open tickets come from customers with a recent order, more often when it hasn't
  arrived. Some of those customers write 2 or 3 times, older tickets are closed, and 2 open
  tickets come from phone numbers that have no orders.

Result (seed 42): orders are 14 packed, 69 shipped, 869 delivered, 48 returned, from 353
customers. Tickets are 60 open and 87 closed, and 10 customers have more than 1 open ticket.
