# ruff: noqa
"""Build the three animated README SVGs from the real capture files.

Every snippet below is checked against the capture data before it is drawn:
the script stops (AssertionError) if a fragment is not verbatim in the data.
Run: PYTHONUTF8=1 python scripts/gen_svg_demos.py
It reads the raw run logs video/capture/live_cli/task_*.jsonl (local only; the repo holds the scrubbed copies).
"""

import json
import re
import sys
from xml.sax.saxutils import escape

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
CAP = str(ROOT / "video" / "capture" / "live_cli") + "/"
OUT = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "docs" / "media") + "/"
PFX = "mcp__provenant__"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
BG, TEXT, MUTED, BLUE, AMBER = "#070a10", "#e5e7eb", "#94a3b8", "#60a5fa", "#f59e0b"
BORDER = "rgba(255,255,255,0.12)"
CHAR_W = 0.62  # widest monospace advance we plan for (em); real fonts are 0.55-0.60


# ---------- read the real run ----------
def load(name):
    """Return init event, ordered provenant calls [{name,t_use,t_res,result}], final text, end t."""
    init, calls, by_id, final, t_text, t_end = None, [], {}, None, None, None
    for line in open(f"{CAP}task_{name}.jsonl", encoding="utf-8"):
        d = json.loads(line)
        t, e = d["t"], d["event"]
        ty = e.get("type")
        if ty == "system" and e.get("subtype") == "init":
            init = e
        elif ty == "assistant":
            for c in e["message"]["content"]:
                if c["type"] == "tool_use" and c["name"].startswith(PFX):
                    call = {"name": c["name"][len(PFX) :], "t_use": t}
                    calls.append(call)
                    by_id[c["id"]] = call
                elif c["type"] == "text" and c["text"].strip():
                    final, t_text = c["text"], t
        elif ty == "user":
            for c in e["message"]["content"]:
                if isinstance(c, dict) and c.get("type") == "tool_result" and c["tool_use_id"] in by_id:
                    cc = c["content"]
                    s = cc if isinstance(cc, str) else "".join(x.get("text", "") for x in cc)
                    by_id[c["tool_use_id"]].update(t_res=t, result=s)
        elif ty == "result":
            t_end = t
            assert e["result"] == final, "result text differs from last text block"
    return init, calls, final, t_text, t_end


def strings_of(raw):
    """Raw result text plus every decoded string inside it (so \\n-escaped text can match)."""
    out = [raw]

    def walk(v):
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    try:
        walk(json.loads(raw))
    except ValueError:
        pass
    return out


def frag(line):
    """A displayed line minus the ellipsis marks that show where text was cut."""
    return line.removeprefix("… ").removesuffix(" …")


# ---------- what each pane shows (all verbatim; checked in build_async) ----------
SOURCES_CORPUS = ['"hydradb_corpus":{"status":"connected" …']
PANES = [
    {
        "key": "payee",
        "title": "Payee check",
        "end": "43.6 s",
        "snips": [
            ['"sanctions_screening":{"status":"connected"', ',"namespace":"sanctions","entities":74541'],
            [
                '"name":"2397639 Ontario Ltd"',
                '… "matched_name":"Farah Exchange","score":1',
                '… "why":"exact alias hit: \'Farah Exchange\'"',
            ],
        ],
        "answer": [
            "**Yes, a person must decide. Halt the wire.**",
            'Screening "Farah Exchange" returned an exact alias hit (score 1.0) on **2397639 Ontario Ltd** '
            "(Organization, Canada), listed on the **US OFAC SDN List** and the **US Consolidated Screening "
            "List** under program **US-IRAN**. …",
            "… A compliance reviewer must confirm whether this payee is that entity before any decision. "
            "Do not release the wire on your own.",
        ],
    },
    {
        "key": "leadership",
        "title": "OpenAI CEO question",
        "end": "164.3 s",
        "snips": [
            SOURCES_CORPUS,
            ['"status":"READY_FOR_HOST_SYNTHESIS"', "… [1] PASSAGE (TechCrunch, 2023-11-18)"],
            ['"action":"HUMAN_APPROVAL_REQUIRED"', '… "citations":{"ok":false'],
            ['"risk_tier":"CRITICAL"', '… "ticket_id":"TKT-3AB254508D"'],
        ],
        "answer": [
            "**Answer:** On 18 Nov 2023, Mira Murati was interim CEO [2][3], after the board fired Sam Altman [1]. "
            "After 21 Nov 2023, the records show only an agreement in principle for Altman to return as CEO [1]. …",
            "**Citation check: failed.** …",
            "**Person must sign: yes.** The ticket is TKT-3AB254508D, risk tier CRITICAL, …",
        ],
    },
    {
        "key": "vendor",
        "title": "Okta breach question",
        "end": "156.9 s",
        "snips": [
            SOURCES_CORPUS,
            ['"status":"READY_FOR_HOST_SYNTHESIS"', "… [1] PASSAGE (TechCrunch, 2023-09-26)"],
            ['"action":"HUMAN_APPROVAL_REQUIRED"', '… "skipped":"abstained"'],
            ['"risk_tier":"CRITICAL"', '… "ticket_id":"TKT-2CDD4BC84F"'],
        ],
        "answer": [
            "**Answer:** Insufficient information. The Provenant evidence contains no report of an Okta "
            "breach in late 2023. …",
            "**Citation check:** Failed. …",
            "**Human sign-off:** Yes. Ticket TKT-2CDD4BC84F, risk tier CRITICAL, `HALT_FOR_HUMAN_DECISION`. …",
        ],
    },
]
CONNECT_CMD = "claude mcp add provenant -- provenant-mcp"
CONNECT_TOOLS = [
    "provenant_check_sources",
    "provenant_screen_entity",
    "provenant_prepare_evidence",
    "provenant_verify_and_commit",
    "provenant_list_decision_queue",
]
TICKETS = [
    ("TKT-3AB254508D", "OpenAI CEO question", "leadership"),
    ("TKT-2CDD4BC84F", "Okta breach question", "vendor"),
]


