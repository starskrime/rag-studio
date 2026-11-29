# T02 Application shell and design system: design

Date 2026-11-29. Status: draft for owner approval. Sources: `docs/tickets/T02-app-shell-design-system.md`, `docs/tickets/README.md`, `AGENTS.md`, spec sections 5 and 19, `docs/mockups/pipeline-original.svg`, plan D6/D9 and the cross-ticket contracts, `docs/research/frontend-infra.md`, `backend/app/errors.py`, `backend/app/api/health.py`, the T01 `frontend/` scaffold.
The card was run as an autonomous kanban card: the brainstorming questions were opted out, so every decision below is marked "my call" with its reason.

## 1. Intent

Every later screen (T03 to T18) is built inside this shell and from these components. T02 gives the product its look (the compact dark developer tool in the supplied SVG), a stable navigation contract, one API client, and one set of loading, empty, processing and error states. It ships exactly one real screen, Settings, backed by live `/api/v1/ready`, so the shell is proven against real data and not a mock.

## 2. Goals, non-goals, anti-goals

Goals: the spec section 19 tokens as Tailwind 4 `@theme` variables; AppShell with expanded sidebar, icon rail, overlay and drawer; the 11-item nav contract (`nav.ts`); the shared components in section 6; `apiFetch` with the T01 envelope and correlation id; the Settings page on real `/ready`; Playwright navigation specs at 1440/1024/390; WCAG AA token pairs guarded by a test.

Non-goals: any real screen other than Settings; `ArtifactViewer`, `ConfigEditor`, `VersionSelector`, `CitationCard`, PDF, Markdown/KaTeX, diff; the KB/index selector logic (slot only); SSE client code; the full axe audit and full Playwright suite (T19); a light theme.

Anti-goals (a failure even if every test passes):
- A generic dashboard look: default shadcn "nova" grey/zinc styling, big rounded cards, gradients, hero blocks, decorative animation, a template admin sidebar. The SVG's density, 1px `#344153` borders, 6px radii, 13px text and cyan-on-dark active item are the target.
- Fake data presented as live: no placeholder counts, no invented models/limits on Settings, no stub pages for unbuilt screens (D6).
- Component sprawl: a component used once stays inline, no wrapper around a library for its own sake.

## 3. Constraints

Next 16.4.6, React 19.3, TS 5.9, Tailwind 4 via `@tailwindcss/postcss`, TanStack Query 5, Node 24. No `next lint`; `npm run lint` runs `eslint`. No `dangerouslySetInnerHTML`. Shared components take props only and never fetch. Body 13px, metadata 12px, titles 20 to 24px, metrics 24 to 30px, spacing 4/8/12/16/24/32, radii 6 to 10px. System sans (no build-time font download), `ui-monospace` for JSON and ids. `prefers-reduced-motion` kills transitions. Unknown search params survive in-screen navigation. Clean-code showcase rule is binding (AGENTS.md section 3, tickets README).
Scaffold facts found: the app lives in `frontend/app/` with `@/*` mapped to `./*` and a `/api/:path*` rewrite whose destination is baked at build (`Dockerfile` passes `API_URL` as a build arg); there is no `src/`, no `globals.css` tokens (create-next-app defaults), and `layout.tsx`/`page.tsx` are stubs.

## 4. Approaches

**Design system.**
- A. shadcn/ui (radix base) copied into the repo, re-themed by mapping its semantic variables onto our tokens in `@theme inline`. Only the 8 primitives the ticket lists. Pros: accessible focus trap, Escape and focus restore for Sheet/AlertDialog/Tooltip come for free and are battle-tested; matches the plan and research. Cons: default styling must be stripped or it looks generic; copied code is ours to maintain.
- B. Radix primitives directly, hand-styled. Same behavior, no shadcn files, but re-implements what shadcn's CLI already gives and drifts from the ticket.
- C. Fully hand-rolled dialog/drawer/tooltip. Highest risk on the a11y criteria (focus trap, restore), most code, worst fit for a clean-code showcase.
- My call: A. Why: ticket scope item 2 mandates it, focus management is the riskiest acceptance criterion (AC 4, 5, 11), and the generic look is prevented by tokens, not by avoiding the library. After `add`, edit each copied component's default classes to the SVG metrics (36px buttons, 6px radius, 1px border); delete any that goes unused.

