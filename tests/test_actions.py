"""Milestone M1: what a person does with a flag is recorded, with random ids and no name. Public sample, no network."""

from __future__ import annotations

import io
import json
import shutil
import sqlite3
import tempfile
import uuid
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from erm import actions, alert_tools, assist, lender_tools, telemetry
from erm.api import Engine
from erm.connectors.bdc import PROFILE
from erm.store import Store

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "data/demo/sample_list.csv"
NAMES = [n for n in pd.read_csv(DEMO).Company if n != "Not A Real Company Xyzzy"]
TRACKER = json.loads((ROOT / "tracker/portfolios.json").read_text())


@pytest.fixture(scope="module")
def shared_engine():
    folder = Path(tempfile.mkdtemp())
    shutil.copy(ROOT / "data/public/decisions.sqlite", folder / "d.sqlite")
    return Engine(
        holdings_path=str(ROOT / "data/public/holdings.parquet"),
        store_path=str(folder / "d.sqlite"),
        index_cache=str(Path(tempfile.gettempdir()) / "erm_index.pkl"),
    )


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "m.sqlite"
    monkeypatch.setenv("ERM_METRICS_PATH", str(path))
    return path


def events(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with sqlite3.connect(path) as con:
        con.row_factory = sqlite3.Row
        if not con.execute(
            "select 1 from sqlite_master where name = 'action_events'"
        ).fetchone():
            return []  # the table is made by the first event
        return [dict(r) for r in con.execute("select * from action_events")]


class Tools(dict):
    def tool(self, name, **_kw):
        return lambda fn: self.setdefault(name, fn)


def loop_tools(engine, tmp_path) -> Tools:
    mcp = Tools()
    alert_tools.register(
        mcp,
        engine=lambda: engine,
        owner=lambda: "local",
        source="test",
        max_names=200,
        runs_dir=tmp_path / "runs",
    )
    return mcp


def fund(pid: str) -> list[dict]:
    return next(p for p in TRACKER["portfolios"] if p["id"] == pid)["companies"]


def test_output_id_is_random_stable_and_per_person(tmp_path):
    a, b = Store(tmp_path / "a.sqlite"), Store(tmp_path / "b.sqlite")
    first = a.output_id("local", "flag", "knowbe4", "2026-06-30")
    assert str(uuid.UUID(first)) == first
    assert a.output_id("local", "flag", "knowbe4", "2026-06-30") == first
    assert a.output_id("ana", "flag", "knowbe4", "2026-06-30") != first
    assert a.output_id("local", "flag", "knowbe4", "2026-03-31") != first
    assert b.output_id("local", "flag", "knowbe4", "2026-06-30") != first
    # Reopening the store keeps the id. The store links it to a keyed hash, never to the name.
    assert (
        Store(tmp_path / "a.sqlite").output_id("local", "flag", "knowbe4", "2026-06-30")
        == first
    )
    assert b"knowbe4" not in (tmp_path / "a.sqlite").read_bytes().lower()


def test_only_flags_are_recorded_as_shown(db, tmp_path):
    store = Store(tmp_path / "s.sqlite")
    actions.flags_shown(
        store,
        "local",
        [
            ("Alpha", "2026-06-30", "Flagged"),
            ("Beta", "2026-06-30", "worth_a_look"),
            ("Gamma", "2026-06-30", "Not flagged"),
            ("Delta", "2026-06-30", ""),
        ],
        source="app",
    )
    got = events(db)
    assert [e["flag_level"] for e in got] == ["flagged", "worth_a_look"]
    assert {e["event"] for e in got} == {"shown"} and {e["source"] for e in got} == {
        "app"
    }


def test_nothing_is_recorded_outside_a_run(db, tmp_path):
    store = Store(tmp_path / "s.sqlite")
    actions.flags_shown(store, "local", [("Alpha", "2026-06-30", "Flagged")])
    actions.on_match(store, "local", "abc", True)
    assert events(db) == []


def test_unknown_event_is_refused(db, tmp_path):
    with pytest.raises(ValueError, match="unknown event"):
        actions.on_flag(
            Store(tmp_path / "s.sqlite"), "local", "Alpha", "2026-06-30", "liked"
        )


def test_a_failed_write_never_stops_the_person(tmp_path, monkeypatch):
    blocked = tmp_path / "file"
    blocked.write_text("")
    monkeypatch.setenv("ERM_METRICS_PATH", str(blocked / "m.sqlite"))
    store = Store(tmp_path / "s.sqlite")
    actions.flags_shown(store, "local", [("Alpha", "q", "Flagged")], source="app")
    actions.on_flag(store, "local", "Alpha", "q", "confirmed", source="app")


def test_every_flag_from_check_list_is_recorded_once_per_company(
    shared_engine, db, tmp_path
):
    rows = [{"name": n} for n in NAMES]
    out = assist.check_list(shared_engine, rows, PROFILE, source="mcp")
    flagged = [r for r in out["rows"] if r["flag"] in ("Flagged", "Worth a look")]
    assist.check_list(shared_engine, rows, PROFILE, source="desk")  # shown again
    got = events(db)
    assert len(flagged) > 0 and len(got) == 2 * len(flagged)
    assert len({e["output_id"] for e in got}) == len(flagged)
    with sqlite3.connect(db) as con:
        runs = {r[0] for r in con.execute("select request_id from run_metrics")}
    assert {e["request_id"] for e in got} == runs  # each event joins its run


def test_record_shown_false_records_no_event(shared_engine, db):
    assist.check_list(
        shared_engine,
        [{"name": "KnowBe4"}],
        PROFILE,
        source="watch",
        record_shown=False,
    )
    assert events(db) == []


def test_the_public_demo_records_no_event(shared_engine, db):
    mcp = Tools()
    lender_tools.register(
        mcp,
        engine=lambda: shared_engine,
        owner=lambda: "demo",
        source="service_mcp",
        max_names=200,
        with_confirm=False,
    )
    mcp["check_lenders"]([{"name": "KnowBe4"}])
    assert events(db) == []


def test_a_verdict_in_chat_joins_the_flag_it_is_about(shared_engine, db, tmp_path):
    tools = loop_tools(shared_engine, tmp_path)
    out = tools["what_changed"](fund("demo-fund-i"), "demo-fund-i")
    alert = next(c for c in out["changed_at_company"] if c["company"] == "KnowBe4")
    tools["mark_alert"](alert["alert_id"], "early_warning", changed_decision=True)
    got = events(db)
    by_event = {e["event"]: e["output_id"] for e in got if e["event"] != "shown"}
    assert set(by_event) == {"confirmed", "decision_changed"}
    shown = {e["output_id"] for e in got if e["event"] == "shown"}
    assert set(by_event.values()) < shown  # one of several flags shown
    # Only the latest quarter was shown, so the earlier one adds no flag.
    assert len(shown) <= len(out["changed_at_company"]) + len(out["changed_by_engine"])


@pytest.mark.parametrize("verdict", ["wrong_company", "not_stressed"])
def test_a_false_alarm_is_a_dismissal_and_no_decision_is_guessed(
    shared_engine, db, tmp_path, verdict
):
    tools = loop_tools(shared_engine, tmp_path)
    out = tools["what_changed"](fund("demo-fund-i"), "demo-fund-i")
    alert = next(c for c in out["changed_at_company"] if c["company"] == "Anaplan")
    tools["mark_alert"](alert["alert_id"], verdict)
    assert [e["event"] for e in events(db) if e["event"] != "shown"] == ["dismissed"]


def test_a_match_answer_is_counted_and_a_changed_mind_is_one_match(
    shared_engine, db, tmp_path
):
    with telemetry.run("app_answer"):
        shared_engine.answer("Some Company", "some key", True)
    with telemetry.run("app_answer"):
        shared_engine.answer("Some Company", "some key", False)
    got = events(db)
    assert [e["event"] for e in got] == ["match_same", "match_different"]
    assert len({e["output_id"] for e in got}) == 1


def test_no_name_and_no_name_made_id_in_metrics_or_logs(shared_engine, db, tmp_path):
    buf = io.StringIO()
    telemetry.configure(level="INFO", stream=buf)
    try:
        tools = loop_tools(shared_engine, tmp_path)
        out = tools["what_changed"](fund("demo-fund-i"), "demo-fund-i")
        alert = next(c for c in out["changed_at_company"] if c["company"] == "KnowBe4")
        tools["mark_alert"](alert["alert_id"], "early_warning")
    finally:
        telemetry.configure(level="INFO")
    text = buf.getvalue() + json.dumps(events(db))
    assert "action_recorded" in text
    ids = [c["alert_id"] for c in out["changed_at_company"]]
    assert not [x for x in (*NAMES, *ids) if x.casefold() in text.casefold()]


def test_the_app_records_open_verdict_and_decision(db, monkeypatch):
    monkeypatch.chdir(ROOT)
    monkeypatch.setenv("ERM_PUBLIC", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    st.cache_resource.clear()
    at = AppTest.from_file(str(ROOT / "app/review.py"), default_timeout=300).run()
    at.text_area[0].input("\n".join(NAMES)).run()
    next(b for b in at.button if b.label == "Check lender filings").click().run()
    shown = {e["output_id"] for e in events(db)}
    assert shown and {e["event"] for e in events(db)} == {"shown"}

    def press(label: str) -> None:
        next(b for b in at.button if b.label == label).click().run()

    picker = next(s for s in at.selectbox if s.label.startswith("Pick a company"))
    flagged = at.dataframe[0].value
    flagged = list(flagged[flagged.Flag.isin(["Flagged", "Worth a look"])].Company)
    target = next(n for n in flagged if n != picker.value)
    picker.select(target).run()
    press("Real warning")
    press("Yes, it did")
    assert not at.exception
    assert any("You said: real warning" in m.value for m in at.markdown)
    did = [e for e in events(db) if e["event"] != "shown"]
    assert [e["event"] for e in did] == ["opened", "confirmed", "decision_changed"]
    assert len({e["output_id"] for e in did}) == 1 and did[0]["output_id"] in shown
    # A click's callback runs before the page script, and must still carry the visitor's own session.
    with sqlite3.connect(db) as con:
        [session] = {r[0] for r in con.execute("select session_id from run_metrics")}
    assert {e["session_id"] for e in events(db)} == {session}


def test_a_click_outside_a_run_logs_the_same_request_id_it_saves(db, tmp_path):
    buf = io.StringIO()
    telemetry.configure(level="INFO", stream=buf)
    try:
        actions.on_flag(
            Store(tmp_path / "s.sqlite"), "local", "Alpha", "q", "opened", source="app"
        )
    finally:
        telemetry.configure(level="INFO")
    [line] = [json.loads(x) for x in buf.getvalue().splitlines()]
    assert line["request_id"] and line["request_id"] == events(db)[0]["request_id"]
    assert telemetry.current()["request_id"] is None
