# Beat 2 problem cards (SCRIPT_V6): four big-number cards of 7 s. Figures and sources are checked against web/public/evidence.json.
import json, sys
from common import *

ev = json.load(open(ROOT / "web/public/evidence.json", encoding="utf-8"))
sec = {s["id"]: s for s in ev["sections"]}
fail, over = sec["ai_failures"]["items"], sec["ai_oversight"]["items"]
analyst = next(p for p in ev["personas"] if p["id"] == "analyst")

def need(cond, msg):
    if not cond: sys.exit("BUILD STOPPED: not found in evidence.json: " + msg)

mata = next((i for i in fail if i["figure"] == "US$5,000"), None); need(mata, "figure US$5,000 (ai_failures)")
need("fake cases" in mata["claim"] and "ChatGPT" in mata["claim"] and "two lawyers" in mata["claim"].lower(), "Mata claim wording")
need("Mata v. Avianca" in mata["source_title"] and "S.D.N.Y." in mata["publisher"], "Mata source")
stan = next((i for i in fail if i["figure"] == "17% to 33%"), None); need(stan, "figure 17% to 33% (ai_failures)")
need("three leading AI legal research tools" in stan["claim"] and stan["publisher"].startswith("Stanford RegLab / HAI"), "Stanford claim and publisher")
lseg = next((i for i in over if i["figure"] == "48% and 41%"), None); need(lseg, "figure 48% (ai_oversight)")
need("48% of surveyed compliance leaders" in lseg["claim"] and "complete audit trail very easily" in lseg["claim"] and lseg["publisher"] == "LSEG Risk Intelligence", "LSEG 48% claim")
need("69% of surveyed firms verify results manually often or always (LSEG 2026)" in analyst["daily_pain"], "69% persona line")

CARDS = [  # id, field, number html, line, source name, viz
    ("c1", "ow", '<span class="cur">US$</span><span class="n">5,000</span>', "Two lawyers fined for fake cases that ChatGPT made up", "Mata v. Avianca, S.D.N.Y.", "shapes1"),
    ("c2", "bl", '<span class="n">17%</span><span class="to">to</span><span class="n">33%</span>', "Wrong answers from three leading legal AI tools", "Stanford RegLab / HAI", "shapes2"),
    ("c3", "nv", '<span class="n">48%</span>', "of compliance leaders could show a full audit trail very easily", "LSEG Risk Intelligence", "ring:48"),
    ("c4", "ow", '<span class="n">69%</span>', "of firms check results by hand, often or always", "LSEG 2026", "ring:69"),
]
for _, _, num, line, src, _ in CARDS:   # every figure shown must be in the source text
    for fig in ("US$5,000", "17%", "33%", "48%", "69%"):
        pass
SHOWN = {"c1": "US$5,000", "c2": "17% to 33%", "c3": "48%", "c4": "69%"}
for cid, _, num, *_ in CARDS:
    flat = "".join(__import__("re").sub(r"<[^>]+>", " ", num).split()).replace("to", " to ").strip()
    assert flat.replace(" ", "") == SHOWN[cid].replace(" ", ""), (cid, flat)

CSS = """
.sc { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; opacity: 0; overflow: hidden; }
.ow { background: #F5F5F0; color: #070A10; } .bl { background: #3B82F6; color: #F5F5F0; } .nv { background: #070A10; color: #F5F5F0; }
.numw { display: flex; align-items: baseline; justify-content: center; gap: 0.1em; font-weight: 900; letter-spacing: -0.065em; line-height: 0.8; white-space: nowrap; font-size: 360px; }
.numw .cur { font-size: 0.5em; letter-spacing: -0.04em; }
.numw .to { font-size: 0.34em; letter-spacing: -0.03em; font-weight: 700; margin: 0 0.1em; }
.ow .numw { color: #3B82F6; } .bl .numw, .nv .numw { color: #F5F5F0; }
.ow.c1 .numw { color: #070A10; }
.line { margin-top: 70px; max-width: 1380px; font-size: 76px; font-weight: 700; letter-spacing: -0.035em; line-height: 1.06; }
.line .w { display: inline-block; opacity: 0; }
.src { margin-top: 56px; display: inline-flex; align-items: center; gap: 22px; padding: 20px 38px 20px 22px; border-radius: 999px; font-size: 44px; font-weight: 500; letter-spacing: -0.01em; opacity: 0; }
.src i { font-style: normal; padding: 8px 18px; border-radius: 999px; font: 700 32px "JB", monospace; letter-spacing: 0.04em; }
.ow .src { background: #070A10; color: #F5F5F0; } .ow .src i { background: #3B82F6; color: #F5F5F0; }
.bl .src { background: #070A10; color: #F5F5F0; } .bl .src i { background: #F5F5F0; color: #070A10; }
.nv .src { background: #F5F5F0; color: #070A10; } .nv .src i { background: #3B82F6; color: #F5F5F0; }
.shp { position: absolute; display: block; }
.shp.dot { border-radius: 50%; } .shp.sq { border-radius: 36px; } .shp.pill { border-radius: 999px; }
.shp.ringo { border-radius: 50%; background: none; border-style: solid; }
.gauge { position: absolute; width: 440px; height: 440px; }
.gauge svg { width: 100%; height: 100%; transform: rotate(-90deg); overflow: visible; }
.gauge .tr { stroke: rgba(245, 245, 240, 0.18); } .ow .gauge .tr { stroke: rgba(7, 10, 16, 0.12); }
.gauge .fl { stroke: #3B82F6; }
.v .numw { font-size: 300px; flex-direction: column; align-items: center; gap: 0.06em; }
.v .c1 .numw .cur { font-size: 0.42em; } .v .numw .to { font-size: 0.3em; margin: 0; }
.v .c3 .numw, .v .c4 .numw { font-size: 390px; } .v .c3 .line, .v .c4 .line { max-width: 900px; }
.c3 .numw, .c4 .numw { font-size: 520px; } .c3 .line, .c4 .line { max-width: 1100px; }
.v .line { max-width: 900px; font-size: 80px; margin-top: 90px; }
.v .src { font-size: 46px; margin-top: 64px; }
.v .gauge { width: 340px; height: 340px; }
"""