**Routing structure.**
- A. Flat App Router: one root `layout.tsx` that wraps `children` in `AppShell`; one folder per enabled nav item; disabled items have no route.
- B. Route groups `(app)` and `(bare)` for pages without a shell. Nothing needs a bare page now: YAGNI.
- C. Catch-all `[...slug]` rendering a "coming in Txx" page for disabled items. Rejected: it is a placeholder page, which D6 forbids.
- My call: A. Why: simplest, matches D6. An unbuilt href that someone types returns the default 404. A later ticket adds `app/<route>/page.tsx` and flips `enabled` in `nav.ts`; the shell does not change.

**Proxy** (ticket "Research first"). My call: keep a narrowed `rewrites()` for `/api/v1/:path*` (the scaffold has `/api/:path*`) and keep `compress:false`. Why: the Dockerfile already supplies `API_URL` at build time and compose uses one value. The builder must still run the ticket's check (change `API_URL` at container start). If the destination is proven fixed and that matters, replace it with the catch-all Route Handler `app/api/v1/[...path]/route.ts` (forwards method, headers, body; returns the upstream body unmodified). Record the outcome in `docs/decisions.md`.

**Source layout.** My call: move the scaffold into `frontend/src/` (`src/app`, `src/components`, `src/lib`) and set `@/*` to `./src/*`. Why: every ticket text and the cross-ticket table cite `frontend/src/...`; one `git mv` now beats a mismatch everywhere. Do it first so later diffs are clean.

## 5. Tokens

Dark only. Set `<html class="dark" style="color-scheme:dark">` statically in the root layout; no `next-themes`, no light variables. My call: no theme switch. Why: spec says "dark default", the SVG is dark-only, and a light palette is unspecified design the owner never asked for.

Raw palette in `@theme` (generates `bg-canvas`, `text-fg-2`, `border-line` ...). Hexes are spec section 19 verbatim, plus values lifted from the SVG for things section 19 does not name:

| Token | Value | Use |
|---|---|---|
| `--color-canvas` | #101722 | page background, JSON panel |
| `--color-panel` | #182231 | sidebar, panes |
| `--color-card` | #1d2939 | metric cards |
| `--color-raised` | #222f40 | rows, popovers, hover |
| `--color-line` | #344153 | all borders |
| `--color-fg` / `fg-2` / `fg-muted` | #f1f5f9 / #a3b3c7 / #8193a8 | text levels |
| `--color-brand` | #38bdf8 | accent, focus ring, running |
| `--color-success` / `warning` / `error` | #6ee7b7 / #fbbf24 / #f87171 | status |
| `--color-nav-active` | #28465b | active item fill |
| `--color-on-nav-active` | #e0f2fe | text on it (SVG) |
| `--color-success-bg` / `success-line` | #163c33 / #347b64 | completed fill and border (SVG) |
| `--color-running-bg` | #173a53 | running fill (SVG; border is `brand`) |
| `--color-code-key` / `code-string` | #7dd3fc / #86efac | JSON viewer (SVG) |

