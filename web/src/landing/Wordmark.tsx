import { useEffect, useRef, useState } from "react";
import { gsap } from "../motion";
import { api } from "../api";
import type { AuditVerify, Policies, Usage } from "../types";

// Hero wordmark. Solid white text; a soft lens under the pointer turns the letters into windows onto a slow
// stream of Provenant's real data (audit chain, risk rules, usage). Every token comes from the API; nothing is made up.
// Layers: .wm-ink (the real <h1> text) is masked out inside the lens, .wm-data (canvas, aria-hidden) is masked in.

type Tone = 0 | 1 | 2; // 0 muted, 1 bright (hashes, rule ids), 2 accent (event types)
type Tok = { t: string; tone: Tone };
interface Feed {
  toks: Tok[];
}

const COLORS = ["rgba(148, 163, 184, 0.92)", "rgba(245, 245, 247, 0.96)", "#60A5FA"];

interface AuditRecord {
  seq?: number;
  event_type?: string;
  record_hash?: string;
  timestamp_utc?: string;
  payload?: Record<string, unknown> & { rules?: string[]; decision?: Record<string, unknown> & { triggered_rules?: string[] } };
}

function auditTokens(ndjson: string): { toks: Tok[]; count: number } {
  const recs: AuditRecord[] = [];
  for (const line of ndjson.split("\n").slice(-80)) {
    if (!line.trim()) continue;
    try {
      recs.push(JSON.parse(line));
    } catch {
      /* skip a torn line; verify() reports chain damage elsewhere */
    }
  }
  const toks: Tok[] = [];
  for (const r of recs) {
    if (r.seq !== undefined) toks.push({ t: `#${String(r.seq).padStart(4, "0")}`, tone: 0 });
    if (r.event_type) toks.push({ t: r.event_type, tone: 2 });
    if (r.record_hash) toks.push({ t: r.record_hash, tone: 1 });
    if (r.timestamp_utc) toks.push({ t: `${r.timestamp_utc.slice(0, 19)}Z`, tone: 0 });
    const p = r.payload ?? {};
    const d = p.decision ?? {};
    for (const id of [...(p.rules ?? []), ...(d.triggered_rules ?? [])]) toks.push({ t: id, tone: 1 });
    for (const k of ["compute_tier", "risk_tier", "status", "disposition"]) {
      const v = p[k] ?? d[k];
      if (typeof v === "string") toks.push({ t: `${k}=${v}`, tone: 0 });
    }
  }
  return { toks, count: recs.length };
}

function stateTokens(v?: AuditVerify, p?: Policies, u?: Usage): Tok[] {
  const toks: Tok[] = [];
  if (v?.ok) toks.push({ t: "audit chain verified", tone: 2 }, { t: `records ${v.records}`, tone: 0 }, { t: `head ${v.head ?? "GENESIS"}`, tone: 1 });
  for (const r of [...(p?.builtin ?? []), ...(p?.custom ?? [])]) {
    toks.push({ t: r.rule_id, tone: 1 }, { t: r.severity.toLowerCase(), tone: 0 }, { t: r.title, tone: 0 });
  }
  if (u) {
    toks.push(
      { t: `calls ${u.total_calls}`, tone: 0 },
      { t: `zero_llm_token_calls ${u.zero_llm_token_calls}`, tone: 0 },
      { t: `corpus_epoch ${u.corpus_epoch}`, tone: 0 },
      { t: `policy_epoch ${u.policy_epoch}`, tone: 0 },
    );
  }
  return toks;
}

// Offline lens feed: only facts that are true in the repo itself, so the circular
// in-text animation still runs when the API is unreachable (sources in results/metrics.json,
// artifacts/ingest_report_proofgraph.json and artifacts/sanctions_load_report.json).
const OFFLINE_TOKS: Tok[] = [
  { t: "audit chain", tone: 2 }, { t: "SHA-256", tone: 1 },
  { t: "POL-001", tone: 1 }, { t: "sanctions screening", tone: 0 },
  { t: "POL-004", tone: 1 }, { t: "superseded facts", tone: 0 },
  { t: "POL-006", tone: 1 }, { t: "citation check", tone: 0 },
  { t: "21,576 entities", tone: 0 }, { t: "74,541 OpenSanctions", tone: 0 },
  { t: "Hit@4 78.8%", tone: 1 }, { t: "accuracy 57.6%", tone: 0 },
  { t: "make eval", tone: 2 }, { t: "HydraDB + SelfGraph", tone: 0 },
];

