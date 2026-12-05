"""Build one row per company per quarter from SEC BDC data sets, with next-quarter label.

Run: uv run python -m lab.panel --raw data/raw/bdc --out data/lab/panel.parquet

Rules that keep the panel honest:
- Only a filing's own schedule counts. Each filing repeats the prior year-end schedule; those rows are dropped.
- One filing per lender per quarter end: the latest filed, so amendments replace originals.
- The label compares the same lender's marks across two quarters, so a new or departing lender can't fake a fall.
- Features use quarter t and earlier only. The label uses quarter t+1.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import numpy as np
import pandas as pd

from erm.connectors.bdc import COLUMNS, enrich
from erm.match.features import GENERIC
from erm.textparse import _STOP_LEFT, SUFFIXES, borrowers_in, core, norm

EXTRA = {"Industry Sector Axis": "industry"}
META = ["adsh", "cik", "name", "ddate", "qtrs", "period", "filed", "inlineurl"]
# The event we predict: next quarter, value falls this many points of par...
DROP_EVENT = 5.0
# ...and ends below this % of par. A fall from 108 to 101 is repricing, not stress.
END_BELOW = 95.0
QUARTER_ENDS = ("03-31", "06-30", "09-30", "12-31")
# Words that describe a borrower's legal layer, not the business. "Spark Buyer, LLC" and "Spark Holdings" key together.
_LAYER = set(
    "holdings holding intermediate bidco buyer purchaser parent topco midco holdco acquisition acquisitions "
    "acquireco borrower opco group us usa newco merger sub finco i ii iii".split()
)
# Category words some filers print before the borrower ("Secured Debt Wine.com"). Stripped from the left only.
_LEFT = _STOP_LEFT | set(
    "unaffiliated business prtfl comp other total by durables consumable luxury electrical specialized north america "
    "unsecured foreign usd eur gbp cad automobile industries sdct brdy utilitie infrastructure".split()
)
_NOT_A_COMPANY = re.compile(
    r"loan obligation|\bclo\b|investments? non|non controlled|money market|treasury",
    re.I,
)


def company_key(raw: str) -> str | None:
    """A plain key for the borrowing company. Simple on purpose: errors here add noise, which the report measures."""
    if (
        not isinstance(raw, str)
        or _NOT_A_COMPANY.search(norm(raw))
        and not borrowers_in(raw)
    ):
        return None
    names = borrowers_in(raw)
    if names:
        toks = core(names[0]).split()[-4:]
    else:
        toks = core(re.split(r"\||,|\(", raw)[0]).split()
        if not 1 <= len(toks) <= 5 or "investment" in toks or "investments" in toks:
            return None
    toks = [t for t in toks if t not in _LAYER and not t.isdigit()]
    while len(toks) > 1 and toks[0] in _LEFT:
        toks = toks[1:]
    while len(toks) > 1 and toks[-1] in ("foreign", "debt", "loan"):
        toks = toks[:-1]
    toks = list(dict.fromkeys(toks))  # "congruex congruex" -> "congruex"
    if not toks or all(t in SUFFIXES or t in GENERIC for t in toks):
        return None
    key = " ".join(toks)
    return key if len(key) >= 3 else None


def load_own_schedules(paths: list[Path], keep: str = "latest") -> pd.DataFrame:
    """Rows from each filing's own schedule at a calendar quarter end, one filing per lender and date.

    keep="latest" uses amendments; keep="first" uses only what was filed first, as known at the time.
    """
    if keep not in ("latest", "first"):
        raise ValueError(f'keep must be "latest" or "first", not {keep!r}')
    frames = []
    want = META + list(COLUMNS) + list(EXTRA)
    for path in paths:
        if path.stat().st_size == 0:
            continue
        df = pd.read_csv(
            path, sep="\t", dtype=str, low_memory=False, usecols=lambda c: c in want
        )
        df = df[df["Investment, Identifier Axis"].notna() & (df.qtrs == "0")]
        df = df[df.ddate.str[:4].str.isdigit()]
        own = pd.to_datetime(df.ddate, errors="coerce") == pd.to_datetime(
            df.period, errors="coerce"
        )
        df = df[own & df.ddate.str[5:].isin(QUARTER_ENDS)]
        frames.append(df)
    h = pd.concat(frames, ignore_index=True).rename(
        columns=COLUMNS | EXTRA | {"name": "lender"}
    )
    # One filing per lender and quarter, so two filings on the same day never double-count positions.
    chosen = (
        h[["cik", "ddate", "filed", "adsh"]]
        .drop_duplicates()
        .sort_values(["filed", "adsh"])
        .groupby(["cik", "ddate"])
        .adsh.agg("last" if keep == "latest" else "first")
        .rename("chosen")
    )
    h = h.join(chosen, on=["cik", "ddate"])
    h = h[h.adsh == h.chosen].drop(columns="chosen")
    h = h.assign(period=h.ddate).drop(columns=["ddate", "qtrs"])
    for c in list(COLUMNS.values()) + list(EXTRA.values()):
        if c not in h:
            h[c] = None
    for c in ["principal", "cost", "fair_value", "spread", "pik_rate"]:
        h[c] = pd.to_numeric(h.get(c), errors="coerce")
    h = enrich(h.drop_duplicates(ignore_index=True))
    h = h[h.excluded_reason == ""].copy()
    h["company"] = h.raw_text.map(company_key)
    return h[h.company.notna()]


def _wavg(values: pd.Series, weights: pd.Series) -> float:
    ok = values.notna() & weights.notna() & (weights > 0)
    return float(np.average(values[ok], weights=weights[ok])) if ok.any() else np.nan


def weighted(
    df: pd.DataFrame, keys: list[str], cols: list[str], weight: str
) -> pd.DataFrame:
    """Size-weighted mean of each column per group, ignoring missing values. Whole-column sums, so it's fast."""
    parts = {}
    for c in cols:
        w = df[weight].where(df[c].notna() & (df[weight] > 0), 0.0)
        parts[c + "_wx"] = w * df[c].fillna(0.0)
        parts[c + "_w"] = w
    g = pd.DataFrame(parts).groupby([df[k] for k in keys]).sum()
    return pd.DataFrame(
        {c: g[c + "_wx"] / g[c + "_w"].replace(0, np.nan) for c in cols}
    )


