# Material Design 3 for the whole UI: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every screen reads as Material Design 3 (dark), with no change to behaviour, data, layout or copy.

**Architecture:** Re-theme in place (spec route b). The token layer in `frontend/src/app/globals.css` becomes the M3 dark scheme; the shadcn primitives and the shell take M3 anatomy; screens lose their hard-coded hexes and arbitrary radii and inherit the rest.

**Tech Stack:** Next.js 16, React 19, Tailwind v4 (`@theme`), shadcn on radix, cva, recharts, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-06-material-design-design.md`

## Global Constraints

- No new npm dependency. Roboto and Roboto Mono come from `next/font/google`.
- Dark is the only theme. Lucide icons stay. No layout, route, nav order, copy or data change. Do not rename "OpenRAG", rename Configuration, or reorder the nav (other cards own those).
- Colour tokens stay `--color-<name>: #xxxxxx` (6-digit hex) in the FIRST `@theme {` block of `globals.css`: `contrast.test.ts` parses only that block.
- Colour values (M3 baseline dark, seed #6750A4): canvas #141218, panel #1D1B20, card #211F26, raised #2B2930, raised-2 (surface-container-highest) #36343B, line #49454F, fg #E6E0E9, fg-2 #CAC4D0, fg-muted #938F99, brand #D0BCFF, on-brand #381E72, running-bg #4F378B, nav-active #4A4458, on-nav-active #E8DEF8, error #F2B8B5, on-error #601410, error-container #8C1D18, success #8BD5A0, success-bg #1E3A28, success-line #3B6E4A, warning #F2C46D, code-key #EFB8C8, code-string #B5D6A5, inverse-surface #E6E0E9, inverse-on-surface #322F35.
- Never put fg-muted text on raised-2 (3.87, below AA). Measured: fg-muted on raised 4.53 is the tightest allowed pair.
- Type: text-meta 12px/16px, text-body 14px/20px, text-title 22px/28px, text-metric 24px/32px. Labels (buttons, tabs, nav): 14px/20px, weight 500, tracking 0.1px. Badges: 11px/16px, weight 500.
- Shape: `--radius: 12px`; rounded-sm 4px, rounded-md 8px, rounded-lg 12px, rounded-xl 16px. Buttons and the nav indicator `rounded-full`; dialogs 28px; tooltips 4px; badges 8px; text fields 4px.
- Motion: `--default-transition-duration: 200ms`, `--default-transition-timing-function: cubic-bezier(0.2, 0, 0, 1)`. The reduced-motion block stays unchanged.
- State layer: ONE definition, `@utility state-layer` in `globals.css`: `position: relative` plus an `::after` overlay (`inset: 0`, `border-radius: inherit`, `background: currentColor`, `opacity: 0`, `pointer-events: none`), opacity 0.08 on hover, 0.10 on focus-visible and active, none when disabled.
- e2e invariants: the element `gallery.spec.ts` checks must carry no class matching `/error|destructive/`; `run-view.spec.ts` needs `animation-name: none` under reduced motion. Every `frontend/e2e/ui` spec keeps passing; change a selector only where markup legitimately changed.
- Code rules (AGENTS.md section 3 and 4): smallest change, no wrappers, no duplication, delete what becomes unused. Keep loading, empty, processing, success and error states; keyboard, visible focus, AA, reduced motion; 1280+ / 768-1279 / <768 with no horizontal overflow.
- Long outputs (npm ci, build, Playwright) go to a file in the scratchpad dir; read only the tail.

## Review Focus

1. Focus visibility on the new surfaces: the global `:focus-visible` outline (2px brand) must stay visible on pill buttons, tabs and nav items, and the state layer must not hide it. Test: the existing navigation e2e keyboard checks; add none.
2. Text on the new tonal fills: labels on filled buttons (on-brand on brand 7.71), destructive (on-error on error 7.66), tooltip (inverse-on-surface on inverse-surface 10.17). Task 1 adds these pairs to `contrast.test.ts`.
3. Hard-coded colours creeping back: Task 4 adds a vitest guard that fails on `#xxxxxx` or `rounded-[` inside `className` strings under `src/` (excluding `globals.css`).
4. Pill buttons and 48px tabs at mobile width: no horizontal overflow at <768. Test: the mobile Playwright project runs every ui spec.
5. Reduced motion with the new 200ms default transition: the reduced-motion block must still win. Test: `run-view.spec.ts` (stack) unchanged; manual check in QA.

---

### Task 1: Tokens, fonts, state layer

**Files:**
- Modify: `frontend/src/app/globals.css`
- Modify: `frontend/src/app/layout.tsx`
- Test: `frontend/src/lib/contrast.test.ts`

**Interfaces:**
- Produces: colour utilities `bg-raised-2`, `text-on-brand`, `bg-error-container`, `text-on-error`, `bg-inverse-surface`, `text-inverse-on-surface` (plus every existing token name, unchanged); the `state-layer` utility; `font-sans` = Roboto, `font-mono` = Roboto Mono; font variables `--font-roboto`, `--font-roboto-mono` on `<html>`.

- [ ] **Step 1: Write the failing test.** In `contrast.test.ts` add test `"M3 on-colour pairs meet AA"` asserting `ratio(token("on-brand"), token("brand"))`, `ratio(token("on-error"), token("error"))`, `ratio(token("inverse-on-surface"), token("inverse-surface"))` and `ratio(token("fg-2"), token("raised-2"))` are each `>= AA`. Keep every existing test.
- [ ] **Step 2: Run** `cd frontend && npm run test -- contrast` and expect FAIL with "token --color-on-brand missing from @theme".
- [ ] **Step 3: Implement.** In the first `@theme {}` set every value from Global Constraints and add the new tokens. Set `--font-sans: var(--font-roboto), ui-sans-serif, system-ui, sans-serif;` and `--font-mono: var(--font-roboto-mono), ui-monospace, monospace;`, the four text sizes with their `--text-*--line-height`, and the two default-transition variables. In `:root`: `--primary-foreground: var(--color-on-brand)`, `--secondary: var(--color-nav-active)`, `--secondary-foreground: var(--color-on-nav-active)`, `--destructive-foreground: var(--color-on-error)` if shadcn reads it, `--radius: 12px`. In `@theme inline` set radius-sm/md/lg/xl to 4px/8px/12px/16px. Add `@utility state-layer` as specified. In `layout.tsx` load `Roboto({ subsets: ["latin"], weight: ["400", "500", "700"], variable: "--font-roboto" })` and `Roboto_Mono({ subsets: ["latin"], variable: "--font-roboto-mono" })` and add both `.variable` classes to `<html>`.
- [ ] **Step 4: Run** `npm run test` (all vitest) and expect PASS, including `"ratio rejects a known failing pair"` (#334155 on #141218 is 1.80).
- [ ] **Step 5: Commit** `feat(ui): M3 dark tokens, Roboto, state layer`.

### Task 2: Primitives

**Files:**
- Modify: `frontend/src/components/ui/{button,input,textarea,tabs,dialog,alert-dialog,popover,sheet,tooltip,badge}.tsx`
- Test: `frontend/e2e/ui/gallery.spec.ts` (run, change only if markup legitimately changed)

**Interfaces:**
- Consumes: Task 1 tokens and `state-layer`.
- Produces: unchanged component names, props and variant names (`default`, `secondary`, `outline`, `ghost`, `destructive`, `link`; sizes unchanged), so no caller changes.

- [ ] **Step 1: Button.** Base: `rounded-full state-layer text-[14px] leading-5 font-medium tracking-[0.1px]`, default size `h-10 px-6`; keep the other sizes' heights but make them pills (icon size stays square-ish `rounded-full`). Variants: default `bg-brand text-on-brand`; secondary `bg-nav-active text-on-nav-active`; outline `border border-fg-muted text-brand bg-transparent`; ghost `text-brand bg-transparent`; destructive `bg-error text-on-error`; link unchanged. Disabled: `disabled:opacity-38`-equivalent (`disabled:opacity-[.38]`) and no state layer.
- [ ] **Step 2: Input and Textarea.** `rounded-sm border border-fg-muted bg-transparent`, focus `focus-visible:border-brand focus-visible:border-2` (compensate padding by 1px so text does not shift), invalid uses `border-error`.
- [ ] **Step 3: Tabs.** List: `bg-transparent border-b border-line h-12 rounded-none`. Trigger: `state-layer h-12 px-4 text-fg-2 font-medium tracking-[0.1px]`, active `text-brand` with a 3px bottom indicator (`after:` or `border-b-[3px] border-brand`; the state layer already uses `::after`, so use the border or a `before:` pseudo).
- [ ] **Step 4: Overlays.** Dialog and AlertDialog content: `bg-raised rounded-[28px] p-6`, title `text-[24px] leading-8`. Popover `bg-card rounded-lg`; Sheet `bg-card` with `rounded-xl` on its inner edge only. Tooltip `bg-inverse-surface text-inverse-on-surface rounded-sm text-meta px-2 py-1` (arrow, if rendered, uses the same fill).
- [ ] **Step 5: Badge.** `rounded-md text-[11px] leading-4 font-medium`; keep variant names.
- [ ] **Step 6: Run** `npm run lint && npm run typecheck && npm run test`, then `npx playwright test --project=desktop --project=mobile e2e/ui/gallery.spec.ts > $SCRATCH/e2e-gallery.log 2>&1; tail -20 $SCRATCH/e2e-gallery.log` and expect all passed.
- [ ] **Step 7: Commit** `feat(ui): M3 anatomy for primitives`.

### Task 3: Shell and navigation

**Files:**
- Modify: `frontend/src/components/app-shell.tsx`, `frontend/src/components/nav-list.tsx`
- Test: `frontend/e2e/ui/navigation.spec.ts` (run)

**Interfaces:**
- Consumes: Task 1 tokens and `state-layer`.

- [ ] **Step 1: Nav item.** `state-layer rounded-full h-14`-free (keep current height) `text-fg-2 font-medium tracking-[0.1px]`; active `bg-nav-active text-on-nav-active` (remove any left bar or brand-tint active style it replaces). Keep `aria-current` and the collapsed-rail and drawer behaviour exactly.
- [ ] **Step 2: Shell surfaces.** Sidebar `bg-panel` (surface-container-low), top bar and canvas `bg-canvas`, no borders that M3 tonal surfaces make redundant unless they separate scroll regions.
- [ ] **Step 3: Run** `npx playwright test e2e/ui/navigation.spec.ts > $SCRATCH/e2e-nav.log 2>&1; tail -20 $SCRATCH/e2e-nav.log` (all three ui projects) and expect all passed.
- [ ] **Step 4: Commit** `feat(ui): M3 navigation and shell`.

### Task 4: Screens sweep (hexes and radii)

**Files:**
- Modify: `frontend/src/app/pipeline/run-wizard.tsx`, `frontend/src/app/pipeline/files-phase.tsx`, `frontend/src/app/configuration/config-form.tsx`, `frontend/src/app/experiments/[experimentId]/results/{metric-chart,leaderboard,drilldown,questions-tab,judge-controls,review-tab,results-view}.tsx`, and every other file `grep -rln 'rounded-\[' src` lists
- Create: `frontend/src/lib/tokens.test.ts`

**Interfaces:**
- Consumes: Task 1 tokens.

- [ ] **Step 1: Write the failing test** `tokens.test.ts`, test `"screens use tokens, not hard-coded colours or radii"`: walk `src/` for `.tsx`/`.ts` files (skip `*.test.ts`), and expect the list of files whose text matches `/(?:bg|text|border|fill|stroke|from|to|via)-\[#[0-9a-fA-F]{3,8}\]|rounded-\[(?!28px\])/` to equal `[]` (the dialog's 28px is the one allowed arbitrary radius).
- [ ] **Step 2: Run** `npm run test -- tokens` and expect FAIL listing the files above.
- [ ] **Step 3: Replace** by closest role: #e2e8f0 -> `fg`; #cbd5e1, #dbe5ef, #b6c2d1 -> `fg-2`; #9aaec2, #64748b -> `fg-muted`; #202b3a / #173a53 fills -> `raised` / `running-bg`; #7dd3fc -> `brand`; #6ee7b7 / #347b64 / #163c33 -> `success` / `success-line` / `success-bg`. Radii: <=5px -> `rounded-sm`, 6-9px -> `rounded-md`, 10-13px -> `rounded-lg`, larger -> `rounded-xl`; chips and pills -> `rounded-md` (M3 chip 8px). The config-form TabsTrigger drops its local overrides and uses the Task 2 Tabs anatomy. Keep `var(--color-*)` usage in charts.
- [ ] **Step 4: Run** `npm run test && npm run lint && npm run typecheck` and expect PASS.
- [ ] **Step 5: Commit** `feat(ui): screens read M3 tokens only`.

### Task 5: Docs and full verification

**Files:**
- Modify: `AGENTS.md` (section 4 first bullet), `RAG_STUDIO_SPEC.md` (section 19), `docs/decisions.md`, `docs/limitations.md`

- [ ] **Step 1: Docs.** AGENTS.md section 4: the design source is Material Design 3 (dark) as tokenised in `frontend/src/app/globals.css`; new UI uses the primitives and tokens, no hard-coded hex or arbitrary radius. RAG_STUDIO_SPEC.md section 19: replace the slate/sky palette, type and radius values with the M3 tables from the spec. decisions.md: one entry, route (b) and why (not MUI, not @material/web), Roboto via next/font. limitations.md: Lucide icons, not Material Symbols; dark only; M3 approximated on shadcn/radix, no ripple.
- [ ] **Step 2: Full check** (each to a log in the scratchpad dir, read the tail): `npm ci && npm run lint && npm run typecheck && npm run test && npm run build`, then `npx playwright test --project=desktop --project=tablet --project=mobile`. Expect all passed.
- [ ] **Step 3: Commit** `docs: Material Design 3 is the UI design source`.
