export const meta = {
  name: 'review-part-c-checkpoint-2',
  description: 'Five-lens read-only review of Part C checkpoint 2 (search, replies, Flask pages, tests), each lens adversarially verified',
  phases: [
    { title: 'Review', detail: 'one reviewer per lens: spec, correctness, security, content, tests+simplicity' },
    { title: 'Verify', detail: 'one adversarial verifier per lens tries to refute each finding' },
  ],
}

const CONTEXT = `You are reviewing Checkpoint 2 of "Part C" of a take-home assignment, in the repo at K:\\gutbasket-internship
(Windows, Git Bash shell; Python is .venv/Scripts/python. Plain \`python\` is not on PATH).

## The assignment's Part C (from the brief)
"Where is my order?" tool for the support team. The support team spends hours on "Where is my order?" messages. Build a small internal tool that helps them.
Start from the sample data (4 orders, 2 tickets; now in part_c/data/sample/). Use a script to grow orders.csv to about 1,000 rows with realistic-looking data.
Build:
1. Search: look up by phone number, order ID or AWB, and show all of that customer's orders, newest first.
2. Suggested reply: for each open ticket, show the customer's latest order and a suggested reply based on its status (packed / shipped / delivered / returned). Support should be able to edit it before sending.
3. Flags: highlight orders "shipped more than 7 days ago and still not delivered", and customers with more than 1 open ticket.
4. A simple web page or command-line interface is fine.
5. README answer about 1 lakh orders and indexes (checkpoint 3, OUT OF SCOPE now).
Graders score: does it run and do what it says; honest numbers; does the author understand their own code; how well AI tools were used and checked; building on the given data.

## The user's requirements (the user is an intern who must explain every line in a live interview)
- Search orders by phone number, order ID, or AWB. Display all matching orders, newest first. Show open tickets for the customer. Generate an editable suggested reply based on the latest order status. Flag orders shipped more than 7 days ago that are not delivered. Flag customers with multiple open tickets. Use a fixed AS_OF_DATE for reproducible results.
- Beginner-friendly and maintainable; do NOT invent features that are not required; no API calls; tests for the core search, ticket and flagging logic.
- Conditions set when approving the plan: AS_OF_DATE = 2026-11-27T00:00:00; returned orders are EXCLUDED from the delayed flag (deliberate: "still not delivered" = delivery still pending; a returned parcel needs a refund, not a courier chase); clearly label all assumed/generated data so nobody mistakes it for real customer data; preserve all original sample records; keep Part B untouched; keep it simple enough to explain in an interview.

## Approved design (decided; do not re-litigate, but DO report if the code does not match it)
- SQLite (part_c/schema.sql), built by part_c/build_db.py from part_c/data/generated/*.csv (1,000 orders, 147 tickets; every row has source = sample|generated). shipped_at for the brief's sample orders is ASSUMED = created_at + 1 day.
- A customer is identified by phone (no customers table). Search box: 'DB' + digits -> order ID; 10 digits (spaces, dashes, +91 or a leading 0 allowed) -> phone; 2 letters + digits -> AWB. Order ID / AWB resolve to the customer's phone, then ALL of that customer's orders are shown newest first with the matched row highlighted. Exact matches only.
- "Latest order" = newest created_at. Replies are fixed templates per status (plus a delayed-shipment variant and a no-order variant) using facts from the Part B knowledge base kb/orders.yaml, shown in an editable <textarea>; nothing is sent or saved.
- Pages (GET only, read-only database connection): / (search), /tickets (every open ticket, oldest first), /flags.
- Delayed = status 'shipped' AND shipped_at < AS_OF minus 7 days (strictly more than 7 days), defined once in queries.DELAYED.
- Out of scope for this checkpoint: README and CLAUDE.md docs, the 1-lakh benchmark.

## Files in scope
Code: part_c/queries.py, part_c/replies.py, part_c/app.py, part_c/templates/*.html
Tests: tests/test_part_c_queries.py, tests/test_part_c_replies.py, tests/test_part_c_app.py
Context (read as needed): part_c/config.py, part_c/schema.sql, part_c/build_db.py, part_c/generate_data.py, part_c/data/README.md, part_c/data/generated/*.csv, kb/orders.yaml, kb/offers.yaml, tests/test_part_c_data.py`

