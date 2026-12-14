export const meta = {
  name: 'precommit-audit',
  description: 'Independent read-only audit of the staged Part C commit for secrets, personal data and files that should not be published',
  phases: [{ title: 'Audit', detail: 'two lenses: secrets/excluded files, personal data/unintended content' }],
}

const FINDINGS = {
  type: 'object',
  properties: {
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          file: { type: 'string' },
          line: { type: 'string' },
          kind: { type: 'string' },
          evidence: { type: 'string', description: 'the exact text found (mask the middle of anything that looks like a real secret)' },
          severity: { type: 'string', enum: ['block', 'warn', 'info'] },
          why: { type: 'string' },
        },
        required: ['file', 'kind', 'evidence', 'severity', 'why'],
      },
    },
    checked: { type: 'array', items: { type: 'string' }, description: 'each check you ran: the command or file read, and what it covered' },
  },
  required: ['findings', 'checked'],
}

const COMMON = `Repository: K:\\gutbasket-internship (Windows, Git Bash shell). A commit for Part C of a take-home assignment is STAGED (see \`git diff --cached --name-status\`: 28 files, 26 added, 2 modified). The repository will later be pushed to a PUBLIC GitHub repository, so anything in the staged content will be published.

You are an independent pre-commit auditor. STRICTLY READ-ONLY:
- do not run git add, reset, restore, checkout, switch, stash, commit, rm or mv; do not edit, create or delete any file; no network requests; do not start servers or run the test suite.
- Inspect the STAGED content, not the working tree: \`git diff --cached\`, \`git show :<path>\` (staged version of a file), \`git grep --cached -n -I -E '<regex>'\`, \`git diff --cached --name-status\`. You may also use the Read and Grep tools on the files.
- Cover every staged file, including the CSVs (about 1,000 and 150 rows) and the markdown files. Do not sample.

Background you can rely on: Daily Brew is a fictional brand. All customer names and phone numbers in part_c/data are made up on purpose: the brief's 4 sample orders use 98765000xx numbers, generated customers use 98765xxxxx, and names are "First L" style from a fixed list in part_c/generate_data.py. The README and part_c/data/README.md say so. Flag such data only if something looks real or breaks that pattern. Machine specs in part_c/benchmark_results*.md (CPU model, RAM, OS build, Python and SQLite versions) are intentional benchmark context.

Report only what you can show: file, line, the exact text, and why it matters. Severity: block = must not be published (a real secret, a real person's personal data, a file that must not be in the commit); warn = worth the author's attention before publishing; info = noted, harmless. An empty findings list is a valid answer. In "checked", list each check you ran and what it covered, so coverage can be judged.`

const LENSES = [
  {
    key: 'secrets',
    prompt: COMMON + `

Your lens: SECRETS AND FILES THAT MUST NOT BE COMMITTED.
1. Search all staged content for credentials: API keys (Groq keys start with "gsk_"; also "sk-", "AKIA", "AIza", "ghp_", "xox"), bearer tokens, passwords, private keys ("BEGIN ... PRIVATE KEY"), connection strings, cookies, session IDs, and assignments like KEY=..., api_key=..., token=... with a real-looking value. Placeholders such as "GROQ_API_KEY" with no value are fine.
2. Check the staged FILE LIST: it must contain no .env (or .env.*), nothing under .venv/, no database files (*.db, *.sqlite, *.sqlite3, -journal, -wal), no PDFs, no temporary or cache files (__pycache__, *.pyc, .pytest_cache, *.tmp, tmp* folders), no .claude/ files, and no unexpectedly large or binary files (report sizes from \`git diff --cached --stat\` or \`git cat-file -s\`).
3. Check that .gitignore (tracked, not staged) still excludes .env, .venv/, *.db and docs/*.pdf, and that nothing in the staged set would have needed one of those rules.`,
  },
  {
    key: 'personal',
    prompt: COMMON + `

Your lens: PERSONAL DATA AND UNINTENDED PUBLICATION.
1. Search all staged content for real personal identifiers: email addresses (any), student or employee ID numbers, real people's names other than the made-up customers, local Windows usernames, absolute local paths (C:\\Users\\..., /c/Users/..., AppData, Temp folders, K:\\ or /k/ paths), machine or host names, IP addresses, and phone numbers that break the made-up 98765xxxxx pattern (check every 10-digit number and every +91 number).
2. Look for content not meant for a public repo: notes to self, debug leftovers, commented-out secrets, TODOs that reveal private context, copied text from the company's assignment PDF beyond short references (the brief's 4 sample orders and 2 tickets are deliberately copied and labelled as such in part_c/data/sample/), or anything that names the company's internal people.
3. Check the README.md and CLAUDE.md diffs (\`git diff --cached README.md CLAUDE.md\`) for anything personal or private that the author might not want published.`,
  },
]

phase('Audit')
const results = await parallel(LENSES.map(l => () =>
  agent(l.prompt, { label: `audit:${l.key}`, phase: 'Audit', schema: FINDINGS })
    .then(r => ({ lens: l.key, ...r }), e => ({ lens: l.key, error: String(e) }))))
return results.filter(Boolean)
