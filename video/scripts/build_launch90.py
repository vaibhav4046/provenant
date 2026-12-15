"""Build video/launch90/index.html: the 90 s, 60 fps Provenant launch film.

Reuses the design system (CSS) of the long film, retimes every scene to the
90 s narration anchors, and adds a "run your own" MCP act.
"""

from __future__ import annotations

import json
import math
import re
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIDEO = ROOT / "video"
SRC = VIDEO / "src"
OUT = VIDEO / "launch90"

data = json.loads((SRC / "verified_data.json").read_text(encoding="utf-8"))
words = json.loads((SRC / "narration90_timestamps.json").read_text(encoding="utf-8"))
anchors = json.loads((SRC / "narration90_anchors.json").read_text(encoding="utf-8"))
A = [a["start_s"] for a in anchors["anchors"]]
NARR_END = anchors["total_s"]
END = 90.5  # holds the end card after the narration

with wave.open(str(VIDEO / "assets" / "audio" / "master_audio90.wav"), "rb") as wav:
    AUDIO_S = wav.getnframes() / wav.getframerate()

long_html = (VIDEO / "index.html").read_text(encoding="utf-8")
CSS = long_html[long_html.index("<style>"): long_html.index("</style>") + len("</style>")]
EXTRA_CSS = """
#run-card { position: absolute; left: 240px; top: 130px; width: 1440px; height: 760px; overflow: hidden; }
#run-card .a5-body { padding: 26px 34px; gap: 14px; }
#run-card .tl { font-size: 23px; }
#run-card .tl b { color: var(--blue); }
#run-card .tl.ok { color: #DBEAFE; }
#run-card .tl.cmt { color: #64748B; }
#run-title { position: absolute; left: 0; right: 0; top: 54px; text-align: center;
  font: 500 24px "JB", monospace; letter-spacing: .18em; color: var(--ink2); text-transform: uppercase; }
#a7-prove { top: 610px; font-size: 176px; }
#run-tag { position: absolute; right: 240px; top: 700px; padding: 10px 18px; border-radius: 999px;
  border: 1px solid rgba(59,130,246,.7); background: rgba(59,130,246,.14); color: #DBEAFE;
  font: 700 18px "JB", monospace; }
"""


def esc(t: str) -> str:
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


CAPS: list[dict] = []
group: list[dict] = []
for w in words:
    group.append(w)
    if len(group) == 3:
        CAPS.append({"words": group, "start": group[0]["start_s"], "end": group[-1]["end_s"] + 0.12})
        group = []
if group:
    CAPS.append({"words": group, "start": group[0]["start_s"], "end": group[-1]["end_s"] + 0.3})
for i in range(len(CAPS) - 1):
    CAPS[i]["end"] = min(CAPS[i]["end"], CAPS[i + 1]["start"] - 0.03)

caps_html = "\n".join(
    f'<div class="cap" id="cap{i}">' + "".join(
        f'<span id="cw{i}_{j}">{esc(w["word"])}</span>' for j, w in enumerate(g["words"])) + "</div>"
    for i, g in enumerate(CAPS)
)

js: list[str] = []
js.append(f"const A = {json.dumps([round(x, 3) for x in A])};")
js.append(f"const END = {END};")
js.append("const at = (i, f) => A[i] + f * ((A[i + 1] ?? END) - A[i]);")
js.append("const cut = (s, a, b) => { if (a > 0) tl.set(s, {opacity: 1}, a); if (b < END - 0.01) tl.set(s, {opacity: 0}, b); };")
js.append('const enter = (s, t, y = 26) => tl.fromTo(s, {y, opacity: 0, scale: 0.92}, {y: 0, opacity: 1, scale: 1, duration: 0.32, ease: "back.out(1.7)"}, t);')
js.append('const slam = (s, t) => tl.fromTo(s, {x: -120, opacity: 0, skewX: -8}, {x: 0, opacity: 1, skewX: 0, duration: 0.34, ease: "power4.out"}, t);')
js.append('const stamp = (s, t) => tl.fromTo(s, {scale: 1.45, opacity: 0}, {scale: 1, opacity: 1, duration: 0.55, ease: "elastic.out(1, 0.5)"}, t);')

