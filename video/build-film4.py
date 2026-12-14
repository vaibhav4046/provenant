# Builds film4 (16:9) and film4-v (9:16) from film3 / film3-v (SCRIPT_V4.md): beats 4-8 move by D seconds and the
# new beat L (real Claude Code run, capture/live_cli/*.jsonl) goes in at 20.6 s. film3* stay untouched.
# Every snippet shown in a pane is checked to be a verbatim substring of its real event text (assert).
# Run from video/: .venv python build-film4.py   (after node gen-narration-v4.mjs)
import json, re, shutil
from pathlib import Path

V = Path(__file__).parent
LIVE = V / "capture" / "live_cli"
D = 16.3                      # = gen-narration-v4.mjs D (beat L voice length + 0.6 s)
L0 = 20.6                     # beat L start (old beat 4 start)
END = round(57 + D, 1)

# --- real events -----------------------------------------------------------------------------------------------
def events(name):
    out, ids = [], {}
    for line in open(LIVE / f"task_{name}.jsonl", encoding="utf-8"):
        r = json.loads(line); e = r["event"]; ty = e.get("type")
        if ty == "assistant":
            for c in e["message"]["content"]:
                if c["type"] == "tool_use": ids[c["id"]] = c["name"]; out.append(("tool", r["t"], c["name"], c["input"]))
                elif c["type"] == "text": out.append(("text", r["t"], c["text"].replace("**", ""), None))
        elif ty == "user" and isinstance(e["message"]["content"], list):
            for c in e["message"]["content"]:
                if c.get("type") == "tool_result":
                    cc = c["content"]; s = cc if isinstance(cc, str) else " ".join(x.get("text", "") for x in cc)
                    out.append(("result", r["t"], s, ids.get(c.get("tool_use_id"), "").replace("mcp__provenant__", "")))
        elif ty == "result": out.append(("end", r["t"], "", None))
    return out

RES = {  # verbatim result snippets, by tool
    "provenant_check_sources": ['"hydradb_corpus":{"status":"connected","namespace":"proofgraph","articles":609}'],
    "provenant_screen_entity": ['"strong_match":true', '"name":"2397639 Ontario Ltd","schema":"Organization","matched_name":"Farah Exchange","score":1'],
    "provenant_prepare_evidence": ['"status":"READY_FOR_HOST_SYNTHESIS"'],
    "provenant_verify_and_commit": ['"risk_tier":"CRITICAL","action":"HUMAN_APPROVAL_REQUIRED"'],
}
FINAL = {  # verbatim pieces of each final answer (markdown ** removed), in order; first one is the headline
    "payee": ["Yes, a person must decide. Halt the wire.", 'Screening "Farah Exchange" returned an exact alias hit (score 1.0) on 2397639 Ontario Ltd'],
    "leadership": ["On 18 Nov 2023, Mira Murati was interim CEO [2][3], after the board fired Sam Altman [1].", "Citation check: failed.", "Person must sign: yes. The ticket is TKT-3AB254508D, risk tier CRITICAL"],
    "vendor": ["Insufficient information. The Provenant evidence contains no report of an Okta breach in late 2023.", "Citation check: Failed.", "Human sign-off: Yes. Ticket TKT-2CDD4BC84F, risk tier CRITICAL"],
}
QUESTION = {  # verbatim excerpts of run_meta.json tasks
    "payee": "A new payee named Farah Exchange asks for a wire. Screen the name with provenant_screen_entity.",
    "leadership": "Who was the CEO of OpenAI on 18 November 2023, and who is the CEO after 21 November 2023?",
    "vendor": "Did Okta report a security breach in late 2023, and what was affected?",
}
META = json.load(open(LIVE / "run_meta.json", encoding="utf-8"))
for k, q in QUESTION.items():
    assert q.lower() in META["tasks"][k].lower(), k

