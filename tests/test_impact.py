"""Milestone M2: the impact report counts what it says it counts, and never shows demo or builder runs as real use."""

from __future__ import annotations

import datetime as dt
import re
import sqlite3
from pathlib import Path

import pytest

from erm import actions, telemetry
from erm.store import Store
from eval import impact, impact_demo

SOURCES = frozenset({"app", "mcp", "mcp_answer"})
QUALITY = {"precision": 1.0, "recall": 0.936, "pairs": 1028}
UNSET = impact.Config(None, None, SOURCES)
SINCE_2020 = impact.Config(None, dt.date(2020, 1, 1), SOURCES)


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "m.sqlite"
    monkeypatch.setenv("ERM_METRICS_PATH", str(path))
    return path


def use(store: Store, source: str, flags: list[str], verdicts: dict[str, list[str]]):
    """One run that shows flags, then what the person did with each."""
    with telemetry.run(source):
        for _ in flags:
            telemetry.count("matched", "flagged")
        actions.flags_shown(
            store, "local", [(n, "2026-06-30", "Flagged") for n in flags]
        )
    for name, did in verdicts.items():
        for event in did:
            actions.on_flag(store, "local", name, "2026-06-30", event, source=source)


def counted(db: Path, cfg: impact.Config, grp: str) -> dict:
    return impact.measure(impact.load([db], cfg), grp)


def test_each_flag_counts_once_and_the_last_verdict_wins(db, tmp_path):
    store = Store(tmp_path / "s.sqlite")
    use(store, "app", ["Alpha", "Beta", "Gamma", "Delta"], {"Beta": ["opened"]})
    use(
        store,
        "app",
        ["Alpha", "Beta"],
        {
            "Alpha": ["confirmed", "dismissed", "confirmed", "decision_changed"],
            "Gamma": ["dismissed", "decision_changed", "decision_unchanged"],
            "Never shown": ["confirmed"],
        },
    )
    m = counted(db, SINCE_2020, impact.REAL)
    assert (m["runs"], m["names"]) == (2, 6)
    assert [n for _, n in impact.funnel(m)] == [4, 3, 2, 1]
    assert (m["confirmed"], m["dismissed"]) == (1, 1)


def test_nothing_is_real_use_until_the_date_is_set(db, tmp_path):
    use(Store(tmp_path / "s.sqlite"), "app", ["Alpha"], {"Alpha": ["confirmed"]})
    assert counted(db, UNSET, impact.REAL)["runs"] == 0
    assert counted(db, UNSET, impact.BUILDER)["flags_with_verdict"] == 1
    later = impact.Config(None, dt.date(2999, 1, 1), SOURCES)
    assert counted(db, later, impact.REAL)["runs"] == 0


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("app", impact.REAL),
        ("demo", impact.DEMO),
        ("demo_answer", impact.DEMO),
        ("test", impact.BUILDER),
        ("prototype_measure", impact.BUILDER),
        (None, impact.BUILDER),
    ],
)
def test_only_tags_a_person_can_make_are_real(source, expected):
    assert impact.group(source, "2026-12-04T10:00:00Z", SINCE_2020) == expected


def test_the_committed_settings_claim_no_real_use_and_no_demo_tag():
    cfg = impact.load_config()
    assert "demo" not in cfg.real_sources and "test" not in cfg.real_sources


def test_no_hours_without_the_assumption():
    assert impact.hours_saved(10, None) is None
    assert impact.hours_saved(10, 30) == 5


def test_the_saved_minutes_say_where_they_come_from():
    saved = impact.load_config()
    assert saved.minutes is None or "Nobody has timed it" in saved.minutes_basis
    assert impact.load_config(minutes=45).minutes_basis == ""


def test_bad_settings_are_refused(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("minutes_per_manual_check: 0\nreal_use_since:\nreal_sources: [app]\n")
    with pytest.raises(ValueError, match="more than 0"):
        impact.load_config(p)
    p.write_text("minutes_per_manual_check:\nreal_use_since: soon\nreal_sources: [a]\n")
    with pytest.raises(ValueError, match="must be a date"):
        impact.load_config(p)


def test_a_judge_run_with_no_answer_does_not_lower_the_cost(db):
    with telemetry.run("cli", judge_on=True):
        telemetry.count("matched")
    with telemetry.run("cli", judge_on=True):
        telemetry.count("matched")
        telemetry.add_judge_call(0.02)
    m = counted(db, UNSET, impact.BUILDER)
    assert m["names_with_judge"] == 1 and m["judge_cost"] == pytest.approx(0.02)


def test_one_unpriced_call_makes_the_cost_unknown(db):
    with telemetry.run("cli", judge_on=True):
        telemetry.count("matched")
        telemetry.add_judge_call(None)
    assert counted(db, UNSET, impact.BUILDER)["judge_cost"] is None
    data = impact.build(db, db.with_name("none.sqlite"), UNSET, QUALITY)
    assert "1 calls, unknown, no priced run" in impact.report(data)


def test_report_with_no_records_at_all(tmp_path):
    none = tmp_path / "none.sqlite"
    data = impact.build(none, none, UNSET, QUALITY)
    text = impact.report(data)
    assert "Nobody uses it yet" in text and "none to count" in text
    assert not none.exists()  # reading never creates a file
    assert all(p.stat().st_size > 0 for p in impact.write(data, tmp_path / "out"))


def test_report_on_real_use_drops_the_demo_banner_and_marks_the_estimate(db, tmp_path):
    use(
        Store(tmp_path / "s.sqlite"), "app", ["Alpha", "Beta"], {"Alpha": ["confirmed"]}
    )
    cfg = impact.Config(30.0, dt.date(2020, 1, 1), SOURCES)
    text = impact.report(impact.build(db, tmp_path / "none.sqlite", cfg, QUALITY))
    assert "DEMO DATA" not in text and "1 of 2 (50%)" in text
    assert "| Minutes per manual check | 30 | **Assumption, unobserved.** |" in text
    assert "| Hours saved | 0.5 |" in text


def test_the_demo_is_tagged_separate_and_repeatable(tmp_path, monkeypatch):
    """The scripted demo runs the real tools. It must leave the real metrics file alone."""
    real = tmp_path / "real.sqlite"
    monkeypatch.setenv("ERM_METRICS_PATH", str(real))
    demo = impact_demo.make(tmp_path / "demo.sqlite")
    assert not real.exists()
    with sqlite3.connect(demo) as con:
        for table in ("run_metrics", "action_events"):
            tags = {r[0] for r in con.execute(f"SELECT DISTINCT source FROM {table}")}
            assert tags == {"demo", "demo_answer"}
    cfg = impact.Config(None, dt.date(2020, 1, 1), impact.load_config().real_sources)
    data = impact.build(real, demo, cfg, QUALITY)
    assert data["groups"][impact.REAL]["runs"] == 0 and data["shown"] == impact.DEMO
    assert [n for _, n in impact.funnel(data["groups"]["demo"])] == [4, 3, 2, 1]
    text = impact.report(data)
    assert "DEMO DATA" in text and "not calculated" in text
    names = re.compile("knowbe4|anaplan|exabeam|proofpoint|zendesk", re.I)
    assert not names.search(text) and not names.search(
        demo.read_bytes().decode("latin-1")
    )
