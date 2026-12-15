"""In-process structured JSON metrics and invariant counters for Provenant engine."""

from __future__ import annotations

import threading
from collections import Counter


class EngineTelemetry:
    """Thread-safe metrics collector exposed via /metrics."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.assessments_total: int = 0
        self.latencies_ms: list[float] = []
        self.belnap_counts: Counter[str] = Counter()
        self.gate_counts: Counter[str] = Counter()
        self.critical_false_clears: int = 0
        self.partial_traversals: int = 0
        self.upstream_degradations: int = 0
        self.cache_hits: int = 0
        self.cache_misses: int = 0
        self.llm_tokens_spent: int = 0
        self.quarantined_unanchored_claims: int = 0

    def record_assessment(
        self,
        *,
        latency_ms: float,
        gate: str,
        belnap_states: list[str],
        critical_false_clears: int,
        partial_traversal: bool,
        upstream_degraded: bool,
        unanchored_count: int,
    ) -> None:
        with self._lock:
            self.assessments_total += 1
            self.latencies_ms.append(float(latency_ms))
            if len(self.latencies_ms) > 10_000:
                self.latencies_ms = self.latencies_ms[-5_000:]
            self.gate_counts[gate] += 1
            for st in belnap_states:
                self.belnap_counts[st] += 1
            self.critical_false_clears += critical_false_clears
            if partial_traversal:
                self.partial_traversals += 1
            if upstream_degraded:
                self.upstream_degradations += 1
            self.quarantined_unanchored_claims += unanchored_count

    def record_cache(self, *, hit: bool) -> None:
        with self._lock:
            if hit:
                self.cache_hits += 1
            else:
                self.cache_misses += 1

    def record_llm_tokens(self, tokens: int) -> None:
        with self._lock:
            self.llm_tokens_spent += max(0, int(tokens))

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            lats = sorted(self.latencies_ms)
            n = len(lats)

            def pct(p: float) -> float:
                if n == 0:
                    return 0.0
                idx = min(n - 1, max(0, int(round((p / 100.0) * (n - 1)))))
                return round(lats[idx], 3)

            total_cache = self.cache_hits + self.cache_misses
            return {
                "assessments_total": self.assessments_total,
                "eval_latency_ms": {"p50": pct(50), "p95": pct(95), "p99": pct(99)},
                "belnap_distribution": dict(self.belnap_counts),
                "gate_distribution": dict(self.gate_counts),
                "critical_false_clear_invariant_violations": self.critical_false_clears,
                "partial_traversals": self.partial_traversals,
                "upstream_degradations": self.upstream_degradations,
                "quarantined_unanchored_claims": self.quarantined_unanchored_claims,
                "cache_hit_rate": round(self.cache_hits / total_cache, 4) if total_cache else 0.0,
                "llm_tokens_spent": self.llm_tokens_spent,
            }
