"""The same check as a tool that an AI agent can call (Model Context Protocol, stdio).

    claude mcp add sanctions -- python -m provenant.sanctions mcp

The agent can ask. It cannot record a decision: that stays with a person, on the web page or the command line.
"""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer

from .service import Screener, as_dict


def build_server(screener: Screener) -> MCPServer:
    server = MCPServer(
        "sanctions",
        instructions="Check names against the official UK and US sanctions lists. A match is not proof. "
        "Tell the user to have a person review every POSSIBLE or STRONG match before any payment or contract. "
        "NOT CHECKED means the name was not checked at all: never report it as clear. Always pass on the warnings.",
    )

    @server.tool()
    def screen_name(
        name: str, type: str = "", birth_year: int | None = None, country: str = "", number: str = ""
    ) -> dict[str, Any]:
        """Check one person or organisation. type: person, organisation, ship, aircraft or empty.
        number: a passport, company registration or IMO number, if you have one."""
        result = screener.screen(
            name, kind=type, birth_year=birth_year, country=country, number=number, actor="mcp-agent"
        )
        return as_dict(result)

    @server.tool()
    def list_versions() -> dict[str, Any]:
        """Which version of each official list the checks use."""
        return screener.versions

    return server
