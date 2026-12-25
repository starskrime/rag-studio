# Scratchpad: Show math formulas properly in chat

## Card
User words (verbatim, they win; asked 2026-12-24): "yes go ahead", answering the Lead's proposal "shows math formulas properly in chat". Size: small

## Prompt
Show math formulas in chat answers as typeset math instead of raw LaTeX code; done when an answer with inline and block formulas displays them properly and other text is unchanged.

## Branch
fix/show-math-formulas-properly-in-chat

## Worktree
.claude/worktrees/show-math-formulas-properly-in-chat

## Head
2dd7b40

## Step
6 Review

## Steps
none

## Done
- [x] Size
- [x] Build
- [ ] Review
- [ ] Final review and QA
- [ ] Ship

## Plan
1. Swap the parser in frontend/src/components/markdown.tsx; tests in markdown.test.tsx.
2. Hold back unfinished formulas in frontend/src/lib/chat.ts; tests in chat.test.ts.
3. Mocked UI spec frontend/e2e/ui/chat-math.spec.ts; correct docs/limitations.md, docs/decisions.md, README.md.

## In flight
none

## Next action
Review: openkanban:reviewer on `git diff main...` in the worktree. The card is still in Doing; move it with board.py when Review starts.

## Decisions
- Cause confirmed: 15 of 48 saved answers in docs/results/transformer-v1.json hold formulas: 44 `\(`, 4 `\[`, 0 `$`. remark-math 6.0.0 reads only `$`; markdown takes `\(` as an escaped bracket, so raw LaTeX shows.
- my call: replace `remark-math` with `remark-math-extended` 6.1.1 (MIT, same output, maintained; source read, no install scripts) — why: it parses both delimiters inside the markdown parser, so code stays literal; no parser of our own.
- my call: `singleDollarTextMath: false` — why: `$5 and $10` turned into math; real answers use no `$`. `$x$` is now plain text, `$$x$$` still renders.
- my call: while streaming, hide an unfinished formula until it closes (one function, replacing the `$$` escape) — why: raw LaTeX would flash.
- my call (Lead): no paid OpenAI call — why: "use economic"; real answers with formulas are already saved.

## Open findings
- For Review: a `\[..\]` block that starts in the middle of a line, or has text after its closing `\]`, still shows as LaTeX code (probed: 4 such shapes 0 typeset, 5 normal shapes typeset). None of the 48 saved answers does this; written in docs/limitations.md:9.

## Tests
In the worktree's frontend/, 2026-12-25, all exit 0:
- `npx vitest run src/lib/chat.test.ts src/components/markdown.test.tsx`: 41 passed (new cases seen failing first).
- `npx playwright test e2e/ui/chat-math.spec.ts --project=desktop --project=tablet --project=mobile`: 3 passed; desktop fails with `backslashDelimiters: false`.
- `npm run lint`, `npm run typecheck`, `git diff --check`: clean.
- Not run: the full Vitest and Playwright suites (release runs them), a live model answer.

## External state
none

## Notes
Facts from the Lead, read on main at 35d2708:
- frontend/src/components/markdown.tsx already uses remark-math and rehype-katex; markdown.test.tsx:32 covers $ and $$ only.
- Unproven guess: the model writes \( \) and \[ \], which remark-math does not parse. Real answers to check it against: docs/results/transformer-v1.json, or the t20 volumes mounted read-only.
- holdUnterminatedMath (frontend/src/lib/chat.ts:148) holds back only an open $$ block while streaming.
- Watch: code spans and code blocks must stay literal, citation chips inside or beside math must work, plain dollar amounts must not turn into math, escaped \\( must stay.
- Remove or correct the limitation lines when true: docs/limitations.md:9 and :176, README.md:215.

## Release
none

## Ledger
none
