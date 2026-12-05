"""Lender Watch Lab: the panel's label rules and the walk-forward split's no-peeking rule."""

import numpy as np
import pandas as pd
import pytest

from lab import panel as P
from lab import predict as M


def test_company_key_strips_legal_layers():
    assert P.company_key("Spark Buyer, LLC Initial Term Loan") == "spark"
    assert P.company_key("Kleinfelder Intermediate, LLC | One stop 3") == "kleinfelder"
    assert P.company_key("Johnstone Supply | First Lien Debt") == "johnstone supply"


def test_company_key_skips_fund_vehicles():
    assert P.company_key("OAKC 2023-15RA, Collaterized loan obligation") is None


def lenders(rows):
    return pd.DataFrame(
        rows, columns=["company", "period", "cik", "principal", "pct_par"]
    )


def test_label_uses_only_lenders_in_both_quarters():
    # Lender 2 arrives in Q2 at 60. A naive average would show a 20-point fall; lender 1 held steady.
    lend = lenders(
        [
            ("acme", "2025-03-31", "1", 100, 95.0),
            ("acme", "2025-06-30", "1", 100, 95.0),
            ("acme", "2025-06-30", "2", 100, 60.0),
        ]
    )
    ch = P.matched_change(lend, "2025-03-31", "2025-06-30")
    assert ch.loc["acme", "change"] == 0.0
    assert ch.loc["acme", "lenders_matched"] == 1


def test_change_is_weighted_by_loan_size():
    # A small position falling hard must not swamp a large one holding steady.
    lend = lenders(
        [
            ("acme", "2025-03-31", "1", 1000, 98.0),
            ("acme", "2025-06-30", "1", 1000, 98.0),
            ("acme", "2025-03-31", "2", 10, 90.0),
            ("acme", "2025-06-30", "2", 10, 40.0),
        ]
    )
    ch = P.matched_change(lend, "2025-03-31", "2025-06-30")
    assert ch.loc["acme", "change"] == pytest.approx(-50 * 10 / 1010)


def test_prior_period_rows_dropped(tmp_path):
    cols = P.META + [
        "Investment, Identifier Axis",
        "Investment Owned, Balance, Principal Amount",
        "Adjusted cost basis",
        "Initial fair value of Investment",
    ]
    rows = [
        [
            "a1",
            "1",
            "L",
            "2025-06-30",
            "0",
            "2025-06-30",
            "2025-08-10",
            "u",
            "Acme Holdings, LLC | First lien",
            "100",
            "100",
            "80",
        ],
        [
            "a1",
            "1",
            "L",
            "2024-12-31",
            "0",
            "2025-06-30",
            "2025-08-10",
            "u",
            "Acme Holdings, LLC | First lien",
            "100",
            "100",
            "99",
        ],
    ]
    f = tmp_path / "soi.tsv"
    pd.DataFrame(rows, columns=cols).to_csv(f, sep="\t", index=False)
    h = P.load_own_schedules([f])
    assert h.period.tolist() == ["2025-06-30"]
    assert h.pct_par.tolist() == [80.0]


def synthetic_panel(quarters=8, n=300, seed=0):
    rng = np.random.default_rng(seed)
    periods = [
        str(d.date()) for d in pd.date_range("2023-03-31", periods=quarters, freq="QE")
    ]
    rows = []
    for t in periods:
        x = rng.uniform(60, 100, n)
        rows.append(
            pd.DataFrame(
                {
                    "company": [f"c{i}" for i in range(n)],
                    "period": t,
                    "pct_par": x,
                    **{f: rng.normal(size=n) for f in M.FEATURES if f != "pct_par"},
                    "event": (rng.uniform(size=n) < (100 - x) / 60).astype(float),
                }
            )
        )
    p = pd.concat(rows, ignore_index=True)
    p.loc[p.period == periods[-1], "event"] = (
        np.nan
    )  # the latest quarter has no label yet
    return p


def test_walk_forward_never_trains_on_test_or_later(monkeypatch):
    seen = []

    class Spy:
        def fit(self, x, y):
            seen.append(x.index)
            return self

        def predict_proba(self, x):
            return np.full((len(x), 2), 0.5)

    panel = synthetic_panel()
    monkeypatch.setattr(M, "models", lambda: {"logistic": Spy(), "boosting": Spy()})
    preds = M.walk_forward(panel, M.split_quarters(panel, 3)[1])
    tests = sorted(preds.period.unique())
    assert len(tests) == 3
    for i, t in enumerate(np.repeat(tests, 2)):
        assert panel.loc[seen[i], "period"].max() < t


