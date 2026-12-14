// Provenant signature kit: node-and-edge glyph, gradient capsules, pointer-border buttons, one risk scale, one score bar.
// Props are documented in web/DESIGN_SYSTEM.md. Styles live in signature.css (class prefix sg-).
import {
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type AnchorHTMLAttributes,
  type ButtonHTMLAttributes,
  type CSSProperties,
  type PointerEvent,
  type ReactNode,
} from "react";
import { gsap } from "../motion";
import "./signature.css";

const prefersReduced = () => typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---------- tones and the one risk scale ----------
export type Tone = "blue" | "teal" | "amber" | "magenta" | "neutral";
export type RiskLevel = "low" | "medium" | "high" | "critical";

/** Where each level sits on the calm-blue -> teal -> amber -> warm-magenta gradient (0..1), and what it means. */
export const RISK: Record<RiskLevel, { pos: number; label: string; tone: Tone; meaning: string }> = {
  low: { pos: 0.14, label: "Low", tone: "teal", meaning: "Routine. The evidence supports the answer and no rule needs a second look." },
  medium: { pos: 0.42, label: "Medium", tone: "blue", meaning: "A rule found something worth a second look. A person may review it." },
  high: { pos: 0.72, label: "High", tone: "amber", meaning: "A person must review this before it goes out." },
  critical: { pos: 1, label: "Very high", tone: "magenta", meaning: "Stopped. A person must decide. Nothing is released automatically." },
};

/** "HIGH", "critical", "Very high" -> a RiskLevel; unknown input -> undefined. */
export function toRiskLevel(x?: string | null): RiskLevel | undefined {
  const k = (x ?? "").toLowerCase().replace(/[^a-z]/g, "");
  if (k === "low" || k === "medium" || k === "high" || k === "critical") return k;
  if (k === "veryhigh" || k === "severe") return "critical";
  return undefined;
}

// ---------- node-and-edge glyph ----------
export interface NodeGlyphProps {
  /** The link between the two nodes animates when true. */
  live?: boolean;
  /** "ok" solid link, "off" dashed link and hollow node, "alert" second node glows amber. Overrides `live` look when set. */
  state?: "ok" | "off" | "alert";
  tone?: Tone;
  size?: number;
  className?: string;
}

export function NodeGlyph({ live = false, state, tone = "blue", size = 26, className = "" }: NodeGlyphProps) {
  const id = useId().replace(/:/g, "");
  const cls = `sg-glyph sg-tone-${tone} ${live || state === "ok" ? "is-live" : ""} ${state === "off" ? "is-off" : ""} ${state === "alert" ? "is-alert" : ""} ${className}`;
  return (
    <svg viewBox="0 0 26 12" width={size} height={(size * 12) / 26} aria-hidden="true" focusable="false" className={cls}>
      <defs>
        <linearGradient id={`g${id}`} gradientUnits="userSpaceOnUse" x1="6" y1="0" x2="20" y2="0">
          <stop offset="0" stopColor="var(--c1)" />
          <stop offset="1" stopColor="var(--c2)" />
        </linearGradient>
      </defs>
      <path className="sg-glyph-edge" d="M6 6h14" stroke={`url(#g${id})`} />
      <path className="sg-glyph-flow" d="M6 6h14" stroke={`url(#g${id})`} />
      <circle className="sg-glyph-n1" cx="5" cy="6" r="3.2" />
      <circle className="sg-glyph-n2" cx="21" cy="6" r="3.2" />
    </svg>
  );
}

// ---------- chips ----------
export interface ChipProps {
  tone?: Tone;
  /** Draws the node-and-edge glyph before the text. */
  glyph?: boolean;
  /** Mono type, for ids and paths. */
  mono?: boolean;
  title?: string;
  children: ReactNode;
}

