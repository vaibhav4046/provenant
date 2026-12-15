"""Bounded asyncio.Queue worker pool for bulk ingestion & entity screening with backpressure."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, Field

from ..epistemic.closure import IncrementalClosureEngine, evaluate_entity
from ..policy.compiler import CompiledPolicyPack
from ..ports.interfaces import GraphRepository
from ..provenance.audit_ledger import AtomicAuditLedger
from ..provenance.verdict import AssessmentBundle
from ..telemetry import EngineTelemetry


class ScreeningRequest(BaseModel):
    """Single entity evaluation job queued into BoundedScreeningPipeline."""

    target_id: str
    facts_override: dict[str, Any] = Field(default_factory=dict)
    epistemic_override: dict[str, str] = Field(default_factory=dict)
    derived_override: dict[str, Any] = Field(default_factory=dict)
    upstream_unavailable: list[str] = Field(default_factory=list)
    preset: str | None = None
    context_overrides: dict[str, Any] = Field(default_factory=dict)
    commit_to_ledger: bool = True


class PipelineStats(BaseModel):
    """Aggregate execution statistics for a batch screening run."""

    submitted: int
    completed: int
    failed: int
    cancelled: int
    hard_locked: int
    avg_latency_ms: float


class BoundedScreeningPipeline:
    """Asyncio bounded-queue screening pool supporting backpressure and graceful cancellation drain."""

    def __init__(
        self,
        compiled: CompiledPolicyPack,
        repo: GraphRepository,
        *,
        ledger: AtomicAuditLedger | None = None,
        telemetry: EngineTelemetry | None = None,
        max_concurrency: int = 8,
        max_queue_size: int = 128,
    ) -> None:
        self.compiled = compiled
        self.repo = repo
        self.ledger = ledger
        self.telemetry = telemetry
        self.max_concurrency = max(1, max_concurrency)
        self.max_queue_size = max(1, max_queue_size)
        self.closure_engine = IncrementalClosureEngine(repo)

    async def run_batch(
        self,
        requests: list[ScreeningRequest],
        *,
        on_progress: Callable[[int, int, AssessmentBundle], None] | None = None,
        stop_event: asyncio.Event | None = None,
    ) -> tuple[list[AssessmentBundle], PipelineStats]:
        queue: asyncio.Queue[tuple[int, ScreeningRequest] | None] = asyncio.Queue(maxsize=self.max_queue_size)
        results: list[AssessmentBundle | None] = [None] * len(requests)
        errors: list[tuple[int, Exception]] = []
        completed_count = 0
        cancelled_count = 0
        lock = asyncio.Lock()
        total = len(requests)

        async def worker() -> None:
            nonlocal completed_count
            while True:
                item = await queue.get()
                try:
                    if item is None:
                        return
                    idx, req = item
                    bundle = await asyncio.to_thread(
                        evaluate_entity,
                        self.compiled,
                        req.target_id,
                        self.repo,
                        facts_override=req.facts_override or None,
                        epistemic_override=req.epistemic_override or None,
                        derived_override=req.derived_override or None,
                        upstream_unavailable=set(req.upstream_unavailable) if req.upstream_unavailable else None,
                        preset=req.preset,
                        context_overrides=req.context_overrides or None,
                        closure_engine=self.closure_engine,
                        telemetry=self.telemetry,
                    )
                    if req.commit_to_ledger and self.ledger is not None:
                        await asyncio.to_thread(self.ledger.append, bundle)
                    results[idx] = bundle
                    async with lock:
                        completed_count += 1
                        done_now = completed_count
                    if on_progress is not None:
                        on_progress(done_now, total, bundle)
                except Exception as exc:  # noqa: BLE001
                    errors.append((item[0] if item else -1, exc))
                finally:
                    queue.task_done()

        async def producer() -> None:
            nonlocal cancelled_count
            for idx, req in enumerate(requests):
                if stop_event is not None and stop_event.is_set():
                    cancelled_count += len(requests) - idx
                    break
                await queue.put((idx, req))
            for _ in range(self.max_concurrency):
                await queue.put(None)

        workers = [asyncio.create_task(worker()) for _ in range(self.max_concurrency)]
        await producer()
        await queue.join()
        await asyncio.gather(*workers)

        final_bundles = [b for b in results if b is not None]
        hard_locked = sum(1 for b in final_bundles if b.gate == "HARD_LOCK")
        avg_lat = (
            round(sum(b.eval_latency_ms for b in final_bundles) / len(final_bundles), 3)
            if final_bundles
            else 0.0
        )
        stats = PipelineStats(
            submitted=total,
            completed=len(final_bundles),
            failed=len(errors),
            cancelled=cancelled_count,
            hard_locked=hard_locked,
            avg_latency_ms=avg_lat,
        )
        return final_bundles, stats