async function loadFeed(): Promise<Feed | null> {
  const [exp, ver, pol, use] = await Promise.allSettled([api.auditExport(), api.audit(), api.policies(), api.usage()]);
  const val = <T,>(r: PromiseSettledResult<T>) => (r.status === "fulfilled" ? r.value : undefined);
  const audit = auditTokens(val(exp) ?? "");
  const rest = stateTokens(val(ver), val(pol), val(use));
  const toks = [...audit.toks, ...rest];
  if (!toks.length) return { toks: OFFLINE_TOKS }; // API offline: keep the lens with repo facts
  return { toks };
}

function buildStream(toks: Tok[], w: number, h: number, dpr: number, glyphPx: number): HTMLCanvasElement {
  const fs = Math.max(6.5, Math.min(11.5, glyphPx * 0.07)); // data type scales with the letters (phone vs desktop)
  const LINE = Math.round(fs * 1.3);
  const rows = Math.ceil(h / LINE) + 2;
  const c = document.createElement("canvas");
  c.width = Math.ceil(w * dpr);
  c.height = rows * LINE * dpr;
  const g = c.getContext("2d")!;
  g.scale(dpr, dpr);
  g.font = `500 ${fs}px "JetBrains Mono", ui-monospace, monospace`;
  g.textBaseline = "middle";
  const gap = g.measureText("   ").width;
  let k = 0;
  for (let row = 0; row < rows; row++) {
    let x = -((row * 37) % (fs * 8)); // stagger row starts so columns never line up
    while (x < w) {
      const tok = toks[k++ % toks.length];
      g.fillStyle = COLORS[tok.tone];
      g.fillText(tok.t, x, row * LINE + LINE / 2);
      x += g.measureText(tok.t).width + gap;
    }
  }
  return c;
}