# real seconds -> film seconds: monotonic, events keep their real order (SCRIPT_V4 rule); knots tied to the voice
KNOTS = [(0, 26.2), (26, 26.8), (39.2, 31.1), (44, 31.8), (140, 32.4), (165.7, 33.6)]
def film(t):
    for (r0, f0), (r1, f1) in zip(KNOTS, KNOTS[1:]):
        if t <= r1: return round(f0 + (f1 - f0) * (t - r0) / (r1 - r0), 3)
    return KNOTS[-1][1]

esc = lambda s: s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def pane(name):
    ev = events(name); rows = []
    def row(t, cls, html): rows.append((film(t), cls, html))
    for kind, t, a, b in ev:
        if kind == "tool":
            short = a.replace("mcp__provenant__", "")
            if a == "ToolSearch": row(t, "dim", "› ToolSearch"); continue
            arg = json.dumps(b, ensure_ascii=False)
            if len(arg) > 70:  # long input: first key only, then an ellipsis
                k0 = next(iter(b)); arg = "{" + json.dumps(k0) + ": " + json.dumps(b[k0], ensure_ascii=False)[:60] + " …}"
            row(t, "tool", f'› <b>{esc(short)}</b> <i>{esc(arg)}</i>')
        elif kind == "result" and b in RES:  # b = the tool this result answers (matched by tool_use_id)
            for snip in RES[b]:
                assert snip in a, (name, b, snip)
            row(t, "res", "← " + esc(" ".join(RES[b])))
        elif kind == "text":
            for i, piece in enumerate(FINAL[name]):
                assert piece in a, (name, piece)
                row(t, "ans head" if i == 0 else "ans", esc(piece))
        elif kind == "end":
            row(t, "done", f"✓ done · {t:.1f} s")
    head = f'<div class="ph"><span>{name}</span><q>{esc(QUESTION[name])}</q></div>'
    body = "".join(f'<div class="ev {c}" data-t="{ft}">{h}</div>' for ft, c, h in rows)
    return f'<div class="pane" id="pane-{name}">{head}<div class="pb">{body}</div></div>'

CSS = """
  /* Beat L: real Claude Code run (capture/live_cli), replayed faster */
  #lcmd { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; opacity: 0; }
  #lcmd .k { font: 400 30px "Geist", sans-serif; color: #8b95a7; margin-bottom: 28px; }
  #lcmd code { padding: 28px 44px; border-radius: 18px; background: #0a0d13; border: 1px solid rgba(255,255,255,0.14); font: 400 46px "JB", monospace; color: #e6e9ef; box-shadow: 0 40px 120px rgba(0,0,0,0.6); }
  #lcmd code b { color: #7aa7ff; font-weight: 400; }
  #lrun { position: absolute; inset: 0; opacity: 0; }
  #lrun .lab { position: absolute; left: 0; right: 0; top: 34px; text-align: center; font: 400 30px "JB", monospace; color: #cfd6e2; }
  #lrun .lab b { color: #f5f5f7; } #lrun .lab em { font-style: normal; color: #8b95a7; margin-left: 28px; }
  #lrun .panes { position: absolute; left: 50px; right: 50px; top: 104px; bottom: 120px; display: flex; gap: 26px; }
  .pane { flex: 1; min-width: 0; display: flex; flex-direction: column; border-radius: 18px; background: #0a0d13; border: 1px solid rgba(255,255,255,0.12); box-shadow: 0 30px 90px rgba(0,0,0,0.55); overflow: hidden; }
  .ph { padding: 16px 20px 14px; border-bottom: 1px solid rgba(255,255,255,0.08); font: 400 17px/1.4 "JB", monospace; color: #8b95a7; }
  .ph span { display: inline-block; margin-right: 10px; padding: 2px 10px; border-radius: 6px; background: rgba(59,130,246,0.18); color: #cfe0ff; font-weight: 700; }
  .ph q { quotes: none; color: #c3cad6; }
  .pb { flex: 1; min-height: 0; overflow: hidden; display: flex; flex-direction: column; justify-content: flex-end; padding: 10px 20px 18px; }
  .ev { display: none; font: 400 18px/1.45 "JB", monospace; color: #c3cad6; margin-top: 7px; overflow-wrap: anywhere; }
  .ev.dim { color: #5f6878; } .ev.tool b { color: #7aa7ff; font-weight: 700; } .ev.tool i { font-style: normal; color: #8b95a7; }
  .ev.res { color: #8fb39a; }
  .ev.ans { color: #e6e9ef; font-family: "Geist", sans-serif; font-size: 21px; line-height: 1.35; }
  .ev.ans.head { margin-top: 14px; font-weight: 700; color: #ffd4d4; }
  .ev.done { color: #6fcf97; font-weight: 700; margin-top: 12px; }
  #pane-payee .ev.ans.head { font-size: 26px; }
  .v #lcmd code { font-size: 34px; padding: 24px 30px; }
  .v #lrun .lab { top: 60px; font-size: 28px; } .v #lrun .lab em { display: block; margin: 10px 0 0; }
  .v #lrun .panes { flex-direction: column; left: 34px; right: 34px; top: 170px; bottom: 300px; gap: 20px; }
  .v .ev { font-size: 19px; } .v .ev.ans { font-size: 22px; }
"""

