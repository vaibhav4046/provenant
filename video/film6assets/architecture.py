# Beat 5 architecture animation (SCRIPT_V6), 16 s, 1920x1080 and 1080x1920. HTML + GSAP; one paused timeline (window.__tl); render.mjs steps it.
# Brand marks used: HydraDB, OpenSanctions, Claude, OpenAI, GitHub Copilot (video/logos/, unchanged). SelfGraph has no logo file: shown as a text wordmark.
import json, sys
from common import *

# facts shown on screen are checked against their sources
sl = json.load(open(ROOT / "artifacts/sanctions_load_report.json", encoding="utf-8"))
assert sl["entities_in_hydradb"] == 74541
for f in ("hydradb.svg", "opensanctions-white.svg", "claude.svg", "openai.svg", "githubcopilot-white.svg"):
    assert (HERE / "assets/logos" / f).read_bytes() == (ROOT / "video/logos" / f).read_bytes(), f   # logos copied unchanged
payee = (ROOT / "video/capture/live_cli/task_payee.public.jsonl").read_text(encoding="utf-8")
for s in ("Farah Exchange", "US OFAC SDN List"):
    assert s in payee, s

CSS = """
#root { background: #070A10; }
canvas, #g, #ui, #chat { position: absolute; left: 0; top: 0; }
#g { width: 100%; height: 100%; overflow: visible; }
#g text { font-family: "Geist", sans-serif; font-weight: 700; fill: #F5F5F0; paint-order: stroke; stroke: #070A10; stroke-width: 14px; stroke-linejoin: round; }
#g text.date { font-family: "JB", monospace; font-weight: 500; fill: #93C5FD; font-size: 36px; }
#g text.nl { font-size: 38px; }
#ui > *, #chat > * { position: absolute; }
.kick { display: flex; align-items: center; gap: 22px; padding: 14px 40px 14px 16px; border-radius: 999px; background: #0F1626; border: 2px solid rgba(245,245,240,0.16); font-size: 52px; font-weight: 700; letter-spacing: -0.03em; white-space: nowrap; opacity: 0; }
.kick b { width: 72px; height: 72px; border-radius: 50%; background: #3B82F6; display: grid; place-items: center; font-size: 44px; font-weight: 900; }
.chip { border-radius: 22px; font-weight: 700; white-space: nowrap; display: flex; align-items: center; justify-content: center; }
.q { padding: 0 40px; height: 84px; background: #F5F5F0; color: #070A10; font-size: 42px; letter-spacing: -0.02em; border-radius: 999px; opacity: 0; }
.ev { width: 112px; height: 64px; background: #3B82F6; color: #F5F5F0; font: 700 40px "JB", monospace; opacity: 0; }
.bubble { background: #111A2C; border: 3px solid rgba(245,245,240,0.28); border-radius: 44px; opacity: 0; }
.bubble i { position: absolute; display: block; background: rgba(245,245,240,0.34); height: 24px; border-radius: 999px; transform-origin: left center; transform: scaleX(0); }
.slot { position: absolute; width: 112px; height: 64px; }
.hosts { display: flex; gap: 26px; align-items: center; opacity: 0; }
.hosts img { width: 76px; height: 76px; display: block; }
.cap { font-size: 46px; font-weight: 700; letter-spacing: -0.025em; opacity: 0; white-space: nowrap; text-align: center; }
.tk { width: 46px; height: 46px; border-radius: 50%; display: grid; place-items: center; opacity: 0; }
.tk svg { width: 28px; height: 28px; }
.pillr { padding: 0 34px; height: 76px; background: #DC2626; color: #F5F5F0; font-size: 42px; border-radius: 999px; opacity: 0; letter-spacing: -0.01em; }
.sg { padding: 0 44px; height: 112px; background: #F5F5F0; color: #070A10; font-size: 70px; font-weight: 900; letter-spacing: -0.04em; border-radius: 999px; opacity: 0; }
.small { font-size: 42px; font-weight: 500; opacity: 0; white-space: nowrap; color: #C9CEDA; }
.hdb { display: flex; align-items: center; gap: 22px; font-size: 70px; font-weight: 900; letter-spacing: -0.04em; opacity: 0; white-space: nowrap; }
.hdb img { width: 112px; height: 112px; border-radius: 14px; display: block; }
.rule { height: 112px; padding: 0 48px; border-radius: 999px; font-size: 54px; font-weight: 700; letter-spacing: -0.025em; background: #1A2236; color: #F5F5F0; border: 3px solid rgba(245,245,240,0.3); opacity: 0; position: absolute; overflow: hidden; }
.rule span { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; white-space: nowrap; }
.osrow { display: flex; align-items: center; gap: 22px; font-size: 40px; font-weight: 500; color: #C9CEDA; opacity: 0; white-space: nowrap; }
.osrow img { height: 52px; display: block; }
.stop { background: #F59E0B; color: #070A10; border-radius: 64px; display: grid; place-items: center; font-weight: 900; letter-spacing: -0.05em; opacity: 0; }
.person { opacity: 0; }
.blk { height: 100px; border-radius: 22px; border: 4px solid #3B82F6; background: #0F1A33; display: grid; place-items: center; font: 500 38px "JB", monospace; color: #F5F5F0; opacity: 0; }
.lnk { height: 6px; background: #3B82F6; border-radius: 3px; transform-origin: left center; transform: scaleX(0); }
"""