const RULES = `## Rules (strict)
- READ-ONLY. Do not create, edit or delete any file inside the repo. Do not run part_c.generate_data or part_c.build_db (they rewrite repo files, and a dev server is using part_c/orders.db). For experiments, build databases in a temp directory (Python tempfile) or in memory with part_c.build_db.create_db(conn, orders, tickets), and use Flask's test client (from part_c.app import app; set app.config["DB_PATH"] to your temp database path).
- No network and no API calls. Never run baseline.py, brewbuddy.py or "evaluate.py run" (they spend the user's paid LLM quota). Running pytest is fine: .venv/Scripts/python -m pytest tests -q
- To test a "what if the code were wrong" idea without editing files, patch in memory and run pytest in the same process, for example:
  .venv/Scripts/python -c "import pytest; from part_c import queries; queries.CUSTOMER_ORDERS_SQL = queries.CUSTOMER_ORDERS_SQL.replace('DESC', 'ASC'); raise SystemExit(pytest.main(['-q', '-p', 'no:cacheprovider', 'tests/test_part_c_queries.py', 'tests/test_part_c_app.py']))"
- Report only real, specific problems with evidence: file, line, and what you ran or read. No generic advice, no style preferences, no re-litigating approved decisions. Severity: bug = wrong behaviour you demonstrated; spec_gap = a stated requirement not met; risk = a plausible failure you could not demonstrate; nit = minor. At most 8 findings, most important first. An empty list is a fine answer if you find nothing real.`

const LENSES = [
  {
    key: 'spec',
    title: 'Spec and plan conformance',
    prompt: `Check the implementation against (a) the brief's Part C items 1-4, (b) the user's requirements, and (c) the approved design and the user's conditions above. Go requirement by requirement: is it met, partly met, or missing? Point to the code and, where useful, prove it with the Flask test client against a temp database built from part_c/data/generated/*.csv. Also report anything that was built but NOT asked for (the user said not to invent features), and any place where the code does not match the approved design (e.g. ordering, what counts as delayed, what the reply is based on, read-only, labels for sample/assumed data).`,
  },
  {
    key: 'correctness',
    title: 'Bugs and edge cases',
    prompt: `Hunt for real bugs: wrong results, crashes, wrong ordering, bad edge-case handling. Exercise the code instead of only reading it. Ideas: parse_search with odd input (spaces, +91, leading 0, lower case, 11 or 12 digits, non-ASCII digits, very long text, None); find_phone; customer_orders ordering and the delayed column; open_tickets ordering; ticket_cards when a phone has no orders; templates with NULL fields (packed orders have NULL courier/awb/shipped_at); search for a phone with tickets but no orders; '+' in the q URL parameter; date helpers (when, short_date, days_ago) for single-digit days; get_db with paths containing spaces (Path.as_uri) and the read-only URI; one connection per request via flask.g. Report only what you can demonstrate or clearly show from the code.`,
  },
  {
    key: 'security',
    title: 'Security and robustness',
    prompt: `Review as an internal tool that displays untrusted customer text. Check: XSS (Jinja autoescape for .html templates, any |safe, attribute contexts, textarea contents, links built with url_for), SQL injection (every SQL string built with f-strings or concatenation in queries.py and build_db.py: can any user input reach them?), the read-only database guarantee, error messages that leak internals, debug mode and host binding in app.py, very large or malicious q input, and catastrophic regex backtracking in parse_search. Demonstrate with the test client where possible. Calibrate severity for a local internal tool in a take-home; do not inflate.`,
  },
  {
    key: 'content',
    title: 'Reply wording, knowledge-base facts and data labels',
    prompt: `Check the words the app shows. (1) Every fact or promise in part_c/replies.py against the knowledge base (kb/orders.yaml, kb/offers.yaml): wrong numbers, promises the KB does not make, anything risky to promise a customer. (2) Whether each reply suits its status and the typical messages in part_c/data/generated/tickets.csv (including Hinglish ones, angry follow-ups like "This is my third message", and the brief's T501/T502), and whether anything reads badly. (3) Labels for made-up and assumed data (user condition 3) on every page and in the code: can anyone mistake generated rows or the assumed shipped_at for real data? (4) Accuracy of explanatory text on the pages (banner, flags page note, tickets page hint) and of code comments and docstrings in the files in scope: report any statement that is false.`,
  },
  {
    key: 'tests',
    title: 'Test strength and simplicity',
    prompt: `(1) Test strength: for queries.py, replies.py and app.py, think of plausible bugs and check whether the current tests catch them, by patching in memory and running pytest (never edit files). Examples: reverse a sort order; break phone normalisation; use the oldest order instead of the latest for replies; drop the delayed reply variant; stop highlighting the matched row; drop the sample tag or the (assumed) label; change the >1 open ticket rule to >=1. Report every mutation that SURVIVES the tests, with the exact patch and the pytest summary line. (2) Simplicity: the author must explain every line in a live interview. Report anything over-engineered, too clever, misleading (names, comments) or dead. Suggest the smallest change; no big rewrites.`,
  },
]

