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
7b7a07a

## Step
8 QA (done, next 9 Ship)

## Steps
none

## Done
- [x] Size
- [x] Build
- [x] Review
- [x] Final review and QA
- [ ] Ship

## Plan
1. Swap the parser in frontend/src/components/markdown.tsx; tests in markdown.test.tsx.
2. Hold back unfinished formulas in frontend/src/lib/chat.ts; tests in chat.test.ts.
3. Mocked UI spec frontend/e2e/ui/chat-math.spec.ts; correct docs/limitations.md, docs/decisions.md, README.md.

## In flight
none

## Next action
Ship, only when the Lead says go: not merged, not pushed. The branch is clean at 7b7a07a.

## Decisions
- Cause confirmed: 15 of 48 saved answers in docs/results/transformer-v1.json hold formulas: 44 `\(`, 4 `\[`, 0 `$`. remark-math 6.0.0 reads only `$`; markdown takes `\(` as an escaped bracket, so raw LaTeX shows.
- my call: replace `remark-math` with `remark-math-extended` 6.1.1 (MIT, same output, maintained; source read, no install scripts) — why: it parses both delimiters inside the markdown parser, so code stays literal; no parser of our own.
- my call: `singleDollarTextMath: false` — why: `$5 and $10` turned into math; real answers use no `$`. `$x$` is now plain text, `$$x$$` still renders.
- my call: while streaming, hide an unfinished formula until it closes (one function, replacing the `$$` escape) — why: raw LaTeX would flash.
- my call (Lead): no paid OpenAI call — why: "use economic"; real answers with formulas are already saved.
- my call: keep `remark-math-extended` after review — why: source compared, it only adds the backslash delimiters, no network or eval, pinned to 6.1.1; our own version would be a tokenizer of about 300 lines or unsafe text rewriting.

## Open findings
Fixed in 7b7a07a: an unclosed `\[` or `$$` hid the rest while streaming; the fork risk and the `$x$` cost in docs/decisions.md; the table `|` limit in docs/limitations.md. Final review: no new findings.
Kept, documented:
- A `\[..\]` in the middle of a line stays LaTeX code. The package has no such construct, and rewriting the text first would turn `\[1\]` into math.
- A bare `|` in a formula in a table cell splits the cell; `$x$` is plain text.

## Tests
In the worktree's frontend/ at 7b7a07a, 2026-12-25, all exit 0:
- `npx vitest run`: 23 files, 170 passed (the 2 fix-round cases seen failing first).
- `npm run lint`, `npm run typecheck`, `npm run build`: clean.
- `npx playwright test e2e/ui/chat-math.spec.ts e2e/ui/run-summary.spec.ts` on desktop, tablet, mobile: 24 passed.
- Throwaway check, 48 saved answers through the real Markdown component: 15 with math, 48 formulas typeset, 0 with raw LaTeX, 0 with KaTeX errors.
- Screenshots of saved answers (mocked API) viewed on desktop and mobile: typeset, citations intact, no page overflow; wide formulas stay inside their own block.
- Not run: the full Playwright suite (release runs it), a live model answer.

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