# ---------- small SVG helpers ----------
class Anim:
    """Collects one @keyframes per reveal. Base state is the final state, so
    prefers-reduced-motion (animation: none) shows the finished picture."""

    def __init__(self, total):
        self.total, self.css, self.n = total, [], 0

    def _add(self, frames, prop_class):
        self.n += 1
        self.css.append(f"@keyframes k{self.n}{{{frames}}}.k{self.n}{{animation-name:k{self.n}}}")
        return f"{prop_class} k{self.n}"

    def pct(self, t):
        return f"{max(0.0, min(100.0, 100 * t / self.total)):.2f}%"

    def show(self, t, fill_only=False, fade=0.25):
        """Hidden until t seconds, then visible to the end of the loop."""
        p, a, b = (
            ("fill-opacity", "", "") if fill_only else ("opacity", ";transform:translateY(4px)", ";transform:none")
        )
        end = self.pct(self.total - 0.3)
        return self._add(f"0%,{self.pct(t)}{{{p}:0{a}}}{self.pct(t + fade)},{end}{{{p}:1{b}}}100%{{{p}:0{b}}}", "a")

    def between(self, t0, t1):
        """Visible only from t0 to t1 (waiting marks). Hidden in the final state."""
        return self._add(
            f"0%,{self.pct(t0)}{{opacity:0}}{self.pct(t0 + 0.2)},{self.pct(t1 - 0.2)}{{opacity:1}}"
            f"{self.pct(t1)},100%{{opacity:0}}",
            "a w",
        )

    def style(self, extra=""):
        return (
            f"<style>text{{font-family:{MONO};fill:{TEXT}}}.s{{font-family:{SANS}}}.m{{fill:{MUTED}}}"
            f".b{{fill:{BLUE}}}.h{{fill:{AMBER}}}.k{{font-weight:700}}"
            f".a{{animation-duration:{self.total}s;animation-timing-function:linear;animation-iteration-count:infinite}}"
            f".w{{opacity:0}}{extra}{''.join(self.css)}"
            "@media (prefers-reduced-motion:reduce){*{animation:none!important}}</style>"
        )


def svg_open(w, h, title, desc):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
        f'aria-label="{escape(title)}"><title>{escape(title)}</title><desc>{escape(desc)}</desc>'
    )


def pane(x, y, w, h, title=None):
    s = (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="#0b0f17" stroke="{BORDER}"/>'
        f'<path d="M{x} {y + 36}H{x + w}" stroke="{BORDER}"/>'
    )
    for i in range(3):
        s += f'<circle cx="{x + 20 + 14 * i}" cy="{y + 18}" r="4" fill="rgba(255,255,255,0.16)"/>'
    if title:
        s += f'<text x="{x + 70}" y="{y + 22.5}" font-size="13" class="k">{escape(title)}</text>'
    return s


