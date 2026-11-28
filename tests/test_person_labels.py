"""Stream D2: person labels from "wrong company" marks, their eval check, and outcomes a quarter later."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from erm.store import JUDGE, PERSON, Mark, Store
from eval import alert_outcomes, person_labels

RUNS = Path(__file__).parent / "fixtures" / "runs"


def _mark(**kw) -> Mark:
    base = dict(
        alert_id="a1",
        owner="local",
        verdict="wrong_company",
        decided_by=PERSON,
        reason="",
        policy_version="p",
        run_id="r1",
        list_id="demo",
        as_of="2026-03-31",
        name="Exabeam",
        kind="worse",
        listed_as="LogRhythm Inc.",
        filing_url="https://www.sec.gov/x",
        decided_at="",
    )
    return Mark(**{**base, **kw})


def test_export_appends_only_person_wrong_company_marks(tmp_path):
    store = Store(tmp_path / "d.sqlite")
    store.save_mark(_mark())
    store.save_mark(
        _mark(alert_id="a2", decided_by=JUDGE)
    )  # Claude's: never a person label
    store.save_mark(_mark(alert_id="a3", verdict="early_warning"))
    path = tmp_path / "labels.csv"
    assert person_labels.export(store, "local", path) == 1
    assert person_labels.export(store, "local", path) == 0  # no duplicates
    rows = person_labels.read(path)
    assert len(rows) == 1
    assert rows[0]["basis"] == PERSON and rows[0]["label"] == "no_match"
    assert rows[0]["lender_name"] == "LogRhythm Inc."


def test_export_splits_several_lender_names(tmp_path):
    store = Store(tmp_path / "d.sqlite")
    store.save_mark(_mark(listed_as="Alpha LLC; Beta Inc"))
    path = tmp_path / "labels.csv"
    assert person_labels.export(store, "local", path) == 2


def _engine(links: dict[str, list[tuple[str, str, str]]]):
    """A fake engine: name -> [(borrower, verdict, decided_by)]."""

    def resolve_entity(name, as_of=None, owner=None):
        assert owner == person_labels.NOBODY  # never a person's own answers
        return SimpleNamespace(
            candidates=[
                SimpleNamespace(borrower=b, verdict=v, decided_by=d)
                for b, v, d in links.get(name, [])
            ]
        )

    return SimpleNamespace(resolve_entity=resolve_entity)


def test_check_finds_a_pair_the_engine_still_links(tmp_path):
    path = tmp_path / "labels.csv"
    path.write_text(
        "name,lender_name,label,basis,alert_id,as_of,filing_url,decided_at\n"
        "Exabeam,LogRhythm Inc.,no_match,person,a1,2026-06-30,https://www.sec.gov/x,\n"
    )
    still = _engine({"Exabeam": [("LogRhythm, Inc.", "match", "judge")]})
    fixed = _engine({"Exabeam": [("LogRhythm, Inc.", "no_match", "judge")]})
    n, wrong = person_labels.check(lambda: still, path)
    assert n == 1 and len(wrong) == 1
    assert person_labels.check(lambda: fixed, path) == (1, [])
    text = person_labels.report(n, wrong)
    assert "a1" in text and "Exabeam" not in text and "LogRhythm" not in text


def test_no_labels_builds_no_engine(tmp_path):
    def boom():
        raise AssertionError("engine built for nothing")

    assert person_labels.check(boom, tmp_path / "missing.csv") == (0, [])
    assert person_labels.report(0, []) == "person labels  0 (none yet)"


def test_committed_label_file_has_only_the_header():
    rows = person_labels.read()
    assert (
        rows == []
    )  # no person has marked an alert yet; Claude's labels never go here


# --- outcomes -------------------------------------------------------------------------------------------


def test_outcome_rules():
    flagged = {"flag": "Flagged", "value_pct": 86.0}
    assert alert_outcomes.outcome(flagged, None) == "not_yet"
    assert (
        alert_outcomes.outcome(flagged, {"flag": "Flagged", "value_pct": 78.0})
        == "fell_further"
    )
    assert (
        alert_outcomes.outcome(flagged, {"flag": "Not flagged", "value_pct": 96.0})
        == "recovered"
    )
    assert (
        alert_outcomes.outcome(flagged, {"flag": "Flagged", "value_pct": 84.0})
        == "held"
    )
    look = {"flag": "Worth a look", "value_pct": 98.5}
    assert (
        alert_outcomes.outcome(look, {"flag": "Flagged", "value_pct": 97.0})
        == "fell_further"
    )


def test_outcomes_from_the_fixture_runs(tmp_path):
    runs_dir = tmp_path / "runs"
    runs_dir.mkdir()
    q1 = json.loads((RUNS / "fixture-2026q1.json").read_text())
    for f in RUNS.glob("*.json"):
        (runs_dir / f.name).write_text(f.read_text())
    store = Store(tmp_path / "d.sqlite")
    store.save_mark(
        _mark(
            alert_id="k1",
            name="KnowBe4",
            verdict="early_warning",
            run_id=q1["run_id"],
            list_id=q1["list_id"],
            as_of=q1["as_of"],
        )
    )
    store.save_mark(
        _mark(
            alert_id="k2",
            name="KnowBe4",
            verdict="not_stressed",
            decided_by=JUDGE,
            run_id=q1["run_id"],
            list_id=q1["list_id"],
            as_of=q1["as_of"],
        )
    )
    rows = {r["alert_id"]: r for r in alert_outcomes.outcomes(store, "local", runs_dir)}
    # KnowBe4 went from 89.2% to 78.0% between the two fixture quarters.
    assert rows["k1"]["outcome"] == "fell_further"
    assert alert_outcomes.borne_out(rows["k1"]) is True
    assert alert_outcomes.borne_out(rows["k2"]) is False  # "not stressed" was wrong
