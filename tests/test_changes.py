"""What changed between two runs. The fixtures are real runs on the public sample; the variations copy them and
change one thing, so each rule is tested on its own."""

import copy
from pathlib import Path

import pytest

from erm import changes, runs

FIXTURES = Path(__file__).parent / "fixtures/runs"


@pytest.fixture
def q1():
    return runs.load_run(FIXTURES / "fixture-2026q1.json")


@pytest.fixture
def q2():
    return runs.load_run(FIXTURES / "fixture-2026q2.json")


def _row(run, name):
    return next(r for r in run["rows"] if r["name"] == name)


def test_the_two_fixture_quarters_give_three_changes_at_the_company(q1, q2):
    out = changes.compare(q1, q2)
    assert out["compared"] is True
    assert [(c["name"], c["kind"]) for c in out["at_company"]] == [
        ("Anaplan", "newly_flagged"),
        ("Exabeam", "newly_flagged"),
        ("KnowBe4", "worse"),
    ]
    assert out["by_engine"] == []
    knowbe4 = out["at_company"][2]
    assert (knowbe4["value_pct_before"], knowbe4["value_pct_after"]) == (89.2, 78.0)
    assert knowbe4["flag_before"] == knowbe4["flag_after"] == "Flagged"


def test_every_change_keeps_its_filing_link(q1, q2):
    out = changes.compare(q1, q2)
    for c in out["at_company"] + out["by_engine"]:
        assert c["filing_url"].startswith("https://www.sec.gov/")
        assert c["sources"] and all(s["filing_row"] for s in c["sources"])


def test_unchanged_companies_are_not_reported(q1, q2):
    out = changes.compare(q1, q2)
    reported = {c["name"] for c in out["at_company"] + out["by_engine"]}
    # Apex Group improved but kept its flag, Foundation held, the made-up name has no data either time
    assert reported.isdisjoint({"Apex Group", "Foundation", "Not A Real Company Xyzzy"})
    assert changes.compare(q2, q2)["counts"]["at_company"] == 0


def test_the_same_two_runs_always_give_the_same_changes_and_ids(q1, q2):
    assert changes.compare(q1, q2) == changes.compare(
        copy.deepcopy(q1), copy.deepcopy(q2)
    )


def test_a_flag_that_goes_down_is_cleared_or_eased(q1, q2):
    out = changes.compare(q2, q1)  # read backwards: Q2 to Q1
    kinds = {c["name"]: c["kind"] for c in out["at_company"] + out["by_engine"]}
    assert kinds["Anaplan"] == "cleared"  # Worth a look to Not flagged
    assert kinds["Exabeam"] == "eased"  # Flagged to Worth a look
    # Q1 links Anaplan to a second lender name Q2 doesn't, so read backwards that is a matching change
    assert [c["name"] for c in out["by_engine"]] == ["Anaplan"]


def test_lender_data_that_appears_or_disappears_is_a_change(q1, q2):
    old = copy.deepcopy(q1)
    _row(old, "Foundation")["loans"] = []
    out = changes.compare(old, q2)
    found = {c["name"]: c for c in out["at_company"]}
    assert found["Foundation"]["kind"] == "new_lender_data"
    gone = changes.compare(q2, old)
    assert {c["name"]: c["kind"] for c in gone["at_company"]}[
        "Foundation"
    ] == "lender_data_gone"


def test_a_new_rule_version_puts_every_change_under_the_engine(q1, q2):
    new = copy.deepcopy(q2)
    new["rule_version"] = "flag-v2"
    out = changes.compare(q1, new)
    assert out["at_company"] == []
    assert len(out["by_engine"]) == 3
    assert all("flag-v1 to flag-v2" in c["engine_reasons"][0] for c in out["by_engine"])


def test_the_same_quarter_read_from_new_data_is_an_engine_change(q2):
    old, new = copy.deepcopy(q2), copy.deepcopy(q2)
    old["run_id"], new["data_version"] = "older", "different"
    _row(new, "Foundation")["flag"] = "Flagged"
    out = changes.compare(old, new)
    assert [c["name"] for c in out["by_engine"]] == ["Foundation"]
    assert "same quarter" in out["by_engine"][0]["engine_reasons"][0]


def test_a_new_quarter_with_new_data_is_not_an_engine_change(q1, q2):
    assert q1["data_version"] == q2["data_version"]
    new = copy.deepcopy(q2)
    new["data_version"] = "next-refresh"
    assert changes.compare(q1, new)["counts"]["by_engine"] == 0


def test_a_change_after_linking_a_new_lender_name_is_an_engine_change(q1, q2):
    new = copy.deepcopy(q2)
    _row(new, "KnowBe4")["linked_because"].append(
        {"listed_as": "KnowBe4 Holdings LLC", "how": "AI check, saved", "reason": "x"}
    )
    out = changes.compare(q1, new)
    moved = next(c for c in out["by_engine"] if c["name"] == "KnowBe4")
    assert moved["new_links"] == ["KnowBe4 Holdings LLC"]
    assert "not linked to last run" in moved["engine_reasons"][0]
    assert [c["name"] for c in out["at_company"]] == ["Anaplan", "Exabeam"]


def test_different_lists_are_not_compared_except_for_names_added_and_removed(q1, q2):
    new = copy.deepcopy(q2)
    new["rows"] = [r for r in new["rows"] if r["name"] != "Foundation"]
    new["rows"].append({**_row(q2, "KnowBe4"), "name": "Pluralsight"})
    new["list_hash"] = runs.list_hash([r["name"] for r in new["rows"]])
    out = changes.compare(q1, new)
    assert out["compared"] is False
    assert out["at_company"] == out["by_engine"] == []
    assert (out["added"], out["removed"]) == (["Pluralsight"], ["Foundation"])
    assert "different lists" in changes.as_text(out)


def test_a_change_with_no_filing_link_is_counted_not_reported(q1, q2):
    new = copy.deepcopy(q2)
    for loan in _row(new, "KnowBe4")["loans"]:
        loan["filing_url"] = ""
    _row(new, "KnowBe4")["filing_url"] = None
    old = copy.deepcopy(q1)
    for loan in _row(old, "KnowBe4")["loans"]:
        loan["filing_url"] = ""
    out = changes.compare(old, new)
    assert "KnowBe4" not in {c["name"] for c in out["at_company"]}
    assert out["counts"]["left_out_no_filing_link"] == 1


def test_the_text_lists_only_changes_each_with_a_link(q1, q2):
    text = changes.as_text(changes.compare(q1, q2))
    assert text.count("Filing: https://www.sec.gov/") == 3
    assert "Foundation" not in text
    assert changes.as_text(changes.compare(q2, q2)).endswith("Nothing changed.")
