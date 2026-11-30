# Scratchpad: got erro on using start.sh : migrate-1 |

## Card
User (asked 2026-11-29, web board): start.sh failed — migrate-1 logged alembic "Can't locate revision identified by '0002…'". Size: small. Kind: bug.

## Branch
fix/got-erro-on-using-start-sh-migrate-1

## Worktree
.claude/worktrees/got-erro-on-using-start-sh-migrate-1

## Head
58d458a34a19a120395b78ac554f1c6e1eecfdbb

## Step
7 Review done → QA

## Steps
none

## Done
- Drop pinned compose name — d4db033 — why: worktrees shared the owner's volumes
- Configurable host ports API_PORT/WEB_PORT — 3c86b2f — why: worktree stacks collided with the owner's running stack
- Doc nits from review — 58d458a

## In flight
none

## Next action
Rebase, run the suite on API_PORT=8100 WEB_PORT=3200, ship.

## Decisions
- my call: widened the fix to configurable host ports — why: same root cause (worktree isolation); full worktree stacks could not run beside the owner's.
- my call: review nits (AGENTS.md placement, a comment) fixed by the lead — why: two doc lines, no code.
- my call: root cause = compose.yaml pins `name: openrag`, so every worktree's compose runs shared the owner's `openrag_*` volumes; a T04 worktree applied migration 0002 to the owner's DB while main still had only 0001.
- my call: the immediate symptom cleared when T04 (with 0002) shipped to main (5c9dd0a); the owner's data was not touched or deleted.
- my call: fix = remove `name: openrag` (Compose then uses the directory name: the main checkout stays `openrag`, so existing volumes keep working; each worktree gets its own project). Smallest change that makes isolation the default.

## Open findings
- One chroma-stop stack test flaked once then passed (watch in T19).
- Implementer ran 'docker builder prune -f' (build cache only, 9.8 GB) on a full Docker disk; no-prune rule goes in every brief from now.

## Tests
none

## External state
origin/main = 5c9dd0a.

## Notes
- Compose project-name precedence: -p > COMPOSE_PROJECT_NAME > top-level name > directory basename (verify against docs).

## Release
none

## Ledger
none