/** Soft gradient capsule. Use instead of pills and bordered tags. Never plain red text. */
export function Chip({ tone = "neutral", glyph = false, mono = false, title, children }: ChipProps) {
  return (
    <span className={`sg-chip sg-tone-${tone} ${mono ? "is-mono" : ""}`} title={title}>
      {glyph && <NodeGlyph size={18} tone={tone === "neutral" ? "blue" : tone} />}
      {children}
    </span>
  );
}

/** A rule id as a capsule. Severity picks the colour from the risk scale; with a plain-words `title` the id moves to hover. */
export function RuleChip({ id, title, severity }: { id: string; title?: string; severity?: string | null }) {
  const level = toRiskLevel(severity);
  const tone: Tone = level ? RISK[level].tone : id === "POL-005" ? "amber" : "neutral";
  return (
    <Chip tone={tone} mono={!title} title={title ? id : severity ? `${id} · ${RISK[level ?? "low"].label}` : undefined}>
      {title ?? id}
    </Chip>
  );
}

// ---------- buttons ----------
type BtnBase = { variant?: "primary" | "ghost" | "quiet"; size?: "sm" | "md" | "lg"; icon?: "arrow" | "none"; children: ReactNode };
export type SgButtonProps = BtnBase & (({ href: string } & AnchorHTMLAttributes<HTMLAnchorElement>) | ({ href?: undefined } & ButtonHTMLAttributes<HTMLButtonElement>));

const Arrow = () => (
  <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true" className="sg-btn-arrow">
    <path d="M3 8h9.5M8.5 4l4 4-4 4" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
  </svg>
);

/** Button or link with a thin gradient border that follows the pointer (hover, fine pointers only; focus ring on keyboard). */
export function SgButton({ variant = "ghost", size = "md", icon = "none", children, ...rest }: SgButtonProps) {
  const track = (e: PointerEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    e.currentTarget.style.setProperty("--mx", `${e.clientX - r.left}px`);
    e.currentTarget.style.setProperty("--my", `${e.clientY - r.top}px`);
  };
  const cls = `sg-btn sg-btn-${variant} sg-btn-${size}`;
  const inner = (
    <>
      <span className="sg-btn-label">{children}</span>
      {icon === "arrow" && <Arrow />}
    </>
  );
  if ("href" in rest && rest.href !== undefined) {
    const { href, ...a } = rest as AnchorHTMLAttributes<HTMLAnchorElement> & { href: string };
    return (
      <a className={cls} href={href} onPointerMove={track} {...a}>
        {inner}
      </a>
    );
  }
  const b = rest as ButtonHTMLAttributes<HTMLButtonElement>;
  return (
    <button type="button" className={cls} onPointerMove={track} {...b}>
      {inner}
    </button>
  );
}

// ---------- RiskBar ----------
export interface RiskBarProps {
  /** "low" | "medium" | "high" | "critical", or a backend tier such as "HIGH". */
  level?: RiskLevel | string | null;
  /** Alias of `level`, so call sites that already pass `tier` swap in unchanged. */
  tier?: string | null;
  /** Exact 0..1 position; overrides the level's default position. */
  score?: number;
  /** Hide the text label (the bar still has an accessible name). */
  hideLabel?: boolean;
  /** Replace the default meaning shown on hover and focus. */
  meaning?: string;
}

/** The only risk indicator. Fill length and colour both come from one gradient: calm blue-teal, amber, warm magenta. Hover or focus shows what the level means. */
export function RiskBar({ level, tier, score, hideLabel = false, meaning }: RiskBarProps) {
  const tipId = useId();
  const lv = toRiskLevel(level ?? tier);
  const info = lv ? RISK[lv] : undefined;
  const pos = Math.max(0, Math.min(1, score ?? info?.pos ?? 0));
  const name = info ? `${info.label} risk` : "Risk not rated";
  const text = meaning ?? info?.meaning ?? "No risk level was recorded for this item.";
  return (
    <span className="sg-risk" tabIndex={0} role="meter" aria-label={name} aria-valuemin={0} aria-valuemax={1} aria-valuenow={Number(pos.toFixed(2))} aria-valuetext={name} aria-describedby={tipId} style={{ "--pos": pos } as CSSProperties}>
      <span className="sg-risk-track" aria-hidden="true">
        <span className="sg-risk-fill" />
        <span className="sg-risk-mark" />
      </span>
      {!hideLabel && <span className="sg-risk-label">{info?.label ?? "Unrated"}</span>}
      <span id={tipId} role="tooltip" className="sg-tip">
        <strong>{name}</strong>
        {text}
        <span className="sg-tip-scale" aria-hidden="true" />
      </span>
    </span>
  );
}

