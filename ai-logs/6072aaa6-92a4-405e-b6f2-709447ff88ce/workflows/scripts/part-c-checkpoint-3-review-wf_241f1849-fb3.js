export const meta = {
  name: 'part-c-checkpoint-3-review',
  description: 'Review the Part C benchmark, README and CLAUDE.md changes through 4 lenses, then adversarially verify each lens',
  phases: [
    { title: 'Review', detail: '4 read-only reviewers, one per lens' },
    { title: 'Verify', detail: 'one adversarial verifier per reviewer' },
  ],
}

const CONTEXT = `Context: Windows machine, Git Bash shell, repo at K:/gutbasket-internship (the current directory). Python: .venv/Scripts/python (plain "python" is not on PATH). Set PYTHONIOENCODING=utf-8 when printing non-ASCII text.
This is Part C, Checkpoint 3, of a take-home assignment: a Flask + SQLite "Where is my order?" tool for the support team of a fictional coffee brand. Part B (the Brew Buddy bot) is frozen and must stay untouched. Nothing is committed yet: all Part C files are untracked.
New or changed in this checkpoint:
- part_c/benchmark.py (new): times the app's queries on 100,000 made-up orders in a database with indexes and one without.
- part_c/benchmark_results.md (new): written by ONE real run of the benchmark. Its numbers are quoted in README.md.
- tests/test_part_c_benchmark.py (new).
- part_c/generate_data.py: new "scale" parameter on generate() (scale=1 must still produce exactly the committed CSVs; scale=100 is the benchmark's data, kept in memory only); make_tickets got an n_closed parameter.
- part_c/app.py: ticket_cards() now counts each customer's open tickets with collections.Counter over the tickets passed in, instead of running the busy-customers query on every page.
- README.md: new Part C section, plus changed top lines (Part C status line, the "Needs Python 3.11+" line, the pytest line's test count, two part_c commands added to the run block).
- CLAUDE.md: Part C layout, run commands, conventions, do-not rules.
Earlier Part C files for reference: part_c/config.py, part_c/schema.sql, part_c/build_db.py, part_c/queries.py, part_c/replies.py, part_c/templates/, part_c/data/ (sample/, generated/, README.md), tests/test_part_c_*.py.
The user's requirements for this checkpoint: identical data and identical queries for the indexed and non-indexed databases; median timings over repeated runs; SQLite query plans included; do not fabricate or manipulate results; clearly document hardware/environment and benchmark limitations; README with Part C setup, architecture, indexing explanation, benchmark results and limitations; keep everything simple enough for the author to explain in an interview; Part B results untouched; returned orders are excluded from the delayed flag and the README must explain why; all assumed or generated data clearly labelled.

HARD RULES: you are a READ-ONLY reviewer.
- Do not edit, create or delete any file inside the repo. Temporary files outside the repo are fine (tempfile.TemporaryDirectory()).
- Do NOT run "python -m part_c.benchmark" and do not call benchmark.main(): it rewrites part_c/benchmark_results.md, whose numbers the README quotes. You MAY import part_c.benchmark and call its other functions (build, connect, index_names, all_rows, check_same_answers, measure, query_plan, in_ms) at small scale, e.g. generate(scale=2) or scale=20, with the databases in a temp folder.
- Do not run "python -m part_c.generate_data" or "python -m part_c.build_db" (they rewrite repo files; a running dev server holds part_c/orders.db open). For pages, use Flask's test client: from part_c.app import app; set app.config["DB_PATH"] to a temp database built with part_c.build_db.create_db.
- No API calls: never run baseline.py, brewbuddy.py or "evaluate.py run". No git commit, stash, checkout or reset.
- Running pytest is fine: .venv/Scripts/python -m pytest -q
Report only real problems that you verified, each with concrete evidence (file and line, command output, numbers). Not style preferences. In "checked", list briefly what you verified as correct.`