/** Wires pointer/sweep → CSS mask vars and paints the data canvas. Returns a cleanup. */
function startLens(h1: HTMLElement, ink: HTMLElement, canvas: HTMLCanvasElement, toks: Tok[]): () => void {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const sweeping = matchMedia("(hover: none)").matches && !reduced;
  if (matchMedia("(hover: none)").matches && reduced) return () => {}; // static: no lens at all
  const ctx = canvas.getContext("2d");
  if (!ctx) return () => {};

  let W = 0, H = 0, inkH = 0, pad = 0, R = 200, dataH = 1, dpr = 1;
  let glyph: HTMLCanvasElement | null = null, edge: HTMLCanvasElement | null = null, stream: HTMLCanvasElement | null = null;
  let off = 0, inView = true, alive = true, ticking = false, wantR = 0;
  let sweep: gsap.core.Timeline | null = null;
  const lens = { x: 0, y: 0, r: 0 }; // tweened by GSAP, read by the ticker

  async function measure() {
    await Promise.all([document.fonts.load('900 100px "Geist"'), document.fonts.load('500 12px "JetBrains Mono"')]).catch(() => {});
    if (!alive) return;
    const cs = getComputedStyle(ink);
    const text = cs.textTransform === "uppercase" ? (ink.textContent ?? "").toUpperCase() : ink.textContent ?? "";
    const cRect = canvas.getBoundingClientRect();
    const iRect = ink.getBoundingClientRect();
    const range = document.createRange();
    range.selectNodeContents(ink);
    const tr = range.getBoundingClientRect();
    W = canvas.offsetWidth;
    H = canvas.offsetHeight;
    inkH = ink.offsetHeight;
    pad = iRect.top - cRect.top;
    dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    const layer = () => {
      const c = document.createElement("canvas");
      c.width = canvas.width;
      c.height = canvas.height;
      const g = c.getContext("2d")!;
      g.scale(dpr, dpr);
      g.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
      g.letterSpacing = cs.letterSpacing === "normal" ? "0px" : cs.letterSpacing;
      g.textBaseline = "alphabetic";
      return [c, g] as const;
    };
    const [gc, gg] = layer();
    const x0 = tr.left - cRect.left;
    const y0 = tr.top - cRect.top + gg.measureText(text).fontBoundingBoxAscent; // text rect top = content-area top
    gg.fillStyle = "#fff";
    gg.fillText(text, x0, y0);
    const [ec, eg] = layer();
    eg.strokeStyle = "rgba(245, 245, 247, 0.42)";
    eg.lineWidth = 1;
    eg.strokeText(text, x0, y0);
    glyph = gc;
    edge = ec;
    stream = buildStream(toks, W, H, dpr, parseFloat(cs.fontSize));
    dataH = stream.height / dpr;
    R = Math.max(90, Math.min(220, parseFloat(cs.fontSize) * 1.05));
  }

  function paint() {
    ctx!.setTransform(1, 0, 0, 1, 0, 0);
    ctx!.clearRect(0, 0, canvas.width, canvas.height);
    if (!glyph || !edge || !stream || lens.r < 0.5) return;
    ctx!.globalCompositeOperation = "source-over";
    ctx!.fillStyle = "rgba(59, 130, 246, 0.07)";
    ctx!.fillRect(0, 0, canvas.width, canvas.height);
    const o = off % dataH;
    ctx!.drawImage(stream, 0, Math.round(-o * dpr));
    ctx!.drawImage(stream, 0, Math.round((dataH - o) * dpr));
    ctx!.globalCompositeOperation = "destination-in";
    ctx!.drawImage(glyph, 0, 0);
    ctx!.globalCompositeOperation = "source-over";
    ctx!.drawImage(edge, 0, 0);
  }

  function apply() {
    h1.style.setProperty("--lx", `${lens.x.toFixed(1)}px`);
    h1.style.setProperty("--ly", `${lens.y.toFixed(1)}px`);
    h1.style.setProperty("--cly", `${(lens.y + pad).toFixed(1)}px`);
    h1.style.setProperty("--lr", `${lens.r.toFixed(1)}px`);
    canvas.style.visibility = lens.r > 0.5 ? "visible" : "hidden"; // no idle layer to composite
    paint();
  }

  // One ticker callback paints while the lens is open; it unhooks itself once the lens has closed.
  const tick = (_time: number, deltaMs: number) => {
    if (!reduced) off += Math.min(64, deltaMs) * 0.016; // ~16 px/s upward drift
    apply();
    if (!sweep && wantR === 0 && lens.r < 0.5) {
      lens.r = 0;
      apply();
      stopTicker();
    }
  };
  const startTicker = () => {
    if (ticking || !alive || reduced) return;
    ticking = true;
    gsap.ticker.add(tick);
  };
  const stopTicker = () => {
    if (!ticking) return;
    ticking = false;
    gsap.ticker.remove(tick);
  };

  const dur = reduced ? 0 : 0.32;
  let xTo!: gsap.QuickToFunc, yTo!: gsap.QuickToFunc, rTo!: gsap.QuickToFunc;
  const ctxG = gsap.context(() => {
    xTo = gsap.quickTo(lens, "x", { duration: dur, ease: "power3.out" });
    yTo = gsap.quickTo(lens, "y", { duration: dur, ease: "power3.out" });
    rTo = gsap.quickTo(lens, "r", { duration: reduced ? 0 : 0.45, ease: "power2.out" });
  });

  const onMove = (e: PointerEvent) => {
    if (e.pointerType === "touch" || !glyph) return;
    if (sweep && !sweeping) {
      sweep.kill(); // the visitor took over from the one-time intro pass
      sweep = null;
    }
    const r = ink.getBoundingClientRect();
    const x = e.clientX - r.left;
    const y = e.clientY - r.top;
    if (lens.r < 0.5) {
      lens.x = x; // grow from the pointer instead of sliding in from a corner
      lens.y = y;
    }
    xTo(x);
    yTo(y);
    wantR = R;
    rTo(R);
    if (reduced) apply();
    else startTicker();
  };
  const onLeave = () => {
    wantR = 0;
    rTo(0);
    if (reduced) apply();
  };
  h1.addEventListener("pointermove", onMove);
  h1.addEventListener("pointerleave", onLeave);

  const io = new IntersectionObserver(([e]) => {
    inView = e.isIntersecting;
    if (!sweep) return;
    if (inView) {
      sweep.resume();
      startTicker();
    } else {
      sweep.pause();
      stopTicker();
    }
  });
  io.observe(h1);

  let resizeRaf = 0;
  const ro = new ResizeObserver(() => {
    cancelAnimationFrame(resizeRaf);
    resizeRaf = requestAnimationFrame(() => measure().then(paint));
  });
  ro.observe(ink);

  // Touch: a slow Lissajous sweep (two yoyo tweens with different periods) once the entrance has settled.
  const sweepTimer = sweeping
    ? window.setTimeout(() => {
        ctxG.add(() => {
          lens.x = W * 0.08;
          lens.y = inkH * 0.5;
          sweep = gsap
            .timeline()
            .to(lens, { r: R * 0.8, duration: 0.6, ease: "power2.out" }, 0)
            .to(lens, { x: W * 0.92, duration: 7.5, ease: "sine.inOut", repeat: -1, yoyo: true }, 0)
            .to(lens, { y: inkH * 0.22, duration: 2.2, ease: "sine.inOut", repeat: -1, yoyo: true }, 0);
        });
        if (inView) startTicker();
        else sweep?.pause();
      }, 1300)
    : 0;

  // Pointer devices: one slow pass across the name after the entrance, so the lens is discovered, then it hands over.
  const introTimer =
    !sweeping && !reduced
      ? window.setTimeout(() => {
          if (!inView || lens.r > 0.5 || wantR > 0) return;
          ctxG.add(() => {
            lens.x = W * 0.1;
            lens.y = inkH * 0.55;
            sweep = gsap
              .timeline({ onComplete: () => (sweep = null) })
              .to(lens, { r: R * 0.8, duration: 0.5, ease: "power2.out" }, 0)
              .to(lens, { x: W * 0.9, duration: 2.6, ease: "sine.inOut" }, 0)
              .to(lens, { y: inkH * 0.4, duration: 1.3, ease: "sine.inOut", yoyo: true, repeat: 1 }, 0)
              .to(lens, { r: 0, duration: 0.6, ease: "power2.in" }, 2);
          });
          startTicker();
        }, 1700)
      : 0;

  return () => {
    alive = false;
    clearTimeout(introTimer);
    stopTicker();
    cancelAnimationFrame(resizeRaf);
    clearTimeout(sweepTimer);
    io.disconnect();
    ro.disconnect();
    ctxG.revert();
    h1.removeEventListener("pointermove", onMove);
    h1.removeEventListener("pointerleave", onLeave);
  };
}

export function Wordmark() {
  const h1 = useRef<HTMLHeadingElement>(null);
  const ink = useRef<HTMLSpanElement>(null);
  const cv = useRef<HTMLCanvasElement>(null);
  const [feed, setFeed] = useState<Feed | null>(null);

  useEffect(() => {
    let live = true;
    loadFeed().then((f) => live && setFeed(f));
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    if (!feed || !h1.current || !ink.current || !cv.current) return;
    return startLens(h1.current, ink.current, cv.current, feed.toks);
  }, [feed]);

  return (
    <div className="wm-wrap">
      <h1 id="hero-title" ref={h1} className={`wordmark ${feed ? "has-lens" : ""}`}>
        <span ref={ink} className="wm-ink">
          Provenant
        </span>
        <canvas ref={cv} className="wm-data" aria-hidden="true" />
      </h1>
    </div>
  );
}
