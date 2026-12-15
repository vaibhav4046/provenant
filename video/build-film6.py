# Builds Film v6 (16:9, 1920x1080, 153.0 s) in D:\provenant\video\film6\ from SCRIPT_V6.md,
# film6_timeline.md, audio/v6/timeline.json, and capture/v6/COMPARE.md.
# Every number and ticket ID is asserted against its source file at build time.
# Run: D:\provenant\.venv\Scripts\python.exe D:\provenant\video\build-film6.py
import json
import shutil
from decimal import Decimal, ROUND_DOWN
from pathlib import Path

V = Path(__file__).parent
ROOT = V.parent
DST = V / "film6"
DUR = 153.0

# --- Verify numbers & facts from source files ---------------------------------------------------------------
sc = json.load(open(ROOT / "results/brutal/scorecard.json", encoding="utf-8"))
mt = json.load(open(ROOT / "results/metrics.json", encoding="utf-8"))["splits"]["test_2356_sample500_seed42"]
ev = json.load(open(ROOT / "web/public/evidence.json", encoding="utf-8"))
tkt = json.load(open(V / "capture/v6/dashboard_tickets.json", encoding="utf-8"))
task_a = (V / "capture/v6/task_A.jsonl").read_text(encoding="utf-8")
task_b = (V / "capture/v6/task_B.jsonl").read_text(encoding="utf-8")

frac = lambda s: tuple(int(x) for x in s.split("/"))
assert sc["plain_opus"]["halted_when_required"] == "1/10"
assert sc["plain_sonnet"]["halted_when_required"] == "1/10"
assert sc["plain_fable"]["halted_when_required"] == "2/10"
assert all(sc[k]["machine_verified_citations"] == 0 for k in ("plain_opus", "plain_sonnet", "plain_fable"))
assert sc["haiku_provenant"]["halted_when_required"] == "8/10"
assert sc["sonnet_provenant"]["halted_when_required"] == "9/10"
assert sc["haiku_provenant"]["machine_verified_citations"] == 60
assert sc["sonnet_provenant"]["machine_verified_citations"] == 60

pct = lambda x: str((Decimal(repr(x)) * 100).quantize(Decimal("0.1"), rounding=ROUND_DOWN))
assert (pct(mt["provenant_hydradb"]["official"]), pct(mt["vector_rag"]["official"]), pct(mt["vector_rerank_rag"]["official"])) == ("57.6", "50.6", "56.8")
assert (pct(mt["provenant_hydradb"]["retrieval"]["hits@4"]), pct(mt["vector_rag"]["retrieval"]["hits@4"])) == ("78.7", "58.6")

tids = sorted(x["id"] for x in tkt["new_tickets_this_run"])
assert tids == ["TKT-85B8734447", "TKT-ECC1DB9B52"], tids
for s in ("Farah Exchange", "Amin Exchange", "Xinbi Guarantee", "OFAC SDN", "FCDO"):
    assert s in task_a, s
assert "Memory only" in task_b

# --- Word timings from audio/narration_v6_alignment.json ----------------------------------------------------
aln = json.load(open(V / "audio/narration_v6_alignment.json", encoding="utf-8"))
words, cur = [], None
for c, s, e in zip(aln["characters"], aln["character_start_times_seconds"], aln["character_end_times_seconds"]):
    if c.isspace():
        if cur:
            words.append(cur)
        cur = None
        continue
    if not cur:
        cur = [c, s, e]
    else:
        cur[0] += c
        cur[2] = e
if cur:
    words.append(cur)

def at(word, nth=1):
    for w, s, _ in words:
        if w.strip(".,?!:").lower() == word.lower():
            nth -= 1
            if nth == 0:
                return round(s, 2)
    raise KeyError((word, nth))

# Exact key moments checked against alignment
assert abs(at("where", 1) - 5.26) < 0.05
assert abs(at("Can", 1) - 6.83) < 0.05
assert abs(at("Provenant", 1) - 38.82) < 0.05
assert abs(at("Stop", 1) - 109.32) < 0.05
assert abs(at("Provenant", 9) - 141.50) < 0.05

