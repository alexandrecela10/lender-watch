"""Stream D1: marks on alerts, the review policy, and Claude as judge (fake client, no network)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from erm import alert_judge, alert_review
from erm.alert_review import TO_JUDGE, TO_PERSON, WAIT, load_policy, route
from erm.changes import compare
from erm.store import JUDGE, PERSON, Mark, Store

RUNS = Path(__file__).parent / "fixtures" / "runs"
SIZES = {  # synthetic, as in tracker/portfolios.json
    "KnowBe4": 42.0,
    "Apex Group": 8.5,
    "Foundation": 3.0,
    "Exabeam": 27.5,
    "Anaplan": 61.0,
}


@pytest.fixture
def runs():
    old = json.loads((RUNS / "fixture-2026q1.json").read_text())
    new = json.loads((RUNS / "fixture-2026q2.json").read_text())
    return old, new, compare(old, new)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "d.sqlite")


@pytest.fixture
def policy(tmp_path):
    return load_policy()


def _mark(**kw) -> Mark:
    base = dict(
        alert_id="a1",
        owner="local",
        verdict="wrong_company",
        decided_by=JUDGE,
        reason="r",
        policy_version="p",
        run_id="run",
        list_id="demo",
        as_of="2026-06-30",
        name="X",
        kind="worse",
        listed_as="Y",
        filing_url="https://www.sec.gov/x",
        decided_at="",
    )
    return Mark(**{**base, **kw})


def _policy_file(tmp_path, **kw) -> Path:
    p = {
        "large_investment_usd_m": 25,
        "sample_one_in": 3,
        "always_check": ["early_warning"],
        "max_disagreement_share": 0.2,
        "min_checked_for_limit": 5,
        **kw,
    }
    path = tmp_path / "policy.yaml"
    path.write_text(json.dumps(p))  # JSON is valid YAML
    return path


# --- marks in the store ---------------------------------------------------------------------------------


def test_person_mark_beats_judge_mark_and_both_are_kept(store):
    store.save_mark(_mark())
    store.save_mark(_mark(decided_by=PERSON, verdict="early_warning"))
    assert store.final_mark("a1").decided_by == PERSON
    assert store.final_mark("a1").verdict == "early_warning"
    assert {m.decided_by for m in store.marks()} == {JUDGE, PERSON}


def test_judge_mark_alone_is_final(store):
    store.save_mark(_mark())
    assert store.final_mark("a1").decided_by == JUDGE


def test_mark_needs_a_known_verdict_and_a_filing_link(store):
    with pytest.raises(ValueError):
        store.save_mark(_mark(verdict="looks_bad"))
    with pytest.raises(ValueError):
        store.save_mark(_mark(filing_url=""))


def test_marks_are_per_owner(store):
    store.save_mark(_mark(owner="ana"))
    assert store.marks("ana") and not store.marks("ben")


# --- routing --------------------------------------------------------------------------------------------


def test_route_by_size_and_engine(policy):
    alert = {"changed_by": "company", "filing_url": "u", "to_confirm": 0}
    assert route(alert, 3.0, policy, True)[0] == TO_JUDGE
    assert route(alert, 42.0, policy, True)[0] == TO_PERSON
    assert route(alert, None, policy, True)[0] == TO_PERSON
    assert route(alert, 3.0, policy, False)[0] == TO_PERSON
    assert route({**alert, "changed_by": "engine"}, 3.0, policy, True)[0] == WAIT
    assert route({**alert, "to_confirm": 1}, 3.0, policy, True)[0] == WAIT
    assert route({**alert, "filing_url": ""}, 3.0, policy, True)[0] == WAIT


def test_sample_is_repeatable_and_about_one_in_n(policy):
    ids = [f"{i:010x}" for i in range(3000)]
    drawn = [alert_review.in_sample(i, policy) for i in ids]
    assert drawn == [alert_review.in_sample(i, policy) for i in ids]
    assert 0.25 < sum(drawn) / len(ids) < 0.42


def test_policy_version_changes_with_the_file(tmp_path):
    a = load_policy(_policy_file(tmp_path))
    b = load_policy(_policy_file(tmp_path, sample_one_in=4))
    assert a.version != b.version


def test_disagreement_suspends_claude_only_past_the_minimum(tmp_path):
    policy = load_policy(_policy_file(tmp_path, min_checked_for_limit=3))
    agree = [
        _mark(alert_id="x"),
        _mark(alert_id="x", decided_by=PERSON),
    ]
    disagree = [
        m
        for i in range(2)
        for m in (
            _mark(alert_id=f"d{i}"),
            _mark(alert_id=f"d{i}", decided_by=PERSON, verdict="early_warning"),
        )
    ]
    assert alert_review.disagreement(agree + disagree)["checked"] == 3
    assert alert_review.suspended(policy, agree + disagree)  # 2 of 3 disagree
    assert not alert_review.suspended(policy, disagree)  # only 2 checked


# --- the review over real fixture runs -----------------------------------------------------------------


def test_review_routes_the_fixture_alerts(runs, store, policy):
    _old, new, changes = runs
    calls = []

    def judge(alert, row):
        calls.append(alert["name"])
        return "wrong_company", "fake"

    out = alert_review.review(changes, new, SIZES, store, policy, judge)
    route_of = {i["name"]: i["route"] for i in out["items"]}
    assert route_of == {"Anaplan": TO_PERSON, "Exabeam": WAIT, "KnowBe4": TO_PERSON}
    # Large positions get a suggestion only: nothing saved as Claude's verdict.
    assert sorted(calls) == ["Anaplan", "KnowBe4"]  # Exabeam waits: a name to confirm
    assert store.marks() == []
    assert all(i["person_needed"] for i in out["items"])


def test_small_positions_get_a_final_judge_mark(runs, store, policy):
    _old, new, changes = runs
    small = {name: 1.0 for name in SIZES}
    out = alert_review.review(
        changes, new, small, store, policy, lambda a, r: ("not_stressed", "fake")
    )
    route_of = {i["name"]: (i["route"], i["final"]) for i in out["items"]}
    assert route_of == {
        "Anaplan": (TO_JUDGE, "not_stressed"),
        "Exabeam": (WAIT, None),  # a lender name still waits for a person
        "KnowBe4": (TO_JUDGE, "not_stressed"),
    }
    marks = store.marks()
    assert len(marks) == 2 and {m.decided_by for m in marks} == {JUDGE}
    assert all(m.filing_url.startswith("https://www.sec.gov/") for m in marks)
    assert all(m.policy_version == policy.version for m in marks)
    checked = [i for i in out["items"] if i["person_needed"] and i["route"] == TO_JUDGE]
    assert len(checked) == out["counts"]["check"]


def test_early_warning_from_claude_always_goes_to_a_person(runs, store, policy):
    _old, new, changes = runs
    small = {name: 1.0 for name in SIZES}
    out = alert_review.review(
        changes, new, small, store, policy, lambda a, r: ("early_warning", "fake")
    )
    assert all(i["person_needed"] for i in out["items"])


def test_unsure_goes_to_a_person_and_saves_nothing(runs, store, policy):
    _old, new, changes = runs
    small = {name: 1.0 for name in SIZES}
    out = alert_review.review(
        changes, new, small, store, policy, lambda a, r: ("unsure", "?")
    )
    assert store.marks() == [] and out["counts"]["unsure"] == 2


def test_second_review_reuses_claude_and_respects_the_person(runs, store, policy):
    _old, new, changes = runs
    small = {name: 1.0 for name in SIZES}
    alert_review.review(
        changes, new, small, store, policy, lambda a, r: ("not_stressed", "x")
    )
    first = changes["at_company"][0]
    store.save_mark(
        alert_review.mark_from_alert(
            first, new, "early_warning", PERSON, "", policy, "local"
        )
    )

    def must_not_call(a, r):
        raise AssertionError("judge called twice")

    out = alert_review.review(changes, new, small, store, policy, must_not_call)
    item = next(i for i in out["items"] if i["alert_id"] == first["alert_id"])
    assert item["final"] == "early_warning" and not item["person_needed"]


def test_without_a_judge_everything_goes_to_a_person(runs, store, policy):
    _old, new, changes = runs
    out = alert_review.review(
        changes, new, {n: 1.0 for n in SIZES}, store, policy, None
    )
    assert (
        all(i["route"] in (TO_PERSON, WAIT) for i in out["items"])
        and not out["claude_final"]
        and store.marks() == []
    )


def test_review_logs_no_company_names(runs, store, policy, caplog):
    _old, new, changes = runs
    with caplog.at_level(logging.INFO):
        alert_review.review(
            changes, new, SIZES, store, policy, lambda a, r: ("unsure", "")
        )
    text = caplog.text
    assert "alert review" in text
    for row in new["rows"]:
        assert row["name"] not in text


# --- Claude as judge ------------------------------------------------------------------------------------


def _message(text=None, stop="end_turn"):
    content = [SimpleNamespace(type="text", text=text)] if text is not None else []
    return SimpleNamespace(stop_reason=stop, content=content)


def test_judge_parse_turns_failures_into_unsure():
    ok = alert_judge.parse(
        _message('{"verdict": "wrong_company", "reason": "different business"}')
    )
    assert ok.verdict == "wrong_company"
    assert alert_judge.parse(_message(stop="refusal")).verdict == "unsure"
    assert alert_judge.parse(_message(stop="max_tokens")).verdict == "unsure"
    assert alert_judge.parse(_message("not json")).verdict == "unsure"
    assert (
        alert_judge.parse(_message('{"verdict": "match", "reason": ""}')).verdict
        == "unsure"
    )


def test_judge_sees_filing_rows_and_code_numbers_only(runs):
    _old, new, changes = runs
    alert = next(c for c in changes["at_company"] if c["name"] == "Exabeam")
    row = next(r for r in new["rows"] if r["name"] == "Exabeam")
    text = alert_judge.user_message(alert, row)
    assert text.startswith("<alert>") and text.endswith("</alert>")
    assert "LogRhythm" in text and "86.2%" in text


def test_make_judge_calls_the_client_once():
    sent = []

    class Messages:
        def create(self, **kw):
            sent.append(kw)
            return _message('{"verdict": "early_warning", "reason": "marks fell"}')

    client = SimpleNamespace(beta=SimpleNamespace(messages=Messages()))
    alert = {"name": "X", "label": "Worse", "what": "Still Flagged, 90% to 80%."}
    assert alert_judge.make_judge(client)(alert, None) == (
        "early_warning",
        "marks fell",
    )
    assert len(sent) == 1 and sent[0]["system"] == alert_judge.SYSTEM


def test_judge_is_off_unless_asked():
    assert not alert_judge.enabled({})
    assert alert_judge.enabled({alert_judge.ON: "1"})


def test_opening_a_store_adds_no_marks_table(tmp_path):
    import sqlite3

    path = tmp_path / "seed.sqlite"
    Store(path)
    tables = {
        r[0] for r in sqlite3.connect(path).execute("SELECT name FROM sqlite_master")
    }
    assert "marks" not in tables
    assert Store(path).marks() == []
