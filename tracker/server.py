"""A stand-in portfolio tracking system, as a tool AI agents can call on this computer (MCP over stdin).

Run: uv run python -m tracker.server

It stands in for the system a firm uses to track what it owns. It holds two portfolios of public company names.
Investment sizes are synthetic and every answer says so. It knows nothing about lenders: the assistant reads a
portfolio here, then hands the list to Lender Watch itself. The engine in erm/ never reads this folder.
Logs go to stderr and carry portfolio ids and counts, never company names.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from mcp.server.mcpserver import MCPServer

SERVER_NAME = "portfolio-tracker"
DATA = Path(__file__).with_name("portfolios.json")
SYNTHETIC_NOTE = (
    "investment_size_usd_m is synthetic: made up for this demo, not any investor's real position. "
    "Company names, sponsors and sectors are public."
)

LIST_PORTFOLIOS = """List the portfolios in the portfolio tracker: id, name, number of companies.

Use it when someone asks which portfolios or funds they can check, or before get_portfolio when the portfolio id is
not known. Returns no company names."""

GET_PORTFOLIO = """Get the companies in one portfolio from the portfolio tracker.

Use it when someone asks to check "my portfolio", "my companies" or a named fund, instead of asking them to paste
names. `portfolio_id` comes from list_portfolios.

Returns one item per company: {name, sponsor, sector, investment_size_usd_m}. The name, sponsor and sector fit
straight into Lender Watch's check_lenders `companies` list. investment_size_usd_m is synthetic, and the answer says
so in `synthetic_fields` and `note`: never present it as a real position."""

log = logging.getLogger("tracker")
mcp = MCPServer(SERVER_NAME)


def load(path: Path = DATA) -> dict:
    return json.loads(path.read_text())


def list_portfolios(data: dict | None = None) -> dict:
    data = data or load()
    out = [
        {"id": p["id"], "name": p["name"], "companies": len(p["companies"])}
        for p in data["portfolios"]
    ]
    log.info("list_portfolios portfolios=%d", len(out))
    return {"portfolios": out}


def get_portfolio(portfolio_id: str, data: dict | None = None) -> dict:
    data = data or load()
    for p in data["portfolios"]:
        if p["id"] == portfolio_id:
            log.info("get_portfolio id=%s companies=%d", p["id"], len(p["companies"]))
            return {
                "id": p["id"],
                "name": p["name"],
                "description": p["description"],
                "companies": [dict(c) for c in p["companies"]],
                "synthetic_fields": list(data["synthetic_fields"]),
                "note": SYNTHETIC_NOTE,
            }
    log.info("get_portfolio id_not_found")
    known = ", ".join(p["id"] for p in data["portfolios"])
    raise ValueError(f"No portfolio with id {portfolio_id!r}. Known ids: {known}.")


@mcp.tool(name="list_portfolios", description=LIST_PORTFOLIOS)
def list_portfolios_tool() -> dict:
    return list_portfolios()


@mcp.tool(name="get_portfolio", description=GET_PORTFOLIO)
def get_portfolio_tool(portfolio_id: str) -> dict:
    return get_portfolio(portfolio_id)


if __name__ == "__main__":
    # stderr only: stdout carries the MCP protocol
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    mcp.run()
