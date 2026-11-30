# Scratchpad: got erro on using start.sh : migrate-1 |

## Card
User (asked 2026-11-29, web board): start.sh failed — migrate-1 logged alembic "Can't locate revision identified by '0002…'". Size: small. Kind: bug.

## Branch
fix/got-erro-on-using-start-sh-migrate-1

## Worktree
.claude/worktrees/got-erro-on-using-start-sh-migrate-1

## Head
none

## Step
6 Build (small)

## Steps
none

## Done
none

## In flight
none

## Next action
Dispatch one implementer: drop the pinned compose project name so worktrees isolate by default; document it; verify.

## Decisions
- my call: root cause = compose.yaml pins `name: openrag`, so every worktree's compose runs shared the owner's `openrag_*` volumes; a T04 worktree applied migration 0002 to the owner's DB while main still had only 0001.
- my call: the immediate symptom cleared when T04 (with 0002) shipped to main (5c9dd0a); the owner's data was not touched or deleted.
- my call: fix = remove `name: openrag` (Compose then uses the directory name: the main checkout stays `openrag`, so existing volumes keep working; each worktree gets its own project). Smallest change that makes isolation the default.

## Open findings
none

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