def per_lender(h: pd.DataFrame) -> pd.DataFrame:
    """One row per lender, company and quarter: size-weighted value as % of par, plus loan terms."""
    h = h.assign(
        months_left=(
            pd.to_datetime(h.maturity, errors="coerce") - pd.to_datetime(h.period)
        ).dt.days
        / 30.4,
        has_pik=(h.pik_rate.fillna(0) > 0).astype(float),
        first_lien=(h.lien == "first lien").astype(float),
        cost_ratio=h.cost / h.principal,
        spread=h.spread.where(
            h.spread < 0.5, h.spread / 100
        ),  # some filers tag 6.5 for 6.5%
    )
    keys = ["company", "period", "cik"]
    out = weighted(
        h,
        keys,
        ["pct_par", "spread", "has_pik", "first_lien", "cost_ratio"],
        "principal",
    )
    g = h.groupby(keys)
    out["principal"] = g.principal.sum()
    out["months_left"] = g.months_left.min()
    out["lender"] = g.lender.first()
    out["industry"] = g.industry.first()
    out["filing_url"] = g.inlineurl.first()
    return out.reset_index()


def matched_change(lend: pd.DataFrame, a: str, b: str) -> pd.DataFrame:
    """Size-weighted change in % of par from quarter a to b, using only lenders present in both."""
    x = lend[lend.period == a].set_index(["company", "cik"])
    y = lend[lend.period == b].set_index(["company", "cik"])
    both = x.join(y, suffixes=("_a", "_b"), how="inner").reset_index()
    both["chg"] = both.pct_par_b - both.pct_par_a
    out = weighted(both, ["company"], ["chg", "pct_par_b"], "principal_a").rename(
        columns={"chg": "change", "pct_par_b": "end_mark"}
    )
    out["lenders_matched"] = both.groupby("company").size()
    return out