// ---------- ScoreBar ----------
export interface ScoreBarProps {
  value: number;
  /** Value that fills the whole track. Default 1 (for fractions). */
  max?: number;
  /** Text for the number; default rounds to a whole number. */
  format?: (v: number) => string;
  label?: ReactNode;
  /** Small note under or beside the bar. */
  note?: ReactNode;
  /** "signature" blue-teal gradient (ours), "slate" and "mute" for the systems we compare against. */
  tone?: "signature" | "slate" | "mute";
  /** 95% interval as [low, high] in the same units as `value`. Drawn as a whisker over the bar. */
  whisker?: [number, number];
  /** "stack" label above bar, "row" label | bar | value on one line (charts). */
  layout?: "stack" | "row";
  /** Text read by screen readers; default "<label>: <value>". */
  valueText?: string;
}

const whole = (v: number) => String(Math.round(v));

/** The only comparing bar. One height, one radius, one easing. Fills and counts up once when it scrolls into view. */
export function ScoreBar({ value, max = 1, format = whole, label, note, tone = "signature", whisker, layout = "stack", valueText }: ScoreBarProps) {
  const root = useRef<HTMLDivElement>(null);
  const num = useRef<HTMLSpanElement>(null);
  const [seen, setSeen] = useState(false);
  const pct = max > 0 ? Math.max(0, Math.min(1, value / max)) * 100 : 0;
  const lo = whisker ? Math.max(0, (whisker[0] / max) * 100) : 0;
  const hi = whisker ? Math.min(100, (whisker[1] / max) * 100) : 0;

  useLayoutEffect(() => {
    if (!prefersReduced() && num.current) num.current.textContent = format(0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const el = root.current;
    if (!el) return;
    if (prefersReduced() || typeof IntersectionObserver === "undefined") {
      setSeen(true);
      return;
    }
    const io = new IntersectionObserver(
      ([e]) => {
        if (!e.isIntersecting) return;
        io.disconnect();
        setSeen(true);
      },
      { threshold: 0.4 },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    if (!seen || !num.current || prefersReduced()) return;
    const o = { v: 0 };
    const t = gsap.to(o, { v: value, duration: 0.9, ease: "expo.out", onUpdate: () => num.current && (num.current.textContent = format(o.v)), onComplete: () => num.current && (num.current.textContent = format(value)) });
    return () => {
      t.kill();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seen, value]);

  const aria = valueText ?? `${typeof label === "string" ? `${label}: ` : ""}${format(value)}`;
  return (
    <div ref={root} className={`sg-score sg-score-${layout} ${seen ? "is-in" : ""}`}>
      {label !== undefined && <div className="sg-score-label">{label}</div>}
      <div className="sg-score-track" role="img" aria-label={aria}>
        <span className={`sg-score-fill sg-score-${tone}`} style={{ width: `${pct}%` }} />
        {whisker && (
          <span className="sg-score-whisker" style={{ left: `${lo}%`, width: `${Math.max(0, hi - lo)}%` }} aria-hidden="true" />
        )}
      </div>
      <span className="sg-score-value num" aria-hidden="true">
        <span ref={num}>{format(value)}</span>
      </span>
      {note !== undefined && <div className="sg-score-note">{note}</div>}
    </div>
  );
}
