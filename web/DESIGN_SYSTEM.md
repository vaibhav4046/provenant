# Provenant design system (signature kit)

Dark obsidian `#05070B`, Geist for text, JetBrains Mono for data. The logo mark is unchanged.
Import from `src/ui/signature.tsx`. Styles load with it (`signature.css`, class prefix `sg-`).

## Rules

- No dots or plain pills. Status is a node-and-edge glyph. Tags are gradient capsules.
- Risk uses one gradient: calm blue-teal, amber, warm magenta. Never a solid red label.
- Numbers that compare use `<ScoreBar/>`. Risk uses `<RiskBar/>`. Nothing else.
- Buttons have a thin gradient border that follows the pointer (fine pointers only).
- Motion respects `prefers-reduced-motion`.

## Components

### `<NodeGlyph/>`
Two linked nodes. The link animates when live.
Props: `live?: boolean`, `state?: "ok" | "off" | "alert"` (ok = live link, off = dashed link, alert = amber second node),
`tone?: "blue" | "teal" | "amber" | "magenta" | "neutral"`, `size?: number` (width in px, default 26), `className?`.
Swap for the dashboard `StatusGlyph`: `<NodeGlyph state="ok" />`.

### `<Chip/>`
Soft gradient capsule.
Props: `tone?: Tone` (default `neutral`), `glyph?: boolean` (draws a small NodeGlyph), `mono?: boolean` (ids, paths), `title?: string`, `children`.

### `<RuleChip/>`
A rule as a capsule. Severity picks the colour from the risk scale.
Props: `id: string`, `title?: string` (plain words; the id then moves to hover), `severity?: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL"`.
Swap for `RuleCapsule`: `<RuleChip id={id} title={title} severity={sev} />`.

### `<SgButton/>`
Link or button with the pointer-following gradient border.
Props: `href?: string` (renders `<a>` when set), `variant?: "primary" | "ghost" | "quiet"` (default `ghost`),
`size?: "sm" | "md" | "lg"` (default `md`), `icon?: "arrow" | "none"`, plus any normal anchor or button props (`onClick`, `disabled`, `type`).

### `<RiskBar/>`
The only risk indicator. Fill length and colour both come from one gradient. Hover or focus shows what the level means.
Keyboard: focusable, `role="meter"`, tooltip linked with `aria-describedby`.
Props: `level?: "low" | "medium" | "high" | "critical" | string` (backend tiers such as `"HIGH"` work),
`tier?: string | null` (alias of `level`, so `<RiskBar tier={t} />` from the dashboard placeholder swaps in unchanged),
`score?: number` (0..1, overrides the level position), `hideLabel?: boolean`, `meaning?: string` (replaces the default tooltip text).
Helpers: `RISK` (level table), `toRiskLevel(x)`.

### `<ScoreBar/>`
The only comparing bar. One height (8px), one radius, one easing. Fills once and counts up when it scrolls into view.
Props: `value: number`, `max?: number` (default 1), `format?: (v) => string` (default whole number; pass a percent formatter for fractions),
`label?: ReactNode`, `note?: ReactNode`, `tone?: "signature" | "slate" | "mute"` (signature = ours),
`whisker?: [low, high]` (95% interval, same units as `value`), `layout?: "stack" | "row"` (row = label | bar | value, for charts),
`valueText?: string` (screen-reader text).

## Tokens

`--sg-risk` (risk gradient), `--sg-sig` (blue-teal signature gradient), `--sg-h` (bar height), `--sg-ease` (`cubic-bezier(0.23, 1, 0.32, 1)`).
Tone variables `--c1` and `--c2` are set by the `sg-tone-*` classes.

## Other shared pieces

- `src/ui/reveal.ts`: `useReveal(ref)` reveals elements with `data-reveal` once on scroll. `goTo(id)` scrolls to a section.
- Landing and About share `SiteHeader` and `SiteFooter` (`src/landing/SiteChrome.tsx`).
- Data: `/api/proof` feeds the Proof section, `/evidence.json` feeds About, `/use-cases.json` feeds the cards, `/clips/clip-<id>.mp4` and `/clips/clip-hero.mp4` feed the video.