BODY = '<canvas id="dots"></canvas><svg id="g" xmlns="http://www.w3.org/2000/svg"></svg><div id="chat"></div><div id="ui"></div>'

JS = r"""
const W = +host.dataset.width, H = +host.dataset.height, NS = "http://www.w3.org/2000/svg";
const L = {
  g: { kick: [80, 56], q: [80, 160], hl: 0 },
  // graph nodes: [x, y, label, kind, r, label dx, dy]
  nodes: [[860, 540, "Farah Exchange", "org", 40, 0, 84], [500, 380, "Person", "person", 28, 0, -50], [470, 690, "Bank", "org", 28, 0, 66], [760, 330, "Place", "org", 28, 0, -50], [1160, 420, "Court", "org", 28, 0, -50],
          [1120, 700, "Company", "org", 28, 0, 66], [290, 540, null, "x", 18], [700, 780, null, "x", 18], [900, 810, null, "x", 18], [1050, 800, null, "x", 18], [1215, 590, null, "x", 18], [1010, 300, null, "x", 18]],
  edges: [[1, 0, "2024-03", .5], [0, 4, "2025-11", .5], [2, 0, "2023-07", .32], [0, 5, "2025-02", .8], [1, 3], [3, 4], [2, 6], [1, 6], [0, 7], [7, 8], [8, 9], [9, 5], [4, 10], [5, 10], [3, 11], [11, 4], [0, 3]],
  path: [1, 0, 4], qchip: [80, 150, 760], logos: [1325, 300], sgw: 520,
  hosts: [1320, 250], bub: [1320, 340, 540, 440], capb: [1590, 806], blocked: [1190, 880], rule: [960, 190, 1100], os: [960, 330], stop: [960, 690, 560, 640, 620, 340], person: [1290, 600], chain: [420, 925, 5, 210, 48], chainLab: [80, 947],
};
if (PORTRAIT) Object.assign(L, {
  g: { kick: [70, 60], q: [70, 170] },
  nodes: L.nodes.map(([x, y, ...r]) => [110 + (x - 250) * 0.84, 440 + (y - 300) * 1.25, ...r]),
  qchip: [70, 170, 760], logos: [540, 1330], sgw: 520,
  hosts: [540, 1200], bub: [90, 1290, 900, 400], capb: [540, 1712], blocked: [215, 1800], rule: [540, 330, 960], os: [540, 460], stop: [540, 860, 520, 330, 840, 360], person: [800, 840], chain: [72, 1640, 4, 205, 40], chainLab: [72, 1560],
});
const N = L.nodes.map(([x, y]) => [x, y]);
const el = (tag, attrs, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); (parent || svg).appendChild(e); return e; };
const svg = document.getElementById("g"); svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
const ui = document.getElementById("ui"), chat = document.getElementById("chat");
const box = (parent, cls, css, html) => { const d = document.createElement("div"); d.className = cls; Object.assign(d.style, css); d.innerHTML = html || ""; parent.appendChild(d); return d; };
const BL = "#3B82F6", OW = "#F5F5F0", NV = "#070A10", AM = "#F59E0B";

// ---------- stage kickers ----------
const STAGES = ["documents", "SelfGraph builds a graph", "Provenant numbers the evidence", "Provenant checks each citation", "Rules, then a person"];
const kicks = STAGES.map((s, i) => box(ui, "kick", { left: L.g.kick[0] + "px", top: L.g.kick[1] + "px" }, `<b>${i + 1}</b>${s}`));
const T0 = [0.15, 3.0, 6.0, 9.0, 12.0];
kicks.forEach((k, i) => {
  tl.fromTo(k, { opacity: 0, y: 26 }, { opacity: 1, y: 0, duration: 0.34, ease: "power3.out" }, T0[i]);
  if (i < 4) tl.to(k, { opacity: 0, y: -22, duration: 0.2, ease: "power2.in" }, T0[i + 1] - 0.22);
});

// ---------- dots (canvas): drift, then pull into clusters ----------
const cv = document.getElementById("dots"); cv.width = W; cv.height = H; const cx = cv.getContext("2d");
let seed = 11; const rnd = () => { seed |= 0; seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const R = (a, b) => a + (b - a) * rnd();
const NDOT = 270, dots = [];
for (let i = 0; i < NDOT; i++) {
  const linked = i < 156, k = linked ? i % N.length : -1;
  dots.push({ bx: R(30, W - 30), by: R(30, H - 30), ax: R(30, 110), ay: R(30, 110), wx: R(0.35, 0.9), wy: R(0.35, 0.9), px: R(0, 6.28), py: R(0, 6.28),
    w2: R(1.1, 2.0), a2: R(8, 30), k, ang: R(0, 6.28), rad: R(36, 92), spin: R(-0.5, 0.5) * (rnd() < .5 ? 1 : -1), dl: R(0, 1.1), r: R(4.5, 8.5), al: R(0.55, 0.95) });
}
const ss = (x) => { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); };
const Pdot = { t: 0 };
function drawDots() {
  const t = Pdot.t; cx.clearRect(0, 0, W, H);
  const dimAll = 1 - 0.78 * ss((t - 12.0) / 0.5);          // phase 5: everything steps back
  const dim3 = 1 - 0.45 * ss((t - 6.0) / 0.6);              // linked dots calm down once the chat opens
  for (const d of dots) {
    const dx = d.bx + d.ax * Math.sin(d.wx * t + d.px) + d.a2 * Math.sin(d.w2 * t * 1.7 + d.py), dy = d.by + d.ay * Math.sin(d.wy * t + d.py) + d.a2 * Math.cos(d.w2 * t * 1.3 + d.px);
    let x = dx, y = dy, a = d.al;
    if (d.k >= 0) {
      const s = ss((t - 3.0 - d.dl) / 1.5), n = N[d.k], an = d.ang + d.spin * t, rr = d.rad * (0.85 + 0.15 * Math.sin(t * 1.5 + d.px));
      x = dx + (n[0] + Math.cos(an) * rr - dx) * s; y = dy + (n[1] + Math.sin(an) * rr * 0.8 - dy) * s;
      a *= dim3 * (1 - 0.35 * s);
    } else a *= 1 - 0.8 * ss((t - 3.2) / 1.6);              // documents that stay unlinked fade back
    cx.globalAlpha = a * dimAll; cx.fillStyle = OW; cx.beginPath(); cx.arc(x, y, d.r, 0, 6.2832); cx.fill();
  }
}
tl.fromTo(Pdot, { t: 0 }, { t: 16, duration: 16, ease: "none", onUpdate: drawDots }, 0);

// ---------- graph: edges, nodes, labels ----------
const gEdges = L.edges.map(([a, b, date, tt], i) => {
  const [x1, y1] = N[a], [x2, y2] = N[b], len = Math.hypot(x2 - x1, y2 - y1);
  const ln = el("line", { x1, y1, x2, y2, stroke: "rgba(245,245,240,0.42)", "stroke-width": 3.5, "stroke-linecap": "round", "stroke-dasharray": len, "stroke-dashoffset": len });
  let dt = null; if (date) { const f = tt || .5; dt = el("text", { class: "date", x: x1 + (x2 - x1) * f, y: y1 + (y2 - y1) * f + 12, "text-anchor": "middle", opacity: 0 }); dt.textContent = date; }
  return { ln, dt, len, a, b };
});
const gNodes = L.nodes.map(([x, y, label, kind, r, dx, dy], i) => {
  const col = kind === "person" ? OW : BL;
  const c = el("circle", { cx: x, cy: y, r: 0, fill: NV, stroke: col, "stroke-width": 7 });
  let tx = null; if (label) { tx = el("text", { class: "nl", x: x + dx, y: y + dy + 12, "text-anchor": "middle", opacity: 0 }); tx.textContent = label; }
  return { c, tx, r, x, y };
});
gNodes.forEach((n, i) => {
  const t = 3.35 + (i % 6) * 0.13 + Math.floor(i / 6) * 0.2;
  tl.to(n.c, { attr: { r: n.r }, duration: 0.45, ease: "back.out(2.6)" }, t);
  if (n.tx) tl.to(n.tx, { opacity: 1, duration: 0.3 }, t + 0.25);
});
gEdges.forEach((e, i) => {
  tl.to(e.ln, { strokeDashoffset: 0, duration: 0.8, ease: "power2.inOut" }, 4.15 + (i % 8) * 0.1);
  if (e.dt) tl.to(e.dt, { opacity: 1, duration: 0.35 }, 5.0 + i * 0.12);
});

// ---------- step 2: SelfGraph -> HydraDB (logo) ----------
const lg = L.logos, lx = PORTRAIT ? lg[0] : lg[0] + 270, ly = lg[1];
const sg = box(ui, "chip sg", { left: lx - 260 + "px", top: ly + "px", width: "520px" }, "SelfGraph");
const bt = box(ui, "small", { left: lx - 260 + "px", top: ly + 132 + "px", width: "520px", textAlign: "center" }, "builds the graph in");
const hd = box(ui, "hdb", { left: lx - 260 + "px", top: ly + 200 + "px", width: "520px", justifyContent: "center" }, '<img src="assets/logos/hydradb.svg" alt="HydraDB"><span>HydraDB</span>');
slam(sg, 3.25, { from: 700, blur: 70, dur: 0.38 }); up(bt, 3.85, 18); tl.fromTo(hd, { opacity: 0, scale: 0.5 }, { opacity: 1, scale: 1, duration: 0.45, ease: "back.out(2)" }, 4.15);
[sg, bt, hd].forEach((e) => tl.to(e, { opacity: 0, x: 60, duration: 0.25, ease: "power2.in" }, 5.85));

// ---------- step 3: question, path, evidence chips, chat ----------
const q = L.qchip;
const qc = box(ui, "chip q", { left: q[0] + "px", top: q[1] + "px" }, "Is Farah Exchange safe to pay?");
slam(qc, 6.1, { from: -900, blur: 80, dur: 0.4 });
const hostsEl = box(chat, "hosts", { left: (PORTRAIT ? L.hosts[0] - 150 : L.hosts[0]) + "px", top: L.hosts[1] + "px" },
  '<img src="assets/logos/claude.svg" alt="Claude"><img src="assets/logos/openai.svg" alt="OpenAI"><img src="assets/logos/githubcopilot-white.svg" alt="GitHub Copilot">');
const [bx, by, bw, bh] = L.bub;
const bub = box(chat, "bubble", { left: bx + "px", top: by + "px", width: bw + "px", height: bh + "px" });
const capb = box(chat, "cap", { left: L.capb[0] - 300 + "px", top: L.capb[1] + "px", width: "600px" }, "your AI writes the answer");
tl.fromTo(hostsEl, { opacity: 0, y: -20 }, { opacity: 1, y: 0, duration: 0.35, ease: "power3.out" }, 6.2);
tl.fromTo(bub, { opacity: 0, scale: 0.6, transformOrigin: "0% 50%" }, { opacity: 1, scale: 1, duration: 0.5, ease: "back.out(1.8)" }, 6.35);
up(capb, 6.7, 20);
const rowY = (i) => by + 38 + i * 96, slotX = bx + 38, barX = slotX + 112 + 22, barW = [0.78, 0.62, 0.7, 0.5].map((f) => (bw - 76 - 134) * f);
const slots = [0, 1, 2, 3].map((i) => box(chat, "slot", { left: slotX + "px", top: rowY(i) + "px" }));
const bars = [0, 1, 2, 3].map((i) => { const b = document.createElement("i"); Object.assign(b.style, { left: barX + "px", top: rowY(i) + 20 + "px", width: barW[i] + "px" }); chat.appendChild(b); return b; });
// the walk: Q -> first node, then along the path in blue
const [p0, p1, p2] = L.path.map((i) => N[i]);
const qcx = q[0] + 380, qcy = q[1] + 84;
const hlq = el("line", { x1: q[0] + 200, y1: qcy, x2: p0[0], y2: p0[1], stroke: BL, "stroke-width": 9, "stroke-linecap": "round", "stroke-dasharray": 2000, "stroke-dashoffset": 2000 });
const segs = [[p0, p1], [p1, p2]].map(([a, b]) => { const len = Math.hypot(b[0] - a[0], b[1] - a[1]); return el("line", { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: BL, "stroke-width": 9, "stroke-linecap": "round", "stroke-dasharray": len, "stroke-dashoffset": len }); });
const lens = [0, 1].map((i) => segs[i].getAttribute("stroke-dasharray"));
tl.to(hlq, { strokeDashoffset: 2000 - Math.hypot(p0[0] - (q[0] + 200), p0[1] - qcy) , duration: 0.4, ease: "power2.inOut" }, 6.55);
const PT = [6.85, 7.3, 7.75];   // times the walk reaches path[0], path[1], path[2]
tl.to(segs[0], { strokeDashoffset: 0, duration: 0.45, ease: "power2.inOut" }, PT[0]);
tl.to(segs[1], { strokeDashoffset: 0, duration: 0.45, ease: "power2.inOut" }, PT[1]);
L.path.forEach((ni, k) => {
  const g = gNodes[ni];
  tl.to(g.c, { attr: { stroke: BL, r: g.r + 9, "stroke-width": 11 }, duration: 0.25, ease: "back.out(3)" }, PT[k]);
  if (g.tx) tl.to(g.tx, { fill: "#93C5FD", duration: 0.2 }, PT[k]);
});
svg.querySelectorAll("text").forEach((t) => svg.appendChild(t));   // labels and dates stay above the blue path
// evidence chips: pop on the path, fly right (horizontal blur), land in the chat
const evs = [0, 1, 2].map((k) => {
  const [px, py] = N[L.path[k]], off = [[0, 84], [0, -92], [0, 84]][k], sx0 = px - 56 + off[0], sy0 = py - 32 + off[1];
  const e = box(ui, "chip ev", { left: sx0 + "px", top: sy0 + "px" }, `[${k + 1}]`);
  const g = blurFx(e), dx = slotX - sx0, dy = rowY(k) - sy0, t0 = PT[k] + 0.12, tf = t0 + 0.42;
  tl.fromTo(e, { opacity: 0, scale: 0 }, { opacity: 1, scale: 1, duration: 0.32, ease: "back.out(2.6)" }, t0);
  tl.to(e, { x: dx, y: dy, duration: 0.62, ease: "power3.inOut" }, tf);
  tl.fromTo(g, { attr: { stdDeviation: "0 0" } }, { attr: { stdDeviation: "34 0" }, duration: 0.28, ease: "power2.in" }, tf);
  tl.to(g, { attr: { stdDeviation: "0 0" }, duration: 0.3, ease: "power3.out" }, tf + 0.32);
  tl.set(e, { filter: "none" }, tf + 0.7);
  tl.to(bars[k], { scaleX: 1, duration: 0.5, ease: "power3.out" }, tf + 0.55);
  return e;
});
// the evidence chips live in #ui; the chat group fades with them in step 5, so give them the same z-order and dim target
// ---------- step 4: citation check ----------
const GRN = "#16A34A", RED = "#DC2626";
const tick = (cx0, cy0, ok) => {
  const d = box(chat, "tk", { left: cx0 + "px", top: cy0 + "px", background: ok ? "#22C55E" : RED, border: "4px solid #111A2C" },
    ok ? '<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="4.5" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>' : '<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="4.5" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>');
  return d;
};
[0, 1, 2].forEach((k) => {
  const t = 9.25 + k * 0.42, tk = tick(slotX + 112 - 26, rowY(k) - 20, true);
  tl.to(evs[k], { backgroundColor: GRN, duration: 0.2 }, t);
  tl.fromTo(tk, { opacity: 0, scale: 0 }, { opacity: 1, scale: 1, duration: 0.35, ease: "back.out(3)" }, t);
  tl.fromTo(evs[k], { scale: 1 }, { scale: 1.12, duration: 0.15, yoyo: true, repeat: 1, ease: "power2.out" }, t);
});
const e9 = box(chat, "chip ev", { left: slotX + "px", top: rowY(3) + "px" }, "[9]");
const tk9 = tick(slotX + 112 - 26, rowY(3) - 20, false);
tl.fromTo(e9, { opacity: 0, scale: 0 }, { opacity: 1, scale: 1, duration: 0.35, ease: "back.out(2.4)" }, 10.55);
tl.to(bars[3], { scaleX: 1, duration: 0.45, ease: "power3.out" }, 10.85);
tl.to(e9, { backgroundColor: RED, duration: 0.15 }, 11.25);
tl.fromTo(tk9, { opacity: 0, scale: 0 }, { opacity: 1, scale: 1, duration: 0.35, ease: "back.out(3)" }, 11.25);
tl.fromTo(e9, { x: 0 }, { x: 0, keyframes: { x: [0, -14, 14, -9, 9, 0] }, duration: 0.4, ease: "none" }, 11.3);
tl.to(bars[3], { backgroundColor: "rgba(220,38,38,0.8)", duration: 0.2 }, 11.3);
const bl = box(chat, "chip pillr", { left: L.blocked[0] + "px", top: L.blocked[1] + "px" }, "[9] blocked: not in the evidence");
slam(bl, 11.35, { from: 500, blur: 60, dur: 0.36 });

// ---------- step 5: rule, STOP, person, audit log ----------
tl.to(["#g", "#dots"], { opacity: 0.14, duration: 0.45, ease: "power2.out" }, 12.0);
tl.to([chat, ...evs], { opacity: 0.07, duration: 0.45, ease: "power2.out" }, 12.0);
tl.to([qc], { opacity: 0, duration: 0.2 }, 11.95);
const [rx, ry, rw] = L.rule;
const rule = box(ui, "rule", { left: rx - rw / 2 + "px", top: ry + "px", width: rw + "px" }, '<span class="a">Rule: sanctions name match</span><span class="b" style="opacity:0">Rule hit: sanctions name match</span>');
const osr = box(ui, "osrow", { left: L.os[0] - 520 + "px", top: L.os[1] + "px", width: "1040px", justifyContent: "center" }, 'checked against <img src="assets/logos/opensanctions-white.svg" alt="OpenSanctions">');
tl.fromTo(rule, { opacity: 0, y: -40, scale: 0.9 }, { opacity: 1, y: 0, scale: 1, duration: 0.45, ease: "back.out(1.8)" }, 12.15);
up(osr, 12.45, 18);
tl.to(rule, { backgroundColor: AM, color: NV, borderColor: AM, duration: 0.25 }, 12.95);
tl.to(rule.querySelector(".a"), { opacity: 0, duration: 0.12 }, 12.95);
tl.to(rule.querySelector(".b"), { opacity: 1, duration: 0.12 }, 12.99);
tl.fromTo(rule, { scale: 1 }, { scale: 1.06, duration: 0.15, yoyo: true, repeat: 1, ease: "power2.out" }, 12.95);
// Farah Exchange node turns amber in the dimmed graph
tl.to(gNodes[0].c, { attr: { stroke: AM, r: 52, "stroke-width": 12 }, duration: 0.3, ease: "back.out(3)" }, 12.95);
const [sx, sy, ss1, sx2, sy2, ss2] = L.stop;
const stop = box(ui, "chip stop", { left: sx - ss1 / 2 + "px", top: sy - ss1 / 2 + "px", width: ss1 + "px", height: ss1 + "px", fontSize: ss1 * 0.36 + "px" }, "STOP");
const sgf = blurFx(stop);
tl.fromTo(stop, { opacity: 0, scale: 2.4, rotation: -8 }, { opacity: 1, scale: 1, rotation: 0, duration: 0.34, ease: "back.out(1.9)" }, 13.35);
tl.fromTo(sgf, { attr: { stdDeviation: "70 0" } }, { attr: { stdDeviation: "0 0" }, duration: 0.3, ease: "power3.out" }, 13.35);
tl.set(stop, { filter: "none" }, 13.75);
tl.fromTo(stop, { x: 0 }, { keyframes: { x: [0, -16, 14, -9, 6, 0] }, duration: 0.34, ease: "none" }, 13.68);   // slam shake
tl.to(stop, { x: sx2 - sx, y: sy2 - sy, scale: ss2 / ss1, duration: 0.5, ease: "power3.inOut" }, 14.0);
// person icon signs
const [px0, py0] = L.person, pr = PORTRAIT ? 1 : 1;
const prs = box(ui, "person", { left: px0 - 180 + "px", top: py0 - 190 + "px", width: "360px", height: "380px" },
  `<svg viewBox="0 0 360 380" width="360" height="380"><circle cx="180" cy="86" r="62" fill="${OW}"/><path d="M50 250c0-62 58-98 130-98s130 36 130 98v18H50z" fill="${OW}"/>
   <rect x="40" y="258" width="280" height="108" rx="22" fill="#111A2C" stroke="${BL}" stroke-width="5"/>
   <path id="sig" d="M70 328c14-34 28-34 34-6s16 26 28-12c8-24 20-12 24 8s22 14 30-6 24-18 34 2 26 10 34-8" fill="none" stroke="${BL}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="520" stroke-dashoffset="520"/></svg>`);
const sigl = box(ui, "cap", { left: px0 - 260 + "px", top: py0 + 214 + "px", width: "520px" }, "a person signs");
tl.fromTo(prs, { opacity: 0, scale: 0.4, y: 40 }, { opacity: 1, scale: 1, y: 0, duration: 0.5, ease: "back.out(2)" }, 14.25);
tl.to(prs.querySelector("#sig"), { strokeDashoffset: 0, duration: 0.65, ease: "power1.inOut" }, 14.6);
up(sigl, 14.55, 18);
// audit log: linked blocks extend along the bottom
const [cx0, cy0, cn, cw, cg] = L.chain, hashes = ["a3f9", "7c21", "e08b", "5d64", "b1c7"];
const cl = box(ui, "cap", { left: L.chainLab[0] + "px", top: L.chainLab[1] + "px", width: "300px", textAlign: "left", fontSize: "52px" }, "audit log");
up(cl, 14.75, 16);
for (let i = 0; i < cn; i++) {
  const bxp = cx0 + i * (cw + cg), t = 14.85 + i * 0.2;
  if (i) { const lk = box(ui, "lnk", { left: bxp - cg + "px", top: cy0 + 47 + "px", width: cg + "px" }); tl.to(lk, { scaleX: 1, duration: 0.18, ease: "none" }, t - 0.16); }
  const b = box(ui, "chip blk", { left: bxp + "px", top: cy0 + "px", width: cw + "px" }, hashes[i] + "…");
  tl.fromTo(b, { opacity: 0, x: 60, scale: 0.85 }, { opacity: 1, x: 0, scale: 1, duration: 0.3, ease: "back.out(1.8)" }, t);
}
"""

if __name__ == "__main__":
    for name, w, h in SIZES:
        (HERE / f"architecture_{name}.html").write_text(page(w, h, "architecture-" + name, 16, CSS, BODY, JS, "architecture"), encoding="utf-8")
    print("ok architecture")
