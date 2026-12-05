"""Predict which companies' lenders will mark their debt down 5+ points next quarter. Walk-forward, no peeking.

Run: uv run python -m lab.predict --panel data/lab/panel.parquet --out lab/results

For each test quarter t, models train only on quarters before t. A quarter's label needs the next quarter's
filings, so labels for t-1 are known by the time t is filed, and nothing later is used.
Writes lab/results/summary.json (counts and scores, no company names) and watchlist.csv (latest quarter, with
filing links). Logs each run to MLflow when it's installed (`uv sync --group lab`).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = [
    "pct_par",
    "min_mark",
    "lender_gap",
    "n_lenders",
    "log_principal",
    "spread",
    "has_pik",
    "first_lien",
    "cost_ratio",
    "months_left",
    "last_change",
    "market_change",
]
EXTRA = ["change_2q", "rel_spread", "below_lowest"]
FEATURE_SETS = {"base": FEATURES, "base_plus_trend": FEATURES + EXTRA}
PLAIN = {
    "change_2q": "Change over two quarters",
    "rel_spread": "Interest margin vs the quarter's median",
    "below_lowest": "Average minus lowest lender's value",
    "pct_par": "Value now, % of par",
    "min_mark": "Lowest lender's value",
    "lender_gap": "Gap between lenders",
    "n_lenders": "Number of lenders",
    "log_principal": "Size of debt",
    "spread": "Interest margin",
    "has_pik": "Share paying interest in kind",
    "first_lien": "Share first lien",
    "cost_ratio": "Cost vs amount owed",
    "months_left": "Months to maturity",
    "last_change": "Change last quarter",
    "market_change": "Market-wide change last quarter",
}
TOP_SHARE = 0.05  # an analyst reads the top 5% of names each quarter
SEED = 7


def add_features(panel: pd.DataFrame) -> pd.DataFrame:
    """Features built from the same company's earlier quarters and the same quarter's market. Nothing later."""
    p = panel.sort_values(["company", "period"]).copy()
    prev = p.groupby("company").last_change.shift(1)
    prev_period = p.groupby("company").period.shift(1)
    quarters = sorted(p.period.unique())
    before = dict(zip(quarters[1:], quarters[:-1]))
    p["change_2q"] = p.last_change + prev.where(prev_period == p.period.map(before))
    p["rel_spread"] = p.spread - p.groupby("period").spread.transform("median")
    p["below_lowest"] = p.pct_par - p.min_mark
    return p.sort_index()


def models() -> dict:
    return {
        "logistic": make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True),
            StandardScaler(),
            LogisticRegression(max_iter=2000, C=0.5),
        ),
        "boosting": HistGradientBoostingClassifier(
            max_iter=300,
            learning_rate=0.04,
            max_leaf_nodes=15,
            min_samples_leaf=80,
            l2_regularization=1.0,
            random_state=SEED,
        ),
    }


def rule_scores(x: pd.DataFrame) -> dict[str, np.ndarray]:
    """Scores that need no training. Higher means more likely to fall."""
    return {
        "rule_low_value": (100 - x.pct_par).to_numpy(),
        "rule_lender_gap": x.lender_gap.fillna(0).to_numpy(),
    }


def precision_at(y: np.ndarray, s: np.ndarray, share: float = TOP_SHARE) -> float:
    k = max(1, int(round(len(y) * share)))
    return float(y[np.argsort(-s)[:k]].mean())


def score(y: np.ndarray, s: np.ndarray, prob: bool, period: np.ndarray) -> dict:
    """Pooled ranking scores; the top-5% hit rate is taken within each quarter, then averaged."""
    top = [precision_at(y[period == t], s[period == t]) for t in np.unique(period)]
    out = {
        "avg_precision": float(average_precision_score(y, s)),
        "roc_auc": float(roc_auc_score(y, s)),
        "precision_top5": float(np.mean(top)),
    }
    if prob:
        out["brier"] = float(brier_score_loss(y, s))
    return out


def walk_forward(
    panel: pd.DataFrame, quarters: list[str], features: list[str] = FEATURES
) -> pd.DataFrame:
    """Score each quarter in `quarters` with models trained only on earlier labelled quarters."""
    lab = panel[panel.event.notna()]
    preds = []
    for t in quarters:
        train, test = lab[lab.period < t], lab[lab.period == t]
        if train.event.sum() < 50 or test.empty:
            continue
        p = test[["company", "period", "event"]].copy()
        for name, s in rule_scores(test).items():
            p[name] = s
        for name, m in models().items():
            m.fit(train[features], train.event)
            p[name] = m.predict_proba(test[features])[:, 1]
        preds.append(p)
    return pd.concat(preds, ignore_index=True)


def split_quarters(
    panel: pd.DataFrame, test_quarters: int, val_quarters: int = 4
) -> tuple[list, list]:
    labelled = sorted(panel[panel.event.notna()].period.unique())
    return labelled[-(test_quarters + val_quarters) : -test_quarters], labelled[
        -test_quarters:
    ]


def choose_features(panel: pd.DataFrame, val: list[str]) -> tuple[str, dict]:
    """Pick the feature set on validation quarters, before the test quarters are ever scored."""
    scores = {}
    for name, feats in FEATURE_SETS.items():
        v = walk_forward(panel, val, feats)
        scores[name] = round(float(average_precision_score(v.event, v.boosting)), 4)
    return max(scores, key=scores.get), scores


def bootstrap_gain(
    p: pd.DataFrame, a: str, b: str, n: int = 400
) -> tuple[float, float]:
    """95% range for avg precision of a minus b, resampling companies so one company's quarters move together."""
    rng = np.random.default_rng(SEED)
    comps = p.company.unique()
    idx = p.groupby("company").indices
    diffs = []
    for _ in range(n):
        pick = np.concatenate([idx[c] for c in rng.choice(comps, len(comps))])
        q = p.iloc[pick]
        if q.event.nunique() < 2:
            continue
        diffs.append(
            average_precision_score(q.event, q[a])
            - average_precision_score(q.event, q[b])
        )
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return float(lo), float(hi)