My call: name ours `brand`, not `accent`. Why: shadcn's semantic `--accent` means "hover surface"; reusing the word would make `bg-accent` ambiguous.
shadcn semantic variables, defined in `:root` and exposed via `@theme inline` so copied components work untouched: `--background`=canvas, `--foreground`=fg, `--card`=card, `--popover`=raised, `--primary`=brand with `--primary-foreground`=canvas, `--secondary`/`--muted`/`--accent`=raised, `--muted-foreground`=fg-muted, `--destructive`=error, `--border`/`--input`=line, `--ring`=brand, `--radius`=6px.
Type and shape: `--font-sans: ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif`; `--font-mono: ui-monospace, "SF Mono", Menlo, monospace`; `--text-meta` 12px, `--text-body` 13px, `--text-title` 20px, `--text-metric` 24px. Spacing is Tailwind's 4px scale restricted to 1/2/3/4/6/8 in components. Sidebar widths 232px (expanded) and 56px (rail).
Where the SVG and section 19 disagree on a color (SVG card label #9aaec2, nav text #b6c2d1), section 19 wins and the ticket says to follow the spec tokens: use `fg-2`/`fg-muted`. Reduced motion: one global `@media (prefers-reduced-motion: reduce)` rule setting `transition-duration` and `animation-duration` to 0.01ms.
Contrast: `lib/contrast.test.ts` parses `globals.css`, computes ratios for the pairs the ticket lists (fg, fg-2, fg-muted on canvas/panel/card/raised; brand on canvas; each status color on card; `on-nav-active` on `nav-active`), and fails below 4.5 (3 for large text and icons). Any failing pair is fixed or restricted (for example the SVG's pending glyph #64748b is decorative next to a text label), and the computed numbers go into `docs/decisions.md`.

## 6. Route map

| Nav label (spec order) | href | Delivered | T02 state |
|---|---|---|---|
| Overview | `/overview` | T12 | disabled |
| Knowledge Bases | `/knowledge-bases` | T03 | disabled |
| Documents | `/documents` | T04 | disabled |
| Pipeline Explorer | `/pipeline` | T07 | disabled |
| Prompt Studio | `/prompts` | T05 | disabled |
| Configuration | `/configuration` | T06 | disabled |
| Vector Explorer | `/vectors` | T13 | disabled |
| Chat Playground | `/chat` | T15 | disabled |
| Evaluations | `/evaluations` | T16 | disabled |
| Experiments | `/experiments` | T17 | disabled |
| Settings | `/settings` | T02 | enabled |

Also `/` (server `redirect()` to the first enabled item, computed from `nav.ts`, not hard-coded) and `/dev/components` (not in nav). My call on hrefs: short, noun-based, reserved now so later tickets cannot disagree. The SVG shows eight items and "Playground"; the spec and ticket list eleven, so use the eleven and the spec label "Chat Playground".
`nav.ts` exports `NavItem = {label, href, icon: LucideIcon, ticket, enabled}` and `navItems`. Settings has `ticket: "T02"` and no badge is rendered for enabled items. Active item is chosen by `usePathname().startsWith(href)`. Disabled item markup: a `button type="button" aria-disabled="true"` (not a link, no handler, still focusable so its tooltip "Delivered in T07" is reachable by keyboard), with the ticket id visible as a small mono badge when labels are shown. My call: focusable disabled items. Why: AC 2 forbids navigation only, and a tooltip must be keyboard reachable.

## 7. Shell behaviour

`AppShell` (client component, root layout child): skip link first in the DOM; `<aside>` with brand block (Lucide icon, "RAG Studio", "MULTIMODAL AI PLATFORM" in 10px as in the SVG) and one `<nav aria-label="Primary">` list; a 48px top bar holding the sidebar toggle and a `selector` slot (an optional `selector?: ReactNode` prop, rendered right-aligned; empty in T02); `<main id="main">` scrolls, the page itself never does.
Breadcrumb: my call: it lives in `PageHeader` above the title, as in the SVG ("Knowledge Bases / Financial Reports / Pipeline" sits directly over the 20px title), and takes `trail: {label, href?}[]` so a screen can append dynamic segments with real names. Why: a top-bar breadcrumb could not show per-screen dynamic parts without a context/portal mechanism, which would be the very sprawl we avoid. Settings renders `trail=[{label:"Settings"}]` (AC 3 text).

| Width | Sidebar | Toggle button does | Main |
|---|---|---|---|
| >=1280 | expanded 232px; user can collapse to the 56px rail | collapse or expand in place; state in `localStorage` (try/catch, renders fine without) | split panes side by side |
| 768 to 1279 | rail 56px, always | opens a left `Sheet` with full labels (overlay) | inspector as tabs |
| <768 | none | opens the same `Sheet` as the drawer | stacked, tables and timeline scroll sideways, touch targets >=40px |

My call: two CSS-toggled buttons (`xl:hidden` opens the Sheet, `hidden xl:inline-flex` collapses) and one `NavList` component rendered in both the sidebar and the Sheet. Why: no JS breakpoint hook for the shell, and `NavList` is genuinely reused (sidebar, rail, overlay, drawer), so it earns its file. Rail items are icon-only with `aria-label` and a Tooltip. The Sheet gives focus trap, Escape, outside-tap close and focus return to the opener; a resize past 1280 while it is open closes it (`xl:hidden` on the content plus controlled `open` reset is the builder's detail). Route and search params persist across resize because only CSS changes.

## 8. Component inventory

Folder `frontend/src/components/`; shadcn primitives in `components/ui/` (button, tooltip, sheet, alert-dialog, skeleton, resizable, tabs, badge; `sonner` only if a toast is used, and none is planned). Components in the table are the ones the ticket requires; each is a props-only contract for later tickets. They are exempt from "used once stays inline" only where a later ticket consumes them; anything else is inline.

| Component | Does | First real use |
|---|---|---|
| `AppShell` (+ internal `NavList`) | frame, nav, skip link, selector slot | every page |
| `PageHeader` | breadcrumb trail, 20px title, subtitle, right slot for status/actions | Settings |
| `MetricCard` | label, value (24px), optional hint; props only | Settings ("Checks passing 3/4" from live data) |
| `StatusBadge` | 7 statuses (pending, running, completed, skipped, failed, retrying, cancelled), distinct Lucide icon plus text, optional `label` override; `skipped` is success-family neutral | Settings rows (ok = completed, failed = failed, labels "OK"/"Failed") |
| `StatusAnnouncer` | visually hidden `aria-live="polite"` region rendering a message prop | Settings (announces ok/degraded changes) |
| `ErrorState` | message, correlation id (mono, copyable text), Retry button; accepts an `ApiError` or plain props | Settings |
| `StageTimeline` | horizontal list of `{id,label,status}`, clickable, `overflow-x-auto` inside its own container | gallery; T07 |
| `SplitPane` | two panes: resizable group at >=1280, `Tabs` at 768 to 1279, stacked below; needs a single `useMediaQuery` hook (`useSyncExternalStore`, server snapshot = stacked) so children mount once | gallery; T07 |
| `JsonViewer` | collapsible tree, all values rendered as text, mono, `code-key`/`code-string` colors | gallery; T07 |
| `ConfirmDialog` | AlertDialog; async `onConfirm`, pending state, ignores a second click while pending, focus returns to trigger | gallery; T03 |
| `EmptyState` | title, explanation, next-action slot | gallery; T03 |
| Skeletons | shadcn `Skeleton` used directly; a row-skeleton helper only if two screens need it (Settings alone does not) | Settings |

Later tickets own: `ArtifactViewer`, `ConfigEditor`, `VersionSelector`, `CitationCard`, PDF viewer, Markdown renderer, diff. The KB selector (T03) fills the slot.
Settings' Refresh button, row layout and the "last checked" time (`dataUpdatedAt`) stay inline in the page.

## 9. API client contract

`frontend/src/lib/api.ts`:
- `ApiError extends Error {status, code, message, correlationId, details}`; `details` is passed through untouched (object, list or null; for `validation_error` the T01 list `[{path,message,code}]`).
- `apiFetch<T>(path, init?, opts?: {acceptStatus?: number[]})`: base `/api/v1`; sets `Accept: application/json` and `X-Correlation-ID: crypto.randomUUID()`. 2xx, or a status listed in `acceptStatus`, returns parsed JSON. Otherwise a body `{"error":{code,message,correlation_id,details}}` throws `ApiError` with the server's `correlation_id` (fall back to the response header, then the client id). A non-JSON body (Next/proxy HTML 502) throws `code:"bad_gateway"`; a rejected fetch throws `code:"network_error"`; both carry the client-generated id.
- `getReady = () => apiFetch<Ready>("/ready", undefined, {acceptStatus:[503]})`. My call: one explicit option, not a second code path. Why: a 503 with a valid body is data (ticket), and `acceptStatus` keeps envelope parsing in one place. Types: `Ready = {status:"ok"|"degraded", checks: Record<string,{ok:boolean, detail?:string|null}>}`; the Settings page renders one row per key in returned order, so T03's `sqlite` check appears with no change.
- `ErrorState` shows only the server `message` and `correlationId`; never a stack.
- `components/providers.tsx` (`'use client'`): one `QueryClient` per browser via `useState`, `retry: 1`, no retry on `ApiError` 4xx, mounted in the root layout. Settings uses `useQuery({queryKey:["ready"], queryFn:getReady, refetchInterval:10_000})`; `refetchIntervalInBackground` stays false so polling stops when the tab is hidden. No `NEXT_PUBLIC_*` env; the browser only ever sees `/api/v1`.

## 10. Settings page (the one real screen)

Header "Settings", subtitle "Service readiness" (real, not a claim about config), overall `StatusBadge` mapped from the HTTP-level `status` (ok to OK, degraded to Degraded as failed-family), `MetricCard` "Checks passing", Refresh button (disabled while fetching), and a list with one row per `checks` key: `StatusBadge`, name, `detail` (server text). States: loading shows skeleton rows (first load only; background refetches keep the data on screen); error shows `ErrorState` with Retry calling `refetch`; success announces via `StatusAnnouncer` only when the failing set changes. There is no empty state here (the API always returns checks), so none is invented. T06 later adds model, limits and credential sections; T02 shows none of them and no "coming soon" block.

## 11. Accessibility checklist

Skip link first, visible on focus. Tab order: skip link, sidebar items, top bar, main. 2px `brand` focus ring (`outline-offset` 2px) on every interactive element, set once in `globals.css`. Landmarks: `aside`, `nav[aria-label]`, `main#main`. `aria-current="page"` on the active item. Disabled nav: `aria-disabled`, tooltip names the ticket. Rail icons have accessible names. Status is never color alone (icon plus text). Live regions via `StatusAnnouncer`; loading containers set `aria-busy`. Dialog, drawer and tooltip focus handled by Radix and verified by tests. Touch targets >=40px below 768. Reduced motion honored. Long breadcrumb text truncates with a `title`. Contrast guarded by the Vitest test. Full axe pass is T19.

## 12. Testing plan

- Vitest (D9, logic only): `lib/api.test.ts` (envelope parsing with correlation id, `bad_gateway`, `network_error`, 503 `/ready` as data, `acceptStatus` limited to what was passed); `lib/contrast.test.ts` (ratios computed from the real token file).
- Playwright under `frontend/e2e/`, three projects 1440x900, 1024x768, 390x844 (`isMobile`, `hasTouch`), `devices` spread first and viewport after, `webServer` = `next start` with `ENABLE_DEV_GALLERY=1` and `API_URL=http://localhost:8000`, reusing the compose stack.
  - `navigation.spec.ts`: 11 items in order, disabled items (ticket text, `aria-disabled`, click and Enter do not navigate), `/` lands on `/settings`, rail/overlay/drawer behavior with Escape and focus restore, `scrollWidth <= clientWidth` at each size, reduced-motion emulation, Tab order, per-viewport screenshot as a test artifact.
  - `settings.spec.ts`: real `/ready` end to end; degraded and unreachable use `page.route` and are labelled UI-state tests; stop and start the `api` and `chroma` containers for failure and recovery.
  - `gallery.spec.ts`: `SplitPane` (separator at 1440, tabs at 1024, stacked at 390), `StageTimeline` scrolls inside its box, `ConfirmDialog` runs `onConfirm` once on a double click, 404 without the flag.
- No snapshot tests, no per-component unit tests. CI job runs lint, `tsc --noEmit`, `vitest run`, `next build`, Playwright.

## 13. Gallery route

`app/dev/components/page.tsx` is a server component with `export const dynamic = "force-dynamic"` and `if (process.env.ENABLE_DEV_GALLERY !== "1") notFound()`. My call: force-dynamic. Why: otherwise Next prerenders it at build and the runtime flag would never be read. Each fixture block is titled "Fixture data (not live)", so it can never be mistaken for product data.

## 14. Left to the builder

Exact Lucide icon names (verify they exist in lucide-react 1.x); shadcn 4.x CLI flags and `react-resizable-panels@4` wrapper compatibility; final class strings and the per-component restyle; whether `refetch` on Retry needs `isFetching` handling in `ErrorState`; Sheet-versus-resize edge handling; security headers (`nosniff`, `Referrer-Policy: same-origin`, `frame-ancestors 'none'`); the SSE probe (temporary, kept out of the repo, result in `docs/decisions.md`); the `nav.ts` contract note in AGENTS.md; `docs/decisions.md` entries for proxy, SSE, contrast numbers and the shadcn component list; ESLint flat config for TS 5.9 and Next 16.

## 15. Acceptance checks mapped to the ticket

| AC | Verified by |
|---|---|
| 1 landing, 11 items, `aria-current` | `navigation.spec` (all projects) |
| 2 disabled items with ticket ids | `navigation.spec` (click and Enter, no URL change) |
| 3 1440: 232px, breadcrumb "Settings", no overflow | `navigation.spec` desktop, width assertion |
| 4 1024 rail, tooltips, overlay, Escape, focus return | `navigation.spec` tablet |
| 5 390 drawer, trap, Escape, outside tap, focus return | `navigation.spec` mobile |
| 6 skeleton then one row per check, status matches HTTP | `settings.spec` real stack |
| 7 chroma stop shows failed within 15s, live region, recovery | `settings.spec` container stop/start |
| 8 API down shows `ErrorState` with correlation id, Retry recovers | `settings.spec` stop `api` |
| 9 `ApiError` mapping, 502 `bad_gateway` | `api.test.ts` |
| 10 seven statuses, distinct icon plus text, `skipped` not error | gallery spec asserts text and icon per status |
| 11 `ConfirmDialog` single submit, focus restore | `gallery.spec` |
| 12 SplitPane/StageTimeline responsive, 404 without flag | `gallery.spec` |
| 13 contrast guard | `contrast.test.ts` (and a failing-token sanity run by the builder) |
| 14 reduced motion | `navigation.spec` with `emulateMedia` |
| 15 keyboard order and focus ring | `navigation.spec` Tab walk, computed outline |
| 16 CI green | CI job |

## Builder check: settled calls

- my call: the `src/` move is in scope. Move `frontend/app` → `frontend/src/app`, remap `@/*` to `./src/*`, and update tsconfig, eslint and any Dockerfile COPY or standalone paths it affects. It is verified in QA by `./start.sh` serving :3000. Why: every later ticket cites `frontend/src/...`, so moving now is cheapest.
- my call: install dependencies from npm at their current stable versions, verified on npm at install time, and pin them in package-lock.json. Use the shadcn CLI to add components. If the CLI's output differs from the docs (Radix vs. Base UI, the resizable API), follow what the pinned version generates, record it, and keep to the components this card needs. Why: the lockfile is the pin; nothing is invented.
- my call: Playwright is NOT added to CI (the owner wants fast CI). Specs run locally in QA against the `./start.sh` stack. Specs that stop containers (the AC7/AC8 degraded states) live in one file, run serially (`workers: 1` for that project), and use `docker compose stop/start <svc>` through a small helper. Why: real degraded states with no mocks, and without slowing CI.
- my call: add `src/app/not-found.tsx` rendered inside the shell (EmptyState plus a link to Settings). Typed URLs of disabled items land there. Why: a styled, consistent 404 instead of the default.
- my call: `/ready` returns HTTP 200 with `status: "ok"` or 503 with `status: "degraded"` (backend/app/api/health.py, T01). The client treats a 503 `/ready` body as data, not an error, and the overall badge comes from `status`. A network failure or a non-envelope response becomes an ErrorState. Why: the degraded state must show which check failed.
- my call: render `detail` as plain text (never HTML), truncated to one line with the full text in a tooltip. Why: it's backend-authored diagnostic text in a local single-user tool; plain text rules out injection.
