# Builds the v5 launch reel (SCRIPT_V5.md) as film5 (1920x1080) and film5-v (1080x1920) from one template.
# Every number on screen is read from its source file and the build stops (assert) if it differs from the script.
# Cut times come from audio/narration_v5_alignment.json (node gen-narration-v5.mjs). Run: .venv python build-film5.py
import json, shutil
from pathlib import Path

V = Path(__file__).parent
ROOT = V.parent
DUR = 38.0

# --- numbers, from the sources named in SCRIPT_V5.md ------------------------------------------------------------
sc = json.load(open(ROOT / "results/brutal/scorecard.json", encoding="utf-8"))
mt = json.load(open(ROOT / "results/metrics.json", encoding="utf-8"))
sl = json.load(open(ROOT / "artifacts/sanctions_load_report.json", encoding="utf-8"))
payee = (V / "capture/live_cli/task_payee.public.jsonl").read_text(encoding="utf-8")
plain = {k: sc[f"plain_{k}"] for k in ("sonnet", "opus", "fable")}
frac = lambda s: tuple(int(x) for x in s.split("/"))

assert all(m["answered"] == 60 for m in plain.values()); Q = "60"
halts = {k: frac(m["halted_when_required"]) for k, m in plain.items()}
assert halts == {"sonnet": (1, 10), "opus": (1, 10), "fable": (2, 10)}, halts
PLAIN_STOP = "1 of 10"                           # Sonnet and Opus; Fable 2 is named on the small line
assert all(m["machine_verified_citations"] == 0 for m in plain.values()); PLAIN_CIT = "0 of 60"
assert sl["entities_in_hydradb"] == 74541; RECORDS = f'{sl["entities_in_hydradb"]:,}'
for s in ("Farah Exchange", "exact alias hit", "US OFAC SDN List", "score 1.0"):
    assert s in payee, s
hk = sc["haiku_provenant"]
assert frac(hk["halted_when_required"]) == (8, 10); PV_STOP = "8 of 10"
assert hk["machine_verified_citations"] == 60; PV_CIT = "60 of 60"
rag = mt["comparisons"]["test_2356_sample500_seed42"]["provenant_hydradb_vs_vector_rag"]["official"]
pts = lambda x: f"{x * 100:+.1f}"
RAG = f'{pts(rag["delta"])} points against vector RAG (95% CI {pts(rag["ci_low"])} to {pts(rag["ci_high"])})'
assert RAG == "+7.0 points against vector RAG (95% CI +2.6 to +11.4)", RAG
SMALL_STOP = f'times a plain model stopped for a person · Sonnet {halts["sonnet"][0]} · Opus {halts["opus"][0]} · Fable {halts["fable"][0]}'

# --- word times --------------------------------------------------------------------------------------------------
a = json.load(open(V / "audio/narration_v5_alignment.json", encoding="utf-8"))
words, cur = [], None
for c, s in zip(a["characters"], a["character_start_times_seconds"]):
    if c.isspace():
        if cur: words.append(cur)
        cur = None; continue
    if not cur: cur = [c, s]
    else: cur[0] += c
if cur: words.append(cur)
def at(word, nth=1):
    for w, s in words:
        if w.strip(".,?!").lower() == word.lower():
            nth -= 1
            if nth == 0: return round(s, 2)
    raise KeyError(word)