def at(i: int, f: float) -> float:
    end = A[i + 1] if i + 1 < len(A) else END
    return A[i] + f * (end - A[i])


def cut(sel: str, a: float, b: float) -> None:
    js.append(f'cut("{sel}", {a:.3f}, {b:.3f});')


def enter(sel: str, t: float, y: int = 26) -> None:
    js.append(f'enter("{sel}", {t:.3f}, {y});')


def slam(sel: str, t: float) -> None:
    js.append(f'slam("{sel}", {t:.3f});')


def stamp(sel: str, t: float) -> None:
    js.append(f'stamp("{sel}", {t:.3f});')


# scene cuts
for i in range(7):
    cut(f"#a{i + 1}", A[i], A[i + 1] if i < 6 else END)

# Act 1: problem
slam("#a1-title", at(0, 0.02))
js.append(f'tl.to("#a1-title", {{x:4, duration:0.05, repeat:5, yoyo:true}}, {at(0, 0.06):.3f});')
js.append(f'tl.to("#a1-title", {{x:0, duration:0.05}}, {at(0, 0.1):.3f});')
for i in range(3):
    t = at(0, 0.18 + i * 0.09)
    js.append(f'tl.fromTo("#a1-c{i}", {{y:90, x:0, rotation:0, opacity:0, scale:0.85}}, {{y:{50 - i * 8}, x:{(i - 1) * 400}, rotation:{(i - 1) * 8}, opacity:1, scale:1, duration:0.42, ease:"back.out(1.7)"}}, {t:.3f});')
    js.append(f'tl.fromTo("#a1-t{i}", {{opacity:0, y:10}}, {{opacity:1, y:0, duration:0.2}}, {t + 0.2:.3f});')
js.append(f'tl.fromTo("#a1-line", {{opacity:0, y:16}}, {{opacity:1, y:0, duration:0.3}}, {at(0, 0.3):.3f});')
js.append(f'tl.to("#a1-cards > div", {{x:0, y:0, rotation:0, scale:0.06, opacity:0, duration:0.7, ease:"expo.inOut", stagger:0.03}}, {at(0, 0.72):.3f});')
js.append(f'tl.fromTo("#a1-dot", {{scale:0}}, {{scale:1, duration:0.3, ease:"expo.out"}}, {at(0, 0.75):.3f});')
js.append(f'tl.to("#a1-dot", {{scale:26, opacity:0, duration:0.9, ease:"expo.in"}}, {at(0, 0.85):.3f});')

# Act 2: cost (short act: compact)
for i in range(3):
    t = at(1, 0.05 + i * 0.24)
    js.append(f'tl.fromTo("#a2-r{i}", {{opacity:0, x:-40}}, {{opacity:1, x:0, duration:0.3, ease:"power4.out"}}, {t:.3f});')
    js.append(f'tl.fromTo("#a2-s{i}", {{opacity:0, scale:1.4, rotation:-18}}, {{opacity:1, scale:1, rotation:-9, duration:0.4, ease:"elastic.out(1, 0.5)"}}, {t + 0.1:.3f});')
    js.append(f'tl.to("#a2-s{i}", {{opacity:0, duration:0.18}}, {t + 0.9:.3f});')
    js.append(f'tl.fromTo("#a2-p{i}", {{opacity:0, y:10}}, {{opacity:1, y:0, duration:0.25}}, {t + 1.1:.3f});')
js.append(f'tl.fromTo("#a2-head", {{opacity:0, y:-14}}, {{opacity:1, y:0, duration:0.3}}, {at(1, 0.01):.3f});')
js.append(f'tl.fromTo("#a2-scan", {{y:0, opacity:0}}, {{y:520, opacity:1, duration:1.1, ease:"power1.inOut"}}, {at(1, 0.6):.3f});')
js.append(f'tl.to("#a2-scan", {{opacity:0, duration:0.3}}, {at(1, 0.82):.3f});')

