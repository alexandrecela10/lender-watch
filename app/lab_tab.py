"""The Lab tab: three questions about Lender Watch, each answered with a measured test. Reads saved results only."""

from __future__ import annotations

import json
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

RESULTS = Path(__file__).resolve().parents[1] / "lab" / "results"
METHOD_NAMES = {
    "rule_low_value": "Plain rule: lowest value first",
    "rule_lender_gap": "Plain rule: biggest gap between lenders first",
    "logistic": "Logistic regression",
    "boosting": "Gradient boosting",
}
FIELD_NAMES = {"principal": "Amount owed", "cost": "Cost", "fair_value": "Fair value"}


def _load(name: str) -> dict | None:
    path = RESULTS / name
    return json.loads(path.read_text()) if path.exists() else None


def _pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def _screen(s: dict, share: float) -> dict:
    """The catch-table row for one screen size; ValueError if the results file lacks it."""
    for r in s.get("screens", []):
        if abs(r["screen_share"] - share) < 1e-9:
            return r
    raise ValueError(f"no {share:.0%} screen in summary.json")


def answers(s: dict, e: dict | None, m: dict | None) -> list[str]:
    """The three answers, decision first, in plain words."""
    top, five = _screen(s, 0.02), _screen(s, 0.05)
    rule_hit, model_hit = top["rule_low_value"]["hit_rate"], top["boosting"]["hit_rate"]
    lo, _ = s["gain_vs_rule_95"]
    first = (
        f"**Can lender filings warn you a quarter early? Yes, for a short list.** Of the 2% of companies the model "
        f"ranks highest, {_pct(model_hit)} were marked down the next quarter, against {_pct(s['base_rate'])} of all "
        f"companies. Ranking by lowest value alone gets {_pct(rule_hit)}. At 5% of names: "
        f"{_pct(five['boosting']['hit_rate'])} for the model and {_pct(five['rule_low_value']['hit_rate'])} for the rule."
        if lo > 0
        else f"**Can lender filings warn you a quarter early? Partly.** Ranking by lowest value, {_pct(five['rule_low_value']['hit_rate'])} "
        f"of the top 5% were marked down the next quarter, against {_pct(s['base_rate'])} of all companies. A trained "
        "model doesn't clearly beat that."
    )
    out = [first]
    if e and e["results"].get("claude"):
        fv = e["results"]["claude"]["fair_value"]
        base = e["results"]["baseline"]["fair_value"]
        n = sum(fv.values())
        out.append(
            f"**Can Claude read loan values from a filing without a person checking? Yes, if code checks each number.** "
            f"Claude read the fair value right in {fv.get('correct', 0)} of {n} rows; reading numbers by position got "
            f"{base.get('correct', 0)}. Code then checks each number is printed in the row: "
            f"{e['printed_check_on_claude_values']['passed_and_right']} passed, all right, and no wrong number got through."
        )
    if m:
        lr, sh = (
            m["methods"]["learned_at_0.5"],
            m["methods"]["shipped_exact_rule_then_claude_judge"],
        )
        verdict = "Yes" if lr["precision"] > sh["precision"] else "No"
        out.append(
            f"**Does a learned matcher beat the shipped rules? {verdict}.** It gets {_pct(lr['precision'])} precision, "
            f"against {_pct(sh['precision'])} for the exact-name rule then Claude as judge. A person still has to check "
            "the answer key, which Claude wrote."
        )
    return out


