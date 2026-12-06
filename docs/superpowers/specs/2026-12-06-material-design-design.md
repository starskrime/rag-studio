# Material Design 3 for the whole UI: design

Card: "Convert the whole UI to Material Design". User's words: "i want to convert whole project to Materail Desing Systems otherwise current desing is ai generated".

## Intent

The current look (slate canvas, sky-blue accent, system font, 6px radii) reads as a generic AI-generated dashboard. The owner wants the app to follow a named, recognisable design system: Material Design 3 (M3). Every screen must read as Material, with no change to behaviour or data.

## Goals

- The token layer in `frontend/src/app/globals.css` is the M3 dark scheme: colour roles, the Roboto type scale, the shape scale, motion and state layers.
- Primitives in `frontend/src/components/ui/` and the shell (`app-shell.tsx`, `nav-list.tsx`) follow M3 component anatomy.
- No legacy hard-coded hex colours remain in screen code; charts and badges read tokens.
- AGENTS.md section 4, RAG_STUDIO_SPEC.md section 19 and docs/decisions.md name Material 3 as the design source.

## Non-goals

- No change to layout, routes, navigation order, copy, data flow or component hierarchy.
- No light theme (dark stays the only theme).
- No icon swap: Lucide stays (Material Symbols would add a font dependency for no behavioural gain).

## Anti-goals

- Breaking a real-data state (loading, empty, processing, success, error), responsiveness or accessibility.
- Failing the AA contrast guard (`frontend/src/lib/contrast.test.ts`) or any e2e ui spec.
- Adding a UI library runtime.

## Constraints

- Next.js 16, React 19, Tailwind v4 (`@theme`), shadcn on radix, cva, recharts.
- e2e checks that look at classes or styles: `gallery.spec.ts` asserts no `/error|destructive/` class on a given element; `run-view.spec.ts` asserts `animation-name: none` under reduced motion. Keep both true.
- A new npm dependency needs `board.py approval <slug> dependency`. This design adds none.

## Approaches

| Route | What | Trade-off |
|---|---|---|
| (a1) MUI (`@mui/material`) | Official React M3-ish library | Rewrites about 100 component files, adds the Emotion runtime and SSR setup; MUI v6/v7 still ships M2 visuals by default. Big diff, new dependency. |
| (a2) `@material/web` | Google's M3 web components | In maintenance mode; web components inside React 19 server rendering need wrappers; new dependency. |
| (b) Re-theme in place | M3 values and anatomy on the existing Tailwind tokens and shadcn primitives | Smallest durable diff: tokens are central, screens inherit them. Needs care to cover anatomy, not just colours. |

Picked (b), my call (the Lead left the route to me). Screens already use the tokens and primitives, so changing those two layers converts every screen.

## Decided values

### Colour roles (M3 baseline dark scheme, seed #6750A4)

| Token | M3 role | Value |
|---|---|---|
| canvas | surface | #141218 |
| panel | surface-container-low | #1D1B20 |
| card | surface-container | #211F26 |
| raised | surface-container-high | #2B2930 |
| line | outline-variant | #49454F |
| fg | on-surface | #E6E0E9 |
| fg-2 | on-surface-variant | #CAC4D0 |
| fg-muted | outline | #938F99 |
| brand | primary | #D0BCFF |
| primary-foreground (shadcn) | on-primary | #381E72 |
| running-bg | primary-container | #4F378B |
| nav-active | secondary-container | #4A4458 |
| on-nav-active | on-secondary-container | #E8DEF8 |
| error | error | #F2B8B5 |
| success | custom (M3 harmonised green) | #8BD5A0 |
| warning | custom (M3 harmonised amber) | #F2C46D |
| success-bg | custom success-container | #1E3A28 |
| success-line | custom | #3B6E4A (my call) |
| code-key | tertiary | #EFB8C8 |
| code-string | custom | #B5D6A5 |

Also available for anatomy: surface-container-highest #36343B (dialog-internal fields, hover on raised), on-error #601410, error-container #8C1D18.

Measured against the contrast guard: all pairs pass AA; the tightest is fg-muted on raised at 4.53.

### Typography

Roboto and Roboto Mono via `next/font/google` (part of Next, no new dependency), exposed as CSS variables and used by `--font-sans` and `--font-mono`.

| Token | M3 style | Size / line height |
|---|---|---|
| text-meta | body-small | 12 / 16 |
| text-body | body-medium | 14 / 20 |
| text-title | title-large | 22 / 28 |
| text-metric | headline-small | 24 / 32 |

Labels (buttons, tabs, nav) use weight 500 with 0.1px tracking (label-large 14/20).

### Shape

`--radius: 12px` (M3 medium-large for cards). Utilities: rounded-sm 4 (extra-small), rounded-md 8 (small), rounded-lg 12 (medium), rounded-xl 16 (large). Components: buttons and nav indicator `rounded-full`; dialogs 28 (extra-large); tooltips 4; badges/chips 8; text fields 4 (outlined).

### Motion

`--default-transition-duration: 200ms`, `--default-transition-timing-function: cubic-bezier(0.2, 0, 0, 1)` (M3 standard easing). The reduced-motion block stays.

### State layers

One Tailwind `@utility state-layer`: a `::after` overlay in `currentColor` at 8% opacity on hover and 10% on focus-visible and active. Used on buttons, tabs, nav items. Disabled elements show no layer.

### Elevation

Expressed through the surface-container tones (M3 dark uses tonal elevation); no new shadows beyond the existing overlay shadow on dialogs and popovers.

### Anatomy

- Button: pill, 40px high, label-large. Variants map to M3: default = filled (primary / on-primary), secondary = tonal (secondary-container), outline = outlined (outline border), ghost = text, destructive = filled error (error / on-error), link stays.
- Input and Textarea: outlined text field, 4px radius, outline border, 2px primary border on focus.
- Tabs: list is transparent with a bottom divider; the active tab gets a 3px primary indicator and primary label; tab height 48.
- Dialog and AlertDialog: surface-container-high, 28px radius, headline-small title. Popover and Sheet: surface-container, 12/16 radius. Tooltip: plain M3 tooltip (inverse-surface #E6E0E9 container, inverse-on-surface #322F35 text, 4px radius).
- Badge: 8px radius, label-small 11/16 weight 500.
- Nav: active item is a secondary-container pill with on-secondary-container label; hover via state layer.

## Left to the builder

- Exact class strings per primitive, as long as the values above hold.
- How each hard-coded hex in the Experiments charts, `pipeline/files-phase.tsx`, `pipeline/run-wizard.tsx` and `configuration/config-form.tsx` maps to a token (closest role).
- Whether the state layer is a `@utility` or a small CSS class, as long as it is one definition.