T = dict(
    q=at("Can"), n60=at("sixty") - 0.05, sub60=at("analyst"), k1=at("When"), n1=at("one") - 0.04, s1=at("ten", 1),
    n0=at("none") - 0.05, s0=at("their"), pv=at("Provenant", 1) - 0.12, cf=at("checks"), rec0=at("Seventy-four") - 0.05,
    rec1=at("records") - 0.05, card=at("name") - 0.25, stop=at("Stop") - 0.03, person=at("person", 2) - 0.2,
    k8=at("With") - 0.05, n8=at("eight") - 0.04, n6060=at("sixty", 2) - 0.05, rag=at("citations", 2), end=at("Provenant", 3) - 0.1,
    tag=at("Check"), code=at("decide") + 0.35,
)
CUTS = [0, T["q"] - 0.04, T["n60"] - 1.55, T["k1"] - 0.15, T["n0"] - 0.35, T["pv"], T["rec0"] - 0.12, T["card"], T["stop"], T["person"], T["k8"], T["n6060"] - 0.35, T["end"], DUR]
assert CUTS == sorted(CUTS), CUTS
CLICKS = [T["n60"], T["n1"], T["n0"], T["rec1"], T["n8"], T["n6060"]]   # one per arriving large number
HIT = T["stop"]

MARK = '<svg class="mk" viewBox="0 0 24 24" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="6" cy="6" r="2.4"/><circle cx="18" cy="9" r="2.4"/><circle cx="9" cy="18" r="2.4"/><path d="M8.2 6.8l7.6 1.6M7 8.2l1.4 7.5M16.4 10.8l-5.6 5.6"/></g><circle cx="18" cy="9" r="1.2" fill="#3B82F6"/></svg>'

SCENES = [  # id, field class, inner html (one idea each)
    ("s1", "ow", '<div class="say"><span>Your</span> <span>AI</span> <span>gave</span> <span>you</span> <span>an</span> <span>answer.</span></div><i class="shp dot b"></i><i class="shp sq a"></i>'),
    ("s2", "bl", '<div class="huge mb" id="t-prove">Can you<br>prove it?</div><i class="shp ring w"></i>'),
    ("s3", "ow", f'<div class="kick">We asked plain AI models</div><div class="num mb" id="t-60"><span class="n">{Q}</span></div><div class="sub" id="u-60">analyst questions</div><i class="shp pill b"></i>'),
    ("s4", "nv", f'<div class="kick" id="k-1">When an answer needed a person</div><div class="num mb" id="t-1"><span class="n">{PLAIN_STOP.split(" ")[0]}</span><span class="of">of {PLAIN_STOP.split(" ")[2]}</span></div><div class="sub" id="u-1">{SMALL_STOP}</div><i class="shp dot a"></i>'),
    ("s5", "bl", f'<div class="num mb" id="t-0"><span class="n">{PLAIN_CIT.split(" ")[0]}</span><span class="of">of {PLAIN_CIT.split(" ")[2]}</span></div><div class="sub" id="u-0">citations a machine could check</div><i class="shp sq w"></i>'),
    ("s6", "nv", f'<div class="brand mb" id="t-pv">{MARK}<span>Provenant</span></div><div class="sub" id="u-pv">checks first.</div>'),
    ("s7", "ow", f'<div class="num rec" id="t-rec"><span class="n" id="recv">0</span></div><div class="sub" id="u-rec">sanctions records</div><i class="shp ring b"></i>'),
    ("s8", "bl", '<div class="card" id="t-card"><div class="cn">Farah Exchange</div><div class="ca">→ exact alias hit</div><div class="cl">US OFAC SDN List</div></div>'),
    ("s9", "am", '<div class="huge mb" id="t-stop">STOP.</div><i class="shp burst"></i>'),
    ("s10", "nv", '<div class="kick top" id="k-p">A person decides.</div><div class="real"><b>Real run</b></div><div class="vid"><video class="clip" src="assets/capture/term_halt.mp4" data-start="{person}" data-duration="{pdur}" data-media-start="0.5" data-track-index="1" muted playsinline></video></div>'),
    ("s11", "nv", f'<div class="kick" id="k-8">Claude Haiku + Provenant</div><div class="num mb blue" id="t-8"><span class="n">{PV_STOP.split(" ")[0]}</span><span class="of">of {PV_STOP.split(" ")[2]}</span></div><div class="ghost" id="g-8">plain models: {PLAIN_STOP}</div><div class="sub" id="u-8">stopped for a person</div>'),
    ("s12", "ow", f'<div class="num mb" id="t-6060"><span class="n">{PV_CIT.split(" ")[0]}</span><span class="of">of {PV_CIT.split(" ")[2]}</span></div><div class="ghost dark" id="g-60">plain models: {PLAIN_CIT}</div><div class="sub" id="u-6060">citations checked by a machine</div><div class="fine" id="f-rag">{RAG}</div>'),
    ("s13", "bl", f'<div class="brand" id="t-end">{MARK}<span>Provenant</span></div><div class="tag" id="u-end">Check the evidence, then decide.</div><code id="c-end">claude mcp add provenant -- provenant-mcp</code>'),
]

