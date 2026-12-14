"""Lanes: several providers serving the SAME model, used together as one generator.

Free tiers are small (e.g. Groq: 200K tokens/day for gpt-oss-120b). A lane is one provider endpoint for the
model, with its own client-side limits. Fairness rules:
  * every lane must serve the same model (checked by name: the part after the last '/' and before ':' must match);
  * the evaluator answers one question with ALL systems on ONE lane (see scripts/run_eval.py), so every paired
    comparison is like-for-like; the lane used is stored with each answer;
  * cost is always priced at the primary (first) lane's list price, so $/query is comparable across lanes.

Spec (LLM_LANES), lanes separated by ';', options by ',':
  "groq=groq/openai/gpt-oss-120b,tpm=8000,tpd=200000; openrouter=openrouter/openai/gpt-oss-120b:free,rpd=50"
  "google=openai/gemma-4-26b-a4b-it,base=https://generativelanguage.googleapis.com/v1beta/openai,seed=0"
Options: tpm/tpd/rpd=<int>; base=<OpenAI-compatible URL>; seed=0 for endpoints that reject the seed field;
free=1 for a free tier; key=GROQ_KEY_2 reads that lane's API key from the named env var.
Order lanes free-first: paid lanes are only reached when the free ones are busy or used up.
The budget breaker counts real spend ($0 on free lanes, the lane's own price on paid ones).
A call that finds its lane overloaded or out of quota fails over to the next lane with room (same model).
Empty: one lane named "primary" from LLM_MODEL with LLM_TPM_LIMIT.
"""

from __future__ import annotations

import json
import threading
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

# The lane the current task's LLM calls go to (set per question by the evaluator; unset = primary lane).
CURRENT_LANE: ContextVar[str | None] = ContextVar("provenant_lane", default=None)


class LaneSpecError(ValueError):
    pass


@dataclass(frozen=True)
class Lane:
    name: str
    model: str
    tpm: int = 0  # tokens per minute, client-side pacing (0 = off)
    tpd: int = 0  # tokens per day (0 = unknown / unlimited)
    rpd: int = 0  # requests per day (0 = unknown / unlimited)
    base: str = ""  # OpenAI-compatible endpoint; empty = litellm's default for the model's provider
    seed: bool = True  # False for endpoints that reject the seed field
    free: bool = False  # free tier: real spend is $0 (the reported $/query still uses the list price)
    key_env: str = ""  # name of the env var holding this lane's API key (never the key itself)


def base_model(model: str) -> str:
    """'groq/openai/gpt-oss-120b' and 'openrouter/openai/gpt-oss-120b:free' are both 'gpt-oss-120b'."""
    return model.rsplit("/", 1)[-1].split(":", 1)[0].lower()


def parse_lanes(
    spec: str, default_model: str, default_tpm: int = 0, default_base: str = "", default_seed: bool = True
) -> list[Lane]:
    if not spec.strip():
        return [Lane("primary", default_model, tpm=default_tpm, base=default_base, seed=default_seed)]
    lanes: list[Lane] = []
    for part in (p.strip() for p in spec.split(";")):
        if not part:
            continue
        head, *opts = [x.strip() for x in part.split(",")]
        if "=" not in head:
            raise LaneSpecError(f"lane {part!r}: expected name=model")
        name, model = (x.strip() for x in head.split("=", 1))
        ints: dict[str, int] = {}
        base, seed, free, key_env = "", True, False, ""
        for opt in opts:
            key, _, val = opt.partition("=")
            if key in ("tpm", "tpd", "rpd") and val.isdigit():
                ints[key] = int(val)
            elif key == "base" and val.startswith(("http://", "https://")):
                base = val.rstrip("/")
            elif key == "seed" and val in ("0", "1"):
                seed = val == "1"
            elif key == "free" and val in ("0", "1"):
                free = val == "1"
            elif key == "key" and val.replace("_", "").isalnum() and val.isupper():
                key_env = val
            else:
                raise LaneSpecError(
                    f"lane {name}: bad option {opt!r} (tpm|tpd|rpd=<int>, base=<url>, "
                    "seed=0|1, free=0|1, key=<ENV_VAR>)"
                )
        lanes.append(Lane(name, model, base=base, seed=seed, free=free, key_env=key_env, **ints))
    if not lanes:
        raise LaneSpecError("LLM_LANES has no lanes")
    if len({ln.name for ln in lanes}) != len(lanes):
        raise LaneSpecError("lane names must be unique")
    models = {base_model(ln.model) for ln in lanes}
    if len(models) != 1:
        raise LaneSpecError(f"all lanes must serve the same model (fairness); got {sorted(models)}")
    return lanes


class LaneUsage:
    """Per-day (UTC) token/request counts and provider-reported exhaustion, persisted across runs."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._data: dict[str, dict[str, dict[str, int]]] = {}
        if path.exists():
            try:
                self._data = json.loads(path.read_text(encoding="utf-8"))
            except ValueError:  # torn write after a hard stop
                path.replace(path.with_suffix(".corrupt"))

    @staticmethod
    def today() -> str:
        return datetime.now(UTC).date().isoformat()

    def _day(self, lane: str) -> dict[str, int]:
        return self._data.setdefault(self.today(), {}).setdefault(lane, {"tokens": 0, "requests": 0, "exhausted": 0})

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, indent=1, sort_keys=True), encoding="utf-8")
        tmp.replace(self.path)  # atomic: a crash leaves the old file, never a torn one

    def record(self, lane: str, tokens: int) -> None:
        with self._lock:
            d = self._day(lane)
            d["tokens"] += tokens
            d["requests"] += 1
            self._save()

    def mark_exhausted(self, lane: str) -> None:
        with self._lock:
            self._day(lane)["exhausted"] = 1
            self._save()

    def has_room(self, lane: Lane, tokens: int) -> bool:
        """False once today's known quota would be crossed, or the provider said the day's quota is gone."""
        with self._lock:
            d = self._day(lane.name)
        if d["exhausted"]:
            return False
        if lane.tpd and d["tokens"] + tokens > lane.tpd:
            return False
        return not (lane.rpd and d["requests"] + 1 > lane.rpd)

    def snapshot(self) -> dict[str, dict[str, int]]:
        with self._lock:
            return {k: dict(v) for k, v in self._data.get(self.today(), {}).items()}