def beat_html():
    return f"""
  <!-- Beat L: real Claude Code session, three questions at once (capture/live_cli/task_*.jsonl, run_meta.json). Replayed faster; label says so. -->
  <div id="lcmd"><div class="k">Claude Code · connect Provenant with one line</div><code><b>$</b> claude mcp add provenant -- provenant-mcp</code></div>
  <div id="lrun"><div class="lab"><b>Real run · 166 s · shown faster</b><em>session time <span id="lclock">0</span> s</em></div>
    <div class="panes">{pane("payee")}{pane("leadership")}{pane("vendor")}</div></div>
  <div class="panel" id="pL"><video class="clip" src="assets/capture/inbox_v4.mp4" data-start="34.5" data-duration="2.4" data-media-start="4.6" data-track-index="1" muted playsinline></video></div>
  <div class="line" id="lL"><b>Needs your OK</b><span class="small">TKT-3AB254508D · TKT-2CDD4BC84F · real tickets from this run</span></div>
"""

JS = """
  // Beat L (20.6-36.9): connect line, three panes replaying real events at mapped times, then the inbox
  show("#lcmd", 20.6, 26.0);
  show("#lrun", 26.0, 34.7);
  document.querySelectorAll("#lrun .ev").forEach((el) => tl.set(el, { display: "block" }, +el.dataset.t));
  const ck = { r: 0 }, setClock = () => (document.getElementById("lclock").textContent = Math.floor(ck.r));
  [[0, 26.2], [26, 26.8], [39.2, 31.1], [44, 31.8], [140, 32.4], [165.7, 33.6]].reduce((p, k) => {
    tl.to(ck, { r: k[0], duration: k[1] - p[1], ease: "none", onUpdate: setClock }, p[1]);
    return k;
  });
  panel("#pL", 34.5, 36.9); show("#lL", 34.6, 36.9);
"""

L_TEXT = "Here is a real session in Claude Code. Provenant is connected with one line. Three analyst questions start at the same time. The payee check ends first: stop the wire. The other two end with a ticket. A person must sign each one."

def shift_num(m):
    x = float(m.group(0))
    return f"{round(x + D, 2):g}" if x >= L0 - 1e-9 else m.group(0)

