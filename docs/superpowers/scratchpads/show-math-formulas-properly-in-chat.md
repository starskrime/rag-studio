# Scratchpad: Show math formulas properly in chat

## Card
User words (verbatim, they win; asked 2026-12-24): "yes go ahead", answering the Lead's proposal "shows math formulas properly in chat". Size: ?

## Prompt
Show math formulas in chat answers as typeset math instead of raw LaTeX code; done when an answer with inline and block formulas displays them properly and other text is unchanged.

## Branch
none

## Worktree
none

## Head
none

## Step
3 Size

## Steps
none

## Done
- [ ] Size
- [ ] Build
- [ ] Review
- [ ] Final review and QA
- [ ] Ship

## In flight
none

## Next action
Find how real saved answers write their formulas, confirm the cause, then write Size, Accept and the plan.

## Decisions
- my call (Lead): no paid OpenAI call — why: "use economic"; real answers with formulas are already saved.

## Open findings
none

## Tests
none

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