def show_prediction(s: dict) -> None:
    quarters = s["test_quarters"]
    st.markdown("##### 1. Early warning: who gets marked down next quarter?")
    a, b, c, d = st.columns(4)
    a.metric(
        "Quarters tested",
        len(quarters),
        help=f"{quarters[0]} to {quarters[-1]}. Each quarter is scored by models trained only on earlier quarters.",
    )
    b.metric("Companies a quarter", f"{s['test_rows'] // len(quarters):,}")
    c.metric("Marked down next quarter", _pct(s["base_rate"]))
    d.metric(
        "Model's top 2% marked down", _pct(_screen(s, 0.02)["boosting"]["hit_rate"])
    )

    screens = pd.DataFrame(
        [
            {
                "Names you read": _pct(r["screen_share"]),
                "Plain rule: share marked down": _pct(r["rule_low_value"]["hit_rate"]),
                "Model: share marked down": _pct(r["boosting"]["hit_rate"]),
                "Plain rule: markdowns caught": _pct(
                    r["rule_low_value"]["share_caught"]
                ),
                "Model: markdowns caught": _pct(r["boosting"]["share_caught"]),
            }
            for r in s["screens"]
        ]
    )
    st.dataframe(screens, hide_index=True, width="stretch")
    lo, hi = s["gain_vs_rule_95"]
    st.caption(
        f"Event: {s['label'].lower()}. Average over {len(quarters)} test quarters. Gain of the model over the plain rule "
        f"in average precision: {lo:+.3f} to {hi:+.3f} (95% range, resampling companies)."
    )

    left, right = st.columns(2)
    with left:
        st.markdown("**Do the model's odds mean what they say?**")
        cal = pd.DataFrame(s["calibration_boosting"])
        long = pd.concat(
            [
                pd.DataFrame(
                    {"predicted": cal.predicted * 100, "marked": cal.observed * 100}
                ).assign(line="Happened"),
                pd.DataFrame(
                    {"predicted": cal.predicted * 100, "marked": cal.predicted * 100}
                ).assign(line="Perfect"),
            ]
        )
        st.altair_chart(
            alt.Chart(long)
            .mark_line(point=True)
            .encode(
                x=alt.X("predicted:Q", title="Predicted chance, %"),
                y=alt.Y("marked:Q", title="Marked down, %"),
                color=alt.Color("line:N", title=None),
            )
            .properties(height=260),
            width="stretch",
        )
        st.caption(
            "Each point is a tenth of test companies, grouped by the model's chance. Close to the Perfect line means "
            "a 20% chance happens about 20% of the time."
        )
    with right:
        st.markdown("**What the model leans on**")
        imp = pd.DataFrame(s["importance"]).head(6)
        st.altair_chart(
            alt.Chart(imp)
            .mark_bar()
            .encode(
                x=alt.X(
                    "drop_in_avg_precision:Q",
                    title="Accuracy lost when this input is shuffled",
                ),
                y=alt.Y("feature:N", sort="-x", title=None),
            ),
            width="stretch",
        )
        st.caption(
            "Measured on the last test quarter, which the model never trained on."
        )

    shuffled, forward = (
        s["random_split_avg_precision"],
        s["methods"]["boosting"]["avg_precision"],
    )
    scores = (
        f"shuffling all quarters before splitting scores {shuffled:.3f}, against {forward:.3f} when testing only on "
        "later quarters."
    )
    if abs(shuffled - forward) < 0.01:
        verdict = "About the same: mixing quarters leaks little here. We still test forward, because that's how it's used."
    elif shuffled > forward:
        verdict = "The first is the number you'd report by mistake."
    else:
        verdict = "Here it didn't flatter the model. We still test forward, because that's how it's used."
    mixing = f"{scores} {verdict}"
    st.markdown("**Three checks**")
    st.write(
        f"- **Mixing time:** {mixing}\n"
        f"- **Choosing on the test:** the model's inputs were picked on {len(s['validation_quarters'])} earlier quarters "
        f"({s['validation_quarters'][0]} to {s['validation_quarters'][-1]}), before the test quarters were scored once.\n"
        f"- **The idea we started with:** ranking by the gap between lenders gets "
        f"{_pct(s['methods']['rule_lender_gap']['precision_top5'])} of its top 5% marked down, against "
        f"{_pct(s['methods']['rule_low_value']['precision_top5'])} for lowest value and {_pct(s['base_rate'])} for all."
    )

    w = RESULTS / "watchlist.csv"
    wl = pd.read_csv(w) if w.exists() and w.read_text().strip() else pd.DataFrame()
    if not wl.empty:
        st.markdown(f"**Highest chance of a markdown after {wl.period.iloc[0]}**")
        st.dataframe(
            wl.assign(chance_of_fall=wl.chance_of_fall * 100)[
                [
                    "company",
                    "chance_of_fall",
                    "pct_par",
                    "last_change",
                    "n_lenders",
                    "filing_url",
                ]
            ],
            hide_index=True,
            width="stretch",
            column_config={
                "company": "Company (as lenders name it)",
                "chance_of_fall": st.column_config.NumberColumn(
                    "Chance of a 5-point fall", format="%.0f%%"
                ),
                "pct_par": st.column_config.NumberColumn(
                    "Value now, % of par", format="%.1f"
                ),
                "last_change": st.column_config.NumberColumn(
                    "Change last quarter, points", format="%+.1f"
                ),
                "n_lenders": "Lenders",
                "filing_url": st.column_config.LinkColumn(
                    "Largest lender's filing", display_text="Open filing"
                ),
            },
        )
        k = _load("company_key.json")
        grouping = (
            f"On a checked sample, that key splits {k['companies_split']} of {k['companies']} companies (each borrows "
            f"under another name) and merges {k['other_company_loans_merged']} loan in {k['other_company_loans']}."
            if k
            else "A few companies may be split or merged."
        )
        st.caption(
            "The chance is a model's estimate, not a fact from a filing. Values and changes come from the linked filings. "
            f"Names are lenders' own descriptions, grouped by a simple key. {grouping}"
        )