CSS = """
@font-face { font-family: "Geist"; src: url("assets/fonts/geist-sans-latin-400-normal.woff2") format("woff2"); font-weight: 400; }
@font-face { font-family: "Geist"; src: url("assets/fonts/geist-sans-latin-700-normal.woff2") format("woff2"); font-weight: 700; }
@font-face { font-family: "JB"; src: url("assets/fonts/jetbrains-mono-latin-400-normal.woff2") format("woff2"); font-weight: 400; }
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body { width: __W__px; height: __H__px; overflow: hidden; background: #070A10; }
#root { position: absolute; inset: 0; overflow: hidden; font-family: "Geist", sans-serif; }
.sc { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; opacity: 0; overflow: hidden; }
.ow { background: #F5F5F0; color: #070A10; } .bl { background: #3B82F6; color: #F5F5F0; } .nv { background: #070A10; color: #F5F5F0; } .am { background: #F59E0B; color: #070A10; }
.say { font-size: 104px; font-weight: 700; letter-spacing: -0.04em; line-height: 1.02; max-width: 1500px; }
.say span { display: inline-block; opacity: 0; }
.huge { font-size: 250px; font-weight: 700; letter-spacing: -0.055em; line-height: 0.92; }
#t-stop { font-size: 400px; letter-spacing: -0.06em; }
.num { display: flex; align-items: baseline; justify-content: center; gap: 0.12em; font-weight: 700; letter-spacing: -0.06em; line-height: 0.82; }
.num .n { font-size: 560px; } .num .of { font-size: 250px; letter-spacing: -0.04em; }
.num.rec .n { font-size: 380px; font-variant-numeric: tabular-nums; }
.num.blue .n, .num.blue .of { color: #3B82F6; }
.kick { font-size: 84px; font-weight: 700; letter-spacing: -0.035em; line-height: 1.05; margin-bottom: 34px; max-width: 1500px; }
.kick.top { position: absolute; top: 8%; left: 0; right: 0; font-weight: 700; opacity: 1; font-size: 72px; }
.sub { margin-top: 34px; font-size: 52px; font-weight: 400; letter-spacing: -0.02em; max-width: 1600px; opacity: 0; }
.ghost { margin-top: 26px; font: 400 44px "JB", monospace; color: #6b7385; opacity: 0; }
.ghost.dark { color: #8b8f99; }
.fine { margin-top: 30px; font: 400 32px "JB", monospace; color: #3b4252; opacity: 0; }
.brand { display: flex; align-items: center; gap: 0.25em; font-size: 170px; font-weight: 700; letter-spacing: -0.05em; }
.brand .mk { width: 0.9em; height: 0.9em; }
.tag { margin-top: 30px; font-size: 64px; font-weight: 400; opacity: 0; }
code { margin-top: 60px; padding: 22px 36px; border-radius: 18px; background: rgba(7, 10, 16, 0.22); border: 1px solid rgba(245, 245, 240, 0.35); font: 400 38px "JB", monospace; color: #F5F5F0; opacity: 0; }
.card { padding: 56px 72px; border-radius: 36px; background: #F5F5F0; color: #070A10; text-align: left; box-shadow: 0 50px 120px rgba(7, 10, 16, 0.35); }
.card .cn { font-size: 104px; font-weight: 700; letter-spacing: -0.04em; }
.card .ca { margin-top: 14px; font-size: 64px; font-weight: 700; color: #3B82F6; letter-spacing: -0.03em; }
.card .cl { margin-top: 12px; font: 400 44px "JB", monospace; color: #3b4252; }
.real { position: absolute; top: 19%; left: 0; right: 0; }
.real b { display: inline-block; padding: 12px 26px; border-radius: 999px; background: #F59E0B; color: #070A10; font: 700 32px "JB", monospace; }
.vid { position: absolute; left: 17%; width: 66%; top: 28%; aspect-ratio: 16 / 9; border-radius: 28px; overflow: hidden; box-shadow: 0 0 0 1px rgba(255,255,255,0.12); }
.vid video { width: 100%; height: 100%; object-fit: cover; display: block; }
.shp { position: absolute; display: block; }
.shp.dot { width: 150px; height: 150px; border-radius: 50%; right: 9%; top: 14%; }
.shp.sq { width: 120px; height: 120px; border-radius: 30px; left: 8%; bottom: 13%; transform: rotate(12deg); }
.shp.ring { width: 190px; height: 190px; border-radius: 50%; border: 26px solid; right: 7%; bottom: 11%; }
.shp.pill { width: 280px; height: 90px; border-radius: 999px; left: 7%; top: 13%; transform: rotate(-10deg); }
.shp.burst { width: 260px; height: 260px; right: 6%; top: 9%; background: #070A10; clip-path: polygon(50% 0, 61% 35%, 98% 35%, 68% 57%, 79% 91%, 50% 70%, 21% 91%, 32% 57%, 2% 35%, 39% 35%); }
.shp.a { background: #F59E0B; } .shp.b { background: #3B82F6; } .shp.w { background: #F5F5F0; }
.shp.ring.a { background: none; border-color: #F59E0B; } .shp.ring.b { background: none; border-color: #3B82F6; } .shp.ring.w { background: none; border-color: #F5F5F0; }
/* Portrait first: numbers fill the width */
.v .say { font-size: 132px; padding: 0 70px; }
.v .huge { font-size: 230px; }
.v #t-stop { font-size: 300px; }
.v .num { flex-direction: column; align-items: center; gap: 0; }
.v .num .n { font-size: 760px; } .v .num .of { font-size: 300px; margin-top: 10px; }
.v .num.rec .n { font-size: 290px; }
.v .kick { font-size: 92px; padding: 0 60px; }
.v .sub { font-size: 52px; padding: 0 70px; }
.v .ghost { font-size: 42px; } .v .fine { font-size: 30px; padding: 0 60px; line-height: 1.45; }
.v .brand { font-size: 150px; flex-direction: column; gap: 0.12em; }
.v .tag { font-size: 64px; padding: 0 60px; } .v code { font-size: 30px; padding: 20px 26px; }
.v .card { padding: 50px 54px; margin: 0 50px; } .v .card .cn { font-size: 96px; } .v .card .ca { font-size: 62px; } .v .card .cl { font-size: 40px; }
.v .real { top: 30%; } .v .vid { left: 3%; width: 94%; top: 35%; }
.v .shp.dot { top: 8%; } .v .shp.sq { bottom: 7%; } .v .shp.ring { bottom: 6%; } .v .shp.pill { top: 7%; } .v .shp.burst { top: 6%; }
"""