def catch_table(p: pd.DataFrame, shares=(0.02, 0.05, 0.10, 0.20, 0.30)) -> list[dict]:
    """Per cut-off, averaged over test quarters: share of the screened names that fell, and share of all falls caught.
    Ties in the plain rule (many companies sit at par) are broken at random, as a person reading a list would."""
    out = []
    for share in shares:
        row = {"screen_share": share}
        for m in ("rule_low_value", "boosting"):
            hit, caught = [], []
            for _, g in p.groupby("period"):
                k = max(1, int(len(g) * share))
                top = g.sample(frac=1, random_state=SEED).nlargest(k, m)
                hit.append(top.event.mean())
                caught.append(top.event.sum() / max(g.event.sum(), 1))
            row[m] = {
                "hit_rate": round(float(np.mean(hit)), 3),
                "share_caught": round(float(np.mean(caught)), 3),
            }
        out.append(row)
    return out


def calibration(y: np.ndarray, s: np.ndarray, bins: int = 10) -> list[dict]:
    edges = np.quantile(s, np.linspace(0, 1, bins + 1))
    which = np.clip(np.searchsorted(edges, s, side="right") - 1, 0, bins - 1)
    return [
        {
            "predicted": float(s[which == b].mean()),
            "observed": float(y[which == b].mean()),
            "n": int((which == b).sum()),
        }
        for b in range(bins)
        if (which == b).any()
    ]


def random_split_score(panel: pd.DataFrame, feats: list[str]) -> float:
    """The leaky way: shuffle all quarters together. Shown only to measure how much it flatters the model."""
    lab = panel[panel.event.notna()].sample(frac=1, random_state=SEED)
    cut = int(len(lab) * 0.8)
    m = models()["boosting"].fit(lab[feats][:cut], lab.event[:cut])
    return float(
        average_precision_score(
            lab.event[cut:], m.predict_proba(lab[feats][cut:])[:, 1]
        )
    )