def show_extraction(e: dict) -> None:
    st.markdown("##### 2. Reading filings: can an agent extract numbers unchecked?")
    rows = []
    for method, label in (
        ("claude", "Claude"),
        ("baseline", "Numbers read by position"),
    ):
        for f, counts in e["results"].get(method, {}).items():
            n = sum(counts.values())
            rows.append(
                {
                    "Method": label,
                    "Field": FIELD_NAMES[f],
                    "Right": f"{counts.get('correct', 0)} of {n}",
                    "Wrong unit": counts.get("wrong unit", 0),
                    "Wrong": counts.get("wrong", 0),
                    "Left blank": counts.get("missing", 0),
                }
            )
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(
        f"Answer key: the values each lender tagged in its own filing. {e['rows_located_in_filing']} loan rows, "
        f"latest quarter. Cost of the Claude run: ${e['usd_spent']:.2f}."
    )
    st.markdown("**The rule we now follow**")
    st.dataframe(
        pd.DataFrame(
            [
                [
                    "A number from a filing",
                    "High: a false alarm to a GP",
                    "Yes: the number must be printed in the source row",
                    "Agent extracts, code checks, unchecked numbers never shown",
                ],
                [
                    "Same company or not",
                    "High",
                    "No: it needs knowledge of the business",
                    "Exact rule, then Claude, unclear pairs to a person",
                ],
                [
                    "Chance of a markdown",
                    "Medium: it orders a reading list",
                    "Only a quarter later",
                    "Shown as an estimate, back-test rerun each quarter by hand",
                ],
                [
                    "Wording of an explanation",
                    "Low",
                    "Yes: code fills every number",
                    "Agent writes the words only",
                ],
            ],
            columns=[
                "Output",
                "Cost of an error",
                "Can code check it?",
                "Who signs it off",
            ],
        ),
        hide_index=True,
        width="stretch",
    )


def show_matching(m: dict) -> None:
    st.markdown("##### 3. Matching: does a learned model beat the rules?")
    rows = [
        {"Method": "Name appears in the row", **m["methods"]["name_hit_rule"]},
        {
            "Method": "Exact-name rule, then Claude as judge (shipped)",
            **m["methods"]["shipped_exact_rule_then_claude_judge"],
        },
        {
            "Method": "Logistic regression, cut-off 0.5",
            **m["methods"]["learned_at_0.5"],
        },
    ]
    df = pd.DataFrame(rows).rename(
        columns={
            "precision": "Precision",
            "recall": "Recall",
            "wrong_pairs": "Wrong pairs",
        }
    )
    st.dataframe(df, hide_index=True, width="stretch")
    lp = m["learned_avg_precision"]
    st.caption(
        f"{m['pairs']:,} pairs, {m['companies']} companies. Folds split by company. Splitting by pair would have "
        f"flattered the learned model: {lp['split_by_pair_leaky']:.2f} against {lp['split_by_company']:.2f} average "
        f"precision. Labels: {m['labels']} A sheet of pairs is ready for a person to label."
    )


def show_lab() -> None:
    s = _load("summary.json")
    if s is None:
        st.info(
            "No lab results saved yet. Run `uv run python -m lab.panel` then `uv run python -m lab.predict`."
        )
        return
    shares = {round(r.get("screen_share", -1), 4) for r in s.get("screens") or []}
    if not s.get("test_quarters") or not {0.02, 0.05} <= shares:
        st.info("The saved lab results are incomplete. Rerun `make lab`.")
        return
    e, m = _load("extraction.json"), _load("matching.json")
    st.markdown("#### Lender Watch Lab: three questions, each tested on public filings")
    for line in answers(s, e, m):
        st.markdown(line)
    st.divider()
    show_prediction(s)
    if e and e["results"].get("claude"):
        st.divider()
        show_extraction(e)
    if m:
        st.divider()
        show_matching(m)
    st.divider()
    st.markdown("##### Limits")
    st.write(
        "- Lenders' values are their own estimates, not market prices.\n"
        "- A company that repays or is written off leaves the data, so it has no label. Both outcomes are missed.\n"
        "- Non-accrual is almost never tagged in the data, so the event is a fall in value only.\n"
        "- No LP has used this. Whether a 5-point fall matters to them is inferred."
    )
