# Beat 6 benchmark cards (SCRIPT_V6), 10 s. Numbers come from results/metrics.json (split test_2356_sample500_seed42); the build stops if they differ from the script.
import json, sys
from decimal import Decimal, ROUND_DOWN
from common import *

m = json.load(open(ROOT / "results/metrics.json", encoding="utf-8"))["splits"]["test_2356_sample500_seed42"]
pct = lambda x: str((Decimal(repr(x)) * 100).quantize(Decimal("0.1"), rounding=ROUND_DOWN))   # truncated to 1 decimal, as the README prints it (0.7875 -> 78.7)
acc = {k: pct(m[k]["official"]) for k in ("provenant_hydradb", "vector_rag", "vector_rerank_rag")}
hit = {k: pct(m[k]["retrieval"]["hits@4"]) for k in ("provenant_hydradb", "vector_rag")}
EXPECT = dict(acc=("57.6", "50.6", "56.8"), hit=("78.7", "58.6"))
got = (acc["provenant_hydradb"], acc["vector_rag"], acc["vector_rerank_rag"]), (hit["provenant_hydradb"], hit["vector_rag"])
if got != (EXPECT["acc"], EXPECT["hit"]): sys.exit(f"BUILD STOPPED: metrics.json gives {got}, script expects {EXPECT}")
A_P, A_V, A_R = EXPECT["acc"]; H_P, H_V = EXPECT["hit"]

CSS = """
.sc { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; opacity: 0; overflow: hidden; }
.ow { background: #F5F5F0; color: #070A10; } .bl { background: #3B82F6; color: #F5F5F0; }
.kick { font-size: 84px; font-weight: 900; letter-spacing: -0.04em; line-height: 1; opacity: 0; }
.sub { margin-top: 18px; font-size: 48px; font-weight: 500; letter-spacing: -0.015em; opacity: 0; }
.vs { display: flex; align-items: flex-end; justify-content: center; gap: 70px; margin-top: 70px; }
.col { display: flex; flex-direction: column; align-items: center; }
.big { font-weight: 900; letter-spacing: -0.07em; line-height: 0.8; white-space: nowrap; }
.col.p .big { font-size: 290px; } .col.o .big { font-size: 210px; }
.ow .col.p .big { color: #3B82F6; } .ow .col.o .big { color: #070A10; }
.bl .col.p .big { color: #F5F5F0; } .bl .col.o .big { color: #070A10; }
.cap { margin-top: 30px; font-size: 52px; font-weight: 700; letter-spacing: -0.02em; opacity: 0; }
.bar { margin-top: 36px; height: 34px; border-radius: 999px; transform-origin: left center; transform: scaleX(0); }
.col.p .bar { background: #3B82F6; } .bl .col.p .bar { background: #F5F5F0; }
.col.o .bar { background: #070A10; } 
.vsw { font-size: 64px; font-weight: 700; padding-bottom: 150px; opacity: 0; }
.honest { position: absolute; bottom: 7%; left: 0; right: 0; display: flex; justify-content: center; opacity: 0; }
.honest span { padding: 20px 40px; border-radius: 999px; background: #070A10; color: #F5F5F0; font-size: 42px; font-weight: 500; letter-spacing: -0.01em; }
.shp { position: absolute; display: block; } .shp.dot { border-radius: 50%; } .shp.pill { border-radius: 999px; } .shp.ringo { border-radius: 50%; border-style: solid; background: none; }
.v .vs { flex-direction: column; align-items: center; gap: 10px; margin-top: 60px; }
.v .col.p .big { font-size: 340px; } .v .col.o .big { font-size: 260px; }
.v .vsw { padding: 0; font-size: 60px; }
.v .kick { font-size: 92px; padding: 0 50px; } .v .sub { font-size: 50px; padding: 0 70px; line-height: 1.15; }
.v .cap { font-size: 56px; margin-top: 26px; } .v .honest span { font-size: 40px; padding: 20px 36px; line-height: 1.2; } .v .honest { bottom: 5%; padding: 0 40px; }
"""
def scene(cid, field, kick, sub, p, o, cp, co):
    return (f'<div class="sc {field}" id="{cid}"><div class="kick" id="{cid}k">{kick}</div><div class="sub" id="{cid}u">{sub}</div>'
            f'<div class="vs"><div class="col p" id="{cid}p"><div class="big">{p}%</div><div class="bar" id="{cid}pb" data-v="{p}"></div><div class="cap" id="{cid}pc">{cp}</div></div>'
            f'<div class="vsw" id="{cid}v">vs</div>'
            f'<div class="col o" id="{cid}o"><div class="big">{o}%</div><div class="bar" id="{cid}ob" data-v="{o}"></div><div class="cap" id="{cid}oc">{co}</div></div></div></div>')