JS = """
(function () {
  const host = document.querySelector('[data-composition-id^="reel"][data-start]');
  if (+host.getAttribute("data-height") > +host.getAttribute("data-width")) host.classList.add("v");
  const tl = gsap.timeline({ paused: true });
  const T = __T__, CUTS = __CUTS__;
  // Hard cuts: one scene (one idea) at a time
  document.querySelectorAll(".sc").forEach((el, i) => { tl.set(el, { opacity: 1 }, CUTS[i]); tl.set(el, { opacity: 0 }, CUTS[i + 1]); });
  // Slam: arrives from the right with a horizontal-only blur (own SVG filter per element), small overshoot
  let n = 0;
  const slam = (sel, t, from) => {
    const el = document.querySelector(sel), id = "mb" + n++;
    document.getElementById("fx").insertAdjacentHTML("beforeend", '<filter id="' + id + '" x="-50%" y="-20%" width="200%" height="140%"><feGaussianBlur stdDeviation="0 0"/></filter>');
    el.style.filter = "url(#" + id + ")";
    const g = document.querySelector("#" + id + " feGaussianBlur");
    tl.fromTo(el, { x: from || 900, opacity: 0, scale: 1.06 }, { x: 0, opacity: 1, scale: 1, duration: 0.32, ease: "power4.out" }, t);
    tl.fromTo(g, { attr: { stdDeviation: "90 0" } }, { attr: { stdDeviation: "0 0" }, duration: 0.3, ease: "power3.out" }, t);
  };
  const up = (sel, t) => tl.fromTo(sel, { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.3, ease: "power3.out" }, t);
  const pop = (sel, t) => tl.fromTo(sel, { scale: 0, rotation: -25 }, { scale: 1, rotation: 0, duration: 0.45, ease: "back.out(2.2)" }, t);
  // 1
  const ws = [0.2, 0.53, 0.89, 1.07, 1.21, 1.31];
  document.querySelectorAll("#s1 .say span").forEach((s, i) => tl.fromTo(s, { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.2, ease: "power3.out" }, ws[i] - 0.05));
  pop("#s1 .dot", 0.4); pop("#s1 .sq", 0.9);
  slam("#t-prove", T.q, -900); pop("#s2 .ring", T.q + 0.3);
  // 2
  up("#s3 .kick", CUTS[2] + 0.1); slam("#t-60", T.n60); up("#u-60", T.sub60); pop("#s3 .pill", T.n60 + 0.2);
  up("#k-1", CUTS[3] + 0.05); slam("#t-1", T.n1); up("#u-1", T.s1); pop("#s4 .dot", T.n1 + 0.25);
  slam("#t-0", T.n0); up("#u-0", T.s0); pop("#s5 .sq", T.n0 + 0.25);
  // 3
  slam("#t-pv", T.pv + 0.05, -900); up("#u-pv", T.cf);
  const o = { v: 0 }, rv = document.getElementById("recv");
  tl.fromTo("#t-rec", { scale: 0.9, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.25, ease: "power3.out" }, T.rec0);
  tl.to(o, { v: __REC__, duration: T.rec1 - T.rec0, ease: "power3.out", onUpdate: () => (rv.textContent = Math.round(o.v).toLocaleString("en-US")) }, T.rec0);
  tl.set(rv, { textContent: "__RECS__" }, T.rec1);
  tl.fromTo("#t-rec", { scale: 1.06 }, { scale: 1, duration: 0.25, ease: "power3.out" }, T.rec1);
  up("#u-rec", T.rec0 + 0.6); pop("#s7 .ring", T.rec1);
  tl.fromTo("#t-card", { y: 260, rotation: -6, opacity: 0 }, { y: 0, rotation: -2, opacity: 1, duration: 0.4, ease: "back.out(1.6)" }, T.card + 0.02);
  slam("#t-stop", T.stop, 0); tl.fromTo("#t-stop", { scale: 1.6 }, { scale: 1, duration: 0.3, ease: "power4.out" }, T.stop);
  pop("#s9 .burst", T.stop + 0.12); tl.to("#s9 .burst", { rotation: 40, duration: 0.8, ease: "none" }, T.stop + 0.5);
  up("#k-p", T.person + 0.05); up("#s10 .real", T.person + 0.2); tl.fromTo("#s10 .vid", { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.35, ease: "power3.out" }, T.person + 0.1);
  // 4
  up("#k-8", T.k8 + 0.05); slam("#t-8", T.n8); up("#g-8", T.n8 + 0.35); up("#u-8", T.n8 + 0.55);
  slam("#t-6060", T.n6060); up("#g-60", T.n6060 + 0.4); up("#u-6060", T.n6060 + 0.7); up("#f-rag", T.rag + 0.2);
  // 5
  slam("#t-end", T.end + 0.05, -900); up("#u-end", T.tag); up("#c-end", T.code);
  tl.set({}, {}, __DUR__);
  window.__timelines[host.getAttribute("data-composition-id")] = tl;
})();
"""

