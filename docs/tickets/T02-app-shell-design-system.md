# T02 — Application Shell and Design System

Spec: RAG_STUDIO_SPEC.md (V3) · Depends on: T01

## Objective
Deliver the dark developer-tool shell (sidebar, breadcrumb, selector slot), the design tokens and the shared components that every later screen reuses, plus the API client, a Settings page showing real `/ready` status, and the Playwright setup with desktop/tablet/mobile navigation tests. Later tickets add screens without touching shell internals.

## Context
- §5 (shell, loading/empty/error/retry states, statuses), §19 (SVG as primary reference, design tokens, typography, shell and component hierarchy, responsive and interaction criteria, Playwright set), §1 (Next.js, Tailwind, shadcn/ui, TanStack Query), §12.2.
- Plan decisions: D6 (unbuilt screens are disabled nav items labelled with the delivering ticket ID, never fake pages), D9 (Playwright under `frontend/e2e/`, Vitest only for real logic).
- Visual reference: `docs/mockups/pipeline-original.svg` (T01): compact dark UI, 157px-wide sidebar in the mock scaled to 220–240px, breadcrumb above a 20px title, metric cards, horizontal stage timeline, split inspector.
- Research: `docs/research/frontend-infra.md` sections 1, 2, 3, 6 (client), 9, 12, 15.

## Scope
1. Tokens (spec §19 values) as Tailwind v4 `@theme` variables in `frontend/src/app/globals.css`; dark default; typography (system sans, monospace for JSON/IDs), spacing 4/8/12/16/24/32, radii 6–10px.
2. shadcn/ui initialized (Tailwind v4, React 19) with only the primitives used: button, tooltip, sheet, alert-dialog, skeleton, resizable, tabs, badge; Lucide icons; `sonner` only if a toast is actually used.
3. `AppShell`: fixed collapsible sidebar (232px expanded, icon rail collapsed), top bar with breadcrumb and a `selector` slot (KB/index selector, wired by T03), scrollable main, skip-to-content link, drawer navigation below 768px.
4. Navigation config `frontend/src/lib/nav.ts`: the 11 spec items in spec order (Overview, Knowledge Bases, Documents, Pipeline Explorer, Prompt Studio, Configuration, Vector Explorer, Chat Playground, Evaluations, Experiments, Settings). Each entry: `{label, href, icon, ticket, enabled}`. `enabled:true` only for Settings. Disabled entries show the ticket ID badge: Overview T12, Knowledge Bases T03, Documents T04, Pipeline Explorer T07, Prompt Studio T05, Configuration T06, Vector Explorer T13, Chat Playground T15, Evaluations T16, Experiments T17. Each delivering ticket flips `enabled` to true; no other shell change is needed.
5. Shared components in `frontend/src/components/`: `PageHeader`, `MetricCard`, `StatusBadge` (7 statuses: pending, running, completed, skipped, failed, retrying, cancelled; icon + text, never color alone), `StageTimeline` (props-driven horizontal list, clickable stages, scrolls horizontally on mobile), `SplitPane` (resizable at ≥1280px, tabs at 768–1279px, stacked below 768px), `JsonViewer` (collapsible, text-only rendering), `ConfirmDialog` (focus restore, pending state prevents double submit), `EmptyState` (with next-action slot), `ErrorState` (message, correlation ID, retry button), skeleton helpers, `StatusAnnouncer` (`aria-live="polite"` region).
6. API client `frontend/src/lib/api.ts` and TanStack Query provider with the T01 error envelope and correlation ID.
7. `/` redirects to the first enabled nav item; `/settings` page with live readiness.
8. Next config: `/api/v1/*` proxy to the API, `compress:false`, minimal security headers.
9. Playwright config and specs (navigation at 1440/1024/390, settings readiness, no horizontal overflow); CI job.
10. A dev-only component gallery route `/dev/components`, enabled only when `ENABLE_DEV_GALLERY=1`, rendering the shared components with labelled fixture props so responsive behavior can be tested before screens exist. It is not in navigation and returns 404 otherwise.

