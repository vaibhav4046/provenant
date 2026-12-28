"""One LLM client for every system: same model, temperature 0, same max_tokens.

Every call goes: cache lookup -> budget reservation -> API call with timeout and
bounded exponential backoff -> exact cost recorded -> cached on disk.
A cache hit costs $0, which is why re-running `make eval` is free.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .config import Settings, get_settings
from .cost_tracker import CostTracker, Price, UnknownPriceError, resolve_price
from .lanes import CURRENT_LANE, Lane, LaneUsage, parse_lanes
from .tokens import count_tokens
from .tracing import tracer

_TRANSIENT_NAMES = (
    "RateLimitError",
    "APIConnectionError",
    "Timeout",
    "InternalServerError",
    "ServiceUnavailableError",
    "BadGatewayError",
)


_WAIT_RE = re.compile(r"try again in\s+(?:(\d+)m)?\s*([\d.]+)\s*(ms|s)", re.IGNORECASE)


def _is_rate_limit(exc: BaseException) -> bool:
    return getattr(exc, "status_code", None) == 429 or type(exc).__name__ == "RateLimitError"


_THOUGHT = re.compile(r"<(thought|think|thinking)>.*?</\1>", re.S | re.I)


def strip_thoughts(text: str) -> str:
    """Drop inline reasoning blocks some open models emit (Gemma <thought>, Qwen/DeepSeek <think>)."""
    return _THOUGHT.sub("", text).strip()


class DailyRateLimitError(RuntimeError):
    """The provider's per-day quota is used up: waiting minutes will not help, so stop and resume later."""


class HostAnswerPending(RuntimeError):
    """Host mode: the prompt was written to results/host/pending.jsonl for the host AI to answer; rerun to score."""


HOST_PENDING = "__HOST_PENDING__:"  # response text of a completion the host AI has not answered yet


