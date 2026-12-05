"""Stream D5: what_changed and mark_alert as MCP tools, on the public sample. The judge is a fake: no network."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from erm import alert_judge, alert_tools
from erm.api import Engine
from erm.store import JUDGE, PERSON

ROOT = Path(__file__).resolve().parents[1]
TRACKER = json.loads((ROOT / "tracker/portfolios.json").read_text())


def _fund(pid: str) -> list[dict]:
    return next(p for p in TRACKER["portfolios"] if p["id"] == pid)["companies"]


class FakeMCP:
    def __init__(self):
        self.tools = {}

    def tool(self, name, description, **kw):
        def deco(fn):
            self.tools[name] = fn
            return fn

        return deco


@pytest.fixture(scope="module")
def engine():
    folder = Path(tempfile.mkdtemp())
    shutil.copy(ROOT / "data/public/decisions.sqlite", folder / "d.sqlite")
    return Engine(
        holdings_path=str(ROOT / "data/public/holdings.parquet"),
        store_path=str(folder / "d.sqlite"),
        index_cache=str(Path(tempfile.gettempdir()) / "erm_index.pkl"),
    )


def _tools(engine, tmp_path, client=None, owner="local"):
    mcp = FakeMCP()
    alert_tools.register(
        mcp,
        engine=lambda: engine,
        owner=lambda: owner,
        source="test",
        max_names=200,
        runs_dir=tmp_path / "runs",
        judge_client=(lambda: client) if client else None,
    )
    return mcp.tools


def _fake_client(verdict="early_warning", reason="marks fell"):
    calls = []

    class Messages:
        def create(self, **kw):
            calls.append(kw)
            text = json.dumps({"verdict": verdict, "reason": reason})
            return SimpleNamespace(
                stop_reason="end_turn",
                content=[SimpleNamespace(type="text", text=text)],
            )

    return SimpleNamespace(beta=SimpleNamespace(messages=Messages())), calls


def test_what_changed_on_fund_i_routes_every_alert_to_a_person(engine, tmp_path):
    out = _tools(engine, tmp_path)["what_changed"](_fund("demo-fund-i"), "demo-fund-i")
    assert (out["from_quarter"], out["to_quarter"]) == ("2026-03-31", "2026-06-30")
    got = {c["company"]: c["who_decides"] for c in out["changed_at_company"]}
    assert got == {
        "Anaplan": "needs your verdict",
        "Exabeam": "waits for a person",
        "KnowBe4": "needs your verdict",
    }
    assert all(
        c["filing_url"].startswith("https://www.sec.gov/")
        for c in out["changed_at_company"]
    )
    assert len(list((tmp_path / "runs").glob("*.json"))) == 2


def test_what_changed_saves_each_run_once(engine, tmp_path):
    tool = _tools(engine, tmp_path)["what_changed"]
    tool(_fund("demo-fund-i"), "demo-fund-i")
    tool(_fund("demo-fund-i"), "demo-fund-i")
    assert len(list((tmp_path / "runs").glob("*.json"))) == 2


def test_runs_are_never_shared_between_owners(engine, tmp_path):
    _tools(engine, tmp_path, owner="ana")["what_changed"](_fund("demo-fund-i"), "f")
    _tools(engine, tmp_path, owner="ben")["what_changed"](_fund("demo-fund-i"), "f")
    assert len(list((tmp_path / "runs").glob("*.json"))) == 4


def test_with_the_judge_claude_decides_the_small_position(
    engine, tmp_path, monkeypatch
):
    monkeypatch.setenv(alert_judge.ON, "1")
    client, calls = _fake_client("early_warning")
    out = _tools(engine, tmp_path, client)["what_changed"](
        _fund("demo-fund-iii"), "demo-fund-iii"
    )
    got = {c["company"]: c for c in out["changed_at_company"]}
    assert got["Anaplan"]["who_decides"] == "Claude decided, a person checks it too"
    assert got["Anaplan"]["verdict"] == "early_warning"
    assert (
        got["KnowBe4"]["who_decides"] == "needs your verdict"
    )  # $42m: a suggestion only
    assert (
        got["KnowBe4"]["claude_says"] == "early_warning"
        and got["KnowBe4"]["verdict"] is None
    )
    assert (
        len(calls) == 2
    )  # Anaplan decided, KnowBe4 suggested; Exabeam waits, so no call


def test_judge_stays_off_without_the_switch(engine, tmp_path, monkeypatch):
    monkeypatch.delenv(alert_judge.ON, raising=False)
    client, calls = _fake_client()
    out = _tools(engine, tmp_path, client)["what_changed"](
        _fund("demo-fund-iii"), "demo-fund-iii"
    )
    assert calls == []
    anaplan = next(c for c in out["changed_at_company"] if c["company"] == "Anaplan")
    assert (
        anaplan["why"]
        == "Small investment, but Claude as judge is off, so a person decides."
    )


def test_mark_alert_saves_a_person_verdict_and_compares_with_claude(
    engine, tmp_path, monkeypatch
):
    monkeypatch.setenv(alert_judge.ON, "1")
    client, _ = _fake_client("early_warning")
    tools = _tools(engine, tmp_path, client)
    out = tools["what_changed"](_fund("demo-fund-iii"), "demo-fund-iii")
    anaplan = next(c for c in out["changed_at_company"] if c["company"] == "Anaplan")
    saved = tools["mark_alert"](
        anaplan["alert_id"], "not stressed", "refinancing at par"
    )
    assert saved["saved"] and saved["verdict"] == "not_stressed"
    assert (
        saved["claude_had_said"] == "early_warning"
        and saved["agrees_with_claude"] is False
    )
    final = engine.store.final_mark(anaplan["alert_id"], "local")
    assert final.decided_by == PERSON and final.verdict == "not_stressed"
    assert {
        m.decided_by for m in engine.store.marks("local", alert_id=anaplan["alert_id"])
    } == {
        JUDGE,
        PERSON,
    }


def test_mark_alert_wrong_company_keeps_the_lender_names(engine, tmp_path):
    tools = _tools(engine, tmp_path)
    out = tools["what_changed"](_fund("demo-fund-i"), "demo-fund-i")
    knowbe4 = next(c for c in out["changed_at_company"] if c["company"] == "KnowBe4")
    saved = tools["mark_alert"](
        knowbe4["alert_id"], "wrong_company", "", "Some Other Co"
    )
    assert saved["golden_set"]
    assert (
        engine.store.final_mark(knowbe4["alert_id"], "local").listed_as
        == "Some Other Co"
    )


def test_mark_alert_refuses_unknown_alerts_and_verdicts(engine, tmp_path):
    tools = _tools(engine, tmp_path)
    tools["what_changed"](_fund("demo-fund-i"), "demo-fund-i")
    with pytest.raises(ValueError, match="No such alert"):
        tools["mark_alert"]("0000000000", "early_warning")
    with pytest.raises(ValueError, match="verdict must be one of"):
        tools["mark_alert"]("0000000000", "looks bad")


def test_what_changed_leads_with_a_table_worst_first_with_links(
    engine, tmp_path, monkeypatch
):
    monkeypatch.setenv(alert_judge.ON, "1")
    client, _ = _fake_client("early_warning")
    out = _tools(engine, tmp_path, client, owner="table-test")["what_changed"](
        _fund("demo-fund-iii"), "demo-fund-iii"
    )
    assert next(iter(out)) == "table"  # the first thing Claude reads
    rows = [
        ln
        for ln in out["table"].splitlines()
        if ln.startswith("| ") and ln[2].isdigit()
    ]
    assert len(rows) == len(out["changed_at_company"]) + len(out["changed_by_engine"])
    for row, item in zip(rows, out["changed_at_company"], strict=False):
        assert item["company"] in row and f"({item['filing_url']})" in row
    anaplan = next(r for r in rows if "Anaplan" in r)
    assert "| 6 |" in anaplan and "early warning" in anaplan
    knowbe4 = next(r for r in rows if "KnowBe4" in r)
    assert (
        "Claude suggests early warning" in knowbe4 and "needs your verdict" in knowbe4
    )


def test_mark_alert_leads_with_a_one_row_table(engine, tmp_path, monkeypatch):
    monkeypatch.setenv(alert_judge.ON, "1")
    client, _ = _fake_client("early_warning")
    tools = _tools(engine, tmp_path, client, owner="table-test")
    out = tools["what_changed"](_fund("demo-fund-iii"), "demo-fund-iii")
    anaplan = next(c for c in out["changed_at_company"] if c["company"] == "Anaplan")
    saved = tools["mark_alert"](anaplan["alert_id"], "not stressed")
    assert next(iter(saved)) == "table"
    assert (
        f"| {anaplan['alert_id']} | not stressed | person | early warning | disagrees |"
        in saved["table"]
    )


def test_table_escapes_pipes_and_says_when_nothing_changed():
    empty = {
        "from_quarter": "a",
        "to_quarter": "b",
        "changed_at_company": [],
        "changed_by_engine": [],
    }
    assert "Nothing changed." in alert_tools.table(empty, {})
    assert alert_tools._cell("A | B\nC") == "A / B C"
