"""Stream D3: the quarterly report on alerts and verdicts. Counts only, no company names."""

from __future__ import annotations

import json
from pathlib import Path

from erm import alert_review
from erm.changes import compare
from erm.store import PERSON, Store
from eval import alert_report

RUNS = Path(__file__).parent / "fixtures" / "runs"


def _setup(tmp_path):
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    for f in RUNS.glob("*.json"):
        (runs_dir / f.name).write_text(f.read_text())
    q1 = json.loads((RUNS / "fixture-2026q1.json").read_text())
    q2 = json.loads((RUNS / "fixture-2026q2.json").read_text())
    return runs_dir, q2, compare(q1, q2)


def test_report_counts_verdicts_and_disagreement(tmp_path):
    runs_dir, q2, changes = _setup(tmp_path)
    store = Store(tmp_path / "d.sqlite")
    policy = alert_review.load_policy()
    small = {r["name"]: 1.0 for r in q2["rows"]}
    alert_review.review(
        changes, q2, small, store, policy, lambda a, r: ("not_stressed", "x")
    )
    first = next(c for c in changes["at_company"] if c["name"] == "KnowBe4")
    store.save_mark(
        alert_review.mark_from_alert(
            first, q2, "early_warning", PERSON, "", policy, "local"
        )
    )
    report = alert_report.build(store, "local", runs_dir, policy)
    (q,) = report["quarters"]
    assert q["quarter"] == "2026-06-30" and q["alerts"] == 3
    assert q["with_verdict"] == 2 and q["by_person"] == 1 and q["by_claude"] == 1
    assert report["checked"] == 1 and report["disagreed"] == 1
    assert report["claude_final"]  # one disagreement is below the minimum
    text = alert_report.as_text(report)
    assert "A person disagreed on 1 of 1 checked" in text
    for row in q2["rows"]:
        assert row["name"] not in text


def test_report_with_nothing_yet(tmp_path):
    report = alert_report.build(
        Store(tmp_path / "d.sqlite"), "local", tmp_path / "none"
    )
    text = alert_report.as_text(report)
    assert "not checked by a person yet" in text and "No alerts yet." in text