BODY = (scene("a", "ow", "Answers right", "Same text, same model, 500 questions", A_P, A_V, "Provenant", "Vector search")
        + scene("b", "bl", "Right evidence found", "Same text, same model, 500 questions", H_P, H_V, "Provenant", "Vector search")
        + '<div class="honest" id="hn"><span>Level with reranked search: %s%% and %s%%</span></div>' % (A_P, A_R)
        + '<i class="shp dot" id="s1" style="background:#3B82F6;width:130px;height:130px;right:6%;top:9%"></i><i class="shp ringo" id="s2" style="border-color:#070A10;border-width:24px;width:170px;height:170px;left:6%;top:8%"></i>')

JS = """
const SPLIT = 5.0;
tl.set("#a", { opacity: 1 }, 0); tl.set("#a", { opacity: 0 }, SPLIT); tl.set("#b", { opacity: 1 }, SPLIT);
const barw = (id, base) => +document.getElementById(id).dataset.v / 100;
function scene(c, t0, shapeColour) {
  up("#" + c + "k", t0 + 0.05); up("#" + c + "u", t0 + 0.25, 20);
  slam("#" + c + "p .big", t0 + 0.35, { from: -1000 });
  tl.fromTo("#" + c + "pc", { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.3 }, t0 + 0.75);
  tl.fromTo("#" + c + "v", { opacity: 0, scale: 0.4 }, { opacity: 1, scale: 1, duration: 0.4, ease: "back.out(2.4)" }, t0 + 1.15);
  slam("#" + c + "o .big", t0 + 1.35, { from: 1000 });
  tl.fromTo("#" + c + "oc", { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.3 }, t0 + 1.8);
  // bars grow from zero, same scale for both (width proportional to the number)
  const pw = document.querySelector("#" + c + "pb"), ow = document.querySelector("#" + c + "ob");
  const full = PORTRAIT ? 840 : 780, pv = +pw.dataset.v, ov = +ow.dataset.v;
  pw.style.width = full + "px"; ow.style.width = (full * ov / pv) + "px"; ow.style.alignSelf = "flex-start"; pw.parentElement.style.width = full + "px"; ow.parentElement.style.width = full * ov / pv + "px";
  tl.to(pw, { scaleX: 1, duration: 0.7, ease: "power3.out" }, t0 + 2.2);
  tl.to(ow, { scaleX: 1, duration: 0.7, ease: "power3.out" }, t0 + 2.4);
  tl.fromTo("#" + c + "p .big", { scale: 1 }, { scale: 1.035, duration: 0.18, yoyo: true, repeat: 1, ease: "power2.out" }, t0 + 3.2);
}
scene("a", 0); scene("b", SPLIT);
pop("#s1", 0.5); pop("#s2", 0.9, 20); tl.set("#s1", { backgroundColor: "#F5F5F0" }, SPLIT);
tl.to("#s1", { y: 26, rotation: 12, duration: 3, ease: "sine.inOut", yoyo: true, repeat: 2 }, 1.5);
slam("#hn", 7.6, { from: 0, blur: 0, scale: 1.0, dur: 0.4, ease: "power3.out" });
tl.fromTo("#hn", { y: 40 }, { y: 0, duration: 0.4, ease: "power3.out" }, 7.6);
"""
if __name__ == "__main__":
    for name, w, h in SIZES:
        (HERE / f"benchmark_{name}.html").write_text(page(w, h, "benchmark-" + name, 10, CSS, BODY, JS, "benchmark"), encoding="utf-8")
    print("ok benchmark", got)