# Act 3: meet + MCP
enter("#a3-kicker", at(2, 0.02), 20)
js.append(f'tl.fromTo("#a3-shot", {{opacity:0, y:40, scale:0.96}}, {{opacity:1, y:0, scale:1, duration:0.5, ease:"power4.out"}}, {at(2, 0.08):.3f});')
js.append(f'tl.fromTo("#a3-shot img", {{scale:1.06}}, {{scale:1, duration:{(A[3] - A[2]) * 0.85:.3f}, ease:"none"}}, {at(2, 0.1):.3f});')
js.append(f'tl.fromTo("#a3-ring", {{opacity:0, scale:0.8, rotation:-30}}, {{opacity:1, scale:1, rotation:0, duration:0.6, ease:"back.out(1.4)"}}, {at(2, 0.2):.3f});')
for i in range(7):
    js.append(f'tl.fromTo("#a3-l{i}", {{opacity:0, scale:0}}, {{opacity:1, scale:1, duration:0.3, ease:"back.out(2)"}}, {at(2, 0.24) + i * 0.12:.3f});')
enter("#a3-line", at(2, 0.33))

# Act 4: live proof
js.append(f'tl.fromTo("#a4-bar", {{opacity:0, y:-12}}, {{opacity:1, y:0, duration:0.3}}, {at(3, 0.02):.3f});')
js.append(f'tl.fromTo("#a4-card", {{opacity:0, y:30, scale:0.97}}, {{opacity:1, y:0, scale:1, duration:0.45, ease:"power4.out"}}, {at(3, 0.05):.3f});')
js.append(f'tl.fromTo("#a4-hl", {{opacity:0, x:-16}}, {{opacity:1, x:0, duration:0.3}}, {at(3, 0.1):.3f});')
js.append(f'tl.fromTo("#a4-hr", {{opacity:0, x:16}}, {{opacity:1, x:0, duration:0.3}}, {at(3, 0.1):.3f});')
stamp("#a4-sL", at(3, 0.62))
stamp("#a4-sR", at(3, 0.64))
stamp("#a4-sT", at(3, 0.72))

# Act 5: run your own (MCP)
run_lines = [
    ("cmd", "$ git clone https://github.com/vaibhav4046/provenant"),
    ("cmd", "$ cd provenant && make up"),
    ("cmd", "$ make ingest"),
    ("ok", "Graph ready: 609 articles, 21,576 entities"),
    ("cmd", '$ claude mcp add provenant -- provenant-mcp'),
    ("cmt", "# or add the JSON block to OpenCode, Copilot, or ChatGPT"),
    ("cmd", "> provenant_check_sources()"),
    ("ok", "corpus connected  ·  sanctions 74,541  ·  50 rules"),
    ("cmd", "> your first risk question"),
]
for i, (kind, text) in enumerate(run_lines):
    t = at(4, 0.06 + i * 0.1)
    cls = "call" if kind == "cmd" else ("ok" if kind == "ok" else "cmt")
    js.append(f'tl.set("#r-l{i}", {{opacity: 1}}, {t:.3f});')
    if kind == "cmd":
        js.append(f'tl.fromTo("#r-l{i}", {{x:-14}}, {{x:0, duration:0.2, ease:"power4.out"}}, {t:.3f});')
js.append(f'tl.fromTo("#run-card", {{opacity:0, y:40, scale:0.97}}, {{opacity:1, y:0, scale:1, duration:0.45, ease:"power4.out"}}, {at(4, 0.01):.3f});')
enter("#run-title", at(4, 0.02), -16)
enter("#run-tag", at(4, 0.86), 16)

# Act 6: benchmark
enter("#a6-head", at(5, 0.02), -12)
for i, name in enumerate(("vector", "rerank", "provenant")):
    t = at(5, 0.08 + i * 0.05)
    js.append(f'tl.fromTo("#a6-bar-{name}", {{scaleX:0}}, {{scaleX:1, duration:0.7, ease:"back.out(1.4)", transformOrigin:"left center"}}, {t:.3f});')
    js.append(f'tl.fromTo("#a6-v-{name}", {{opacity:0, x:-10}}, {{opacity:1, x:0, duration:0.25}}, {t + 0.35:.3f});')
