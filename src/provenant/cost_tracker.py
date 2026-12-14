"""Exact token/USD accounting with a hard spend circuit breaker.

Like a piggy bank with a lock: before every API call we *reserve* the worst
case cost (prompt tokens + the full max_tokens of output). If that reservation
would push total spend over MAX_USD_BUDGET, the call never happens and
BudgetExceededError is raised. After the call we replace the reservation with
the real cost reported by token usage.
"""

from __future__ import annotations

import json
import os
import threading
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class BudgetExceededError(RuntimeError):
    """Raised before an API call that could take total spend past the budget."""


class UnknownPriceError(RuntimeError):
    """Raised when a model has no known price; we refuse to spend money we cannot count."""


@dataclass(frozen=True)
class Price:
    input_per_mtok: float
    output_per_mtok: float

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        return (prompt_tokens * self.input_per_mtok + completion_tokens * self.output_per_mtok) / 1_000_000


def resolve_price(model: str, override_in: float | None, override_out: float | None) -> Price:
    """Price from explicit overrides first, else litellm's public price map; never a guess."""
    if override_in is not None and override_out is not None:
        return Price(override_in, override_out)
    try:
        import litellm

        info = litellm.get_model_info(model)
        cin = info.get("input_cost_per_token")
        cout = info.get("output_cost_per_token") or 0.0
        if cin is not None:
            return Price(
                override_in if override_in is not None else float(cin) * 1_000_000,
                override_out if override_out is not None else float(cout) * 1_000_000,
            )
    except Exception as exc:  # noqa: BLE001 - litellm raises bare Exception for unknown models
        raise UnknownPriceError(
            f"no price known for {model!r}; set PRICE_INPUT_PER_MTOK and PRICE_OUTPUT_PER_MTOK in .env"
        ) from exc
    raise UnknownPriceError(f"no price known for {model!r}; set PRICE_INPUT_PER_MTOK/PRICE_OUTPUT_PER_MTOK")


@dataclass
class _Bucket:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    usd: float = 0.0


@dataclass
class CostTracker:
    """Thread-safe ledger. `purpose` buckets let us report ingestion vs per-query spend separately."""

    budget_usd: float
    ledger_path: Path | None = None
    spent_usd: float = 0.0
    reserved_usd: float = 0.0
    buckets: dict[str, _Bucket] = field(default_factory=lambda: defaultdict(_Bucket))
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def __post_init__(self) -> None:
        if self.ledger_path and self.ledger_path.exists():
            try:
                data = json.loads(self.ledger_path.read_text(encoding="utf-8"))
            except ValueError:  # torn write after a hard stop: keep the bytes for inspection, start a fresh ledger
                bad = self.ledger_path.with_suffix(".corrupt")
                self.ledger_path.replace(bad)
                print(f"warning: unreadable cost ledger moved to {bad}; starting a new ledger", flush=True)
                data = {}
            self.spent_usd = float(data.get("spent_usd", 0.0))
            for name, b in data.get("buckets", {}).items():
                self.buckets[name] = _Bucket(**b)

    @property
    def remaining_usd(self) -> float:
        return self.budget_usd - self.spent_usd - self.reserved_usd

    def reserve(self, max_cost_usd: float) -> float:
        """Reserve the worst-case cost of one call, or trip the breaker."""
        if max_cost_usd < 0:
            raise ValueError("reservation must be non-negative")
        with self._lock:
            if self.spent_usd + self.reserved_usd + max_cost_usd > self.budget_usd:
                raise BudgetExceededError(
                    f"call could cost up to ${max_cost_usd:.6f}; spent ${self.spent_usd:.6f} + reserved "
                    f"${self.reserved_usd:.6f} would exceed MAX_USD_BUDGET=${self.budget_usd:.2f}"
                )
            self.reserved_usd += max_cost_usd
            return max_cost_usd

    def release(self, reservation: float) -> None:
        with self._lock:
            self.reserved_usd = max(0.0, self.reserved_usd - reservation)

    def record(
        self, purpose: str, prompt_tokens: int, completion_tokens: int, usd: float, reservation: float = 0.0
    ) -> None:
        with self._lock:
            self.reserved_usd = max(0.0, self.reserved_usd - reservation)
            self.spent_usd += usd
            b = self.buckets[purpose]
            b.calls += 1
            b.prompt_tokens += prompt_tokens
            b.completion_tokens += completion_tokens
            b.usd += usd
            self._persist()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "budget_usd": self.budget_usd,
                "spent_usd": round(self.spent_usd, 8),
                "buckets": {k: vars(v).copy() for k, v in sorted(self.buckets.items())},
            }

    def _persist(self) -> None:
        if not self.ledger_path:
            return
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ledger_path.with_suffix(".tmp")
        data = {"spent_usd": self.spent_usd, "buckets": {k: vars(v) for k, v in self.buckets.items()}}
        with tmp.open("w", encoding="utf-8") as f:
            f.write(json.dumps(data, indent=2, sort_keys=True))
            f.flush()
            os.fsync(f.fileno())  # survive a hard stop: never replace the ledger with unflushed bytes
        tmp.replace(self.ledger_path)
