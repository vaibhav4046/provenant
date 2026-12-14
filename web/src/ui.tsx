import { useEffect, useRef, useState, type ReactNode } from "react";
import { gsap, MOTION_OK, useGSAP } from "./motion";

// ---------- data loading ----------
export interface Load<T> {
  data?: T;
  error?: string;
  /** HTTP status of the last failure (404 = endpoint not on this server yet). */
  status?: number;
  loading: boolean;
  reload: () => void;
}

/** Runs `fn` on mount and whenever `key` changes; `reload()` re-runs it. Keeps old data while reloading. */
export function useApi<T>(fn: () => Promise<T>, key: string | number = ""): Load<T> {
  const [s, setS] = useState<{ data?: T; error?: string; status?: number; loading: boolean }>({ loading: true });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    setS((p) => ({ ...p, loading: true }));
    fn().then(
      (data) => live && setS({ data, loading: false }),
      (e: Error & { status?: number }) => live && setS((p) => ({ data: p.data, error: e.message, status: e.status, loading: false })),
    );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tick]);
  return { ...s, reload: () => setTick((t) => t + 1) };
}

// ---------- formatting ----------
export const pct = (x?: number | null) => (x === undefined || x === null ? "–" : `${(100 * x).toFixed(1)}%`);
export const num = (x?: number | null) => (x === undefined || x === null ? "–" : x.toLocaleString("en-US"));
export const ms = (x?: number | null) =>
  x === undefined || x === null ? "–" : x >= 1000 ? `${(x / 1000).toFixed(2)} s` : `${Math.round(x)} ms`;
const rtf = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
/** "3 min ago" / "in 2 hours" from an ISO time; "–" when missing or unparseable. */
export function relTime(iso?: string | null, now = Date.now()): string {
  const t = iso ? Date.parse(iso) : NaN;
  if (Number.isNaN(t)) return "–";
  const s = Math.round((t - now) / 1000);
  const abs = Math.abs(s);
  if (abs < 45) return s < 0 ? "just now" : "in a moment";
  if (abs < 3600) return rtf.format(Math.round(s / 60), "minute");
  if (abs < 86400) return rtf.format(Math.round(s / 3600), "hour");
  return rtf.format(Math.round(s / 86400), "day");
}
/** Clock time for an ISO stamp, e.g. "14:05". */
export const clock = (iso?: string | null) => {
  const t = iso ? new Date(iso) : null;
  return t && !Number.isNaN(t.getTime()) ? t.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }) : "–";
};

export const shortHash = (h?: string) => (h && h.length > 20 ? `${h.slice(0, 12)}…${h.slice(-8)}` : h ?? "");

// ---------- state blocks ----------
export function Loading({ label = "Loading" }: { label?: string }) {
  return (
    <p className="state state-loading" role="status">
      <span className="spinner" aria-hidden="true" /> {label}…
    </p>
  );
}