js.append(f'tl.fromTo("#a6-acc", {{opacity:0, x:40}}, {{opacity:1, x:0, duration:0.4, ease:"power4.out"}}, {at(5, 0.4):.3f});')
enter("#a6-seek", at(5, 0.62), 24)
js.append("tl.to(window.__seek, {v: %d, duration: 1.2, ease: \"expo.out\", onUpdate: () => { window.__seekEl.textContent = Math.round(window.__seek.v) + \" ms\"; }}, %.3f);" % (data["seek_after_ms"], at(5, 0.68)))
js.append(f'tl.fromTo("#a6-x100", {{opacity:0, scale:0.5}}, {{opacity:1, scale:1, duration:0.4, ease:"back.out(2)"}}, {at(5, 0.76):.3f});')

# Act 7: close (hold to END)
cmd = "make up && make eval"
for i, _ in enumerate(cmd):
    js.append(f'tl.set("#a7-c{i}", {{opacity: 1}}, {at(6, 0.02) + i * 0.035:.3f});')
enter("#a7-pill", at(6, 0.01), 24)
enter("#a7-word", at(6, 0.34), 20)
enter("#a7-badges", at(6, 0.42))
js.append(f'tl.fromTo("#a7-prove", {{opacity:0, scale:1.3}}, {{opacity:1, scale:1, duration:0.5, ease:"power4.out"}}, {at(6, 0.52):.3f});')
js.append(f'tl.to("#a7-prove", {{scale:1.02, duration:1.1, ease:"sine.inOut", yoyo:true, repeat:3}}, {at(6, 0.6):.3f});')

# Captions
for i, g in enumerate(CAPS):
    js.append(f'tl.set("#cap{i}", {{opacity: 1}}, {g["start"]:.3f});')
    js.append(f'tl.set("#cap{i}", {{opacity: 0}}, {g["end"]:.3f});')
    for j, w in enumerate(g["words"]):
        js.append(f'tl.to("#cw{i}_{j}", {{color:"#3B82F6", scale:1.08, duration:0.08, ease:"back.out(3)", overwrite:"auto"}}, {w["start_s"]:.3f});')
        js.append(f'tl.to("#cw{i}_{j}", {{color:"#F5F5F7", scale:1, duration:0.1, overwrite:"auto"}}, {w["end_s"]:.3f});')

ring = [
    ('<svg class="lg" viewBox="0 0 24 24" aria-hidden="true"><path fill-rule="evenodd" d="M18 19.5H6V4.5h12v15Zm-3-12H9v9h6v-9Z" fill="currentColor"/><path d="M15 10.5v6H9v-6h6Z" fill="currentColor" opacity="0.45"/></svg>', "OpenCode"),
    ((VIDEO / "assets" / "logos" / "claude-white.svg").read_text(encoding="utf-8"), "Claude"),
    ((VIDEO / "assets" / "logos" / "openai.svg").read_text(encoding="utf-8"), "ChatGPT"),
    ((VIDEO / "assets" / "logos" / "githubcopilot-white.svg").read_text(encoding="utf-8"), "Copilot"),
    ((VIDEO / "assets" / "logos" / "cursor-white.svg").read_text(encoding="utf-8"), "Cursor"),
    ((VIDEO / "assets" / "logos" / "antigravity-white.svg").read_text(encoding="utf-8"), "Antigravity"),
    ((VIDEO / "assets" / "logos" / "ollama-white.svg").read_text(encoding="utf-8"), "Ollama"),
]
ring_items = []
for i, (svg, _name) in enumerate(ring):
    ang = -90 + i * (360 / 7)
    ring_items.append(
        f'<div class="a3-l" id="a3-l{i}" style="transform:translate({230 * math.cos(math.radians(ang)):.1f}px,{230 * math.sin(math.radians(ang)):.1f}px)">{svg}</div>'
    )