## Out of scope
- Real screens: KB (T03), Documents (T04), Prompt Studio (T05), Configuration and the Settings model/limits/credential-status sections (T06), Pipeline Explorer (T07/T12), Vector Explorer (T13), Chat (T15), Evaluations/Experiments (T16–T18), Overview (T12).
- `ArtifactViewer` (T08/T12), `ConfigEditor` and `VersionSelector` (T06), `CitationCard` (T15), PDF viewer (T04), Markdown/KaTeX renderer (T15), diff component (T05).
- The KB/index selector logic (T03); only the slot exists. SSE client code (T07, T15). Full axe/a11y audit and the full Playwright suite (T19). README screenshots (T20).

## Dependencies
T01: scaffold, `/api/v1/ready` and its response shape, the error envelope, `docs/mockups/pipeline-original.svg`, compose stack, Node 24/Next 16.4/TypeScript 5.9 pins.

## Technical implementation guidance

### Libraries & native APIs
`next@16.4.x` (Turbopack default; async `params`/`searchParams`; no `next lint`, run `eslint` directly; no `webpack` config), `react@19`, `tailwindcss@4` + `@tailwindcss/postcss` (`@import "tailwindcss"; @theme {...}`), shadcn CLI (`npx shadcn@latest init`, then `add`; components are copied into the repo), `lucide-react`, `@tanstack/react-query@5` (client-side `useQuery`; one `QueryClient` per browser via a `'use client'` provider), `react-resizable-panels@4` through shadcn `resizable` (v4 primitives: `Group`, `Panel`, `Separator`, `orientation`, percentage-string `defaultSize`, `onLayoutChange`), `@playwright/test`, `vitest` (only for the contrast and api-client logic tests).

### Constraints
- Spec §19 palette: canvas #101722, panel/sidebar #182231, card #1d2939, raised #222f40, border #344153, text #f1f5f9, secondary #a3b3c7, muted #8193a8, accent #38bdf8, success #6ee7b7, warning #fbbf24, error #f87171, active nav #28465b. No gradients, no oversized cards, no decorative animation.
- Body 13–14px, metadata 12px, page titles 20–24px, metrics 24–30px. System sans (no build-time font download), `ui-monospace` for JSON/IDs/vectors.
- Breakpoints: ≥1280 split panes side-by-side and sidebar expanded; 768–1279 sidebar collapsed to the icon rail with an expand overlay, inspector as tabs or drawer; <768 navigation drawer, stacked panels, horizontally scrollable tables/timeline, touch targets ≥40px.
- Components take props only; no data fetching inside shared components. No premature generic frameworks.
- Selection state that screens add later must be URL-addressable (search params); the shell must not clear unknown search params on navigation within a screen.
- No `dangerouslySetInnerHTML` anywhere. `JsonViewer` renders strings as text.

### Data contracts
- Consumes `GET /api/v1/ready` (T01): `{status, checks:{redis,chroma,storage,worker}}` and the `sqlite` check added by T03 are rendered generically (one row per key in `checks`, in returned order), so no frontend change is required when they appear. A 503 with a valid body is data, not an error.
- `apiFetch<T>(path, init?)`: base `/api/v1`, sends `X-Correlation-ID: <crypto.randomUUID()>`, `Accept: application/json`. Non-2xx with the envelope throws `ApiError{status, code, message, correlationId, details}` (`details` is passed through unchanged: object, list or null; for `validation_error` it is the T01 `[{path,message,code}]` list, which forms map to fields). Non-JSON or network failure throws `ApiError` with `code:"network_error"` or `"bad_gateway"` and the client-generated correlation ID. Exposes `getReady()` which returns the parsed body for 200 and 503.
- Query keys: `["ready"]`; refetch every 10s while the tab is visible.
- Nav config type and the `StatusBadge` status union are the shared contracts later tickets import.
- Routes: `/` (redirect), `/settings`, `/dev/components` (flag-gated).

### Persistence
No backend persistence. Sidebar collapsed state may be stored in `localStorage` as a per-viewer convenience; every read/write is wrapped in try/catch and the UI renders correctly without it.

### Configuration options
Runtime env for the frontend server: `API_URL` (default `http://api:8000`, set to `http://localhost:8000` for Playwright), `ENABLE_DEV_GALLERY` (default off). No `NEXT_PUBLIC_*` required. Proxy: `rewrites()` `{source:'/api/v1/:path*', destination:`${API_URL}/api/v1/:path*`}` or, if the destination proves build-time-fixed in the standalone image (see Research first), a catch-all Route Handler `app/api/v1/[...path]/route.ts` that forwards method, headers and body and returns the upstream body unmodified.