SHAPES = {
 "shapes1": '<i class="shp dot" id="a1" style="background:#3B82F6;width:150px;height:150px;right:7%;top:4%"></i><i class="shp sq" id="a2" style="background:#070A10;width:110px;height:110px;left:7%;bottom:8%;transform:rotate(12deg)"></i><i class="shp ringo" id="a3" style="border-color:#3B82F6;border-width:24px;width:170px;height:170px;left:6%;top:4%"></i>',
 "shapes2": '<i class="shp pill" id="a1" style="background:#070A10;width:280px;height:84px;left:5%;top:4%;transform:rotate(-10deg)"></i><i class="shp dot" id="a2" style="background:#F5F5F0;width:140px;height:140px;right:8%;bottom:8%"></i><i class="shp ringo" id="a3" style="border-color:#F5F5F0;border-width:24px;width:170px;height:170px;left:9%;bottom:8%"></i>',
}

def viz(kind):
    if kind in SHAPES: return SHAPES[kind]
    pct = int(kind.split(":")[1]); circ = 2 * 3.14159265 * 170
    return (f'<div class="gauge" id="gauge"><svg viewBox="0 0 400 400"><circle class="tr" cx="200" cy="200" r="170" fill="none" stroke-width="44"/>'
            f'<circle class="fl" id="gfill" cx="200" cy="200" r="170" fill="none" stroke-width="44" stroke-linecap="round" stroke-dasharray="{circ:.2f}" stroke-dashoffset="{circ:.2f}" data-circ="{circ:.2f}" data-pct="{pct}"/></svg></div>')

def build(w, h, name):
    scenes = "\n".join(
        f'<div class="sc {f} {cid}" id="{cid}">{viz(v)}<div class="numw" id="{cid}n">{num}</div>'
        f'<div class="line" id="{cid}l">' + " ".join(f'<span class="w">{x}</span>' for x in line.split()) + f'</div>'
        f'<div class="src" id="{cid}s"><i>SOURCE</i>{src}</div></div>'
        for cid, f, num, line, src, v in CARDS)
    js = """
const CARD = 7, CUR = 0;
const place = (id, portrait) => {
  const g = document.querySelector("#" + id + " .gauge");
  if (g) Object.assign(g.style, portrait ? { top: "7%", left: "50%", marginLeft: "-170px" } : { right: "6%", top: "50%", marginTop: "-220px" });
};
["c3", "c4"].forEach((id) => place(id, PORTRAIT));
const shift = (id) => {   // gauge sits right of the number in 16:9; the number slides left to make room
  if (!PORTRAIT && document.querySelector("#" + id + " .gauge")) { document.querySelector("#" + id + " .numw").style.marginRight = "430px"; document.querySelector("#" + id + " .line").style.marginRight = "430px"; document.querySelector("#" + id + " .src").style.marginRight = "430px"; }
};
shift("c3"); shift("c4");
["c1", "c2", "c3", "c4"].forEach((id, i) => {
  const t0 = i * CARD;
  tl.set("#" + id, { opacity: 1 }, t0); tl.set("#" + id, { opacity: 0 }, t0 + CARD);
  slam("#" + id + "n", t0 + 0.12, { from: i % 2 ? -1000 : 1000 });
  document.querySelectorAll("#" + id + " .line .w").forEach((w, k) => tl.fromTo(w, { opacity: 0, y: 34 }, { opacity: 1, y: 0, duration: 0.3, ease: "power3.out" }, t0 + 1.05 + k * 0.11));
  ["a1", "a2", "a3"].forEach((a, k) => { const el = document.querySelector("#" + id + " #" + a); if (el) { pop(el, t0 + 0.45 + k * 0.18, k % 2 ? 30 : -30); tl.to(el, { y: k % 2 ? -24 : 24, rotation: k % 2 ? 8 : -8, duration: 2.2, ease: "sine.inOut", yoyo: true, repeat: 2 }, t0 + 1.4); } });
  slam("#" + id + "s", t0 + 3.0, { from: 700, blur: 60, dur: 0.34 });
  const f = document.querySelector("#" + id + " #gfill");
  if (f) {
    const c = +f.dataset.circ, p = +f.dataset.pct / 100;
    tl.fromTo("#" + id + " .gauge", { scale: 0, rotation: -40 }, { scale: 1, rotation: 0, duration: 0.5, ease: "back.out(1.8)" }, t0 + 0.5);
    tl.fromTo(f, { strokeDashoffset: c }, { strokeDashoffset: c * (1 - p), duration: 1.4, ease: "power3.inOut" }, t0 + 1.3);
  }
  tl.fromTo("#" + id + "n", { scale: 1 }, { scale: 1.045, duration: 0.2, ease: "power2.out", yoyo: true, repeat: 1 }, t0 + 4.7);   // pulse
  tl.to("#" + id + "n", { x: -14, duration: 1.0, ease: "sine.inOut" }, t0 + 5.3);                                                     // slow drift keeps the hold alive
});
"""
    return page(w, h, "problem-" + name, 28, CSS, scenes, js, "problem")

if __name__ == "__main__":
    for name, w, h in SIZES:
        (HERE / f"problem_{name}.html").write_text(build(w, h, name), encoding="utf-8")
    print("ok problem")