ring_lines = "".join(
    f'<line x1="230" y1="230" x2="{230 + 230 * math.cos(math.radians(-90 + i * 360 / 7)):.1f}" y2="{230 + 230 * math.sin(math.radians(-90 + i * 360 / 7)):.1f}" />'
    for i in range(7)
)

hit = data["hit4_provenant"]
bars = "".join(
    f'<div class="a6-row"><span class="a6-name">{n}</span>'
    f'<span class="a6-track"><span class="a6-fill {cls}" id="a6-bar-{key}" style="width:{v / hit * 92:.1f}%"></span></span>'
    f'<span class="a6-val" id="a6-v-{key}">{v:.1f}%</span></div>'
    for key, n, v, cls in (
        ("vector", "Vector RAG", data["hit4_vector"], "gray"),
        ("rerank", "Reranked", data["hit4_rerank"], "gray"),
        ("provenant", "Provenant", data["hit4_provenant"], "blue"),
    )
)

LIVE_START = A[3] + 0.05 * (A[4] - A[3])
LIVE_DUR = 0.9 * (A[4] - A[3])

run_rows = "".join(
    f'<div class="tl {"call" if kind == "cmd" else ("ok" if kind == "ok" else "cmt")}" id="r-l{i}">'
    f'{"<b>&#8250;</b> " if kind == "cmd" else ""}{esc(text)}</div>'
    for i, (kind, text) in enumerate(run_lines)
)

