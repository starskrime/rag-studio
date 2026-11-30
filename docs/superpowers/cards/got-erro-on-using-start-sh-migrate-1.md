# Scratchpad: got erro on using start.sh : migrate-1 |

## Card line

- ~~**got erro on using start.sh : migrate-1 |**~~ (asked 2026-11-29) — user: "got erro on using start.sh : migrate-1 | {"time": "2026-11-29 23:29:45,187", "level": "INFO", "logger": "alembic.runtime.migration", "message": "Context impl SQLiteImpl.", "correlation_id": "-"} migrate-1 | {"time": "2026-11-29 23:29:45,187", "level": "INFO", "logger": "alembic.runtime.migration", "message": "Will assume transactional DDL.", "correlation_id": "-"} migrate-1 | {"time": "2026-11-29 23:29:45,188", "level": "ERROR", "logger": "alembic.util.messaging", "message": "Can't locate revision identified by '0002_documents'", "correlation_id": "-"} migrate-1 | FAILED: Can't locate revision identified by '0002_documents' migrate-1 exited with code 255 Container openrag-migrate-1 Error service "migrate" didn't complete successfully: exit 255 Container openrag-api-1 not started: condition "service_completed_successfully" of service "migrate" not met Container openrag-frontend-1 not started: condition "service_completed_successfully" of service "migrate" not met Container openrag-worker-1 not started: condition "service_completed_successfully" of service "migrate" not met service "migrate" didn't complete successfully: exit 255 What's next: Debug this Compose error with Gordon → docker ai "help me fix this compose error"". Size: small. Kind: bug. Phase: qa. Branch: fix/got-erro-on-using-start-sh-migrate-1. Scratchpad: `docs/superpowers/scratchpads/got-erro-on-using-start-sh-migrate-1.md`.

## Card

User (asked 2026-11-29, web board): start.sh failed — migrate-1 logged alembic "Can't locate revision identified by '0002…'". Size: small. Kind: bug.

## Steps

none

## Done

- Drop pinned compose name — d4db033 — why: worktrees shared the owner's volumes
- Configurable host ports API_PORT/WEB_PORT — 3c86b2f — why: worktree stacks collided with the owner's running stack
- Doc nits from review — 58d458a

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

Lead on 7a6d329 (API_PORT=8100 WEB_PORT=3200, worktree project): unit 87, integration 68, vitest 41, playwright 90 passed/0 failed; openrag volumes unchanged.

## External state

origin/main = 5c9dd0a.

## Notes

- Compose project-name precedence: -p > COMPOSE_PROJECT_NAME > top-level name > directory basename (verify against docs).

## Evidence

- Tests: `ruff+pytest; compose worker pytest -m integration; npm lint/typecheck/test/build; API_PORT=8100 WEB_PORT=3200 ./start.sh + playwright` -> unit 87; integration 68; vitest 41; build ok; playwright 90 passed, 0 failed on 7a6d329 (on 7a6d329)
- Diff: 9 files changed, 26 insertions(+), 17 deletions(-)
- Commits: 7a6d329 docs: move worktree QA note to testing rules; tidy spec comment; cc0ffa4 Make compose host ports configurable (API_PORT, WEB_PORT); 1ea70b3 Fix compose project name so worktrees do not share the owner's volumes
- Open findings: - One chroma-stop stack test flaked once then passed (watch in T19). - Implementer ran 'docker builder prune -f' (build cache only, 9.8 GB) on a full Docker disk; no-prune rule goes in every brief from now.
- [x] Worktrees no longer share the owner's volumes — worktree project got-erro-on-using-start-sh-migrate-1; openrag_* volume list unchanged before/after
- [x] Owner's stack unaffected — 5 openrag-* containers stayed up during the worktree run
- [x] Owner's start.sh works — main has migrations 0001+0002 (T04 shipped); project name still openrag from the directory

## Retro

- Slowed us: The pinned compose project name made every worktree share the owner's volumes; agents' test migrations broke the owner's start.sh.
- Fix waves: 0
- Open findings at ship: - One chroma-stop stack test flaked once then passed (watch in T19). - Implementer ran 'docker builder prune -f' (build cache only, 9.8 GB) on a full Docker disk; no-prune rule goes in every brief from now.

## Release

v0.4.1, 2026-11-29, commits d4db033..7a6d329 (fast-forward onto main), pushed.