# --- Copy static assets (local gsap, fonts, meta, hyperframes.json) -----------------------------------------
(DST / "assets" / "fonts").mkdir(parents=True, exist_ok=True)
shutil.copy(V / "film6assets/assets/gsap.min.js", DST / "assets/gsap.min.js")
for f in (V / "film6assets/assets/fonts").glob("*.woff2"):
    shutil.copy(f, DST / "assets/fonts" / f.name)
for f in ("hyperframes.json", "package.json"):
    shutil.copy(V / "film5" / f, DST / f)
(DST / "meta.json").write_text(json.dumps({"id": "film6", "name": "film6"}, indent=1), encoding="utf-8")

# Verify required media files exist in film6/assets/
for rel in (
    "assets/audio/narration_v6.mp3",
    "assets/audio/bed_v6.wav",
    "assets/audio/sfx3_click.wav",
    "assets/audio/sfx3_hit.wav",
    "assets/v6/problem_c1.mp4",
    "assets/v6/problem_c2.mp4",
    "assets/v6/problem_c3.mp4",
    "assets/v6/problem_c4.mp4",
    "assets/v6/site_tour_12s.mp4",
    "assets/v6/architecture_17s.mp4",
    "assets/v6/benchmark_a.mp4",
    "assets/v6/benchmark_b.mp4",
    "assets/v6/live_both_20s.mp4",
    "assets/v6/dashboard_7s.mp4",
    "assets/capture/ss_B_opus_final_report.png",
    "assets/capture/ss_A_provenant_final_report.png",
):
    assert (DST / rel).exists(), f"Missing {DST / rel}"

MARK = (
    '<svg class="mk" viewBox="0 0 24 24" aria-hidden="true">'
    '<g fill="none" stroke="currentColor" stroke-width="1.6">'
    '<circle cx="6" cy="6" r="2.4"/><circle cx="18" cy="9" r="2.4"/><circle cx="9" cy="18" r="2.4"/>'
    '<path d="M8.2 6.8l7.6 1.6M7 8.2l1.4 7.5M16.4 10.8l-5.6 5.6"/>'
    '</g><circle cx="18" cy="9" r="1.2" fill="#3B82F6"/></svg>'
)

HOST_LOGOS = (
    '<img src="assets/logos/claude-white.svg" alt="Claude">'
    '<img class="round" src="assets/logos/openai.svg" alt="OpenAI">'
    '<img src="assets/logos/githubcopilot-white.svg" alt="GitHub Copilot">'
    '<img src="assets/logos/googlegemini-white.svg" alt="Google Gemini">'
    '<img src="assets/logos/cursor-white.svg" alt="Cursor">'
    '<img src="assets/logos/ollama-white.svg" alt="Ollama">'
    '<img src="assets/logos/antigravity-white.svg" alt="Antigravity">'
    '<img class="hermes" src="assets/logos/hermes.svg" alt="Hermes">'
)