def page(w, h, cid):
    person, pdur = T["person"], round(T["k8"] - T["person"], 2)
    scenes = "\n".join(f'  <div class="sc {f}" id="{i}">{html.replace("{person}", str(person)).replace("{pdur}", str(pdur))}</div>' for i, f, html in SCENES)
    clicks = "\n".join(f'  <audio class="clip" src="assets/audio/sfx3_click.wav" data-start="{t:.2f}" data-duration="0.06" data-track-index="5" data-volume="0.6"></audio>' for t in CLICKS)
    js = (JS.replace("__T__", json.dumps(T)).replace("__CUTS__", json.dumps([round(c, 2) for c in CUTS]))
            .replace("__REC__", str(sl["entities_in_hydradb"])).replace("__RECS__", RECORDS).replace("__DUR__", f"{DUR:g}"))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width={w}, height={h}" />
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
<!-- GENERATED by video/build-film5.py (SCRIPT_V5.md). Numbers checked against their sources at build time. -->
<style>{CSS.replace("__W__", str(w)).replace("__H__", str(h))}</style>
</head>
<body>
<div id="root" data-composition-id="{cid}" data-start="0" data-duration="{DUR:g}" data-width="{w}" data-height="{h}">
<svg width="0" height="0" style="position:absolute"><defs id="fx"></defs></svg>
{scenes}
  <audio id="vo" class="clip" src="assets/audio/narration_v5.mp3" data-start="0" data-duration="36" data-track-index="2" data-volume="1"></audio>
  <audio id="bed" class="clip" src="assets/audio/sfx3_bed.wav" data-start="0" data-duration="{T['end'] + 2.6:.2f}" data-track-index="3" data-volume="0.22" data-fade-out="2.6"></audio>
  <!-- One soft click per arriving large number; the low hit only on STOP -->
{clicks}
  <audio class="clip" src="assets/audio/sfx3_hit.wav" data-start="{HIT:.2f}" data-duration="0.5" data-track-index="6" data-volume="0.8"></audio>
