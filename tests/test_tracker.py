"""The stand-in portfolio tracker: its two tools, its data, and that it never logs company names."""

from __future__ import annotations

import asyncio
import csv
import json
import logging
import sys
from pathlib import Path

import pytest

from tracker import server

ROOT = Path(__file__).resolve().parents[1]


def all_names(data: dict) -> list[str]:
    return [c["name"] for p in data["portfolios"] for c in p["companies"]]


def test_server_has_exactly_two_tools():
    names = sorted(t.name for t in server.mcp._tool_manager.list_tools())
    assert names == ["get_portfolio", "list_portfolios"]
    assert server.mcp.name == "portfolio-tracker"


def test_list_portfolios_gives_ids_and_counts_only():
    out = server.list_portfolios()
    assert [p["id"] for p in out["portfolios"]] == [
        "demo-fund-i",
        "demo-fund-ii",
        "demo-fund-iii",
    ]
    assert all(p["companies"] == 6 for p in out["portfolios"])
    text = json.dumps(out)
    assert not any(n in text for n in all_names(server.load()))


def test_demo_fund_i_is_the_sample_list():
    with open(ROOT / "data/demo/sample_list.csv") as f:
        sample = [r["Company"] for r in csv.DictReader(f)]
    got = server.get_portfolio("demo-fund-i")
    assert [c["name"] for c in got["companies"]] == sample


def test_every_company_fits_check_lenders_and_carries_a_size():
    for pid in ("demo-fund-i", "demo-fund-ii"):
        for c in server.get_portfolio(pid)["companies"]:
            assert set(c) == {"name", "sponsor", "sector", "investment_size_usd_m"}
            assert isinstance(c["name"], str) and c["name"]
            assert c["investment_size_usd_m"] > 0


def test_sizes_are_labelled_synthetic_in_data_and_in_output():
    data = server.load()
    assert data["synthetic_fields"] == ["investment_size_usd_m"]
    assert "synthetic" in data["about"]
    got = server.get_portfolio("demo-fund-ii")
    assert got["synthetic_fields"] == ["investment_size_usd_m"]
    assert "synthetic" in got["note"]
    assert "synthetic" in server.GET_PORTFOLIO


def test_unknown_portfolio_names_the_known_ids():
    with pytest.raises(ValueError, match="demo-fund-i, demo-fund-ii, demo-fund-iii"):
        server.get_portfolio("nope")


def test_output_is_a_copy_not_the_loaded_data():
    data = server.load()
    got = server.get_portfolio("demo-fund-i", data)
    got["companies"][0]["name"] = "changed"
    assert data["portfolios"][0]["companies"][0]["name"] == "KnowBe4"


def test_logs_carry_no_company_names(caplog):
    caplog.set_level(logging.INFO, logger="tracker")
    server.list_portfolios()
    server.get_portfolio("demo-fund-i")
    server.get_portfolio("demo-fund-ii")
    with pytest.raises(ValueError):
        server.get_portfolio("KnowBe4")
    assert caplog.records
    logged = " ".join(r.getMessage() for r in caplog.records)
    assert not any(n in logged for n in all_names(server.load()))


def test_tracker_does_not_import_the_engine():
    src = (ROOT / "tracker/server.py").read_text()
    assert "from erm" not in src and "import erm" not in src


def test_round_trip_over_stdin():
    """Start the server as Claude Desktop would and call both tools through the MCP protocol."""
    from mcp import ClientSession, StdioServerParameters, stdio_client

    async def run() -> tuple[list[str], dict]:
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "tracker.server"], cwd=str(ROOT)
        )
        async with (
            stdio_client(params) as (read, write),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            tools = sorted(t.name for t in (await session.list_tools()).tools)
            res = await session.call_tool(
                "get_portfolio", {"portfolio_id": "demo-fund-ii"}
            )
            return tools, json.loads(res.content[0].text)

    tools, got = asyncio.run(run())
    assert tools == ["get_portfolio", "list_portfolios"]
    assert got["id"] == "demo-fund-ii"
    assert len(got["companies"]) == 6
    assert got["synthetic_fields"] == ["investment_size_usd_m"]