### Edge cases
API down or proxy returns HTML 502; `/ready` 503 with partial failures; 10 nav labels at 1024px collapsed rail (tooltips + `aria-label`); long breadcrumb text truncates with title attribute; resize across breakpoints keeps the current route and search params; keyboard focus returns to the opener after the drawer or dialog closes; `prefers-reduced-motion` disables transitions; Safari 16.4 and Chrome/Firefox 111+ minimums (Next 16).

### Research first
- Does `rewrites()` destination get fixed at `next build` under `output:"standalone"` (UNVERIFIED)? Build the image once, change `API_URL` at container start, confirm the target. Record the decision (rewrite vs Route Handler) in `docs/decisions.md`.
- SSE through the proxy path is unproven (research risk 1). T02 cannot test it without an SSE endpoint; write a throwaway probe (temporary FastAPI `fastapi.sse.EventSourceResponse` route kept out of the repo) to see whether chunks arrive incrementally through your chosen proxy with `compress:false`, record the result in `docs/decisions.md`; T07 and T15 add the permanent assertion.
- Tailwind v4 `@theme` with the dark palette: compute WCAG AA ratios for every real foreground/background pair used (text on canvas/panel/card/raised, muted on card, accent on canvas, status colors on card, `#e0f2fe` on active nav #28465b). Fix or restrict any pair below 4.5:1 (3:1 for large text and icons) and record the results in `docs/decisions.md` as computed numbers.
- Confirm `shadcn` CLI 4.x flags (`-t next`, base library choice `radix`), that the generated components compile on React 19/Tailwind 4, and that `react-resizable-panels@4` primitives match the shadcn wrapper in this version.
- Confirm `lucide-react` 1.x icon names you use exist. Confirm `eslint` config works with TypeScript 5.9 and Next 16 (`next lint` is removed).
- Confirm `@tanstack/react-query` provider pattern for the App Router (one client per browser).

### Security & reliability
Security headers in `next.config`: `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Content-Security-Policy: frame-ancestors 'none'` (full CSP is T19). The backend origin is never exposed to the browser. Errors never render raw stack traces. `ErrorState` shows only server-provided `message` and `correlation_id`. Polling stops when the tab is hidden.

## Acceptance criteria
1. Given the stack is up, when the user opens `/`, then the browser lands on `/settings` (the first enabled item) and the sidebar lists all 11 items in spec order with Settings marked `aria-current="page"`.
2. Given the 10 unbuilt screens, when the sidebar renders, then each shows its disabled state with the delivering ticket ID text (Overview T12, Knowledge Bases T03, Documents T04, Pipeline Explorer T07, Prompt Studio T05, Configuration T06, Vector Explorer T13, Chat Playground T15, Evaluations T16, Experiments T17), is not a link, has `aria-disabled="true"`, and activating it by click or Enter does nothing and does not navigate.
3. Given a 1440×900 viewport, when `/settings` loads, then the sidebar is expanded at 232px, the breadcrumb reads `Settings`, and the page has no horizontal overflow (`document.documentElement.scrollWidth <= clientWidth`).
4. Given a 1024×768 viewport, when the page loads, then the sidebar is the icon rail, each icon has an accessible name and a tooltip, activating the expand control shows the full labels as an overlay, Escape closes it and focus returns to the control, and there is no horizontal overflow.
5. Given a 390×844 touch viewport, when the user taps the menu button, then a drawer opens with all 11 items, traps focus, closes on Escape or outside tap, restores focus to the menu button, and the page has no horizontal overflow.
6. Given `/settings` with the API healthy, when it loads, then a skeleton shows first, then one row per key of the `/ready` `checks` object with `StatusBadge`, name and detail, and an overall status that matches the HTTP status of `/api/v1/ready`.
7. Given the Chroma container is stopped, when the Settings page refetches (or the user presses Refresh), then within 15 seconds the chroma row shows failed with the backend `detail`, the overall state reads degraded, and the live region announces the change; after Chroma restarts the row returns to ok without a page reload.
8. Given the API is unreachable (container stopped), when Settings loads, then `ErrorState` shows an actionable message with a correlation ID and a Retry button; pressing Retry after the API returns recovers the page.
9. Given a backend error response with envelope `correlation_id:"abc"`, when `apiFetch` handles it, then the thrown `ApiError` carries status, code, message and `correlationId "abc"`; given a non-JSON 502, then `code` is `"bad_gateway"` with the client-generated correlation ID (Vitest).
10. Given the `StatusBadge`, when rendered for each of the 7 statuses, then every status has a distinct icon and visible text label, and `skipped` is styled as a success-family neutral, not as an error.
11. Given `ConfirmDialog` with an async `onConfirm`, when the user clicks Confirm twice quickly, then `onConfirm` runs once, the button shows a pending state, and on close focus returns to the trigger.
12. Given the gallery route with `ENABLE_DEV_GALLERY=1`, then `SplitPane` shows two panes with a draggable separator at 1440, tabs at 1024, and stacked panels at 390; `StageTimeline` scrolls horizontally inside its container at 390 without widening the page; with the flag off, `/dev/components` returns 404.
13. Given the contrast test, when it runs, then every listed token pair meets WCAG AA and the test fails if a token value is changed to a failing one.
14. Given `prefers-reduced-motion: reduce`, then no CSS transition or animation longer than 0.01ms runs on shell elements (checked via emulated media in Playwright).
15. Given keyboard-only use, then Tab order is skip link, sidebar items, header controls, main content; every interactive element shows a visible 2px accent focus ring.
16. Given CI, then `npm run lint`, `tsc --noEmit`, `vitest run`, `next build` and the Playwright specs all pass.

## Testing requirements
- Vitest `lib/api.test.ts`: envelope parsing, network-failure mapping, 503 `/ready` handled as data (protects the Settings page contract with T01).
- Vitest `lib/contrast.test.ts`: computes ratios from the actual token file for the pairs in the ticket (protects the WCAG AA requirement against token drift).
- Playwright `e2e/navigation.spec.ts` (projects desktop 1440×900, tablet 1024×768, mobile 390×844 with `isMobile` and `hasTouch`): proves nav structure, disabled items with ticket IDs, rail/drawer behavior, focus restoration and no horizontal overflow at each size; also captures a screenshot per viewport as a test artifact (screenshot evidence for review, not committed).
- Playwright `e2e/settings.spec.ts`: real `/ready` against the running compose stack proves the live status path end to end; the degraded and unreachable cases use `page.route` to return a 503 body / abort the request, labelled in the test as UI-state tests (they prove rendering and retry, not backend behavior).
- Playwright `e2e/gallery.spec.ts` (server started with the flag): responsive `SplitPane`/`StageTimeline` behavior and `ConfirmDialog` double-submit protection.
- Failure recovery: stop/start the `api` container during the Settings test and assert the error state, then recovery.
- No snapshot tests of markup; no per-component unit tests beyond the two logic suites above.

## Definition of done
Global DoD (docs/tickets/README.md) plus:
- Playwright config contains the three viewport projects and a `webServer` starting `next start` (flag and `API_URL` set), reusing an already running compose stack.
- `docs/decisions.md` records proxy choice, the SSE probe result, contrast results (real numbers) and the shadcn component list; the `nav.ts` contract is described in `frontend/README` section of the main README or AGENTS.md so later tickets know to flip `enabled`.
- No shared component fetches data; no unused shadcn components are left in the repo.

## Verification steps
```bash
./start.sh   # separate shell; wait for healthy
cd frontend && npm ci && npm run lint && npx tsc --noEmit && npx vitest run && npm run build
npx playwright install chromium
ENABLE_DEV_GALLERY=1 API_URL=http://localhost:8000 npx playwright test   # runs 3 projects
curl -s localhost:3000/api/v1/ready          # same JSON as the API (proxy works)
curl -s -o /dev/null -w '%{http_code}\n' localhost:3000/dev/components   # 404 without the flag
docker compose stop chroma && sleep 12 && docker compose start chroma    # watch Settings row flip and recover
```
UI click path: open `http://localhost:3000` → lands on Settings → hover/focus a disabled item (tooltip names its ticket) → collapse and expand the sidebar → resize the window through 1440/1024/390 and confirm the route and layout persist, no horizontal scrollbar → press Tab through the page and confirm the focus ring → open the drawer at 390 and press Escape.
