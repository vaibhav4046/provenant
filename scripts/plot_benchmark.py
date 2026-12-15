"""Regenerate deterministic benchmark SVG/PNG charts directly from results/metrics.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
CHARTS = RESULTS / "charts"

SYSTEM_LABELS = {
    "vector_rag": "Vector RAG",
    "vector_rerank_rag": "Reranked RAG",
    "provenant_hydradb": "Provenant (HydraDB)",
}
COLORS = {
    "vector_rag": "#64748b",
    "vector_rerank_rag": "#3b82f6",
    "provenant_hydradb": "#10b981",
}


def _pick_split(metrics: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    splits = metrics.get("splits", {})
    for name in ("test_2356_sample500_seed42", "test_2356", "all_2556", "dev_200"):
        if name in splits:
            return name, splits[name]
    first = next(iter(splits))
    return first, splits[first]


def render_svg(split_name: str, split: dict[str, Any], perf_comp: dict[str, Any] | None) -> str:
    systems = [s for s in ("vector_rag", "vector_rerank_rag", "provenant_hydradb") if s in split]
    w, h = 920, 440
    lines = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        '<rect width="100%" height="100%" fill="#0b1220"/>',
        '<text x="36" y="40" fill="#f8fafc" font-family="Segoe UI, Arial, sans-serif" font-size="20" font-weight="700">'
        f'Provenant Benchmark Overview ({split_name})</text>',
        '<text x="36" y="62" fill="#94a3b8" font-family="Segoe UI, Arial, sans-serif" font-size="12">'
        'Auto-generated directly from results/metrics.json (same corpus, same Claude Haiku generator)</text>',
    ]

    # Panel 1: Accuracy & Hits@4 (%)
    lines.append('<rect x="30" y="84" width="420" height="320" rx="10" fill="#111a2e" stroke="#1e293b"/>')
    lines.append(
        '<text x="48" y="112" fill="#e2e8f0" font-family="Segoe UI, Arial, sans-serif" '
        'font-size="14" font-weight="600">Accuracy vs. Retrieval Hit@4 (%)</text>'
    )
    bar_w = 42
    base_y = 350
    max_h = 195
    for idx, sname in enumerate(systems):
        m = split[sname]
        acc = float(m.get("official") or 0.0) * 100.0
        hit4 = float((m.get("retrieval") or {}).get("hits@4") or 0.0) * 100.0
        gx = 70 + idx * 124
        ah = acc / 100.0 * max_h
        hh = hit4 / 100.0 * max_h
        col = COLORS.get(sname, "#38bdf8")
        # Accuracy bar
        lines.append(
            f'<rect x="{gx}" y="{base_y - ah:.1f}" width="{bar_w}" height="{ah:.1f}" rx="4" fill="{col}"/>'
        )
        lines.append(
            f'<text x="{gx + bar_w / 2:.1f}" y="{base_y - ah - 6:.1f}" text-anchor="middle" '
            f'fill="#f8fafc" font-family="Segoe UI, Arial, sans-serif" font-size="11">{acc:.1f}%</text>'
        )
        # Hit@4 bar (lighter outline/fill)
        lines.append(
            f'<rect x="{gx + bar_w + 8}" y="{base_y - hh:.1f}" width="{bar_w}" height="{hh:.1f}" '
            f'rx="4" fill="{col}" fill-opacity="0.42" stroke="{col}" stroke-width="1.5"/>'
        )
        lines.append(
            f'<text x="{gx + bar_w * 1.5 + 8:.1f}" y="{base_y - hh - 6:.1f}" text-anchor="middle" '
            f'fill="#cbd5e1" font-family="Segoe UI, Arial, sans-serif" font-size="11">{hit4:.1f}%</text>'
        )
        lines.append(
            f'<text x="{gx + bar_w + 4:.1f}" y="{base_y + 20}" text-anchor="middle" '
            f'fill="#cbd5e1" font-family="Segoe UI, Arial, sans-serif" font-size="11">'
            f'{SYSTEM_LABELS.get(sname, sname)}</text>'
        )
    lines.append(
        '<text x="48" y="390" fill="#94a3b8" font-family="Segoe UI, Arial, sans-serif" font-size="11">'
        'Solid bar = Citation-Verified Accuracy | Translucent bar = Retrieval Hits@4</text>'
    )

    # Panel 2: Cost & Retrieval Latency Card
    lines.append('<rect x="470" y="84" width="420" height="320" rx="10" fill="#111a2e" stroke="#1e293b"/>')
    lines.append(
        '<text x="488" y="112" fill="#e2e8f0" font-family="Segoe UI, Arial, sans-serif" '
        'font-size="14" font-weight="600">Latency, Cost &amp; Speedup Breakdown</text>'
    )
    y_cursor = 148
    for sname in systems:
        m = split[sname]
        lat = m.get("latency_ms", {})
        p50_s = float(lat.get("p50") or 0.0) / 1000.0
        p95_s = float(lat.get("p95") or 0.0) / 1000.0
        usd = float((m.get("cost") or {}).get("usd_per_query") or 0.0)
        zgate = (m.get("abstention") or {}).get("zero_token_gate_abstentions", 0)
        col = COLORS.get(sname, "#38bdf8")
        lines.append(f'<circle cx="496" cy="{y_cursor - 4}" r="5" fill="{col}"/>')
        lines.append(
            f'<text x="510" y="{y_cursor}" fill="#f8fafc" font-family="Segoe UI, Arial, sans-serif" '
            f'font-size="13" font-weight="600">{SYSTEM_LABELS.get(sname, sname)}</text>'
        )
        lines.append(
            f'<text x="510" y="{y_cursor + 18}" fill="#94a3b8" font-family="Segoe UI, Arial, sans-serif" '
            f'font-size="11">p50={p50_s:.2f}s | p95={p95_s:.2f}s | ${usd:.5f}/q | 0-tok gate={zgate}</text>'
        )
        y_cursor += 54

    if perf_comp:
        lines.append('<line x1="488" y1="312" x2="870" y2="312" stroke="#1e293b"/>')
        lines.append(
            '<text x="488" y="336" fill="#10b981" font-family="Segoe UI, Arial, sans-serif" '
            'font-size="13" font-weight="600">HydraDB Retrieval Optimization (20-q Paired Dev Probe)</text>'
        )
        b_med = perf_comp.get("baseline_median_s", 0.0)
        c_med = perf_comp.get("after_cold_median_s", 0.0)
        w_med = perf_comp.get("after_warm_median_s", 0.0)
        lines.append(
            f'<text x="488" y="358" fill="#cbd5e1" font-family="Segoe UI, Arial, sans-serif" font-size="12">'
            f'Baseline p50: {b_med:.2f}s -> Cold p50: {c_med:.2f}s | Warm p50: {w_med:.2f}s</text>'
        )
        lines.append(
            f'<text x="488" y="378" fill="#94a3b8" font-family="Segoe UI, Arial, sans-serif" font-size="11">'
            f'Bit-identical parity: {perf_comp.get("bit_identical_count", 0)}/{perf_comp.get("n", 0)} questions</text>'
        )

    lines.append("</svg>")
    return "\n".join(lines)


def main() -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    metrics = json.loads((RESULTS / "metrics.json").read_text(encoding="utf-8"))
    comp_path = RESULTS / "perf" / "latency_comparison.json"
    perf_comp = json.loads(comp_path.read_text(encoding="utf-8")) if comp_path.exists() else None
    split_name, split = _pick_split(metrics)

    svg_path = CHARTS / "benchmark_overview.svg"
    svg_path.write_text(render_svg(split_name, split, perf_comp), encoding="utf-8")

    # Also render PNG if matplotlib is installed cleanly
    png_path = CHARTS / "benchmark_overview.png"
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        systems = [s for s in ("vector_rag", "vector_rerank_rag", "provenant_hydradb") if s in split]
        labels = [SYSTEM_LABELS.get(s, s) for s in systems]
        accs = [float(split[s].get("official") or 0.0) * 100.0 for s in systems]
        hit4s = [float((split[s].get("retrieval") or {}).get("hits@4") or 0.0) * 100.0 for s in systems]

        fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=160)
        x = list(range(len(systems)))
        width = 0.34
        ax.bar([i - width / 2 for i in x], accs, width, label="Official Accuracy (%)", color="#10b981")
        ax.bar([i + width / 2 for i in x], hit4s, width, label="Retrieval Hits@4 (%)", color="#3b82f6")
        ax.set_xticks(x)
        ax.set_xticklabels(labels)
        ax.set_ylim(0, 100)
        ax.set_ylabel("Percentage (%)")
        ax.set_title(f"Provenant Benchmark ({split_name})")
        ax.legend()
        fig.tight_layout()
        fig.savefig(png_path)
        plt.close(fig)
        print(f"wrote {svg_path} and {png_path}")
    except ImportError:
        print(f"wrote {svg_path} (matplotlib not installed; skipped PNG)")


if __name__ == "__main__":
    main()
