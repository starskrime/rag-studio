# Scratchpad: Show math formulas properly in chat

## Card line

- **Show math formulas properly in chat** (asked 2026-12-24) — user: "yes go ahead". Size: small. Phase: build. After: refuse-questions-the-document-cannot-answer. Scratchpad: `docs/superpowers/scratchpads/show-math-formulas-properly-in-chat.md`. Branch: `fix/show-math-formulas-properly-in-chat`.
  Context: answers the Lead's proposal "shows math formulas properly in chat". Answers can show raw LaTeX (docs/limitations.md).
  Prompt: Show math formulas in chat answers as typeset math instead of raw LaTeX code; done when an answer with inline and block formulas displays them properly and other text is unchanged.
  Accept: (my call) (1) an answer with inline \(..\) and block \[..\] formulas shows both typeset, with no raw LaTeX left, on desktop and mobile without page overflow; (2) code, escaped \\(, dollar amounts and citation chips beside a formula look as before, and unsafe LaTeX still cannot inject content; (3) while an answer streams, an unfinished formula is held back until it closes.

## Card

User words (verbatim, they win; asked 2026-12-24): "yes go ahead", answering the Lead's proposal "shows math formulas properly in chat". Size: small

## Prompt

Show math formulas in chat answers as typeset math instead of raw LaTeX code; done when an answer with inline and block formulas displays them properly and other text is unchanged.

## Steps

none

## Done

- [x] Size
- [x] Build
- [x] Review
- [x] Final review and QA
- [ ] Ship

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
- `npx playwright test e2e/ui` in full on desktop, tablet, mobile: 195 passed, 51 skipped (2.1m), exit 0. The release `tests` command does not run Playwright, so this ran by hand before ship.
- Not run: the Playwright specs outside e2e/ui, a live model answer.

## External state

none

## Notes

Facts from the Lead, read on main at 35d2708:
- frontend/src/components/markdown.tsx already uses remark-math and rehype-katex; markdown.test.tsx:32 covers $ and $$ only.
- Unproven guess: the model writes \( \) and \[ \], which remark-math does not parse. Real answers to check it against: docs/results/transformer-v1.json, or the t20 volumes mounted read-only.
- holdUnterminatedMath (frontend/src/lib/chat.ts:148) holds back only an open $$ block while streaming.
- Watch: code spans and code blocks must stay literal, citation chips inside or beside math must work, plain dollar amounts must not turn into math, escaped \\( must stay.
- Remove or correct the limitation lines when true: docs/limitations.md:9 and :176, README.md:215.

## Evidence

- Tests: `npx playwright test e2e/ui` -> 195 passed, 51 skipped (2.1m) (on 7b7a07a)
- Diff: 11 files changed, 141 insertions(+), 39 deletions(-)
- Commits: 7b7a07a fix: a formula that never closes no longer hides a streaming answer; 2dd7b40 test: mocked UI check of formulas in a chat answer; correct the docs; 067e8d7 fix(chat): hide a streamed formula until it closes; 33fafcf fix(chat): typeset \(..\) and \[..\] formulas in answers
- Open findings: Fixed in 7b7a07a: an unclosed `\[` or `$$` hid the rest while streaming; the fork risk and the `$x$` cost in docs/decisions.md; the table `|` limit in docs/limitations.md. Final review: no new findings. Kept, documented: - A `\[..\]` in the middle of a line stays LaTeX code. The package has no such construct, and rewriting the text first would turn `\[1\]` into math. - A bare `|` in a formula in a table cell splits the cell; `$x$` is plain text.
- Note: branch not rebased on main
- [x] An answer with inline \(..\) and block \[..\] formulas shows both typeset, no raw LaTeX left, on desktop and mobile without page overflow — e2e/ui/chat-math.spec.ts passed on desktop, tablet and mobile (mocked API): 2 formulas typeset, 0 KaTeX errors, page width unchanged; 48 formulas in 15 saved real answers typeset with 0 raw LaTeX
- [x] Code, escaped \\(, dollar amounts and citation chips beside a formula look as before, and unsafe LaTeX still cannot inject content — markdown.test.tsx passed: "leaves code, escaped delimiters and dollar amounts as text", "a citation beside a formula stays a button", and the XSS corpus with \href, \htmlClass and \includegraphics in both delimiters
- [x] While an answer streams, an unfinished formula is held back until it closes — chat.test.ts holdUnterminatedMath cases and markdown.test.tsx "a streamed formula appears only once it is closed" passed; not tried on a live model stream

## Retro

- Slowed us: The QA note assumed the release tests run Playwright; they do not, so the full mocked UI suite was run by hand before ship.
- Fix waves: 0
- Open findings at ship: Fixed in 7b7a07a: an unclosed `\[` or `$$` hid the rest while streaming; the fork risk and the `$x$` cost in docs/decisions.md; the table `|` limit in docs/limitations.md. Final review: no new findings. Kept, documented: - A `\[..\]` in the middle of a line stays LaTeX code. The package has no such construct, and rewriting the text first would turn `\[1\]` into math. - A bare `|` in a formula in a table cell splits the cell; `$x$` is plain text.

## Release

Formulas in chat answers now show as real math instead of raw LaTeX code, both inside a sentence and on their own line, on desktop and mobile. While an answer is still being written, a formula appears once it is complete. Code, prices such as $5 and source links beside a formula look as before. A formula written with single dollar signs stays plain text.