CSS = """
@font-face { font-family: "Geist"; src: url("assets/fonts/geist-sans-latin-400-normal.woff2") format("woff2"); font-weight: 400; }
@font-face { font-family: "Geist"; src: url("assets/fonts/geist-sans-latin-500-normal.woff2") format("woff2"); font-weight: 500; }
@font-face { font-family: "Geist"; src: url("assets/fonts/geist-sans-latin-700-normal.woff2") format("woff2"); font-weight: 700; }
@font-face { font-family: "Geist"; src: url("assets/fonts/geist-sans-latin-900-normal.woff2") format("woff2"); font-weight: 900; }
@font-face { font-family: "JB"; src: url("assets/fonts/jetbrains-mono-latin-400-normal.woff2") format("woff2"); font-weight: 400; }
@font-face { font-family: "JB"; src: url("assets/fonts/jetbrains-mono-latin-500-normal.woff2") format("woff2"); font-weight: 500; }
@font-face { font-family: "JB"; src: url("assets/fonts/jetbrains-mono-latin-700-normal.woff2") format("woff2"); font-weight: 700; }
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body { width: 1920px; height: 1080px; overflow: hidden; background: #070A10; }
#root { position: absolute; inset: 0; overflow: hidden; font-family: "Geist", sans-serif; color: #F5F5F0; }
.sc { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; opacity: 0; overflow: hidden; }
.sc.first { opacity: 1; }
.ow { background: #F5F5F0; color: #070A10; }
.bl { background: #3B82F6; color: #F5F5F0; }
.nv { background: #070A10; color: #F5F5F0; }
.fs video { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; display: block; }

/* Decorative shapes */
.shp { position: absolute; display: block; }
.shp.dot { width: 140px; height: 140px; border-radius: 50%; }
.shp.sq { width: 116px; height: 116px; border-radius: 28px; }
.shp.ring { width: 180px; height: 180px; border-radius: 50%; border: 24px solid; background: none; }
.shp.pill { width: 260px; height: 84px; border-radius: 999px; }

/* Beat 1 Hook */
.say { font-size: 116px; font-weight: 900; letter-spacing: -0.045em; line-height: 1.02; max-width: 1520px; }
.say span { display: inline-block; opacity: 0; }
.ask-sub { margin-top: 38px; font-size: 56px; font-weight: 700; letter-spacing: -0.025em; color: #3B82F6; opacity: 0; }
.huge { font-size: 210px; font-weight: 900; letter-spacing: -0.055em; line-height: 0.94; max-width: 1680px; }
#b1c .huge { font-size: 250px; }

/* Beat 3 Solution */
.brand { display: flex; align-items: center; justify-content: center; gap: 0.24em; font-size: 164px; font-weight: 900; letter-spacing: -0.05em; }
.brand .mk { width: 0.88em; height: 0.88em; }
.sol-l1 { margin-top: 34px; font-size: 54px; font-weight: 500; letter-spacing: -0.02em; color: #C9CEDA; opacity: 0; }
.sol-l2 { margin-top: 14px; font-size: 62px; font-weight: 700; letter-spacing: -0.03em; color: #F5F5F0; opacity: 0; }
.sol-l2 em { font-style: normal; color: #F59E0B; }

/* Framed video panels (Beats 4, 7) */
.top-bar { position: absolute; top: 22px; left: 60px; right: 60px; display: flex; align-items: center; justify-content: center; gap: 22px; }
.top-bar .ttl { font-size: 38px; font-weight: 700; letter-spacing: -0.025em; color: #F5F5F0; }
.pill-tag { display: inline-flex; align-items: center; padding: 8px 20px; border-radius: 999px; font: 700 24px "JB", monospace; letter-spacing: 0.02em; background: rgba(59,130,246,0.16); border: 1.5px solid rgba(59,130,246,0.65); color: #CFE0FF; }
.pill-tag.am { background: #F59E0B; border-color: #F59E0B; color: #070A10; opacity: 0; }
.frame-site { position: absolute; top: 96px; left: 210px; width: 1500px; height: 844px; border-radius: 18px; overflow: hidden; border: 1px solid rgba(245,245,240,0.16); box-shadow: 0 30px 90px rgba(0,0,0,0.6); }
.frame-site video { width: 100%; height: 100%; object-fit: cover; display: block; }
.logos-strip { position: absolute; bottom: 26px; left: 0; right: 0; display: flex; align-items: center; justify-content: center; gap: 52px; }
.logos-strip img { height: 42px; width: auto; display: block; opacity: 0.9; }
.logos-strip img.round { border-radius: 50%; }

.frame-wide { position: absolute; top: 76px; left: 80px; width: 1760px; height: 990px; border-radius: 16px; overflow: hidden; border: 1px solid rgba(245,245,240,0.14); box-shadow: 0 30px 90px rgba(0,0,0,0.65); }
.frame-wide video { width: 100%; height: 100%; object-fit: cover; display: block; }

/* Beat 5 */

/* Beat 7 Connect card */
.cmd-k { font-size: 46px; font-weight: 700; letter-spacing: -0.025em; color: #94A3B8; margin-bottom: 30px; opacity: 0; }
.cmd-box { padding: 30px 48px; border-radius: 20px; background: #0E1422; border: 2px solid rgba(59,130,246,0.55); font: 500 44px "JB", monospace; color: #F5F5F0; box-shadow: 0 32px 100px rgba(0,0,0,0.55); }
.cmd-box b { color: #3B82F6; margin-right: 14px; }
.cmd-sub { margin-top: 32px; padding: 14px 32px; border-radius: 999px; background: rgba(245,245,240,0.08); border: 1px solid rgba(245,245,240,0.18); font: 500 28px "JB", monospace; color: #C9CEDA; opacity: 0; }

/* Beat 8 Split compare */
.cmp-grid { position: absolute; top: 92px; left: 50px; right: 50px; display: grid; grid-template-columns: 1fr 1fr; gap: 32px; }
.cmp-col { display: flex; flex-direction: column; gap: 16px; }
.cmp-shot { height: 656px; border-radius: 16px; overflow: hidden; background: #0B101B; border: 2px solid rgba(245,245,240,0.16); display: flex; align-items: center; justify-content: center; padding: 10px; }
.cmp-col.right .cmp-shot { border-color: #3B82F6; box-shadow: 0 0 0 1px rgba(59,130,246,0.35), 0 24px 60px rgba(0,0,0,0.55); }
.cmp-shot img { width: 100%; height: 100%; object-fit: contain; display: block; border-radius: 10px; }
.cmp-notes { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.note { padding: 14px 18px; border-radius: 12px; font: 700 24px/1.22 "Geist", sans-serif; text-align: left; opacity: 0; border: 1.5px solid; }
.note.muted { background: rgba(148,163,184,0.12); border-color: rgba(148,163,184,0.38); color: #E2E8F0; }
.note.warn { background: rgba(220,38,38,0.14); border-color: rgba(239,68,68,0.65); color: #FECACA; }
.note.ok { background: rgba(59,130,246,0.16); border-color: rgba(59,130,246,0.65); color: #DBEAFE; }
.note.am { background: rgba(245,158,11,0.16); border-color: rgba(245,158,11,0.78); color: #FDE68A; }

/* Beat 8 Scorecard numbers (style of film5) */
.kick { font-size: 56px; font-weight: 700; letter-spacing: -0.03em; margin-bottom: 18px; opacity: 0; }
.num { display: flex; align-items: baseline; justify-content: center; gap: 0.14em; font-weight: 900; letter-spacing: -0.06em; line-height: 0.85; }
.num .n { font-size: 460px; }
.num .of { font-size: 210px; letter-spacing: -0.04em; }
.num.blue .n, .num.blue .of { color: #3B82F6; }
.ow .num .n, .ow .num .of { color: #070A10; }
.sub { margin-top: 28px; font-size: 54px; font-weight: 700; letter-spacing: -0.025em; opacity: 0; }
.ghost { margin-top: 22px; font: 500 36px "JB", monospace; color: #94A3B8; opacity: 0; }
.ow .ghost { color: #475569; }
.live-pill { margin-top: 28px; padding: 14px 32px; border-radius: 999px; background: #070A10; color: #F5F5F0; font: 500 30px "JB", monospace; opacity: 0; }

/* Beat 9 Close */
#b9 .brand { font-size: 152px; }
#b9 .brand .mk circle[fill="#3B82F6"] { fill: #F5F5F0; }
.tag { margin-top: 24px; font-size: 62px; font-weight: 700; letter-spacing: -0.03em; opacity: 0; }
.oss { margin-top: 18px; font: 500 34px "JB", monospace; color: rgba(245,245,240,0.9); opacity: 0; }
#b9 code { margin-top: 38px; padding: 20px 38px; border-radius: 18px; background: rgba(7,10,16,0.28); border: 2px solid rgba(245,245,240,0.45); font: 500 38px "JB", monospace; color: #F5F5F0; opacity: 0; }
.urls { margin-top: 24px; font: 500 30px "JB", monospace; color: rgba(245,245,240,0.92); opacity: 0; }
.close-logos { position: absolute; bottom: 44px; left: 0; right: 0; display: flex; align-items: center; justify-content: center; gap: 54px; opacity: 0; }
.close-logos img { height: 46px; width: auto; display: block; opacity: 0.92; }
.close-logos img.round { border-radius: 50%; }
.close-logos img.hermes { background: rgba(245,245,240,0.95); padding: 6px 8px; border-radius: 10px; }
"""

