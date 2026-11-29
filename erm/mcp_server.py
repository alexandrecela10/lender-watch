"""Lender Watch as a tool AI agents can call on this computer (MCP over stdin). Run: uv run python -m erm.mcp_server

Same two tools as the hosted service, plus one that reads a local file, and what_changed and mark_alert
(erm/alert_tools.py). Answers are saved under "local".
Set ERM_USE_JUDGE=1 to send unclear names, with sector and owner, to Anthropic. Off by default.
"""

from __future__ import annotations

import os

from mcp.server.mcpserver import MCPServer

from erm import lender_tools, prototype_tools, telemetry
from erm.api import Engine, default_client
from erm.assist import MAX_NAMES
from erm.store import LOCAL

mcp = MCPServer(lender_tools.SERVER_NAME, extensions=[lender_tools.table_app()])
_engine: Engine | None = None


# For recorded demos: LW_STATE_DIR holds its own copy of the saved answers and its own runs, so a scripted demo
# never writes into a person's real store. LW_HOLDINGS points at the lender data when it lives elsewhere.
STATE = os.environ.get("LW_STATE_DIR")
HOLDINGS = os.environ.get("LW_HOLDINGS", "data/holdings_clean.parquet")


def engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = Engine(
            holdings_path=HOLDINGS,
            store_path=f"{STATE}/decisions.sqlite"
            if STATE
            else "data/decisions.sqlite",
            client=default_client() if os.environ.get("ERM_USE_JUDGE") == "1" else None,
        )
    return _engine


lender_tools.register(
    mcp,
    engine=lambda: engine(),
    owner=lambda: LOCAL,
    source="mcp",
    max_names=MAX_NAMES,
    with_file_tool=True,
    with_loop=True,
    runs_dir=f"{STATE}/runs" if STATE else None,
)
# The prototype's measures: on this computer only, never on the hosted service.
prototype_tools.register(mcp)


if __name__ == "__main__":
    telemetry.configure()  # stderr only: stdout carries the MCP protocol
    mcp.run()
