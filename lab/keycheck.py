"""How often the panel's simple company key splits or merges companies, on the matching answer key.

Run: uv run python -m lab.keycheck
Split: one company's matching loans land under more than one key. Merge: a loan labelled "different company"
lands under the same key as that company's real loans. Funded-debt rows only, as in the panel.
Labels are Claude's. The word lists in lab/panel.py were tuned after seeing these errors, so this is optimistic.
Writes lab/results/company_key.json (counts only, no company names).
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from erm.textparse import is_funded_debt
from lab.panel import company_key

OUT = Path("lab/results/company_key.json")


def check() -> dict:
    pool = pd.read_csv("data/eval_pool.csv").fillna("")
    key = pd.read_csv("data/eval/answer_key.csv")
    d = pool.merge(key[["pair_id", "label"]], on="pair_id")
    d = d[[is_funded_debt(e) for e in d.example_1]].copy()
    d["key"] = [company_key(e) for e in d.example_1]
    match = d[d.label == "match"]
    keyed = match.dropna(subset=["key"])
    keys_per_company = keyed.groupby("company_id").key.nunique()
    true_keys = keyed.groupby("company_id").key.apply(set)
    other = d[(d.label == "no_match") & d.key.notna()]
    merged = [r.key in true_keys.get(r.company_id, set()) for r in other.itertuples()]
    return {
        "labels": "Claude's. Word lists tuned after seeing these errors, so optimistic",
        "matching_loans": len(match),
        "matching_loans_without_key": int(match.key.isna().sum()),
        "companies": int(len(keys_per_company)),
        "companies_split": int((keys_per_company > 1).sum()),
        "companies_split_before_tuning": 6,
        "other_company_loans": len(other),
        "other_company_loans_merged": int(sum(merged)),
    }


def main() -> None:
    r = check()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(r, indent=1))
    print(json.dumps(r, indent=1))


if __name__ == "__main__":
    main()