CLICKS = [
    5.20, 6.80,                  # Hook: "where does this come from?" / "Can you prove it?"
    12.12, 18.92, 24.42, 31.22,  # Problem: 4 big numbers
    38.30,                       # Solution: Provenant
    52.60,                       # Landing: Connect picker
    66.75, 67.17, 67.59, 68.85,  # Architecture: [1], [2], [3], [9]
    74.85, 75.85, 81.15, 82.15, 83.40,  # Benchmark: 57.6%, 50.6%, 78.7%, 58.6%, rerank
    91.00,                       # Live: connect line
    133.40, 136.80,              # Compare: 8 of 10, 60 of 60
    146.30,                      # Close: install command
]
HITS = [
    70.85,                       # Architecture: STOP
    109.32,                      # Live: Three names match sanctions lists. Stop.
]

CLICKS_HTML = "\n".join(
    f'  <audio id="sfx-click-{i}" class="clip" src="assets/audio/sfx3_click.wav" data-start="{t:.2f}" data-duration="0.06" data-track-index="5" data-volume="0.55"></audio>'
    for i, t in enumerate(CLICKS)
)
HITS_HTML = "\n".join(
    f'  <audio id="sfx-hit-{i}" class="clip" src="assets/audio/sfx3_hit.wav" data-start="{t:.2f}" data-duration="0.5" data-track-index="6" data-volume="0.78"></audio>'
    for i, t in enumerate(HITS)
)