const LENSES = [
  {
    key: 'benchmark-method',
    prompt: `Review the benchmark's method and correctness: part_c/benchmark.py, part_c/benchmark_results.md and tests/test_part_c_benchmark.py, and how they use part_c/generate_data.py, part_c/build_db.py and part_c/queries.py. Check, with evidence (run code at small scale where useful):
1. Is the data really identical in both databases? CREATE TABLE ... AS SELECT: column types and affinity, NULLs, integer totals, row order. Is the all_rows() check strong enough? Can the "plain" database still hold any index?
2. Are the timed calls exactly what the app runs: same functions, SQL text and parameters? Does the SQL passed to EXPLAIN QUERY PLAN for each QUERIES entry match what its timed function actually executes?
3. Is the timing fair: warm-up, the alternation of which database goes first, same targets, no work done for one database only, any systematic bias? Is the median and middle-50% computation (statistics.quantiles with its default method) correct and correctly described?
4. Does the "Rows returned" column mean what its description says?
5. Is the "Smallest read" reference row a fair reference? Its plan differs between the two databases (covering index vs table scan).
6. In CPython's sqlite3 on this Python (3.14), does cursor.fetchone() keep stepping after returning the first row? In other words, does the no-index order-ID lookup scan the whole table even when the match is the first row? Check empirically: build a no-index database at scale=20 and time find_phone for the first order vs the last order.
7. VACUUM is applied to both databases. Does that make the indexed database unrepresentative of the app's database (built without VACUUM) in a way that matters for the conclusions?
8. Is every statement in benchmark.py's docstring and in benchmark_results.md's Data and Method sections true?
9. Are the results internally consistent? For example, the "Smallest read" row shows identical median and quartiles for both databases: plausible, or a sign of a bug (e.g. both columns built from the same list)?`,
  },
  {
    key: 'docs-accuracy',
    prompt: `Verify every factual statement and every number in: README.md (the Part C section, from "## Part C" to the end of its Limitations list, plus the changed top lines), CLAUDE.md (the new layout lines, run commands, conventions and do-not rules) and the prose of part_c/benchmark_results.md. Run "git diff README.md CLAUDE.md" to see exactly what changed: Part B text must be unchanged apart from the top lines listed in the context.
Check each claim against its source: code (part_c/*.py, part_c/templates/*.html), data (part_c/data/**/*.csv, part_c/data/README.md), the knowledge base (kb/*.yaml: kb-004, kb-016, kb-017, kb-018), results (part_c/benchmark_results.md), tests (".venv/Scripts/python -m pytest --collect-only -q" for counts per file) and real EXPLAIN QUERY PLAN output. Things to check include:
- counts: 996 generated orders and 145 generated tickets, 147 tickets, the 167 / 76 / 91 test counts, 35,003 phone numbers, 13,256 tickets, 4,567 open, the database sizes;
- every timing quoted in the prose (must match the table exactly) and that the README's table rows are copied verbatim from the results file;
- the AS_OF_DATE claims; DB10234's assumed ship date of 19 Nov; the data-generation rules (1 in 10 slow parcels taking 8-25 days, 1 in 25 returned, prices and the Rs 49 fee from the knowledge base, customers writing 2 or 3 times);
- the index table: reading the phone index backwards with no sort; the delayed flag as one range; the covering index; "Tests check with EXPLAIN QUERY PLAN that each query uses its index";
- "A search by order ID runs three of the Search queries ... plus the customer's orders once more for each open ticket it shows" (read app.py's search() and ticket_cards());
- the suggested-reply claims (templates per status, two for shipped, one for no orders, the knowledge-base facts);
- "If returned orders should count, it's a one-line change to DELAYED";
- the commands (the modules exist and accept those arguments; the benchmark's --machine option), and that every link and anchor in the new README text points to an existing file or heading;
- the CLAUDE.md layout against the real file tree.
CLAUDE.md says every number in the README must come from a results file in the repo: flag any number in the new README text that has no source in the repo.`,
  },
  {
    key: 'honesty',
    prompt: `Act as a skeptical grader reading README.md's Part C section and part_c/benchmark_results.md. The assignment asks how the tool would scale to 1 lakh (100,000) orders, including indexing choices, with a simple timing measurement if practical. Graders value honest, reproducible numbers and code the author can explain.
Find overclaims, unsupported conclusions, missing caveats and anything that could mislead. For example: general scaling statements that were not measured (only 100,000 orders was measured); comparisons that are not apples to apples; conclusions drawn from one run on a laptop on battery; how realistic the synthetic data is (100,000 orders spread over 90 days from 35,003 phone numbers; the ticket volume); whether the "What I'd change" suggestions are sound and clearly marked as not built; whether the limitations list is complete and accurate; whether the returned-orders reasoning is presented honestly as a judgement call, with the trade-off.
Also check that the user's conditions are met in the documentation: returned orders excluded from the delayed flag, with the reasoning explicitly documented in the README; all assumed or generated data clearly labelled; identical datasets and identical queries for the benchmark; Part B untouched (run "git status --short" and "git diff --stat"; and the SHA-256 of results_baseline.json must start with b33b03fb).
For each problem, quote the exact sentence and give a suggested rewrite.`,
  },
  {
    key: 'simplicity-and-tests',
    prompt: `Review for simplicity, explainability (the author must be able to explain every line in an interview, and the code should be beginner-friendly) and test quality: part_c/benchmark.py, tests/test_part_c_benchmark.py, the scale change in part_c/generate_data.py (read the file; it is untracked, so git diff won't show it), and the ticket_cards change in part_c/app.py.
Check:
1. Is any code unnecessary, cleverer than it needs to be, or hard to explain? Are the comments and docstrings accurate?
2. Does generate(scale=1) still produce exactly the committed CSVs? (tests/test_part_c_data.py should check this: confirm it does.)
3. Is the Counter change in ticket_cards correct on both the search page and /tickets? Does each page pass in every open ticket of each customer it shows? Are the counts tested, and would a broken count be caught?
4. Do the benchmark tests catch real bugs? Try in-memory mutations only (monkeypatch functions or module attributes, then run pytest in-process with pytest.main; never edit files), for example: build() not stripping the indexes; all_rows() comparing only the orders table; check_same_answers() not comparing; measure() timing only one database or never alternating; in_ms() swapping the quartiles; the README test still passing when a README row differs from the results file (simulate by pointing benchmark.RESULTS_PATH at a temp copy of the results file with one changed number). Report which mutations survive, and whether a test for them would be worth adding.`,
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
          id: { type: 'string', description: 'short id, e.g. method-1' },
          file: { type: 'string' },
          location: { type: 'string', description: 'line number, heading or quoted text' },
          claim: { type: 'string', description: 'what is wrong, concretely' },
          evidence: { type: 'string', description: 'commands run, output, code lines or numbers that show it' },
          severity: { type: 'string', enum: ['bug', 'inaccurate-doc', 'missing-caveat', 'weak-test', 'nit'] },
          suggested_fix: { type: 'string', description: 'exact replacement text or code where possible' },
        },
        required: ['id', 'file', 'location', 'claim', 'evidence', 'severity', 'suggested_fix'],
      },
    },
    checked: { type: 'string', description: 'what you verified as correct, briefly' },
  },
  required: ['findings', 'checked'],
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
          reasoning: { type: 'string', description: 'evidence for the verdict: what you ran or read' },
          worth_fixing: { type: 'boolean' },
          fix: { type: 'string', description: 'the minimal concrete fix (exact text or code) if worth fixing' },
        },
        required: ['id', 'verdict', 'reasoning', 'worth_fixing', 'fix'],
      },
    },
  },
  required: ['verdicts'],
}