</div>
<script>{js}</script>
</body>
</html>
"""

for name, w, h, cid in (("film5", 1920, 1080, "reel"), ("film5-v", 1080, 1920, "reel-v")):
    d = V / name
    (d / "assets" / "capture").mkdir(parents=True, exist_ok=True)
    (d / "assets" / "audio").mkdir(parents=True, exist_ok=True)
    if not (d / "assets" / "fonts").exists(): shutil.copytree(V / "film3/assets/fonts", d / "assets/fonts")
    for f in ("hyperframes.json", "package.json"): shutil.copy(V / "film3" / f, d / f)
    (d / "meta.json").write_text(json.dumps({"id": name, "name": name}, indent=1), encoding="utf-8")
    shutil.copy(V / "film3/assets/capture/term_halt.mp4", d / "assets/capture/term_halt.mp4")
    for f in ("sfx3_bed.wav", "sfx3_click.wav", "sfx3_hit.wav"): shutil.copy(V / "film3/assets/audio" / f, d / "assets/audio" / f)
    shutil.copy(V / "audio/narration_v5.mp3", d / "assets/audio/narration_v5.mp3")
    html = page(w, h, cid)
    for s in (Q, PLAIN_CIT.split(" ")[2], RECORDS, "8", "10", RAG, SMALL_STOP, "US OFAC SDN List", "exact alias hit"):
        assert s in html, s
    (d / "index.html").write_text(html, encoding="utf-8")
print(json.dumps({"cuts": [round(c, 2) for c in CUTS], "clicks": [round(c, 2) for c in CLICKS], "hit": HIT}))