html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1920, height=1080" />
<title>Provenant launch 90 s</title>
<script src="assets/gsap.min.js"></script>
{CSS}
<style>{EXTRA_CSS}</style>
</head>
<body>
<div id="root" data-composition-id="launch90" data-start="0" data-duration="{END}" data-width="1920" data-height="1080" data-fps="60">

  <div class="sc" id="a1">
    <div id="a1-title">RAG GUESSES.</div>
    <div id="a1-line">It misses the links, the changes, and the gaps.</div>
    <div id="a1-cards">
      <div class="g" id="a1-c0"><div class="a1-doc"></div><div class="a1-doc short"></div><span class="a1-tag" id="a1-t0">NO LINK</span></div>
      <div class="g" id="a1-c1"><div class="a1-doc"></div><div class="a1-doc short"></div><span class="a1-tag" id="a1-t1">STALE FACT</span></div>
      <div class="g" id="a1-c2"><div class="a1-doc"></div><div class="a1-doc short"></div><span class="a1-tag" id="a1-t2">MEMORY GUESS</span></div>
    </div>
    <div id="a1-dot"></div>
  </div>

  <div class="sc" id="a2">
    <div class="g" id="a2-card">
      <div id="a2-head">The cost of the blind spot</div>
      <div class="a2-row" id="a2-r0"><span class="a2-val">70%+</span><span class="a2-lab">FALSE SCREENING ALARMS</span><span class="a2-stamp" id="a2-s0">NOISE</span><span class="a2-pill" id="a2-p0">0-TOKEN TRIAGE</span></div>
      <div class="a2-row" id="a2-r1"><span class="a2-val">2&#8211;8 HRS</span><span class="a2-lab">MANUAL TIMELINE STITCHING</span><span class="a2-stamp" id="a2-s1">SLOW</span><span class="a2-pill" id="a2-p1">HYDRADB GRAPH</span></div>
      <div class="a2-row" id="a2-r2"><span class="a2-val">$45K&#8211;$125K</span><span class="a2-lab">LEGACY ENTERPRISE PLATFORMS</span><span class="a2-stamp" id="a2-s2">LOCKED OUT</span><span class="a2-pill" id="a2-p2">ZERO EXTRA KEYS</span></div>
      <div id="a2-scan"></div>
    </div>
  </div>

  <div class="sc" id="a3">
    <div id="a3-kicker">ONE MCP. <em>ZERO KEYS.</em></div>
    <div class="g" id="a3-shot"><img src="assets/connect.png" alt="Provenant connect dock"></div>
    <div id="a3-ring">
      <svg class="ring" viewBox="0 0 460 460" aria-hidden="true"><circle cx="230" cy="230" r="230"/>{ring_lines}</svg>
      {''.join(ring_items)}
    </div>
    <div id="a3-line">Connect to the AI you already pay for.</div>
  </div>

  <div class="sc" id="a4">
    <div id="a4-bar"><span class="k">One take &#183; real session &#183; no edits</span><span class="k">1920&#215;1080</span></div>
    <div id="a4-hl" class="a4-head">CLAUDE OPUS ALONE &#183; 15 s</div>
    <div id="a4-hr" class="a4-head">HAIKU + PROVENANT &#183; 26 s</div>
    <div class="g" id="a4-card">
      <video id="v-live" class="clip" src="assets/clips/clip_02_opus_vs_haiku.mp4" data-start="{LIVE_START:.3f}" data-duration="{LIVE_DUR:.2f}" data-media-start="0" data-track-index="1" muted playsinline></video>
      <div class="a4-stamp" id="a4-sL">0 / 3 SANCTIONS CAUGHT</div>
      <div class="a4-stamp" id="a4-sR">3 / 3 OPENSANCTIONS HELD</div>
      <div class="a4-stamp" id="a4-sT">2 TICKETS LOCKED</div>
    </div>
  </div>

  <div class="sc" id="a5">
    <div id="run-title">Run your own Provenant</div>
    <div class="g" id="run-card">
      <div class="a5-bar"><i></i><i></i><i></i><span style="margin-left:12px">terminal &#183; open source &#183; zero API keys</span></div>
      <div class="a5-body">{run_rows}</div>
    </div>
    <div id="run-tag">MCP &#183; one line</div>
  </div>

  <div class="sc" id="a6">
    <div id="a6-head">MultiHop-RAG &#183; {data['n_questions']} questions &#183; same Claude Haiku &#183; Hit@4</div>
    <div class="g" id="a6-chart">{bars}</div>
    <div class="g" id="a6-acc">
      <h3>Final accuracy</h3>
      <div class="a6-arow"><span>Vector RAG</span><b>{data['acc_vector']:.1f}%</b></div>
      <div class="a6-arow"><span>Reranked</span><b>{data['acc_rerank']:.1f}%</b></div>
      <div class="a6-arow hero"><span>Provenant</span><b>{data['acc_provenant']:.1f}%</b></div>
    </div>
    <div class="g mono" id="a6-seek">
      <div><span id="seek-num">{data['seek_before_ms']} ms</span><small>ANCHORED BOLT SEEK</small></div>
      <span id="a6-x100">100&#215;</span>
    </div>
  </div>

  <div class="sc" id="a7">
    <div id="a7-pill"><b>$</b><span style="opacity:1;color:#94A3B8">&#160;</span>{''.join(f'<span id="a7-c{i}">{ch}</span>' for i, ch in enumerate(cmd))}</div>
    <div id="a7-word">PROVENANT</div>
    <div id="a7-badges"><span>HYDRA DB</span><span>SELFGRAPH</span><span>MCP</span></div>
    <div id="a7-prove">PROVE IT.</div>
  </div>

  <div id="caps">
    {caps_html}
  </div>

  <audio id="mix" class="clip" src="assets/audio/master_audio90.wav" data-start="0" data-duration="{AUDIO_S:.3f}" data-track-index="2" data-volume="1"></audio>
</div>
<script>
window.__timelines = window.__timelines || {{}};
window.__seek = {{ v: {data['seek_before_ms']} }};
window.__seekEl = document.getElementById("seek-num");
(function () {{
  const tl = gsap.timeline({{ paused: true }});
  {chr(10).join('  ' + line for line in js)}
  tl.set({{}}, {{}}, {END});
  window.__timelines["launch90"] = tl;
}})();
</script>
</body>
</html>
"""

OUT.mkdir(parents=True, exist_ok=True)
(OUT / "index.html").write_text(html, encoding="utf-8")
print(f"wrote {OUT / 'index.html'}: {len(html)} chars, {len(CAPS)} caption groups, end {END}s, audio {AUDIO_S:.2f}s")
