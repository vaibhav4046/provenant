"""OpenTelemetry spans. They are no-ops until `setup()` runs (or PROVENANT_TRACE_FILE is set).

The exporter writes one JSON object per span to a local file, so no trace leaves the machine.
To send spans to a collector instead, swap the exporter for the OTLP exporter.
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from opentelemetry import trace

tracer = trace.get_tracer("provenant")


def setup(path: Path | str | None = None) -> Path | None:
    """Export finished spans to `path` (or $PROVENANT_TRACE_FILE). Returns None when tracing stays off."""
    path = path or os.environ.get("PROVENANT_TRACE_FILE")
    if not path:
        return None
    from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult

    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)

    class JsonlExporter(SpanExporter):
        def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
            with out.open("a", encoding="utf-8") as f:
                for s in spans:
                    row: dict[str, Any] = {
                        "trace_id": f"{s.context.trace_id:032x}",
                        "span_id": f"{s.context.span_id:016x}",
                        "parent_id": f"{s.parent.span_id:016x}" if s.parent else None,
                        "name": s.name,
                        "start_ns": s.start_time,
                        "ms": round((s.end_time - s.start_time) / 1e6, 3) if s.end_time and s.start_time else None,
                        "status": s.status.status_code.name,
                        "attributes": dict(s.attributes or {}),
                    }
                    f.write(json.dumps(row, default=str) + "\n")
            return SpanExportResult.SUCCESS

    current = trace.get_tracer_provider()
    if not isinstance(current, TracerProvider):
        current = TracerProvider()
        trace.set_tracer_provider(current)
    current.add_span_processor(SimpleSpanProcessor(JsonlExporter()))
    return out