export function ErrorNote({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="state state-error" role="alert">
      <span>{message}</span>
      {onRetry && (
        <button type="button" className="btn btn-quiet" onClick={onRetry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="state state-empty">{children}</p>;
}

/** Grey placeholder bars while a block loads (no layout jump when data lands). */
export function Skeleton({ rows = 3, label = "Loading" }: { rows?: number; label?: string }) {
  return (
    <div className="skeleton" role="status" aria-label={label}>
      {Array.from({ length: rows }, (_, i) => (
        <span key={i} className="skeleton-bar" style={{ width: `${92 - ((i * 17) % 35)}%` }} />
      ))}
    </div>
  );
}

/** Re-runs `reload` every `ms` while the tab is visible. */
export function usePoll(reload: () => void, ms: number, enabled = true) {
  useEffect(() => {
    if (!enabled) return;
    const t = setInterval(() => document.visibilityState === "visible" && reload(), ms);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ms, enabled]);
}

/** One place for loading / error / data branching. */
export function Async<T>({ load, label, children }: { load: Load<T>; label?: string; children: (d: T) => ReactNode }) {
  if (load.data !== undefined) return <>{children(load.data)}</>;
  if (load.error) return <ErrorNote message={load.error} onRetry={load.reload} />;
  return <Loading label={label} />;
}

// ---------- small pieces ----------
type Tone = "ok" | "off" | "danger" | "warn" | "accent" | "neutral";

export function Pill({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return (
    <span className={`pill pill-${tone}`} title={title}>
      <span className="pill-dot" aria-hidden="true" />
      {children}
    </span>
  );
}

export function RuleChip({ id }: { id: string }) {
  // POL-* hard-locks are the only place red is allowed; POL-005 (superseded fact) uses amber.
  const tone = id === "POL-005" ? "warn" : id.startsWith("POL-") ? "danger" : "neutral";
  return <span className={`chip chip-${tone}`}>{id}</span>;
}

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [state, setState] = useState<"idle" | "done" | "fail">("idle");
  useEffect(() => {
    if (state === "idle") return;
    const t = setTimeout(() => setState("idle"), 1600);
    return () => clearTimeout(t);
  }, [state]);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setState("done");
    } catch {
      setState("fail");
    }
  }
  return (
    <button type="button" className={`btn btn-copy ${state === "done" ? "is-done" : ""}`} onClick={copy}>
      <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" className="copy-icon">
        {state === "done" ? (
          <path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
        ) : (
          <g fill="none" stroke="currentColor" strokeWidth="1.4">
            <rect x="5" y="5" width="8" height="8" rx="1.5" />
            <path d="M3 10.5V4a1 1 0 0 1 1-1h6.5" />
          </g>
        )}
      </svg>
      <span aria-live="polite">{state === "done" ? "Copied" : state === "fail" ? "Copy blocked" : label}</span>
    </button>
  );
}

export function ArrowIcon() {
  return (
    <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true" className="arrow-icon">
      <path d="M3 8h9.5M8.5 4l4 4-4 4" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

/** Counts up from 0 to a real number from the API (GSAP). `onView` waits until it scrolls into view. Static under reduced motion. */
export function CountUp({
  value,
  format = num,
  onView = false,
}: {
  value?: number | null;
  format?: (x?: number | null) => string;
  onView?: boolean;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const [shown, setShown] = useState<number | null>(null);
  useGSAP(
    () => {
      if (value === undefined || value === null || !ref.current) return;
      const mm = gsap.matchMedia();
      mm.add(MOTION_OK, () => {
        const o = { v: 0 };
        setShown(0);
        gsap.to(o, {
          v: value,
          duration: 0.9,
          ease: "expo.out",
          onUpdate: () => setShown(Number.isInteger(value) ? Math.round(o.v) : o.v),
          onComplete: () => setShown(value),
          scrollTrigger: onView ? { trigger: ref.current, start: "top 92%", once: true } : undefined,
        });
        return () => setShown(null);
      });
    },
    { dependencies: [value, onView], revertOnUpdate: true },
  );
  return <span ref={ref}>{format(shown ?? value)}</span>;
}

/** Keeps a closing element mounted for its exit animation. */
export function usePresence(open: boolean, exitMs = 200): { mounted: boolean; closing: boolean } {
  const [mounted, setMounted] = useState(open);
  useEffect(() => {
    if (open) {
      setMounted(true);
      return;
    }
    if (!mounted) return;
    const t = setTimeout(() => setMounted(false), reducedMotion() ? 0 : exitMs);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);
  return { mounted: open || mounted, closing: !open && mounted };
}

export function Metric({ label, value, note, hero }: { label: string; value: ReactNode; note?: ReactNode; hero?: boolean }) {
  return (
    <div className={`metric ${hero ? "metric-hero" : ""}`}>
      <dt>{label}</dt>
      <dd>
        <span className="metric-value">{value}</span>
        {note && <span className="metric-note">{note}</span>}
      </dd>
    </div>
  );
}

/** Only http(s) links from backend data are rendered as anchors. */
export function safeUrl(url?: string): string | undefined {
  if (!url) return undefined;
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:" ? url : undefined;
  } catch {
    return undefined;
  }
}