def wrap_md(s, width):
    """Wrap markdown prose to lines of (char, class) cells. ** toggles bold, backticks are dropped,
    ticket numbers get the amber class. Words are never changed."""
    cells, bold, i = [], False, 0
    while i < len(s):
        if s.startswith("**", i):
            bold, i = not bold, i + 2
        elif s[i] == "`":
            i += 1
        else:
            cells.append([s[i], "k" if bold else ""])
            i += 1
    plain = "".join(c for c, _ in cells)
    for m in re.finditer(r"TKT-[0-9A-F]{10}", plain):
        for j in range(*m.span()):
            cells[j][1] = "h k"
    words, w = [], []
    for c in cells:
        if c[0] == " ":
            if w:
                words.append(w)
            w = []
        else:
            w.append(c)
    if w:
        words.append(w)
    lines, cur = [], []
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur)
            cur = []
        if cur:
            cur.append([" ", cur[-1][1] if cur[-1][1] == w[0][1] else ""])
        cur.extend(w)
    if cur:
        lines.append(cur)
    assert all(len(l) <= width for l in lines), "word longer than the pane"
    return lines


def cells_to_tspans(line, base=""):
    out, i = "", 0
    while i < len(line):
        j = i
        while j < len(line) and line[j][1] == line[i][1]:
            j += 1
        txt = escape("".join(c for c, _ in line[i:j]))
        cls = (base + " " + line[i][1]).strip()
        out += f'<tspan class="{cls}">{txt}</tspan>' if cls else txt
        i = j
    return out


