"""MCP tools for the ontology layer. mcp_server.py calls `register(server, _h)` once at import time.

All three tools are read-only and use 0 LLM tokens. Action types (dispositions) are deliberately NOT exposed:
a human records them in the dashboard Decision Inbox.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from mcp.server.mcpserver import Context

from .ontology import card_for, describe, to_jsonld


def register(server: Any, h: Callable[[Context[Any, Any]], Any]) -> None:
    """Add provenant_entity_card, provenant_ontology and provenant_export_entity to `server`."""

    async def _card(ctx: Context[Any, Any], name: str, tool: str) -> dict[str, Any]:
        hx, t0 = h(ctx), time.perf_counter()
        try:
            card = await card_for(hx, name)
        except ValueError as exc:
            return {"error": str(exc)}
        except Exception as exc:  # noqa: BLE001 - HydraDB down / timeout: say so, never invent a card
            return {
                "error": f"graph read failed: {type(exc).__name__}",
                "execution_directive": "HALT_FOR_HUMAN_DECISION",
            }
        hx.store.log_usage(tool, "OK" if card.get("found") else "NOT_FOUND", (time.perf_counter() - t0) * 1000)
        return card

    @server.tool()
    async def provenant_entity_card(name: str, ctx: Context[Any, Any]) -> dict[str, Any]:
        """[READ_ONLY] 0 LLM tokens. Entity 360 for one person or company from HydraDB: canonical name, FIBO type,
        aliases, current vs superseded facts with dates, ownership/control chain (3 hops), officers, adverse rules
        that fire, sanctions screening, open/closed decisions, and LINEAGE (source article title/url/date) for
        every fact plus the audit hash of each decision."""
        return await _card(ctx, name, "provenant_entity_card")

    @server.tool()
    def provenant_ontology(ctx: Context[Any, Any]) -> dict[str, Any]:
        """[READ_ONLY] 0 LLM tokens. The ontology: object types, link types, action types (human-only, with their
        parameters and validation rules) and the FIBO mapping table with verified flags and unmapped terms."""
        return describe()

    @server.tool()
    async def provenant_export_entity(name: str, ctx: Context[Any, Any], format: str = "jsonld") -> dict[str, Any]:
        """[READ_ONLY] 0 LLM tokens. Export an entity card as JSON-LD (FIBO IRIs, schema.org / PROV-O fallbacks,
        one rdf:Statement per fact with prov:wasDerivedFrom its source articles). format: jsonld."""
        if format != "jsonld":
            return {"error": "format must be 'jsonld'"}
        card = await _card(ctx, name, "provenant_export_entity")
        return card if "error" in card else to_jsonld(card)
