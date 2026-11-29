"""Saving and loading runs. No engine and no outside calls: the fixtures are real runs saved earlier on the public sample."""

import datetime as dt
import json
from pathlib import Path

import pytest

from erm import runs

FIXTURES = Path(__file__).parent / "fixtures/runs"
SAMPLE = Path(__file__).resolve().parents[1] / "data/demo/sample_list.csv"


def _result(names=("KnowBe4", "Exabeam")):
    return {
        "rows": [{"name": n, "loans": []} for n in names],
        "counts": {"names": len(names)},
        "as_of": "2026-06-30",
        "compared_with": "2026-03-31",
        "data_version": "abc",
        "rule_version": "flag-v1",
        "flag_rule": "rule text",
    }


def test_the_list_hash_ignores_order_case_spacing_and_duplicates():
    assert runs.list_hash(["KnowBe4", "Exabeam"]) == runs.list_hash(
        [" exabeam", "KNOWBE4", "KnowBe4  "]
    )
    assert runs.list_hash(["KnowBe4"]) != runs.list_hash(["KnowBe4", "Exabeam"])


def test_a_run_is_the_check_result_plus_four_fields():
    result = _result()
    run = runs.make_run(
        result, "demo", ran_at=dt.datetime(2026, 7, 1, 9, 30, tzinfo=dt.UTC)
    )
    assert run["ran_at"] == "2026-07-01T09:30:00Z"
    assert run["list_id"] == "demo"
    assert run["list_hash"] == runs.list_hash(["KnowBe4", "Exabeam"])
    assert run["run_id"].startswith("20260701T093000Z-")
    assert {k: run[k] for k in result} == result


def test_something_that_is_not_a_check_result_is_refused():
    with pytest.raises(ValueError, match="missing: rows"):
        runs.make_run({"counts": {}}, "demo")


def test_save_then_load_gives_the_same_run_and_never_overwrites(tmp_path):
    run = runs.make_run(_result(), "demo")
    path = runs.save_run(run, tmp_path)
    assert runs.load_run(path) == run
    assert runs.load_run(run["run_id"], tmp_path) == run
    with pytest.raises(FileExistsError):
        runs.save_run(run, tmp_path)


def test_runs_are_listed_oldest_first_and_by_list(tmp_path):
    for day, list_id in ((3, "demo"), (1, "demo"), (2, "other")):
        runs.save_run(
            runs.make_run(
                _result(),
                list_id,
                ran_at=dt.datetime(2026, 7, day, tzinfo=dt.UTC),
            ),
            tmp_path,
        )
    demo = runs.list_runs(tmp_path, "demo")
    assert [r["ran_at"][:10] for r in demo] == ["2026-07-01", "2026-07-03"]
    assert runs.latest_run(tmp_path, "demo")["ran_at"].startswith("2026-07-03")
    assert runs.list_runs(tmp_path / "none") == []


def test_saving_a_run_logs_no_company_name(tmp_path, caplog):
    caplog.set_level("INFO", logger="erm.runs")
    runs.save_run(runs.make_run(_result(), "demo"), tmp_path)
    logged = " ".join(f"{r.getMessage()} {r.__dict__}" for r in caplog.records)
    assert "KnowBe4" not in logged and "Exabeam" not in logged


def test_the_fixtures_are_two_quarters_of_the_sample_list_with_a_link_on_every_loan():
    q1, q2 = (runs.load_run(FIXTURES / f"fixture-2026q{i}.json") for i in (1, 2))
    names = [r["name"] for r in runs.read_list(SAMPLE)]
    assert q1["list_hash"] == q2["list_hash"] == runs.list_hash(names)
    assert (q1["as_of"], q2["as_of"]) == ("2026-03-31", "2026-06-30")
    for run in (q1, q2):
        assert [r["name"] for r in run["rows"]] == names
        for row in run["rows"]:
            for loan in row["loans"]:
                assert loan["filing_url"].startswith("https://www.sec.gov/")
                assert loan["filing_row"]


def test_runs_are_git_ignored():
    ignored = (Path(__file__).resolve().parents[1] / ".gitignore").read_text()
    assert "data/runs/" in ignored.splitlines()
    assert (
        json.loads((FIXTURES / "fixture-2026q1.json").read_text())["list_id"] == "demo"
    )