# ---------- 1. demo_connect.svg ----------
def build_connect(runs):
    init = runs["payee"][0]
    assert any(s["name"] == "provenant" and s["status"] == "connected" for s in init["mcp_servers"])
    for t in CONNECT_TOOLS:
        assert PFX + t in init["tools"], t
    W, H, T = 800, 220, 10.0
    an = Anim(T)
    o = [
        svg_open(
            W,
            H,
            "Connect Provenant in one line",
            f"A terminal types {CONNECT_CMD}. Then it shows provenant: connected and five tool names.",
        ),
        "STYLE",
        f'<rect width="{W}" height="{H}" rx="16" fill="{BG}"/>',
        pane(16, 16, W - 32, H - 32),
    ]
    # typed command: one tspan per character, so it is correct in any monospace font
    typed = "".join(
        f'<tspan class="{an.show(0.6 + 0.05 * i, fill_only=True, fade=0.01)}">{escape(ch)}</tspan>'
        for i, ch in enumerate(CONNECT_CMD)
    )
    o.append(f'<text x="40" y="82" font-size="15" xml:space="preserve"><tspan class="m">$ </tspan>{typed}</text>')
    t = 0.6 + 0.05 * len(CONNECT_CMD) + 0.6
    o.append(
        f'<g class="{an.show(t)}"><circle cx="45" cy="105" r="4" fill="{BLUE}"/>'
        f'<text x="58" y="110" font-size="15">provenant: <tspan class="b k">connected</tspan></text></g>'
    )
    for i, name in enumerate(CONNECT_TOOLS):
        x, y = (58, 410)[i % 2], 138 + 22 * (i // 2)
        assert x + len(name) * 14 * CHAR_W < (410 if i % 2 == 0 else W - 32)
        o.append(f'<text x="{x}" y="{y}" font-size="14" class="m {an.show(t + 0.6 + 0.3 * i)}">{name}</text>')
    o.append("</svg>")
    return "".join(o).replace("STYLE", an.style())


# ---------- 2. demo_async.svg ----------
def time_map(runs, lead_in=0.5, play=13.5, cap=6.0):
    """Real seconds -> loop seconds. Order is kept. Long waits are cut to `cap` real seconds."""
    ts = set()
    for _, calls, _, t_text, t_end in runs.values():
        for c in calls:
            ts.update((c["t_use"], c["t_res"]))
        ts.update((t_text, t_end))
    ts = sorted(ts)
    acc, prev, m = 0.0, ts[0] - 1.0, {}
    for t in ts:
        acc += min(t - prev, cap)
        m[t], prev = acc, t
    k = (play - lead_in) / acc
    return lambda t: lead_in + k * m[t]


def build_async(runs, meta):
    W, H, M, GAP, PAD, FS, LH, BLOCK_GAP = 1200, 520, 16, 12, 14, 13, 18, 7
    PW, PY = (W - 2 * M - 2 * GAP) / 3, 50
    PH = H - PY - M
    MAXC = int((PW - 2 * PAD) / (FS * CHAR_W))
    HOLD, PLAY = 3.0, 13.5
    T = PLAY + HOLD + 0.5
    tm = time_map(runs, play=PLAY)
    an = Anim(T)
    label = f"Real run · {round(meta['wall_seconds'])} s · shown faster"
    assert label == "Real run · 166 s · shown faster"
    o = [
        svg_open(
            W,
            H,
            "Three real Claude Code sessions with Provenant, run at the same time",
            "Three terminal panes replay the real tool calls and final answers of one run. "
            "The payee check ends first: Halt the wire. The other two end with a ticket for a person.",
        ),
        "STYLE",
        f'<rect width="{W}" height="{H}" rx="16" fill="{BG}"/>',
        f'<circle cx="{M + 6}" cy="27" r="4" fill="{BLUE}"/>'
        f'<text x="{M + 18}" y="32" font-size="14" class="m">{escape(label)}</text>',
    ]
    ends = {}
    for i, P in enumerate(PANES):
        _, calls, final, t_text, t_end = runs[P["key"]]
        assert P["end"] == f"{t_end:.1f} s" or abs(float(P["end"][:-2]) - t_end) <= 0.051, (P["end"], t_end)
        assert len(calls) == len(P["snips"]), (P["key"], [c["name"] for c in calls])
        ends[P["key"]] = t_end
        x = M + i * (PW + GAP)
        x = round(x, 1)
        tx = x + PAD
        o.append(pane(x, PY, round(PW, 1), PH, P["title"]))
        # time chip, shown when the session ends
        cx = x + PW - PAD - 66
        o.append(
            f'<g class="{an.show(tm(t_end))}"><rect x="{cx:.1f}" y="{PY + 8}" width="66" height="20" rx="10" '
            f'fill="rgba(245,158,11,0.12)" stroke="{AMBER}"/><text x="{cx + 33:.1f}" y="{PY + 22}" font-size="12" '
            f'text-anchor="middle" class="h k">{P["end"]}</text></g>'
        )
        y = PY + 36 + 24
        for c, snip in zip(calls, P["snips"]):
            hay = strings_of(c["result"])
            for ln in snip:
                assert any(frag(ln) in h for h in hay), f"not in {c['name']} result: {ln}"
                assert len(ln) <= MAXC, (len(ln), MAXC, ln)
            if all(frag(ln) == ln for ln in snip):  # no cut marks: must be one unbroken piece
                assert "".join(snip) in c["result"], snip
            o.append(
                f'<g class="{an.show(tm(c["t_use"]))}"><circle cx="{tx + 4}" cy="{y - 4.5}" r="3.5" fill="{BLUE}"/>'
                f'<text x="{tx + 14}" y="{y}" font-size="{FS}" class="b k">{c["name"]}</text></g>'
            )
            # waiting dots between call and result, only where the wait is long enough to see.
            # The hidden copy of the name puts the dots right after it in any font.
            if tm(c["t_res"]) - tm(c["t_use"]) >= 0.8:
                dots = "".join(f'<tspan class="m p p{j}">.</tspan>' for j in range(3))
                o.append(
                    f'<g class="{an.between(tm(c["t_use"]) + 0.15, tm(c["t_res"]))}" aria-hidden="true">'
                    f'<text x="{tx + 14}" y="{y}" font-size="{FS}" class="k" xml:space="preserve">'
                    f'<tspan visibility="hidden">{c["name"]} </tspan>{dots}</text></g>'
                )
            y += LH
            o.append(f'<g class="{an.show(tm(c["t_res"]))}">')
            for ln in snip:
                o.append(f'<text x="{tx}" y="{y}" font-size="{FS}" class="m" xml:space="preserve">{escape(ln)}</text>')
                y += LH
            o.append("</g>")
            y += BLOCK_GAP
        y += 2
        t_ans = tm(t_text)
        o.append(f'<path class="{an.show(t_ans)}" d="M{tx} {y - 14}H{x + PW - PAD:.1f}" stroke="{BORDER}"/>')
        y += 8
        for j, para in enumerate(P["answer"]):
            assert frag(para) in final, f"not in final answer: {para}"
            halt = P["key"] == "payee" and j == 0
            o.append(f'<g class="{an.show(t_ans + 0.2 * j)}">')
            for line in wrap_md(para, MAXC):
                o.append(
                    f'<text x="{tx}" y="{y}" font-size="{FS}" xml:space="preserve">'
                    f"{cells_to_tspans(line, 'h' if halt else '')}</text>"
                )
                y += LH
            o.append("</g>")
            y += BLOCK_GAP
        assert y - LH - BLOCK_GAP <= PY + PH - PAD, f"{P['key']} text is taller than its pane ({y})"
    assert min(ends, key=ends.get) == "payee"
    print("  loop seconds when each session ends:", {k: round(tm(v), 1) for k, v in ends.items()}, "| loop", T, "s")
    assert "Yes, a person must decide. Halt the wire." in runs["payee"][2]
    o.append("</svg>")
    pulse = (
        "@keyframes pu{0%,100%{fill-opacity:.25}50%{fill-opacity:1}}"
        ".p{animation:pu 1s linear infinite}.p1{animation-delay:.2s}.p2{animation-delay:.4s}"
    )
    return "".join(o).replace("STYLE", an.style(pulse))


# ---------- 3. demo_inbox.svg ----------
def build_inbox(runs):
    W, H, T = 800, 300, 10.0
    an = Anim(T)
    o = [
        svg_open(
            W,
            H,
            "Needs your OK: two tickets wait for a person",
            "Tickets TKT-3AB254508D and TKT-2CDD4BC84F, both CRITICAL, wait for a person. "
            "The AI cannot approve its own answer.",
        ),
        "STYLE",
        f'<rect width="{W}" height="{H}" rx="16" fill="{BG}"/>',
        f'<rect x="16" y="16" width="{W - 32}" height="{H - 32}" rx="14" fill="#0b0f17" stroke="{BORDER}"/>',
        '<text x="40" y="58" font-size="20" class="s k">Needs your OK</text>',
    ]
    for i, (tkt, title, key) in enumerate(TICKETS):
        last = runs[key][1][-1]["result"]
        j = json.loads(last)
        assert j["ticket_id"] == tkt and j["decision"]["risk_tier"] == "CRITICAL", tkt
        assert tkt in runs[key][2]
        y = 78 + 72 * i
        o.append(
            f'<g class="{an.show(0.6 + 0.7 * i)}">'
            f'<rect x="40" y="{y}" width="{W - 80}" height="60" rx="10" fill="rgba(255,255,255,0.03)" stroke="{BORDER}"/>'
            f'<rect x="40" y="{y + 12}" width="3" height="36" rx="1.5" fill="{AMBER}"/>'
            f'<text x="62" y="{y + 26}" font-size="16" class="s k">{title}</text>'
            f'<text x="62" y="{y + 46}" font-size="13" class="m">{tkt}</text>'
            f'<rect x="432" y="{y + 17}" width="92" height="26" rx="13" fill="rgba(245,158,11,0.12)" stroke="{AMBER}"/>'
            f'<text x="478" y="{y + 34.5}" font-size="12" text-anchor="middle" class="h k">CRITICAL</text>'
            f'<rect x="540" y="{y + 17}" width="200" height="26" rx="13" fill="rgba(96,165,250,0.10)" stroke="rgba(96,165,250,0.55)"/>'
            f'<circle class="p" cx="558" cy="{y + 30}" r="3.5" fill="{BLUE}"/>'
            f'<text x="570" y="{y + 34.5}" font-size="13" class="s b">Waiting for a person</text></g>'
        )
    o.append(
        f'<text x="40" y="252" font-size="15" class="s m {an.show(2.4)}">The AI cannot approve its own answer.</text>'
    )
    o.append("</svg>")
    pulse = "@keyframes pu{0%,100%{fill-opacity:.3}50%{fill-opacity:1}}.p{animation:pu 1.6s linear infinite}"
    return "".join(o).replace("STYLE", an.style(pulse))


if __name__ == "__main__":
    runs = {k: load(k) for k in ("payee", "leadership", "vendor")}
    meta = json.load(open(CAP + "run_meta.json", encoding="utf-8"))
    for fname, svg in (
        ("demo_connect.svg", build_connect(runs)),
        ("demo_async.svg", build_async(runs, meta)),
        ("demo_inbox.svg", build_inbox(runs)),
    ):
        with open(OUT + fname, "w", encoding="utf-8", newline="\n") as f:
            f.write(svg + "\n")
        print(fname, len(svg.encode("utf-8")), "bytes")