def company_quarter(cur: pd.DataFrame) -> pd.DataFrame:
    comp = weighted(
        cur,
        ["company"],
        ["pct_par", "spread", "has_pik", "first_lien", "cost_ratio"],
        "principal",
    )
    g = cur.groupby("company")
    comp["min_mark"] = g.pct_par.min()
    comp["max_mark"] = g.pct_par.max()
    comp["n_lenders"] = g.size()
    comp["lender_gap"] = (comp.max_mark - comp.min_mark).where(comp.n_lenders > 1)
    comp["log_principal"] = np.log10(g.principal.sum())
    comp["months_left"] = g.months_left.min()
    comp["industry"] = g.industry.first()
    biggest = (
        cur.sort_values("principal").groupby("company").tail(1).set_index("company")
    )
    comp["filing_url"] = biggest.filing_url
    comp["largest_lender"] = biggest.lender
    return comp


def adjacent(a: str, b: str) -> bool:
    """True when b is the calendar quarter right after a, so a missing file never makes a 6-month change look like 3."""
    return (pd.Period(b, "Q") - pd.Period(a, "Q")).n == 1


def build_panel(lend: pd.DataFrame) -> pd.DataFrame:
    periods = sorted(lend.period.unique())
    rows = []
    for i, t in enumerate(periods):
        comp = company_quarter(lend[lend.period == t])
        comp["period"] = t
        prev = periods[i - 1] if i > 0 and adjacent(periods[i - 1], t) else None
        comp["last_change"] = (
            matched_change(lend, prev, t).change.reindex(comp.index) if prev else np.nan
        )
        has_next = i + 1 < len(periods) and adjacent(t, periods[i + 1])
        nxt = matched_change(lend, t, periods[i + 1]) if has_next else None
        comp["next_change"] = (
            nxt.change.reindex(comp.index) if nxt is not None else np.nan
        )
        comp["next_end"] = (
            nxt.end_mark.reindex(comp.index) if nxt is not None else np.nan
        )
        rows.append(comp.reset_index())
    p = pd.concat(rows, ignore_index=True)
    p["market_change"] = p.groupby("period").last_change.transform("median")
    # Fall and end level both use only lenders present in both quarters.
    fell = (p.next_change <= -DROP_EVENT) & (p.next_end < END_BELOW)
    p["event"] = fell.astype(float).where(p.next_change.notna())
    return p


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/raw/bdc")
    ap.add_argument("--out", default="data/lab/panel.parquet")
    a = ap.parse_args()
    paths = sorted(Path(a.raw).glob("*/soi.tsv"))
    cache = Path(a.out).with_name("loans.parquet")
    if cache.exists():
        h = pd.read_parquet(cache)
        h["company"] = h.raw_text.map(
            company_key
        )  # the key rule may have changed since the cache was written
        h = h[h.company.notna()]
    else:
        h = load_own_schedules(paths)
        cache.parent.mkdir(parents=True, exist_ok=True)
        h.to_parquet(cache, index=False)
    lend = per_lender(h)
    panel = build_panel(lend)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(a.out, index=False)
    lend.to_parquet(Path(a.out).with_name("per_lender.parquet"), index=False)
    labelled = panel[panel.event.notna()]
    print(
        f"{len(paths)} files, {len(h):,} loan rows, {panel.period.nunique()} quarters, {len(panel):,} company-quarters, "
        f"{len(labelled):,} with a next-quarter label, {int(labelled.event.sum()):,} falls of {DROP_EVENT:.0f}+ points"
    )


if __name__ == "__main__":
    main()
