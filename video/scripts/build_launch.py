"""Build video/index.html: the 16:9 Provenant launch composition.

Numbers come from video/src/verified_data.json (built from results/metrics.json),
scene cuts from video/src/narration_anchors.json (ElevenLabs word timestamps),
and terminal lines from the real MCP session log.

Run: .venv/Scripts/python.exe video/scripts/build_launch.py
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

data = json.loads((SRC / "verified_data.json").read_text(encoding="utf-8"))
words = json.loads((SRC / "narration_timestamps.json").read_text(encoding="utf-8"))
anchors = json.loads((SRC / "narration_anchors.json").read_text(encoding="utf-8"))
term = json.loads((SRC / "terminal_lines.json").read_text(encoding="utf-8"))

with wave.open(str(VIDEO / "assets" / "audio" / "master_audio.wav"), "rb") as wav:
    AUDIO_S = wav.getnframes() / wav.getframerate()

A = {a["index"]: a["start_s"] for a in anchors["anchors"]}
END = anchors["total_s"]


def word_time(needle: str, after: float, before: float) -> float:
    for w in words:
        if after <= w["start_s"] < before and needle.lower() in w["word"].lower():
            return w["start_s"]
    return after + (before - after) / 2


def esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def logo(name: str) -> str:
    path = VIDEO / "assets" / "logos" / name
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


# Official OpenCode mark geometry, scaled from opencode.ai/favicon.svg.
OPENCODE_SVG = (
    '<svg class="lg" viewBox="0 0 24 24" aria-hidden="true">'
    '<path fill-rule="evenodd" d="M18 19.5H6V4.5h12v15Zm-3-12H9v9h6v-9Z" fill="currentColor"/>'
    '<path d="M15 10.5v6H9v-6h6Z" fill="currentColor" opacity="0.45"/></svg>'
)

# ---------------------------------------------------------------- captions
CAPS: list[dict] = []
group: list[dict] = []
for w in words:
    group.append(w)
    if len(group) == 3:
        CAPS.append({"words": group, "start": group[0]["start_s"], "end": group[-1]["end_s"] + 0.12})
        group = []
if group:
    CAPS.append({"words": group, "start": group[0]["start_s"], "end": group[-1]["end_s"] + 0.3})
for i in range(len(CAPS) - 1):  # a pill never lingers into the next group's slot
    CAPS[i]["end"] = min(CAPS[i]["end"], CAPS[i + 1]["start"] - 0.03)

caps_html = "\n".join(
    f'<div class="cap" id="cap{i}">'
    + "".join(f'<span id="cw{i}_{j}">{esc(w["word"])}</span>' for j, w in enumerate(g["words"]))
    + "</div>"
    for i, g in enumerate(CAPS)
)

# ---------------------------------------------------------------- timeline JS
js: list[str] = []


def cut(sel: str, a: float, b: float) -> None:
    if a > 0:
        js.append(f'tl.set("{sel}", {{opacity: 1}}, {a:.3f});')
    if b < END - 0.01:
        js.append(f'tl.set("{sel}", {{opacity: 0}}, {b:.3f});')


def enter(sel: str, t: float, y: int = 30) -> None:
    js.append(
        f'tl.fromTo("{sel}", {{y:{y}, opacity:0, scale:0.92}}, '
        f'{{y:0, opacity:1, scale:1, duration:0.32, ease:"back.out(1.7)"}}, {t:.3f});'
    )


def stamp(sel: str, t: float) -> None:
    js.append(
        f'tl.fromTo("{sel}", {{scale:1.45, opacity:0}}, '
        f'{{scale:1, opacity:1, duration:0.55, ease:"elastic.out(1, 0.5)"}}, {t:.3f});'
    )


# Act 1: the problem
a1 = A[0]
cut("#a1", a1, A[1])
js.append(f'tl.fromTo("#a1-title", {{x:-140, opacity:0, skewX:-8}}, {{x:0, opacity:1, skewX:0, duration:0.34, ease:"power4.out"}}, {a1 + 0.10:.3f});')
js.append(f'tl.to("#a1-title", {{x:4, duration:0.05, repeat:5, yoyo:true, ease:"power1.inOut"}}, {a1 + 0.44:.3f});')
js.append(f'tl.to("#a1-title", {{x:0, duration:0.05}}, {a1 + 0.74:.3f});')
for i, _tag in enumerate(("NO LINK", "STALE FACT", "MEMORY GUESS")):
    t = a1 + 1.7 + i * 0.75
    js.append(
        f'tl.fromTo("#a1-c{i}", {{y:90, x:0, rotation:0, opacity:0, scale:0.85}}, '
        f'{{y:{50 - i * 8}, x:{(i - 1) * 400}, rotation:{(i - 1) * 8}, opacity:1, scale:1, '
        f'duration:0.42, ease:"back.out(1.7)"}}, {t:.3f});'
    )
    js.append(f'tl.fromTo("#a1-t{i}", {{opacity:0, y:10}}, {{opacity:1, y:0, duration:0.2}}, {t + 0.3:.3f});')
js.append(f'tl.fromTo("#a1-line", {{opacity:0, y:16}}, {{opacity:1, y:0, duration:0.3}}, {a1 + 3.4:.3f});')
js.append(f'tl.to("#a1-cards > div", {{x:0, y:0, rotation:0, scale:0.06, opacity:0, duration:0.7, ease:"expo.inOut", stagger:0.03}}, {a1 + 7.6:.3f});')
js.append(f'tl.fromTo("#a1-dot", {{scale:0}}, {{scale:1, duration:0.3, ease:"expo.out"}}, {a1 + 7.9:.3f});')
js.append(f'tl.to("#a1-dot", {{scale:26, opacity:0, duration:0.9, ease:"expo.in"}}, {a1 + 8.9:.3f});')

# Act 2: the cost ledger
a2 = A[1]
cut("#a2", a2, A[2])
rows = [
    ("70%+", "FALSE SCREENING ALARMS", "NOISE", "0-TOKEN TRIAGE", "seventy"),
    ("2\u20138 HRS", "MANUAL TIMELINE STITCHING", "SLOW", "HYDRADB GRAPH", "Two"),
    ("$45K\u2013$125K", "LEGACY ENTERPRISE PLATFORMS", "LOCKED OUT", "ZERO EXTRA KEYS", "forty-five"),
]
js.append(f'tl.fromTo("#a2-head", {{opacity:0, y:-14}}, {{opacity:1, y:0, duration:0.3}}, {a2 + 0.2:.3f});')
for i, (_val, _label, _tag, _pill, needle) in enumerate(rows):
    t = word_time(needle, a2, A[2])
    js.append(f'tl.fromTo("#a2-r{i}", {{opacity:0, x:-40}}, {{opacity:1, x:0, duration:0.3, ease:"power4.out"}}, {t:.3f});')
    js.append(
        f'tl.fromTo("#a2-s{i}", {{opacity:0, scale:1.4, rotation:-18}}, '
        f'{{opacity:1, scale:1, rotation:-9, duration:0.4, ease:"elastic.out(1, 0.5)"}}, {t + 0.15:.3f});'
    )
    js.append(f'tl.to("#a2-s{i}", {{opacity:0, duration:0.18}}, {t + 1.9:.3f});')
    js.append(f'tl.fromTo("#a2-p{i}", {{opacity:0, y:10}}, {{opacity:1, y:0, duration:0.25}}, {t + 2.2:.3f});')
js.append(f'tl.fromTo("#a2-scan", {{y:0, opacity:0}}, {{y:520, opacity:1, duration:1.1, ease:"power1.inOut"}}, {a2 + 5.6:.3f});')
js.append(f'tl.to("#a2-scan", {{opacity:0, duration:0.3}}, {a2 + 6.8:.3f});')

# Act 3: meet Provenant
a3 = A[2]
cut("#a3", a3, A[3])
js.append(f'tl.fromTo("#a3-kicker", {{opacity:0, y:20}}, {{opacity:1, y:0, duration:0.3}}, {a3 + 0.1:.3f});')
js.append(f'tl.fromTo("#a3-shot", {{opacity:0, y:40, scale:0.96}}, {{opacity:1, y:0, scale:1, duration:0.5, ease:"power4.out"}}, {a3 + 0.9:.3f});')
zoom = A[3] - a3 - 1.2
js.append(f'tl.fromTo("#a3-shot img", {{scale:1.06}}, {{scale:1, duration:{zoom:.3f}, ease:"none"}}, {a3 + 1.0:.3f});')
js.append(f'tl.fromTo("#a3-ring", {{opacity:0, scale:0.8, rotation:-30}}, {{opacity:1, scale:1, rotation:0, duration:0.6, ease:"back.out(1.4)"}}, {a3 + 2.2:.3f});')
for i in range(7):
    js.append(f'tl.fromTo("#a3-l{i}", {{opacity:0, scale:0}}, {{opacity:1, scale:1, duration:0.3, ease:"back.out(2)"}}, {a3 + 2.5 + i * 0.14:.3f});')
js.append(f'tl.fromTo("#a3-line", {{opacity:0}}, {{opacity:1, duration:0.3}}, {a3 + 4.0:.3f});')

# Act 4: live proof
a4 = A[3]
cut("#a4", a4, A[4])
js.append(f'tl.fromTo("#a4-bar", {{opacity:0, y:-12}}, {{opacity:1, y:0, duration:0.3}}, {a4 + 0.2:.3f});')
js.append(f'tl.fromTo("#a4-card", {{opacity:0, y:30, scale:0.97}}, {{opacity:1, y:0, scale:1, duration:0.45, ease:"power4.out"}}, {a4 + 0.5:.3f});')
js.append(f'tl.fromTo("#a4-hl", {{opacity:0, x:-16}}, {{opacity:1, x:0, duration:0.3}}, {a4 + 1.2:.3f});')
js.append(f'tl.fromTo("#a4-hr", {{opacity:0, x:16}}, {{opacity:1, x:0, duration:0.3}}, {a4 + 1.2:.3f});')
stamp("#a4-sL", a4 + 9.0)
stamp("#a4-sR", a4 + 9.2)
stamp("#a4-sT", a4 + 10.2)

# Act 5a: live MCP terminal
a5 = A[4]
cut("#a5-term", a5, a5 + 13.3)
cut("#a5-graph", a5 + 13.3, A[5])
js.append(f'tl.fromTo("#a5-win", {{opacity:0, y:40, scale:0.97}}, {{opacity:1, y:0, scale:1, duration:0.45, ease:"power4.out"}}, {a5 + 0.2:.3f});')
shown = [ln for ln in term if ln["kind"] in ("call", "result", "say")][:15]
for i, ln in enumerate(shown):
    t = a5 + 0.7 + i * 0.62
    js.append(f'tl.set("#a5-l{i}", {{opacity: 1}}, {t:.3f});')
    if ln["kind"] == "call":
        js.append(f'tl.fromTo("#a5-l{i}", {{x:-14}}, {{x:0, duration:0.2, ease:"power4.out"}}, {t:.3f});')

# Act 5b: graph + counters + inbox
js.append(f'tl.fromTo("#a5-gwin", {{opacity:0, x:60}}, {{opacity:1, x:0, duration:0.4, ease:"power4.out"}}, {a5 + 13.6:.3f});')
for i in range(3):
    enter(f"#a5-c{i}", a5 + 14.2 + i * 0.5, 18)
js.append(f'tl.fromTo("#a5-path", {{opacity:0}}, {{opacity:1, duration:0.3}}, {a5 + 15.0:.3f});')
js.append(f'tl.fromTo("#a5-badge", {{opacity:0, scale:1.3}}, {{opacity:1, scale:1, duration:0.4, ease:"elastic.out(1, 0.6)"}}, {a5 + 20.8:.3f});')

# Act 6: benchmark
a6 = A[5]
cut("#a6", a6, A[6])
js.append(f'tl.fromTo("#a6-head", {{opacity:0, y:-12}}, {{opacity:1, y:0, duration:0.3}}, {a6 + 0.2:.3f});')
for i, name in enumerate(("vector", "rerank", "provenant")):
    t = a6 + 1.2 + i * 0.55
    js.append(f'tl.fromTo("#a6-bar-{name}", {{scaleX:0}}, {{scaleX:1, duration:0.7, ease:"back.out(1.4)", transformOrigin:"left center"}}, {t:.3f});')
    js.append(f'tl.fromTo("#a6-v-{name}", {{opacity:0, x:-10}}, {{opacity:1, x:0, duration:0.25}}, {t + 0.35:.3f});')
js.append(f'tl.fromTo("#a6-acc", {{opacity:0, x:40}}, {{opacity:1, x:0, duration:0.4, ease:"power4.out"}}, {a6 + 6.4:.3f});')
js.append(f'tl.fromTo("#a6-seek", {{opacity:0, y:24}}, {{opacity:1, y:0, duration:0.35}}, {a6 + 11.6:.3f});')
js.append(
    "tl.to(window.__seek, {v: %d, duration: 1.2, ease: \"expo.out\", onUpdate: () => { "
    "window.__seekEl.textContent = Math.round(window.__seek.v) + \" ms\"; }}, %.3f);"
    % (data["seek_after_ms"], a6 + 12.2)
)
js.append(f'tl.fromTo("#a6-x100", {{opacity:0, scale:0.5}}, {{opacity:1, scale:1, duration:0.4, ease:"back.out(2)"}}, {a6 + 13.3:.3f});')

# Act 7: close
a7 = A[6]
cut("#a7", a7, END)
cmd = "make up && make eval"
for i, _ch in enumerate(cmd):
    js.append(f'tl.set("#a7-c{i}", {{opacity: 1}}, {a7 + 0.5 + i * 0.045:.3f});')
js.append(f'tl.fromTo("#a7-pill", {{opacity:0, y:24}}, {{opacity:1, y:0, duration:0.35}}, {a7 + 0.3:.3f});')
js.append(f'tl.fromTo("#a7-word", {{opacity:0, y:20}}, {{opacity:1, y:0, duration:0.4}}, {a7 + 3.4:.3f});')
js.append(f'tl.fromTo("#a7-badges", {{opacity:0}}, {{opacity:1, duration:0.35}}, {a7 + 4.1:.3f});')
js.append(f'tl.fromTo("#a7-prove", {{opacity:0, scale:1.3}}, {{opacity:1, scale:1, duration:0.5, ease:"power4.out"}}, {a7 + 5.2:.3f});')
js.append(f'tl.to("#a7-prove", {{scale:1.02, duration:1.1, ease:"sine.inOut", yoyo:true, repeat:1}}, {a7 + 5.9:.3f});')

# Captions, word-synced
for i, g in enumerate(CAPS):
    js.append(f'tl.set("#cap{i}", {{opacity: 1}}, {g["start"]:.3f});')
    js.append(f'tl.set("#cap{i}", {{opacity: 0}}, {g["end"]:.3f});')
    for j, w in enumerate(g["words"]):
        js.append(
            f'tl.to("#cw{i}_{j}", {{color:"#3B82F6", scale:1.08, duration:0.08, ease:"back.out(3)", overwrite:"auto"}}, {w["start_s"]:.3f});'
        )
        js.append(f'tl.to("#cw{i}_{j}", {{color:"#F5F5F7", scale:1, duration:0.1, overwrite:"auto"}}, {w["end_s"]:.3f});')

# ---------------------------------------------------------------- markup
term_rows = []
for i, ln in enumerate([ln for ln in term if ln["kind"] in ("call", "result", "say")][:15]):
    short = ln["text"] if len(ln["text"]) <= 92 else ln["text"][:91].rstrip() + "\u2026"
    text = esc(short)
    if ln["kind"] == "call":
        term_rows.append(f'<div class="tl call" id="a5-l{i}"><b>&#8250;</b> {text}</div>')
    elif ln["kind"] == "say":
        term_rows.append(f'<div class="tl say" id="a5-l{i}">{text}</div>')
    else:
        term_rows.append(f'<div class="tl res" id="a5-l{i}">{text}</div>')

ring = [
    (OPENCODE_SVG, "OpenCode"),
    (logo("claude-white.svg"), "Claude"),
    (logo("openai.svg"), "ChatGPT"),
    (logo("githubcopilot-white.svg"), "Copilot"),
    (logo("cursor-white.svg"), "Cursor"),
    (logo("antigravity-white.svg"), "Antigravity"),
    (logo("ollama-white.svg"), "Ollama"),
]
ring_items = []
for i, (svg, _name) in enumerate(ring):
    ang = -90 + i * (360 / 7)
    x = 230 * math.cos(math.radians(ang))
    y = 230 * math.sin(math.radians(ang))
    ring_items.append(f'<div class="a3-l" id="a3-l{i}" style="transform:translate({x:.1f}px,{y:.1f}px)">{svg}</div>')
ring_lines = "".join(
    f'<line x1="230" y1="230" x2="{230 + 230 * math.cos(math.radians(-90 + i * 360 / 7)):.1f}" '
    f'y2="{230 + 230 * math.sin(math.radians(-90 + i * 360 / 7)):.1f}" />'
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

html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=1920, height=1080" />
<title>Provenant launch 16:9</title>
<script src="assets/gsap.min.js"></script>
<style>
@font-face {{ font-family: "Geist"; src: url("assets/fonts/geist-sans-latin-400-normal.woff2") format("woff2"); font-weight: 400; }}
@font-face {{ font-family: "Geist"; src: url("assets/fonts/geist-sans-latin-500-normal.woff2") format("woff2"); font-weight: 500; }}
@font-face {{ font-family: "Geist"; src: url("assets/fonts/geist-sans-latin-700-normal.woff2") format("woff2"); font-weight: 700; }}
@font-face {{ font-family: "Geist"; src: url("assets/fonts/geist-sans-latin-800-normal.woff2") format("woff2"); font-weight: 800; }}
@font-face {{ font-family: "Geist"; src: url("assets/fonts/geist-sans-latin-900-normal.woff2") format("woff2"); font-weight: 900; }}
@font-face {{ font-family: "JB"; src: url("assets/fonts/jetbrains-mono-latin-500-normal.woff2") format("woff2"); font-weight: 500; }}
@font-face {{ font-family: "JB"; src: url("assets/fonts/jetbrains-mono-latin-700-normal.woff2") format("woff2"); font-weight: 700; }}
:root {{
  --ink: #F5F5F7; --ink2: #94A3B8; --blue: #3B82F6; --red: #EF4444;
  --line: rgba(255,255,255,0.14); --glass: rgba(255,255,255,0.06);
}}
* {{ margin: 0; padding: 0; box-sizing: border-box; }}
html, body {{ width: 1920px; height: 1080px; overflow: hidden; background: #05070B; }}
#root {{ position: absolute; inset: 0; overflow: hidden; color: var(--ink); font-family: "Geist", sans-serif;
  background:
    radial-gradient(1400px 700px at 50% -10%, rgba(59,130,246,0.10), transparent 60%),
    radial-gradient(1000px 600px at 50% 115%, rgba(148,163,184,0.07), transparent 60%),
    #05070B; }}
.sc {{ position: absolute; inset: 0; opacity: 0; overflow: hidden; }}
.g {{ background: var(--glass); border: 1px solid var(--line); border-radius: 20px;
  backdrop-filter: blur(22px);
  box-shadow: 0 30px 80px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.06); }}
.k {{ font: 500 20px/1.2 "JB", monospace; letter-spacing: 0.18em; text-transform: uppercase; color: var(--ink2); }}

/* Act 1 */
#a1-title {{ position: absolute; left: 0; right: 0; top: 300px; text-align: center;
  font-size: 170px; font-weight: 900; letter-spacing: -0.05em; line-height: 0.9; color: var(--red); }}
#a1-line {{ position: absolute; left: 0; right: 0; top: 520px; text-align: center;
  font-size: 40px; font-weight: 500; color: var(--ink2); }}
#a1-cards {{ position: absolute; left: 960px; top: 640px; }}
#a1-cards > div {{ position: absolute; width: 300px; height: 150px; margin: -75px 0 0 -150px; padding: 20px 22px; }}
.a1-tag {{ display: inline-block; margin-top: 56px; padding: 8px 14px; border-radius: 999px;
  border: 1px solid rgba(239,68,68,0.65); color: #FECACA; background: rgba(239,68,68,0.12);
  font: 700 18px "JB", monospace; letter-spacing: 0.08em; }}
.a1-doc {{ height: 46px; border-radius: 8px; background: rgba(255,255,255,0.08); margin-bottom: 8px; }}
.a1-doc.short {{ width: 62%; }}
#a1-dot {{ position: absolute; left: 954px; top: 634px; width: 12px; height: 12px; border-radius: 50%;
  background: var(--blue); box-shadow: 0 0 24px rgba(59,130,246,0.9); }}

/* Act 2 */
#a2-card {{ position: absolute; left: 460px; top: 170px; width: 1000px; height: 620px; padding: 40px 50px; overflow: hidden; }}
#a2-head {{ font: 500 22px "JB", monospace; letter-spacing: 0.16em; color: var(--ink2); text-transform: uppercase; }}
.a2-row {{ position: relative; display: grid; grid-template-columns: 300px 1fr 190px; align-items: center;
  gap: 22px; height: 158px; border-bottom: 1px solid rgba(255,255,255,0.08); }}
.a2-val {{ font-size: 56px; font-weight: 800; letter-spacing: -0.03em; }}
.a2-lab {{ font-size: 24px; font-weight: 500; color: var(--ink2); max-width: 330px; line-height: 1.2; }}
.a2-stamp {{ justify-self: end; padding: 8px 14px; border: 2px solid var(--red); border-radius: 8px;
  color: var(--red); font: 700 20px "JB", monospace; letter-spacing: 0.06em; transform: rotate(-9deg); }}
.a2-pill {{ position: absolute; right: 0; padding: 7px 14px; border-radius: 999px;
  border: 1px solid rgba(59,130,246,0.7); background: rgba(59,130,246,0.14); color: #DBEAFE;
  font: 700 17px "JB", monospace; }}
#a2-scan {{ position: absolute; left: 0; right: 0; top: 60px; height: 3px;
  background: linear-gradient(90deg, transparent, #3B82F6, transparent); box-shadow: 0 0 30px rgba(59,130,246,0.9); opacity: 0; }}

/* Act 3 */
#a3-kicker {{ position: absolute; left: 110px; top: 100px; font-size: 64px; font-weight: 900; letter-spacing: -0.04em; }}
#a3-kicker em {{ font-style: normal; color: var(--blue); }}
#a3-shot {{ position: absolute; left: 110px; top: 260px; width: 900px; height: 520px; padding: 12px; overflow: hidden; }}
#a3-shot img {{ width: 100%; height: 100%; object-fit: cover; border-radius: 12px; display: block; }}
#a3-ring {{ position: absolute; left: 1280px; top: 250px; width: 460px; height: 460px; }}
#a3-ring svg.ring {{ position: absolute; inset: 0; width: 100%; height: 100%; }}
#a3-ring svg.ring circle {{ fill: none; stroke: rgba(59,130,246,0.55); stroke-width: 1.2; stroke-dasharray: 3 6; }}
#a3-ring svg.ring line {{ stroke: rgba(148,163,184,0.28); stroke-width: 1; }}
.a3-l {{ position: absolute; left: 230px; top: 230px; width: 0; height: 0; }}
.a3-l .lg {{ width: 46px; height: 46px; margin: -23px 0 0 -23px; color: var(--ink); }}
#a3-line {{ position: absolute; left: 110px; top: 840px; font-size: 30px; color: var(--ink2); }}

/* Act 4 */
#a4-bar {{ position: absolute; left: 80px; right: 80px; top: 48px; display: flex; justify-content: space-between; align-items: center; }}
#a4-card {{ position: absolute; left: 80px; top: 118px; width: 1760px; height: 790px; padding: 14px; }}
#a4-card video {{ width: 100%; height: 100%; object-fit: cover; border-radius: 12px; display: block; }}
.a4-head {{ position: absolute; top: 76px; display: flex; align-items: center; gap: 14px; font: 700 24px "JB", monospace; letter-spacing: 0.04em; }}
#a4-hl {{ left: 110px; color: #FECACA; }}
#a4-hr {{ right: 110px; color: #DBEAFE; }}
.a4-head::before {{ content: ""; width: 120px; height: 2px; display: block; }}
#a4-hl::before {{ background: var(--red); }}
#a4-hr::before {{ background: var(--blue); }}
.a4-stamp {{ position: absolute; padding: 12px 18px; border-radius: 10px; font: 700 26px "JB", monospace;
  letter-spacing: 0.04em; opacity: 0; }}
#a4-sL {{ left: 40px; top: 700px; color: #FECACA; border: 2px solid var(--red); background: rgba(5,7,11,0.82); }}
#a4-sR {{ right: 40px; top: 640px; color: #DBEAFE; border: 2px solid var(--blue); background: rgba(5,7,11,0.82); }}
#a4-sT {{ right: 40px; top: 718px; color: #DBEAFE; border: 2px solid var(--blue); background: rgba(5,7,11,0.82); }}

/* Act 5 */
#a5-win {{ position: absolute; left: 300px; top: 120px; width: 1320px; height: 700px; overflow: hidden; }}
.a5-bar {{ display: flex; align-items: center; gap: 10px; height: 52px; padding: 0 20px;
  border-bottom: 1px solid rgba(255,255,255,0.08); font: 500 18px "JB", monospace; color: var(--ink2); }}
.a5-bar i {{ width: 11px; height: 11px; border-radius: 50%; background: rgba(255,255,255,0.18); display: block; }}
.a5-body {{ padding: 20px 26px; display: flex; flex-direction: column; gap: 10px; }}
.tl {{ opacity: 0; font: 500 20px/1.3 "JB", monospace; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.tl.call {{ color: var(--ink); }}
.tl.call b {{ color: var(--blue); }}
.tl.res {{ color: var(--ink2); padding-left: 22px; }}
.tl.say {{ color: #CBD5E1; font-style: italic; }}
#a5-graph {{ position: absolute; inset: 0; }}
#a5-gwin {{ position: absolute; left: 80px; top: 130px; width: 1120px; height: 580px; padding: 24px; }}
#a5-path {{ width: 100%; height: 100%; }}
#a5-path .node {{ fill: #1E293B; stroke: rgba(255,255,255,0.62); stroke-width: 1.8; }}
#a5-path .node.on {{ stroke: var(--blue); stroke-width: 2.4; }}
#a5-path .edge {{ stroke: var(--blue); stroke-width: 2.4; fill: none; }}
#a5-path .edge.old {{ stroke: var(--red); stroke-width: 2; stroke-dasharray: 7 7; fill: none; }}
#a5-path text {{ fill: var(--ink2); font: 500 15px "JB", monospace; }}
#a5-path text.hl {{ fill: var(--ink); font-weight: 700; }}
.a5-counter {{ position: absolute; left: 1250px; width: 580px; padding: 14px 24px; }}
.a5-counter b {{ display: block; font-size: 54px; font-weight: 900; letter-spacing: -0.03em; line-height: 1; }}
.a5-counter span {{ font: 500 17px "JB", monospace; letter-spacing: 0.14em; color: var(--ink2); }}
#a5-c0 {{ top: 130px; }} #a5-c1 {{ top: 252px; }} #a5-c2 {{ top: 374px; }}
#a5-badge {{ position: absolute; left: 1250px; top: 500px; width: 580px; display: flex; align-items: center; gap: 14px;
  padding: 14px 22px; border-radius: 14px; border: 1px solid rgba(59,130,246,0.7); background: rgba(59,130,246,0.12);
  font: 700 18px "JB", monospace; color: #DBEAFE; }}
#a5-badge i {{ width: 26px; height: 26px; border-radius: 50%; border: 2px solid var(--blue); display: grid; place-items: center; font-style: normal; font-size: 15px; }}
#a5-inbox {{ position: absolute; left: 1250px; top: 590px; width: 580px; height: 330px; padding: 10px; }}
#a5-inbox video {{ width: 100%; height: 100%; object-fit: cover; border-radius: 10px; display: block; }}

/* Act 6 */
#a6-head {{ position: absolute; left: 120px; top: 80px; font: 500 24px "JB", monospace; color: var(--ink2); letter-spacing: 0.06em; }}
#a6-chart {{ position: absolute; left: 120px; top: 170px; width: 1060px; height: 520px; padding: 40px 50px; }}
.a6-row {{ display: grid; grid-template-columns: 190px 1fr 150px; align-items: center; gap: 20px; height: 140px; }}
.a6-name {{ font-size: 28px; font-weight: 600; color: var(--ink2); }}
.a6-track {{ height: 44px; border-radius: 8px; background: rgba(255,255,255,0.05); overflow: hidden; }}
.a6-fill {{ display: block; height: 100%; border-radius: 8px; }}
.a6-fill.gray {{ background: rgba(148,163,184,0.55); }}
.a6-fill.blue {{ background: var(--blue); box-shadow: 0 0 40px rgba(59,130,246,0.45); }}
.a6-val {{ font: 700 34px "JB", monospace; text-align: right; }}
#a6-acc {{ position: absolute; left: 1230px; top: 170px; width: 570px; height: 300px; padding: 30px 38px; }}
#a6-acc h3 {{ font: 500 20px "JB", monospace; letter-spacing: 0.16em; color: var(--ink2); text-transform: uppercase; margin-bottom: 16px; }}
.a6-arow {{ display: flex; justify-content: space-between; padding: 11px 0; border-bottom: 1px solid rgba(255,255,255,0.08); font-size: 24px; }}
.a6-arow b {{ font-family: "JB", monospace; font-weight: 700; }}
.a6-arow.hero b {{ color: var(--blue); }}
#a6-seek {{ position: absolute; left: 1230px; top: 510px; width: 570px; height: 180px; padding: 24px 38px; display: flex; align-items: center; gap: 26px; }}
#seek-num {{ font: 800 54px "JB", monospace; min-width: 200px; }}
#a6-x100 {{ padding: 8px 16px; border-radius: 999px; border: 1px solid rgba(59,130,246,0.7); color: #DBEAFE;
  background: rgba(59,130,246,0.14); font: 700 24px "JB", monospace; }}
#a6-seek small {{ display: block; font: 500 16px "JB", monospace; color: var(--ink2); letter-spacing: 0.12em; }}

/* Act 7 */
#a7-pill {{ position: absolute; left: 50%; top: 240px; transform: translateX(-50%);
  padding: 22px 40px; border-radius: 16px; background: rgba(255,255,255,0.05); border: 1px solid var(--line);
  font: 700 34px "JB", monospace; white-space: pre; }}
#a7-pill b {{ color: var(--blue); margin-right: 12px; }}
#a7-pill span {{ opacity: 0; }}
#a7-word {{ position: absolute; left: 0; right: 0; top: 390px; text-align: center; font-size: 150px; font-weight: 900; letter-spacing: -0.05em; }}
#a7-badges {{ position: absolute; left: 0; right: 0; top: 580px; text-align: center; }}
#a7-badges span {{ display: inline-block; margin: 0 8px; padding: 8px 18px; border-radius: 999px;
  border: 1px solid var(--line); font: 700 20px "JB", monospace; letter-spacing: 0.12em; color: var(--ink2); }}
#a7-prove {{ position: absolute; left: 0; right: 0; top: 650px; text-align: center; font-size: 190px; font-weight: 900;
  letter-spacing: -0.05em; color: var(--blue); }}

/* Captions */
#caps {{ position: absolute; left: 0; right: 0; bottom: 44px; height: 64px; }}
.cap {{ position: absolute; left: 50%; bottom: 0; transform: translateX(-50%); display: flex; gap: 18px;
  padding: 14px 28px; border-radius: 16px; background: rgba(5,7,11,0.66); border: 1px solid rgba(255,255,255,0.10);
  backdrop-filter: blur(16px); font-family: "Geist", sans-serif; font-weight: 900; font-size: 32px; line-height: 1;
  letter-spacing: 0.02em; text-transform: uppercase; white-space: nowrap; opacity: 0; }}
.cap span {{ display: inline-block; }}
</style>
</head>
<body>
<div id="root" data-composition-id="launch" data-start="0" data-duration="{END}" data-width="1920" data-height="1080">

  <!-- Act 1: the problem -->
  <div class="sc" id="a1">
    <div id="a1-title">RAG GUESSES.</div>
    <div id="a1-line">Flat search finds passages. It misses the links, the changes, and the gaps.</div>
    <div id="a1-cards">
      <div class="g" id="a1-c0"><div class="a1-doc"></div><div class="a1-doc short"></div><span class="a1-tag" id="a1-t0">NO LINK</span></div>
      <div class="g" id="a1-c1"><div class="a1-doc"></div><div class="a1-doc short"></div><span class="a1-tag" id="a1-t1">STALE FACT</span></div>
      <div class="g" id="a1-c2"><div class="a1-doc"></div><div class="a1-doc short"></div><span class="a1-tag" id="a1-t2">MEMORY GUESS</span></div>
    </div>
    <div id="a1-dot"></div>
  </div>

  <!-- Act 2: the cost -->
  <div class="sc" id="a2">
    <div class="g" id="a2-card">
      <div id="a2-head">The cost of the blind spot</div>
      <div class="a2-row" id="a2-r0"><span class="a2-val">70%+</span><span class="a2-lab">FALSE SCREENING ALARMS</span><span class="a2-stamp" id="a2-s0">NOISE</span><span class="a2-pill" id="a2-p0">0-TOKEN TRIAGE</span></div>
      <div class="a2-row" id="a2-r1"><span class="a2-val">2&#8211;8 HRS</span><span class="a2-lab">MANUAL TIMELINE STITCHING</span><span class="a2-stamp" id="a2-s1">SLOW</span><span class="a2-pill" id="a2-p1">HYDRADB GRAPH</span></div>
      <div class="a2-row" id="a2-r2"><span class="a2-val">$45K&#8211;$125K</span><span class="a2-lab">LEGACY ENTERPRISE PLATFORMS</span><span class="a2-stamp" id="a2-s2">LOCKED OUT</span><span class="a2-pill" id="a2-p2">ZERO EXTRA KEYS</span></div>
      <div id="a2-scan"></div>
    </div>
  </div>

  <!-- Act 3: meet Provenant -->
  <div class="sc" id="a3">
    <div id="a3-kicker">ONE MCP. <em>ZERO KEYS.</em></div>
    <div class="g" id="a3-shot"><img src="assets/connect.png" alt="Provenant connect dock"></div>
    <div id="a3-ring">
      <svg class="ring" viewBox="0 0 460 460" aria-hidden="true"><circle cx="230" cy="230" r="230"/>{ring_lines}</svg>
      {''.join(ring_items)}
    </div>
    <div id="a3-line">Plug Provenant into the AI you already pay for.</div>
  </div>

  <!-- Act 4: live proof -->
  <div class="sc" id="a4">
    <div id="a4-bar"><span class="k">One take &#183; real session &#183; no edits</span><span class="k">1920&#215;1080</span></div>
    <div id="a4-hl" class="a4-head">CLAUDE OPUS ALONE &#183; 15 s</div>
    <div id="a4-hr" class="a4-head">HAIKU + PROVENANT &#183; 26 s</div>
    <div class="g" id="a4-card">
      <video id="v-live" class="clip" src="assets/clips/clip_02_opus_vs_haiku.mp4" data-start="{a4 + 0.8:.3f}" data-duration="12" data-media-start="0" data-track-index="1" muted playsinline></video>
      <div class="a4-stamp" id="a4-sL">0 / 3 SANCTIONS CAUGHT</div>
      <div class="a4-stamp" id="a4-sR">3 / 3 OPENSANCTIONS HELD</div>
      <div class="a4-stamp" id="a4-sT">2 TICKETS LOCKED</div>
    </div>
  </div>

  <!-- Act 5: live MCP, graph, inbox -->
  <div class="sc" id="a5-term">
    <div class="g" id="a5-win">
      <div class="a5-bar"><i></i><i></i><i></i><span style="margin-left:12px">OpenCode &#183; provenant-mcp &#183; ses_provenant_demo</span></div>
      <div class="a5-body">
        {''.join(term_rows)}
      </div>
    </div>
  </div>
  <div class="sc" id="a5-graph">
    <div class="g" id="a5-gwin">
      <svg id="a5-path" viewBox="0 0 1040 500" aria-hidden="true">
        <path class="edge old" d="M 322 250 C 380 160, 420 160, 478 250" />
        <path class="edge" d="M 202 250 L 278 250" />
        <path class="edge" d="M 522 250 L 618 250" />
        <path class="edge" d="M 658 240 C 700 220, 710 195, 738 186" />
        <path class="edge" d="M 658 260 C 700 280, 710 315, 738 324" />
        <circle class="node" cx="180" cy="250" r="22" />
        <circle class="node on" cx="300" cy="250" r="22" />
        <circle class="node on" cx="500" cy="250" r="22" />
        <circle class="node on" cx="640" cy="250" r="22" />
        <circle class="node" cx="760" cy="180" r="22" />
        <circle class="node" cx="760" cy="330" r="22" />
        <text x="140" y="300">Acme</text>
        <text x="250" y="300">SPV-4</text>
        <text x="452" y="300" class="hl">HoldCo</text>
        <text x="596" y="300" class="hl">Globex</text>
        <text x="700" y="150">2021 filing</text>
        <text x="700" y="380">2024 filing</text>
        <text x="330" y="120" class="hl">superseded</text>
        <text x="40" y="50">HydraDB path &#183; blue = current, red dashed = superseded</text>
      </svg>
    </div>
    <div class="g a5-counter" id="a5-c0"><b>{data['news_entities']:,}</b><span>ENTITIES</span></div>
    <div class="g a5-counter" id="a5-c1"><b>{data['sanctions_entities']:,}</b><span>OPENSANCTIONS</span></div>
    <div class="g a5-counter" id="a5-c2"><b>SUPERSEDE</b><span>CONTRADICTION</span></div>
    <div id="a5-badge"><i>&#10003;</i> SHA-256 AUDIT VERIFIED</div>
    <div class="g" id="a5-inbox"><video id="v-dash" class="clip" src="assets/clips/clip_04_dashboard_inbox.mp4" data-start="{a5 + 16.3:.3f}" data-duration="9" data-media-start="0" data-track-index="1" muted playsinline></video></div>
  </div>

  <!-- Act 6: benchmark -->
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

  <!-- Act 7: close -->
  <div class="sc" id="a7">
    <div id="a7-pill"><b>$</b><span style="opacity:1;color:#94A3B8">&#160;</span>{''.join(f'<span id="a7-c{i}">{ch}</span>' for i, ch in enumerate(cmd))}</div>
    <div id="a7-word">PROVENANT</div>
    <div id="a7-badges"><span>HYDRA DB</span><span>SELFGRAPH</span><span>MCP</span></div>
    <div id="a7-prove">PROVE IT.</div>
  </div>

  <div id="caps">
    {caps_html}
  </div>

  <audio id="mix" class="clip" src="assets/audio/master_audio.wav" data-start="0" data-duration="{AUDIO_S:.3f}" data-track-index="2" data-volume="1"></audio>
</div>
<script>
window.__timelines = window.__timelines || {{}};
window.__seek = {{ v: {data['seek_before_ms']} }};
window.__seekEl = document.getElementById("seek-num");
(function () {{
  const tl = gsap.timeline({{ paused: true }});
  {chr(10).join('  ' + line for line in js)}
  tl.set({{}}, {{}}, {END});
  window.__timelines["launch"] = tl;
}})();
</script>
</body>
</html>
"""

(VIDEO / "index.html").write_text(html, encoding="utf-8")
print(f"wrote video/index.html: {len(html)} chars, {len(CAPS)} caption groups, end {END}s, audio {AUDIO_S:.3f}s")