def build(src, dst):
    s = (src / "index.html").read_text(encoding="utf-8")
    head, body = s.split("<body>", 1)
    markup, script = body.split("<script>", 1)
    # 1) markup: shift data-start >= 20.6 (beats 4-8, their sounds); beds re-laid below
    markup = re.sub(r'data-start="([\d.]+)"', lambda m: f'data-start="{shift_num(re.match(r"[\d.]+", m.group(1)))}"', markup)
    markup = markup.replace('data-duration="57"', f'data-duration="{END:g}"')
    markup = markup.replace('src="assets/audio/narration_v3.mp3" data-start="0" data-duration="54"', 'src="assets/audio/narration_v4.mp3" data-start="0" data-duration="70"')
    markup = markup.replace(f'<audio id="bed2" class="clip" src="assets/audio/sfx3_bed.wav" data-start="{39 + D:g}"',
        f'<audio id="bedL" class="clip" src="assets/audio/sfx3_bed.wav" data-start="39" data-duration="18" data-track-index="7" data-volume="0.35" data-fade-in="1" data-fade-out="1"></audio>\n'
        f'  <audio id="bed2" class="clip" src="assets/audio/sfx3_bed.wav" data-start="{39 + D:g}"')
    assert 'id="bedL"' in markup
    markup = markup.replace("<!-- One click per visible click",
        '<!-- Beat L: one soft click when the three sessions start (voice: "Three", 26.19) -->\n'
        '  <audio class="clip" src="assets/audio/sfx3_click.wav" data-start="26.19" data-duration="0.06" data-track-index="5" data-volume="0.6"></audio>\n'
        "  <!-- One click per visible click")
    markup = markup.replace('\n  <!-- Beat 4:', beat_html() + '\n  <!-- Beat 4:', 1)
    # 2) script: shift times of beats 4-8, add beat L, captions get the L sentences
    lines = script.split("\n")
    for i, ln in enumerate(lines):
        if re.search(r'panel\("#p[4-6]|show\("#l[4-6]|show\("#proof"|41\.0 \+|"#hosts"|"#logos img"|"#end"', ln):
            lines[i] = re.sub(r"\b\d+\.\d+\b", shift_num, ln)
    script = "\n".join(lines)
    script = script.replace("tl.set({}, {}, 57);", f"tl.set({{}}, {{}}, {END:g});")
    script = script.replace('panel("#p3b", 18.3, 20.6);', 'panel("#p3b", 18.3, 20.6);' + JS)
    script = script.replace("A person decides. Every morning,", f"A person decides. {L_TEXT} Every morning,")
    assert L_TEXT in script and f"{END:g});" in script
    head = head.replace("</style>", CSS + "</style>").replace("narration_v3_alignment.json (node ../sync-narration-v3.mjs)", "narration_v4_alignment.json (build-film4.py)")
    if not dst.exists():
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("renders", ".debug"))
        (dst / "assets" / "audio" / "narration_v3.mp3").unlink()
    shutil.copy(V / "audio" / "narration_v4.mp3", dst / "assets" / "audio" / "narration_v4.mp3")
    shutil.copy(V / "film3" / "assets" / "capture" / "inbox_v4.mp4", dst / "assets" / "capture" / "inbox_v4.mp4")
    (dst / "index.html").write_text(head + "<body>" + markup + "<script>" + script, encoding="utf-8")
    (dst / "assets" / "narration-words.js").write_text(words_js(), encoding="utf-8")

def words_js():  # same output as sync-narration-v3.mjs, from the v4 alignment
    a = json.load(open(V / "audio" / "narration_v4_alignment.json", encoding="utf-8"))
    words, cur = [], None
    for c, s, e in zip(a["characters"], a["character_start_times_seconds"], a["character_end_times_seconds"]):
        if c.isspace():
            if cur: words.append(cur)
            cur = None; continue
        if not cur: cur = {"w": "", "s": s, "e": 0}
        cur["w"] += c; cur["e"] = e
    if cur: words.append(cur)
    norm = lambda w: re.sub(r"[^a-z0-9'-]", "", w.lower())
    out = [{"w": norm(x["w"]), "s": round(x["s"], 3), "e": round(x["e"], 3)} for x in words]
    old = (V / "film3" / "assets" / "narration-words.js").read_text(encoding="utf-8")
    return re.sub(r"window\.__narrWords = .*?;\n", lambda m: "window.__narrWords = " + json.dumps(out, separators=(",", ":")) + ";\n", old, count=1, flags=re.S).replace("narration_v3_alignment", "narration_v4_alignment")

build(V / "film3", V / "film4")
build(V / "film3-v", V / "film4-v")
print("ok", END)