class HostAnswers:
    """Host mode (model 'host/<name>'): no API key. The host AI (Claude Code, Codex, ...) answers the exact prompts
    this client would have sent; answers are matched back by the same cache key, so a rerun scores them."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._lock = threading.Lock()
        self._pending: set[str] = set()
        self._answers: dict[str, str] | None = None

    def get(self, key: str) -> str | None:
        if self._answers is None:
            self._answers = {}
            for f in sorted(self.folder.glob("answers*.jsonl")):
                for line in f.read_text(encoding="utf-8").splitlines():
                    try:
                        row = json.loads(line)
                        self._answers[str(row["key"])] = str(row["text"])
                    except (ValueError, KeyError, TypeError):
                        continue  # a malformed answer line is skipped, its prompt stays pending
        return self._answers.get(key)

    def ask(self, key: str, messages: list[dict[str, str]], max_tokens: int) -> None:
        with self._lock:
            if key in self._pending:
                return
            self._pending.add(key)
            self.folder.mkdir(parents=True, exist_ok=True)
            with (self.folder / "pending.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "max_tokens": max_tokens, "messages": messages}) + "\n")


def _is_daily(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return "per day" in msg or "(tpd)" in msg or "(rpd)" in msg


def _too_large(exc: BaseException) -> bool:
    """A single request bigger than the per-minute token limit can never succeed by waiting."""
    return "request too large" in str(exc).lower()


def _retry_after_s(exc: BaseException) -> float | None:
    """Seconds the provider asked us to wait, from a Retry-After header or 'try again in 1m2.5s' text."""
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    try:
        if headers.get("retry-after"):
            return float(headers["retry-after"])
    except (TypeError, ValueError):
        pass
    m = _WAIT_RE.search(str(exc))
    if not m:
        return None
    minutes, value, unit = m.groups()
    secs = float(value) / (1000 if unit.lower() == "ms" else 1)
    return secs + 60 * int(minutes or 0)


class _TokenPacer:
    """Client-side tokens-per-minute limiter (sliding 60 s window), so free tiers are not hammered."""

    def __init__(self, tpm: int) -> None:
        self.tpm = tpm
        self._events: list[tuple[float, int]] = []
        self._lock = asyncio.Lock()

    async def acquire(self, tokens: int) -> None:
        if self.tpm <= 0:
            return
        tokens = min(tokens, self.tpm)
        async with self._lock:
            while True:
                now = time.monotonic()
                self._events = [(t, n) for t, n in self._events if now - t < 60]
                if sum(n for _, n in self._events) + tokens <= self.tpm:
                    self._events.append((now, tokens))
                    return
                await asyncio.sleep(max(0.5, 60 - (now - self._events[0][0])))


def _is_transient(exc: BaseException) -> bool:
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and (status == 429 or status >= 500):
        return True
    return type(exc).__name__ in _TRANSIENT_NAMES or isinstance(exc, asyncio.TimeoutError | TimeoutError)


class _Cache:
    """Tiny sqlite key-value store; safe across threads and processes."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
        self._db.commit()

    def get(self, key: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute("SELECT v FROM kv WHERE k = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else None

    def put(self, key: str, value: dict[str, Any]) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO kv (k, v) VALUES (?, ?)", (key, json.dumps(value)))
            self._db.commit()


@dataclass(frozen=True)
class Completion:
    text: str
    prompt_tokens: int
    completion_tokens: int
    usd: float
    api_latency_ms: float
    cached: bool
    lane: str = ""


class LLMClient:
    def __init__(self, settings: Settings | None = None, tracker: CostTracker | None = None) -> None:
        self.settings = settings or get_settings()
        s = self.settings
        self.tracker = tracker or CostTracker(s.max_usd_budget, s.artifacts_dir / "cost_ledger.json")
        self.lanes = parse_lanes(s.llm_lanes, s.litellm_model, s.llm_tpm_limit, s.llm_api_base, s.llm_send_seed)
        self.model = self.lanes[0].model  # primary lane: its list price prices every lane (comparable $/query)
        self._lane_by_name = {ln.name: ln for ln in self.lanes}
        self._price: Price | None = None
        self._lane_prices: dict[str, Price] = {}
        self._cache = _Cache(s.artifacts_dir / "llm_cache.sqlite")
        self._pacers = {ln.name: _TokenPacer(ln.tpm) for ln in self.lanes}
        self.usage = LaneUsage(s.artifacts_dir / "lane_usage.json")

    def lane(self) -> Lane:
        """The lane this task's calls use: CURRENT_LANE if set (by the evaluator), else the primary lane."""
        name = CURRENT_LANE.get()
        if name is None:
            return self.lanes[0]
        if name not in self._lane_by_name:
            raise KeyError(f"unknown LLM lane {name!r}; configured: {list(self._lane_by_name)}")
        return self._lane_by_name[name]

    @property
    def price(self) -> Price:
        if self._price is None:
            s = self.settings
            self._price = resolve_price(self.model, s.price_input_per_mtok, s.price_output_per_mtok)
        return self._price

    def generation_contract(self) -> dict[str, Any]:
        """The parity contract: identical for every AnsweringSystem."""
        contract: dict[str, Any] = {
            "model": self.model,
            "temperature": self.settings.gen_temperature,
            "max_tokens": self.settings.gen_max_tokens,
            "reasoning_effort": self.settings.llm_reasoning_effort or None,
        }
        if len(self.lanes) > 1:  # same model on every lane (checked at parse); each answer records its lane
            contract["lanes"] = [ln.model for ln in self.lanes]
        return contract

    async def complete(
        self,
        messages: list[dict[str, str]],
        *,
        purpose: str,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> Completion:
        with tracer.start_as_current_span("llm", attributes={"model": self.model, "purpose": purpose}) as span:
            c = await self._complete(messages, purpose=purpose, max_tokens=max_tokens, json_mode=json_mode)
            span.set_attribute("prompt_tokens", c.prompt_tokens)
            span.set_attribute("completion_tokens", c.completion_tokens)
            span.set_attribute("cached", c.cached)
            return c

    async def _complete(
        self, messages: list[dict[str, str]], *, purpose: str, max_tokens: int | None, json_mode: bool
    ) -> Completion:
        s = self.settings
        max_tokens = max_tokens or s.gen_max_tokens
        preferred = self.lane()
        key_src = json.dumps(
            {
                "m": self.model,  # every lane serves this model, so a cached answer is valid for all lanes
                "msgs": messages,
                "t": s.gen_temperature,
                "max": max_tokens,
                "json": json_mode,
                "re": s.llm_reasoning_effort,
            },
            sort_keys=True,
        )
        key = hashlib.sha256(key_src.encode()).hexdigest()
        hit = self._cache.get(key)
        if hit is not None:
            return Completion(hit["text"], hit["pt"], hit["ct"], 0.0, hit["ms"], True, hit.get("lane", ""))
        if self.model.startswith("host/"):
            return self._host_complete(key, messages, max_tokens)

        prompt_est = sum(count_tokens(m["content"]) + 4 for m in messages) + 8
        order = [preferred] + [ln for ln in self.lanes if ln is not preferred]
        candidates = [ln for ln in order if self.usage.has_room(ln, prompt_est + max_tokens)]
        if not candidates:
            raise DailyRateLimitError("every LLM lane has used up today's quota (client-side count)")
        reservation = self.tracker.reserve(self.price.cost(prompt_est, max_tokens) * 1.05)
        try:
            resp, ms, lane = await self._call_with_failover(candidates, messages, max_tokens, json_mode, prompt_est)
        except BaseException:
            self.tracker.release(reservation)
            raise
        usage = getattr(resp, "usage", None)
        pt = int(getattr(usage, "prompt_tokens", 0) or prompt_est)
        ct = int(getattr(usage, "completion_tokens", 0) or 0)
        text = strip_thoughts(resp.choices[0].message.content or "")
        usd = self._spend(lane, pt, ct)  # real money spent on this lane (the budget breaker counts this)
        self.tracker.record(purpose, pt, ct, usd, reservation)
        self.usage.record(lane.name, pt + ct)
        self._cache.put(key, {"text": text, "pt": pt, "ct": ct, "ms": ms, "lane": lane.name})
        return Completion(text, pt, ct, usd, ms, False, lane.name)

    def _host_complete(self, key: str, messages: list[dict[str, str]], max_tokens: int) -> Completion:
        if not hasattr(self, "_host"):
            self._host = HostAnswers(self.settings.results_dir / "host")
        text = self._host.get(key)
        # tokens are counted locally (the host reports none); latency of the host model is not measured
        pt = sum(count_tokens(m["content"]) + 4 for m in messages) + 8
        if text is None:  # queued; the caller keeps the retrieval and fills in the answer on the next run
            self._host.ask(key, messages, max_tokens)
            return Completion(HOST_PENDING + key, pt, 0, 0.0, 0.0, False, self.lane().name)
        text = strip_thoughts(text)
        ct = count_tokens(text)
        lane = self.lane().name
        self._cache.put(key, {"text": text, "pt": pt, "ct": ct, "ms": 0.0, "lane": lane})
        return Completion(text, pt, ct, 0.0, 0.0, False, lane)

    def host_answer(self, key: str) -> str | None:
        """The host AI's answer for a queued prompt key, or None while it is still pending."""
        if not hasattr(self, "_host"):
            self._host = HostAnswers(self.settings.results_dir / "host")
        text = self._host.get(key)
        return strip_thoughts(text) if text is not None else None

    def _spend(self, lane: Lane, pt: int, ct: int) -> float:
        """Free lanes cost $0. A paid lane is priced at its own list price; unknown -> the primary model's."""
        if lane.free:
            return 0.0
        if lane.model == self.model:
            return self.price.cost(pt, ct)
        if lane.name not in self._lane_prices:
            s = self.settings
            try:
                self._lane_prices[lane.name] = resolve_price(lane.model, None, None)
            except UnknownPriceError:
                self._lane_prices[lane.name] = resolve_price(
                    self.model, s.price_input_per_mtok, s.price_output_per_mtok
                )
        return self._lane_prices[lane.name].cost(pt, ct)

    async def _call_with_failover(
        self, lanes: list[Lane], messages: list[dict[str, str]], max_tokens: int, json_mode: bool, prompt_est: int
    ) -> tuple[Any, float, Lane]:
        """Try lanes in order. An overloaded or out-of-quota lane hands the call to the next one (same model);
        any other error (bad request, auth) is raised at once. The last lane retries with the full budget."""
        last: BaseException | None = None
        for i, lane in enumerate(lanes):
            final = i == len(lanes) - 1
            try:
                await self._pacers[lane.name].acquire(prompt_est + max_tokens)
                resp, ms = await self._call(messages, max_tokens, json_mode, lane, quick=not final)
                return resp, ms, lane
            except DailyRateLimitError as exc:
                self.usage.mark_exhausted(lane.name)
                last = exc
            except Exception as exc:  # noqa: BLE001 - classified: only capacity problems move to the next lane
                if final or not (_is_rate_limit(exc) or _is_transient(exc)):
                    raise
                last = exc
        assert last is not None
        raise last

    async def _call(
        self, messages: list[dict[str, str]], max_tokens: int, json_mode: bool, lane: Lane, *, quick: bool = False
    ) -> tuple[Any, float]:
        """quick=True: give up after 2 transient errors or rate limits so the caller can move to another lane."""
        import litellm

        s = self.settings
        kwargs: dict[str, Any] = {
            "model": lane.model,
            "messages": messages,
            "temperature": s.gen_temperature,
            "max_tokens": max_tokens,
            "timeout": s.llm_timeout_s,
            "drop_params": True,
        }
        if s.llm_reasoning_effort:
            kwargs["reasoning_effort"] = s.llm_reasoning_effort
        if lane.seed:
            kwargs["seed"] = 42
        if lane.base:
            kwargs["api_base"] = lane.base
        if lane.key_env and os.environ.get(lane.key_env):
            kwargs["api_key"] = os.environ[lane.key_env]
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        delay = 1.0
        errors = rate_limits = 0
        while True:
            t0 = time.perf_counter()
            try:
                resp = await asyncio.wait_for(litellm.acompletion(**kwargs), timeout=s.llm_timeout_s + 5)
                return resp, (time.perf_counter() - t0) * 1000
            except Exception as exc:  # noqa: BLE001 - classified below
                if _is_rate_limit(exc) and _is_daily(exc):
                    raise DailyRateLimitError(str(exc)[:500]) from exc
                if _is_rate_limit(exc) and not _too_large(exc):
                    # Rate limits are expected on small tiers: wait as long as the provider asks, more times.
                    rate_limits += 1
                    if rate_limits > (2 if quick else s.llm_rate_limit_retries):
                        raise
                    wait = _retry_after_s(exc)
                    await asyncio.sleep(min(120.0, (wait if wait is not None else delay) + 0.5))
                    delay = min(delay * 2, 60.0)
                    continue
                errors += 1
                if errors > (2 if quick else s.llm_max_retries) or not _is_transient(exc) or _too_large(exc):
                    raise
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30.0)


class Embedder:
    """Dense embeddings for the vector baselines, L2-normalised, cached per text hash."""

    def __init__(self, settings: Settings | None = None, tracker: CostTracker | None = None) -> None:
        self.settings = settings or get_settings()
        self.model = self.settings.embedding_model
        self.tracker = tracker
        self._cache = _Cache(self.settings.artifacts_dir / "embed_cache.sqlite")
        self._local: Any = None

    def _key(self, text: str) -> str:
        return hashlib.sha256(f"{self.model}\x00{text}".encode()).hexdigest()

    async def embed(self, texts: list[str], *, purpose: str, batch: int = 64) -> np.ndarray:
        out: list[list[float] | None] = [None] * len(texts)
        missing: list[int] = []
        for i, t in enumerate(texts):
            hit = self._cache.get(self._key(t))
            if hit is None:
                missing.append(i)
            else:
                out[i] = hit["v"]
        for start in range(0, len(missing), batch):
            idx = missing[start : start + batch]
            vecs = await self._embed_batch([texts[i] for i in idx], purpose)
            for i, v in zip(idx, vecs, strict=True):
                out[i] = v
                self._cache.put(self._key(texts[i]), {"v": v})
        arr = np.asarray(out, dtype="float32")
        norms = np.linalg.norm(arr, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        return arr / norms

    async def _embed_batch(self, texts: list[str], purpose: str) -> list[list[float]]:
        if self.model.startswith("local:"):
            if self._local is None:
                from sentence_transformers import SentenceTransformer

                self._local = SentenceTransformer(self.model.removeprefix("local:"))
            vecs = self._local.encode(texts, normalize_embeddings=True, show_progress_bar=False)
            return [list(map(float, v)) for v in vecs]
        import litellm

        if self.tracker is None:
            raise RuntimeError("API embeddings need a CostTracker")
        tokens = sum(count_tokens(t) for t in texts)
        price = resolve_price(self.model, self.settings.price_embed_per_mtok, 0.0)
        reservation = self.tracker.reserve(price.cost(tokens, 0) * 1.05)
        delay = 1.0
        for attempt in range(self.settings.llm_max_retries + 1):
            try:
                resp = await litellm.aembedding(model=self.model, input=texts, timeout=self.settings.llm_timeout_s)
                break
            except Exception as exc:  # noqa: BLE001
                if attempt >= self.settings.llm_max_retries or not _is_transient(exc):
                    self.tracker.release(reservation)
                    raise
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30.0)
        used = int(getattr(getattr(resp, "usage", None), "prompt_tokens", 0) or tokens)
        self.tracker.record(purpose, used, 0, price.cost(used, 0), reservation)
        return [list(map(float, d["embedding"])) for d in resp.data]