const FINDINGS = {
  type: 'object',
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string', description: 'short unique id like spec-1' },
          title: { type: 'string' },
          file: { type: 'string' },
          line: { type: 'integer' },
          severity: { type: 'string', enum: ['bug', 'spec_gap', 'risk', 'nit'] },
          evidence: { type: 'string', description: 'what you ran or read; for bugs include the command and its output' },
          suggested_fix: { type: 'string', description: 'the smallest change that fixes it' },
        },
        required: ['id', 'title', 'file', 'severity', 'evidence', 'suggested_fix'],
      },
    },
  },
  required: ['findings'],
}

const VERDICTS = {
  type: 'object',
  properties: {
    verdicts: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          verdict: { type: 'string', enum: ['confirmed', 'refuted', 'uncertain'] },
          reasoning: { type: 'string', description: 'what you checked or ran, and the result' },
          worth_fixing: { type: 'boolean', description: 'true only if the fix is small and the problem matters (correctness, a stated requirement, honesty, safety, or explainability); the user values simplicity and does not want unrequested features' },
        },
        required: ['id', 'verdict', 'reasoning', 'worth_fixing'],
      },
    },
  },
  required: ['verdicts'],
}

const results = await pipeline(
  LENSES,
  lens => agent(
    `${CONTEXT}\n\n## Your lens: ${lens.title}\n${lens.prompt}\n\n${RULES}`,
    { label: `review:${lens.key}`, phase: 'Review', schema: FINDINGS },
  ),
  (found, lens) => {
    const findings = (found && found.findings) || []
    if (!findings.length) return { lens: lens.key, findings: [], verdicts: [] }
    return agent(
      `${CONTEXT}\n\n## Your job: adversarial verification\nA reviewer looking at "${lens.title}" reported the findings below. For EACH one, try hard to refute it: re-read the code, reproduce it yourself (run the commands; do not trust the reviewer's output), and check that it really breaks a stated requirement and is in scope. Verdict "confirmed" only if you reproduced it or the code or requirement plainly shows it; "refuted" if it is wrong, out of scope, already handled, or not actually a problem; "uncertain" otherwise. Return one verdict per finding id.\n\nFindings:\n${JSON.stringify(findings, null, 2)}\n\n${RULES}`,
      { label: `verify:${lens.key}`, phase: 'Verify', schema: VERDICTS },
    ).then(
      v => ({ lens: lens.key, findings, verdicts: (v && v.verdicts) || [] }),
      e => ({ lens: lens.key, findings, verdicts: [], error: String(e) }),
    )
  },
)

return results.filter(Boolean)
