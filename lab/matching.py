"""Matching, measured with a learned baseline and a person's labels.

Three commands:
  learned  Logistic regression on name and sector features, folds split by company. Scores it against the
           shipped method on the same pairs, at several cut-offs, plus a leaky pair-level split for contrast.
           Writes lab/results/matching.json. All labels here are Claude's.
  sheet    Writes data/eval/person_label_sheet.csv: about 300 pairs for a person to label, Claude's answer hidden.
           Companies are drawn at random and all their pairs kept, so rates are honest and the split stays by company.
  agree    Once the sheet is filled: how often the person agrees with Claude, and the shipped method's precision
           and recall on the person's labels. Writes lab/results/person_agreement.json.

Usage: uv run python -m lab.matching learned|sheet|agree
Needs data/holdings_clean.parquet (word rarity) for `learned`.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import random
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.model_selection import GroupKFold, KFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from erm.match.features import GENERIC
from erm.match.rules import is_clear_exact
from erm.textparse import norm
from eval import compare

SHEET = Path("data/eval/person_label_sheet.csv")
OUT = Path("lab/results")
SEED, FOLDS, SHEET_PAIRS = 17, 5, 300
CUTOFFS = [0.3, 0.5, 0.7, 0.9]


def sector_overlap(sector: str, text: str) -> float:
    """1 if a distinctive word of the listed sector appears in the lender's row. Weak, but it's a second signal."""
    words = {w for w in norm(sector).split() if len(w) > 3 and w not in GENERIC}
    return float(bool(words & set(norm(text).split())))


def feature_matrix(d: pd.DataFrame, feats) -> np.ndarray:
    base = np.array([[float(v) for v in dataclasses.astuple(f)] for f in feats])
    extra = np.array(
        [
            [sector_overlap(s, f"{a} {b}"), np.log1p(n), float(h)]
            for s, a, b, n, h in zip(
                d.sector, d.example_1, d.example_2, d.n_rows, d.is_name_hit
            )
        ]
    )
    return np.hstack([base, extra])


def pr(y: np.ndarray, p: np.ndarray) -> dict:
    tp, fp, fn = (y & p).sum(), (~y & p).sum(), (y & ~p).sum()
    return {
        "precision": round(float(tp / max(tp + fp, 1)), 3),
        "recall": round(float(tp / max(tp + fn, 1)), 3),
        "wrong_pairs": int(fp),
    }


def cross_val(x, y, splitter, groups=None) -> np.ndarray:
    out = np.zeros(len(y))
    for tr, te in splitter.split(x, y, groups):
        m = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, C=1.0))
        m.fit(x[tr], y[tr])
        out[te] = m.predict_proba(x[te])[:, 1]
    return out


def learned() -> dict:
    d = compare.load()
    df, total = compare.doc_freq_table()
    feats = compare.pair_features(d, df, total)
    keep = (d.label != "unsure").values
    d, feats = d[keep].reset_index(drop=True), [f for f, k in zip(feats, keep) if k]
    x, y = feature_matrix(d, feats), (d.label == "match").to_numpy()
    by_company = cross_val(x, y, GroupKFold(FOLDS), d.company_id)
    by_pair = cross_val(x, y, KFold(FOLDS, shuffle=True, random_state=SEED))
    exact = np.array([is_clear_exact(f) for f in feats]) & d.is_name_hit.to_numpy()
    shipped = exact | ((d.verdict == "match").to_numpy() & d.is_wide_hit.to_numpy())
    report = {
        "labels": "Claude's (two independent Claude labellers, 98.5% agreement). No person has checked them.",
        "pairs": len(d),
        "companies": int(d.company_id.nunique()),
        "matches": int(y.sum()),
        "methods": {
            "name_hit_rule": pr(y, d.is_name_hit.to_numpy()),
            "shipped_exact_rule_then_claude_judge": pr(y, shipped),
            **{f"learned_at_{c}": pr(y, by_company >= c) for c in CUTOFFS},
        },
        "learned_avg_precision": {
            "split_by_company": round(float(average_precision_score(y, by_company)), 3),
            "split_by_pair_leaky": round(float(average_precision_score(y, by_pair)), 3),
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "matching.json").write_text(json.dumps(report, indent=1))
    return report


def sheet() -> int:
    d = pd.read_csv("data/eval_pool.csv").fillna("")
    companies = sorted(d.company_id.unique())
    random.Random(SEED).shuffle(companies)
    picked, n = [], 0
    for c in companies:
        if n >= SHEET_PAIRS:
            break
        picked.append(c)
        n += int((d.company_id == c).sum())
    s = d[d.company_id.isin(picked)][
        ["pair_id", "company_name", "sector", "candidate", "example_1"]
    ].copy()
    s["your_label"] = ""  # match, no_match or unsure
    s["note"] = ""
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    s.to_csv(SHEET, index=False)
    return len(s)


def kappa(a: pd.Series, b: pd.Series) -> float:
    po = float((a == b).mean())
    pe = sum(float((a == k).mean() * (b == k).mean()) for k in set(a) | set(b))
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def agree() -> dict:
    s = pd.read_csv(SHEET).fillna("")
    s = s[s.your_label.isin(["match", "no_match", "unsure"])]
    if s.empty:
        raise SystemExit(f"No labels yet in {SHEET}. Fill the your_label column first.")
    d = compare.load().set_index("pair_id")
    j = s.join(d[["label", "verdict", "is_wide_hit"]], on="pair_id")
    both = j[(j.your_label != "unsure") & (j.label != "unsure")]
    y = (both.your_label == "match").to_numpy()
    judged = ((both.verdict == "match") & both.is_wide_hit).to_numpy()
    report = {
        "pairs_labelled_by_person": len(s),
        "agreement_with_claude_labels": round(
            float((both.your_label == both.label).mean()), 3
        ),
        "cohen_kappa": round(kappa(both.your_label, both.label), 3),
        "claude_judge_on_person_labels": pr(y, judged),
        "disagreements": both[both.your_label != both.label][
            ["pair_id", "company_name", "candidate", "your_label", "label"]
        ].to_dict("records"),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "person_agreement.json").write_text(json.dumps(report, indent=1))
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["learned", "sheet", "agree"])
    a = ap.parse_args()
    if a.command == "sheet":
        print(f"Wrote {sheet()} pairs to {SHEET}")
    else:
        print(json.dumps(learned() if a.command == "learned" else agree(), indent=1))


if __name__ == "__main__":
    main()