def test_walk_forward_skips_unlabelled_latest_quarter():
    panel = synthetic_panel()
    preds = M.walk_forward(panel, M.split_quarters(panel, 3)[1])
    assert panel.period.max() not in set(preds.period)


def test_precision_at_top_share():
    y = np.array([1, 0, 0, 0, 0, 0, 0, 0, 0, 0] * 4, dtype=float)
    s = y.copy()
    assert M.precision_at(y, s, share=0.1) == 1.0


def test_printed_check_blocks_numbers_not_in_the_row():
    from lab.extract import is_printed

    row = "Acme LLC First lien 07/2027 22,500 22,492 21,233 2.05 %"
    assert is_printed(21_233_000, row)  # shown in thousands
    assert not is_printed(492_000, row)  # "492" sits inside "22,492"
    assert not is_printed(None, row)


def test_company_key_strips_category_prefixes_seen_in_filings():
    assert (
        P.company_key("NCNA Brdy Sdct Lns Software Avalara Inc. Type Term loan")
        == "avalara"
    )
    assert P.company_key("Industries Bullhorn, Inc. | First lien") == "bullhorn"
    assert (
        P.company_key("Infrastructure Jeppesen Holdings, LLC | First lien")
        == "jeppesen"
    )


def full_lenders(rows):
    lend = lenders(rows)
    for c in ["spread", "has_pik", "first_lien", "cost_ratio", "months_left"]:
        lend[c] = 0.0
    return lend.assign(industry="x", filing_url="u", lender=lend.cik)


def test_end_level_uses_only_lenders_in_both_quarters():
    # Lender 1 falls 101 to 96 and stays above 95. Lender 2 at 50 leaves, so it must not drag the end level down.
    lend = full_lenders(
        [
            ("acme", "2025-03-31", "1", 10, 101.0),
            ("acme", "2025-03-31", "2", 90, 50.0),
            ("acme", "2025-06-30", "1", 10, 96.0),
        ]
    )
    p = P.build_panel(lend).set_index(["company", "period"])
    assert p.loc[("acme", "2025-03-31"), "next_end"] == 96.0
    assert p.loc[("acme", "2025-03-31"), "event"] == 0.0


def test_missing_quarter_gives_no_label():
    # With no June file, a March-to-September fall is six months, not one quarter.
    lend = full_lenders(
        [
            ("acme", "2025-03-31", "1", 100, 90.0),
            ("acme", "2025-09-30", "1", 100, 70.0),
        ]
    )
    p = P.build_panel(lend).set_index(["company", "period"])
    assert np.isnan(p.loc[("acme", "2025-03-31"), "event"])
    assert np.isnan(p.loc[("acme", "2025-09-30"), "last_change"])


def test_first_filing_ignores_later_amendments(tmp_path):
    # The lender filed at 80, then amended to 60 months later. "first" uses only what was known at the time.
    cols = P.META + [
        "Investment, Identifier Axis",
        "Investment Owned, Balance, Principal Amount",
        "Adjusted cost basis",
        "Initial fair value of Investment",
    ]
    base = ["1", "L", "2025-06-30", "0", "2025-06-30"]
    rows = [
        [
            "a1",
            *base,
            "2025-08-10",
            "u",
            "Acme Holdings, LLC | First lien",
            "100",
            "100",
            "80",
        ],
        [
            "a2",
            *base,
            "2026-02-01",
            "u",
            "Acme Holdings, LLC | First lien",
            "100",
            "100",
            "60",
        ],
    ]
    f = tmp_path / "soi.tsv"
    pd.DataFrame(rows, columns=cols).to_csv(f, sep="\t", index=False)
    assert P.load_own_schedules([f]).pct_par.tolist() == [60.0]
    assert P.load_own_schedules([f], keep="first").pct_par.tolist() == [80.0]


def test_unknown_keep_is_refused():
    with pytest.raises(ValueError, match="keep"):
        P.load_own_schedules([], keep="last")  # refused before any file is read
