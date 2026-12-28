"""Input and score drift, measured with the Population Stability Index (PSI).

Common reading: PSI below 0.1 is stable, 0.1 to 0.25 is a moderate shift, above 0.25 is a large shift.
"""

from __future__ import annotations

import numpy as np

PSI_ALERT = 0.25
MIN_WINDOW = 50


def psi(reference: list[float], current: list[float], bins: int = 5) -> float:
    """Bins are the quantiles of the reference sample, so each bin holds about the same reference share."""
    if not reference or not current:
        raise ValueError("psi needs two non-empty samples")
    edges = np.unique(np.quantile(reference, np.linspace(0, 1, bins + 1))[1:-1])
    share = []
    for sample in (reference, current):
        counts = np.bincount(np.searchsorted(edges, sample, side="right"), minlength=len(edges) + 1)
        share.append(np.clip(counts / len(sample), 1e-4, None))
    ref, cur = share
    return float(np.sum((cur - ref) * np.log(cur / ref)))


def check(reference: dict[str, list[float]], window: dict[str, list[float]]) -> dict[str, object]:
    size = min((len(v) for v in window.values()), default=0)
    if size < MIN_WINDOW:
        return {"status": "not_enough_data", "requests": size, "needed": MIN_WINDOW}
    values = {name: round(psi(reference[name], window[name]), 4) for name in reference}
    status = "drift" if any(v > PSI_ALERT for v in values.values()) else "ok"
    return {"status": status, "requests": size, "psi": values, "alert_above": PSI_ALERT}