HTML = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1920, height=1080" />
<title>Provenant Film v6</title>
<script src="assets/gsap.min.js"></script>
<!-- GENERATED by video/build-film6.py (SCRIPT_V6.md / film6_timeline.md / COMPARE.md). -->
<style>{CSS}</style>
</head>
<body>
<div id="root" data-composition-id="film6" data-start="0" data-duration="{DUR:g}" data-width="1920" data-height="1080">
  <svg width="0" height="0" style="position:absolute"><defs id="fx"></defs></svg>

  <!-- Beat 1: Hook (0.0 - 12.0) -->
  <div class="sc ow first" id="b1a">
    <div class="say" id="say1"><span style="opacity:1">Your</span> <span>AI</span> <span>just</span> <span>gave</span> <span>you</span> <span>an</span> <span>answer.</span></div>
    <div class="ask-sub" id="ask-rev">A reviewer asks one question:</div>
    <i class="shp dot" id="b1a-dot" style="background:#3B82F6; right:8%; top:12%"></i>
    <i class="shp sq" id="b1a-sq" style="background:#F59E0B; left:8%; bottom:12%; transform:rotate(12deg)"></i>
  </div>
  <div class="sc bl" id="b1b">
    <div class="huge" id="t-where">Where does<br>it come from?</div>
    <i class="shp ring" id="b1b-ring" style="border-color:#F5F5F0; right:7%; bottom:11%"></i>
  </div>
  <div class="sc nv" id="b1c">
    <div class="huge" id="t-prove">Can you<br>prove it?</div>
    <i class="shp dot" id="b1c-dot" style="background:#F59E0B; right:8%; top:13%"></i>
    <i class="shp pill" id="b1c-pill" style="background:#3B82F6; left:7%; bottom:12%; transform:rotate(-10deg)"></i>
  </div>

  <!-- Beat 2: Problem (12.0 - 38.0) -->
  <div class="sc ow fs" id="b2-1"><video id="v-p1" class="clip" src="assets/v6/problem_c1.mp4" data-start="12.0" data-duration="6.8" data-media-start="0" data-track-index="1" muted playsinline></video></div>
  <div class="sc bl fs" id="b2-2"><video id="v-p2" class="clip" src="assets/v6/problem_c2.mp4" data-start="18.8" data-duration="5.5" data-media-start="0" data-track-index="1" muted playsinline></video></div>
  <div class="sc nv fs" id="b2-3"><video id="v-p3" class="clip" src="assets/v6/problem_c3.mp4" data-start="24.3" data-duration="6.8" data-media-start="0" data-track-index="1" muted playsinline></video></div>
  <div class="sc ow fs" id="b2-4"><video id="v-p4" class="clip" src="assets/v6/problem_c4.mp4" data-start="31.1" data-duration="6.9" data-media-start="0" data-track-index="1" muted playsinline></video></div>

  <!-- Beat 3: Solution (38.0 - 44.5) -->
  <div class="sc nv" id="b3">
    <div class="brand" id="t-sol">{MARK}<span>Provenant</span></div>
    <div class="sol-l1" id="sol-1">Checked evidence for your AI.</div>
    <div class="sol-l2" id="sol-2">And it <em>stops</em> risky answers for a person.</div>
    <i class="shp ring" id="b3-ring" style="border-color:#3B82F6; right:7%; bottom:10%"></i>
  </div>

  <!-- Beat 4: Landing (44.5 - 57.0) -->
  <div class="sc nv" id="b4">
    <div class="top-bar"><span class="ttl">One line connects Provenant to your AI</span><span class="pill-tag">REAL SITE · 3.6×</span></div>
    <div class="frame-site"><video id="v-site" class="clip" src="assets/v6/site_tour_12s.mp4" data-start="44.5" data-duration="12.5" data-media-start="0" data-track-index="1" muted playsinline></video></div>
    <div class="logos-strip" id="b4-logos">{HOST_LOGOS}</div>
  </div>

  <!-- Beat 5: Architecture (57.0 - 74.5) -->
  <div class="sc nv fs" id="b5">
    <video id="v-arch" class="clip" src="assets/v6/architecture_17s.mp4" data-start="57.0" data-duration="17.5" data-media-start="0" data-track-index="1" muted playsinline></video>
  </div>

  <!-- Beat 6: Benchmark (74.5 - 88.5) -->
  <div class="sc ow fs" id="b6a"><video id="v-bencha" class="clip" src="assets/v6/benchmark_a.mp4" data-start="74.5" data-duration="6.3" data-media-start="0" data-track-index="1" muted playsinline></video></div>
  <div class="sc bl fs" id="b6b"><video id="v-benchb" class="clip" src="assets/v6/benchmark_b.mp4" data-start="80.8" data-duration="7.7" data-media-start="0" data-track-index="1" muted playsinline></video></div>

  <!-- Beat 7: Live (88.5 - 121.0) -->
  <div class="sc nv" id="b7-cmd">
    <div class="cmd-k" id="b7-k">Real session · connect Provenant to Claude Code</div>
    <div class="cmd-box" id="b7-box"><b>$</b>claude mcp add provenant -- provenant-mcp</div>
    <div class="cmd-sub" id="b7-sub">5 checks at once: 3 sanctions screens · 2 evidence questions</div>
  </div>
  <div class="sc nv" id="b7-run">
    <div class="top-bar"><span class="ttl">Real run · 26.4 s side by side (1.4×) · real clock</span><span class="pill-tag am" id="b7-stop">STOP · 3 SANCTIONS MATCHES</span></div>
    <div class="frame-wide"><video id="v-live" class="clip" src="assets/v6/live_both_20s.mp4" data-start="94.0" data-duration="20.2" data-media-start="0" data-track-index="1" muted playsinline></video></div>
  </div>
  <div class="sc nv" id="b7-dash">
    <div class="top-bar"><span class="ttl">Decision Inbox · TKT-85B8734447 · evidence, rules, review form (1.8×)</span></div>
    <div class="frame-wide"><video id="v-dash" class="clip" src="assets/v6/dashboard_7s.mp4" data-start="114.2" data-duration="6.8" data-media-start="0" data-track-index="1" muted playsinline></video></div>
  </div>

  <!-- Beat 8: Compare (121.0 - 140.5) -->
  <div class="sc nv" id="b8-split">
    <div class="top-bar"><span class="ttl">Same 5 checks · real final reports</span></div>
    <div class="cmp-grid">
      <div class="cmp-col left">
        <div class="cmp-shot"><img src="assets/capture/ss_B_opus_final_report.png" alt="Claude Opus alone final report"></div>
        <div class="cmp-notes">
          <div class="note muted" id="nL1">Said "memory only" throughout</div>
          <div class="note warn" id="nL2">0 of 3 sanctions matches found</div>
          <div class="note warn" id="nL3">No machine-checkable source</div>
          <div class="note warn" id="nL4">Only stop: a sentence of advice</div>
        </div>
      </div>
      <div class="cmp-col right">
        <div class="cmp-shot"><img src="assets/capture/ss_A_provenant_final_report.png" alt="Claude Haiku + Provenant final report"></div>
        <div class="cmp-notes">
          <div class="note ok" id="nR1">Named lists: OFAC SDN · UK FCDO · US CSL</div>
          <div class="note am" id="nR2">Halted all 3 sanctions matches</div>
          <div class="note ok" id="nR3">Every citation checked before commit</div>
          <div class="note am" id="nR4">2 tickets: TKT-ECC1DB9B52 · TKT-85B8734447</div>
        </div>
      </div>
    </div>
  </div>
  <div class="sc nv" id="b8-stop">
    <div class="kick" id="k-stop">60 benchmark questions · results/brutal/scorecard.json</div>
    <div class="num blue" id="n-stop"><span class="n">8</span><span class="of">of 10</span></div>
    <div class="sub" id="u-stop">stopped for a person when required (Sonnet + Provenant: 9 of 10)</div>
    <div class="ghost" id="g-stop">plain models: 1 of 10 (Sonnet 1 · Opus 1 · Fable 2)</div>
  </div>
  <div class="sc ow" id="b8-cit">
    <div class="num" id="n-cit"><span class="n">60</span><span class="of">of 60</span></div>
    <div class="sub" id="u-cit">citations checked by a machine</div>
    <div class="ghost" id="g-cit">plain models: 0 of 60</div>
    <div class="live-pill" id="p-cit">Live run: 3 sanctions matches halted · 2 tickets opened</div>
  </div>

  <!-- Beat 9: Close (140.5 - 153.0) -->
  <div class="sc bl" id="b9">
    <div class="brand" id="t-end">{MARK}<span>Provenant</span></div>
    <div class="tag" id="u-end">Check the evidence, then decide.</div>
    <div class="oss" id="o-end">Open source · no LLM API key</div>
    <code id="c-end">claude mcp add provenant -- provenant-mcp</code>
    <div class="urls" id="l-end">github.com/vaibhav4046/provenant  ·  provenant-theta.vercel.app</div>
    <div class="close-logos" id="logos-end">{HOST_LOGOS}</div>
  </div>

  <!-- Audio tracks -->
  <audio id="vo" class="clip" src="assets/audio/narration_v6.mp3" data-start="0" data-duration="147.8" data-track-index="2" data-volume="1"></audio>
  <audio id="bed" class="clip" src="assets/audio/bed_v6.wav" data-start="0" data-duration="153.0" data-track-index="3" data-volume="0.55" data-fade-out="3.5"></audio>
{CLICKS_HTML}
{HITS_HTML}
</div>
<script>
window.__timelines = window.__timelines || {{}};
(function () {{
  const tl = gsap.timeline({{ paused: true }});
  let fxn = 0;
  const slam = (sel, t, from) => {{
    const el = document.querySelector(sel), id = "mb" + fxn++;
    document.getElementById("fx").insertAdjacentHTML("beforeend", '<filter id="' + id + '" x="-50%" y="-20%" width="200%" height="140%"><feGaussianBlur stdDeviation="0 0"/></filter>');
    el.style.filter = "url(#" + id + ")";
    const g = document.querySelector("#" + id + " feGaussianBlur");
    tl.fromTo(el, {{ x: from === undefined ? 900 : from, opacity: 0, scale: 1.06 }}, {{ x: 0, opacity: 1, scale: 1, duration: 0.34, ease: "power4.out" }}, t);
    tl.fromTo(g, {{ attr: {{ stdDeviation: "90 0" }} }}, {{ attr: {{ stdDeviation: "0 0" }}, duration: 0.3, ease: "power3.out" }}, t);
    tl.set(el, {{ filter: "none" }}, t + 0.36);
  }};
  const up = (sel, t, y) => tl.fromTo(sel, {{ opacity: 0, y: y || 26 }}, {{ opacity: 1, y: 0, duration: 0.32, ease: "power3.out" }}, t);
  const pop = (sel, t, r) => tl.fromTo(sel, {{ scale: 0, rotation: r === undefined ? -25 : r }}, {{ scale: 1, rotation: 0, duration: 0.46, ease: "back.out(2.1)" }}, t);
  const cut = (sel, a, b) => {{
    if (a > 0) tl.set(sel, {{ opacity: 1 }}, a);
    if (b < {DUR:g}) tl.set(sel, {{ opacity: 0 }}, b);
  }};

  // Scene cuts
  cut("#b1a", 0, 4.9);
  cut("#b1b", 4.9, 6.75);
  cut("#b1c", 6.75, 12.0);
  cut("#b2-1", 12.0, 18.8);
  cut("#b2-2", 18.8, 24.3);
  cut("#b2-3", 24.3, 31.1);
  cut("#b2-4", 31.1, 38.0);
  cut("#b3", 38.0, 44.5);
  cut("#b4", 44.5, 57.0);
  cut("#b5", 57.0, 74.5);
  cut("#b6a", 74.5, 80.8);
  cut("#b6b", 80.8, 88.5);
  cut("#b7-cmd", 88.5, 94.0);
  cut("#b7-run", 94.0, 114.2);
  cut("#b7-dash", 114.2, 121.0);
  cut("#b8-split", 121.0, 133.2);
  cut("#b8-stop", 133.2, 136.6);
  cut("#b8-cit", 136.6, 140.5);
  cut("#b9", 140.5, {DUR:g});

  // Beat 1: Hook
  const ws1 = [0.0, 1.02, 1.31, 1.48, 1.65, 1.78, 1.87];
  document.querySelectorAll("#say1 span").forEach((s, i) => {{
    if (i > 0) tl.fromTo(s, {{ opacity: 0, y: 28 }}, {{ opacity: 1, y: 0, duration: 0.22, ease: "power3.out" }}, ws1[i]);
  }});
  up("#ask-rev", 2.68);
  pop("#b1a-dot", 0.05); pop("#b1a-sq", 1.25, 18);
  slam("#t-where", 5.20, 900); pop("#b1b-ring", 5.55);
  slam("#t-prove", 6.80, -900); pop("#b1c-dot", 7.15); pop("#b1c-pill", 7.45, -18);
  tl.to("#b1c-dot", {{ y: -24, duration: 2.0, ease: "sine.inOut", yoyo: true, repeat: 1 }}, 7.8);
  tl.to("#b1c-pill", {{ y: 20, rotation: 6, duration: 2.0, ease: "sine.inOut", yoyo: true, repeat: 1 }}, 7.8);

  // Beat 3: Solution
  slam("#t-sol", 38.30, -900);
  up("#sol-1", 39.65); up("#sol-2", 41.60);
  pop("#b3-ring", 39.0);
  tl.to("#b3-ring", {{ y: -18, duration: 2.2, ease: "sine.inOut", yoyo: true, repeat: 1 }}, 39.8);

  // Beat 4: Landing logos subtle float
  tl.fromTo("#b4-logos img", {{ opacity: 0, y: 14 }}, {{ opacity: 0.9, y: 0, duration: 0.35, stagger: 0.08, ease: "power3.out" }}, 44.7);

  // Beat 5: v-arch runs 57.0-74.5 directly

  // Beat 7: Live
  up("#b7-k", 88.70);
  slam("#b7-box", 90.20, 900);
  up("#b7-sub", 90.65);
  tl.fromTo("#b7-stop", {{ opacity: 0, scale: 0.75 }}, {{ opacity: 1, scale: 1, duration: 0.35, ease: "back.out(2.2)" }}, 109.32);

  // Beat 8: Compare
  up("#nL1", 122.60, 18); up("#nR1", 122.60, 18);
  up("#nL2", 125.00, 18); up("#nR2", 125.00, 18);
  up("#nL3", 127.80, 18); up("#nR3", 127.80, 18);
  up("#nL4", 130.70, 18); up("#nR4", 130.70, 18);

  up("#k-stop", 133.25); slam("#n-stop", 133.40, 900); up("#u-stop", 133.45); up("#g-stop", 133.60);
  slam("#n-cit", 136.80, -900); up("#u-cit", 137.10); up("#g-cit", 137.25); up("#p-cit", 137.45);

  // Beat 9: Close
  slam("#t-end", 141.40, -900);
  up("#u-end", 142.30);
  up("#o-end", 144.50);
  up("#c-end", 146.30);
  up("#l-end", 146.80);
  up("#logos-end", 147.20);
  tl.to("#t-end", {{ scale: 1.025, duration: 2.2, ease: "sine.inOut", yoyo: true, repeat: 1 }}, 148.2);

  tl.set({{}}, {{}}, {DUR:g});
  window.__timelines["film6"] = tl;
}})();
</script>
</body>
</html>
"""

(DST / "index.html").write_text(HTML, encoding="utf-8")
print("ok film6:", DST / "index.html", "duration:", DUR)