def run(panel: pd.DataFrame, test_quarters: int = 6) -> tuple[dict, pd.DataFrame]:
    panel = add_features(panel)
    val, test = split_quarters(panel, test_quarters)
    chosen, val_scores = choose_features(panel, val)
    feats = FEATURE_SETS[chosen]
    preds = walk_forward(panel, test, feats)
    y = preds.event.to_numpy()
    methods = ["rule_low_value", "rule_lender_gap", "logistic", "boosting"]
    lab = panel[panel.event.notna()]
    summary = {
        "label": "Lenders' size-weighted value falls 5 or more points of par next quarter and ends below 95% of par, same lenders both quarters",
        "quarters": sorted(panel.period.unique().tolist()),
        "validation_quarters": val,
        "feature_set_scores_on_validation": val_scores,
        "feature_set_chosen": chosen,
        "test_quarters": sorted(preds.period.unique().tolist()),
        "company_quarters_labelled": int(len(lab)),
        "events_labelled": int(lab.event.sum()),
        "test_rows": int(len(preds)),
        "test_events": int(y.sum()),
        "base_rate": float(y.mean()),
        "methods": {
            m: score(
                y,
                preds[m].to_numpy(),
                m in ("logistic", "boosting"),
                preds.period.to_numpy(),
            )
            for m in methods
        },
        "per_quarter": {
            str(t): {
                "rows": int(len(g)),
                "events": int(g.event.sum()),
                **{
                    m: round(float(average_precision_score(g.event, g[m])), 4)
                    for m in methods
                    if g.event.nunique() == 2
                },
            }
            for t, g in preds.groupby("period")
        },
        "screens": catch_table(preds),
        "gain_vs_rule_95": bootstrap_gain(preds, "boosting", "rule_low_value"),
        "calibration_boosting": calibration(y, preds.boosting.to_numpy()),
        "calibration_logistic": calibration(y, preds.logistic.to_numpy()),
        "random_split_avg_precision": random_split_score(panel, feats),
    }
    # What drives the model, measured on the last test quarter it never trained on.
    last = preds.period.max()
    train, test = lab[lab.period < last], lab[lab.period == last]
    gbm = models()["boosting"].fit(train[feats], train.event)
    imp = permutation_importance(
        gbm,
        test[feats],
        test.event,
        scoring="average_precision",
        n_repeats=5,
        random_state=SEED,
    )
    summary["importance"] = sorted(
        (
            {"feature": PLAIN[f], "drop_in_avg_precision": float(v)}
            for f, v in zip(feats, imp.importances_mean)
        ),
        key=lambda r: -r["drop_in_avg_precision"],
    )
    return summary, preds


def watchlist(panel: pd.DataFrame, feats: list[str], top: int = 25) -> pd.DataFrame:
    """Score the latest quarter, which has no label yet, with a model trained on every labelled quarter."""
    panel = add_features(panel)
    lab = panel[panel.event.notna()]
    latest = panel[panel.period == panel.period.max()].copy()
    gbm = models()["boosting"].fit(lab[feats], lab.event)
    latest["chance_of_fall"] = gbm.predict_proba(latest[feats])[:, 1]
    cols = [
        "company",
        "period",
        "chance_of_fall",
        "pct_par",
        "last_change",
        "lender_gap",
        "n_lenders",
        "filing_url",
    ]
    return (
        latest.sort_values("chance_of_fall", ascending=False)[cols].head(top).round(3)
    )


def log_mlflow(summary: dict, out: Path) -> bool:
    try:
        import mlflow
    except ImportError:
        return False
    Path("data/lab").mkdir(parents=True, exist_ok=True)
    mlflow.set_tracking_uri(f"sqlite:///{Path('data/lab/mlflow.db').resolve()}")
    name = "lender-watch-lab-markdown"
    if (
        mlflow.get_experiment_by_name(name) is None
    ):  # artifacts beside the database, never at the repo root
        mlflow.create_experiment(
            name, artifact_location=Path("data/lab/mlartifacts").resolve().as_uri()
        )
    mlflow.set_experiment(name)
    with mlflow.start_run(run_name="walk-forward"):
        mlflow.log_params(
            {
                "features": summary["feature_set_chosen"],
                "top_share": TOP_SHARE,
                "test_quarters": len(summary["test_quarters"]),
            }
        )
        for m, s in summary["methods"].items():
            mlflow.log_metrics({f"{m}.{k}": v for k, v in s.items()})
        mlflow.log_metric(
            "random_split_avg_precision", summary["random_split_avg_precision"]
        )
        mlflow.log_artifacts(str(out))
    return True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", default="data/lab/panel.parquet")
    ap.add_argument("--out", default="lab/results")
    ap.add_argument("--test-quarters", type=int, default=6)
    a = ap.parse_args()
    panel = pd.read_parquet(a.panel)
    summary, preds = run(panel, a.test_quarters)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    preds.to_parquet(Path(a.panel).with_name("test_predictions.parquet"), index=False)
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    watchlist(panel, FEATURE_SETS[summary["feature_set_chosen"]]).to_csv(
        out / "watchlist.csv", index=False
    )
    logged = log_mlflow(summary, out)
    print(
        f"base rate {summary['base_rate']:.3f} on {summary['test_rows']:,} test rows, {summary['test_events']} events"
    )
    for m, s in summary["methods"].items():
        print(
            f"{m:16s} avg precision {s['avg_precision']:.3f}  auc {s['roc_auc']:.3f}  top 5% hit rate {s['precision_top5']:.3f}"
        )
    lo, hi = summary["gain_vs_rule_95"]
    print(
        f"boosting minus plain rule, avg precision, 95% range: {lo:+.3f} to {hi:+.3f}"
    )
    print(
        f"random split (leaky) avg precision: {summary['random_split_avg_precision']:.3f}"
    )
    print(
        "MLflow run logged"
        if logged
        else "MLflow not installed: run `uv sync --group lab` to log runs"
    )


if __name__ == "__main__":
    main()