const results = await pipeline(
  LENSES,
  lens => agent(`${CONTEXT}\n\nYOUR REVIEW LENS: ${lens.key}\n\n${lens.prompt}`,
    { label: `review:${lens.key}`, phase: 'Review', schema: FINDINGS }),
  (review, lens) => {
    if (!review) return { lens: lens.key, review: null, verdicts: null, note: 'reviewer returned nothing' }
    if (!review.findings.length) return { lens: lens.key, review, verdicts: null }
    return agent(`${CONTEXT}\n\nYou are an ADVERSARIAL VERIFIER for findings from the "${lens.key}" reviewer. Try hard to REFUTE each finding: re-check the actual files and run code yourself (same read-only rules). For each finding give a verdict (confirmed, refuted or uncertain) with the evidence. Then decide worth_fixing given the user's priorities: honest documentation and numbers; simplicity and explainability; no new features; Part B frozen; the README's benchmark numbers must be copied from part_c/benchmark_results.md, and re-running the benchmark changes them, so recommend a re-run only if the method itself is flawed. If worth fixing, give the minimal concrete fix (exact text or code); otherwise put "" in fix.\n\nFindings to verify:\n${JSON.stringify(review.findings, null, 2)}`,
      { label: `verify:${lens.key}`, phase: 'Verify', schema: VERDICTS })
      .then(v => ({ lens: lens.key, review, verdicts: v }), e => ({ lens: lens.key, review, error: String(e) }))
  },
)
return results
