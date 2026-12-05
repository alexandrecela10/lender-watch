"""Extraction scored against the filer's own XBRL tags.

Run: uv run python -m lab.extract --rows 60 [--live]

For each sampled loan, find its row in the filing's schedule (HTML), give Claude the table's header and that row,
and ask for principal, cost and fair value in US dollars. The tagged values in SEC's data set are the answer key.
A naive baseline reads the row's numbers by position. Without --live, only the baseline runs, nothing is sent and nothing is saved.
With --live, writes lab/results/extraction.json (counts only, no company names).
"""

from __future__ import annotations

import argparse
import html
import json
import re
from pathlib import Path

import pandas as pd

from eval.verify_flags import fetch, forms

FIELDS = ["principal", "cost", "fair_value"]
COST_CAP_USD = 1.0
SEED = 11
OUT = Path("lab/results")

SYSTEM = """You read one row of a lender's schedule of investments and return its numbers.
Return principal (par or outstanding amount), cost (amortized cost) and fair value, each in whole US dollars.
Apply the table's unit: if amounts are "in thousands", multiply by 1,000. Use null when a value isn't in the row.
Copy numbers; never estimate. Also say which unit you applied."""

OUTPUT_CONFIG = {
    "effort": "low",
    "format": {
        "type": "json_schema",
        "schema": {
            "type": "object",
            "properties": {
                "principal": {"type": ["number", "null"]},
                "cost": {"type": ["number", "null"]},
                "fair_value": {"type": ["number", "null"]},
                "unit": {
                    "type": "string",
                    "enum": ["dollars", "thousands", "millions", "unclear"],
                },
            },
            "required": ["principal", "cost", "fair_value", "unit"],
            "additionalProperties": False,
        },
    },
}

_TR = re.compile(r"<tr\b.*?</tr>", re.S | re.I)
_TABLE = re.compile(r"<table\b.*?</table>", re.S | re.I)
_NUM = re.compile(r"\(?\$?\s?\d[\d,]*(?:\.\d+)?\)?")


def text_of(fragment: str) -> str:
    fragment = re.sub(r"<ix:header>.*?</ix:header>", " ", fragment, flags=re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def find_row(doc: str, word: str, fair_value: float) -> dict | None:
    """The table row that names the borrower and prints its fair value, with the table's header and nearby unit note."""
    printed = forms(fair_value)
    for t in _TABLE.finditer(doc):
        rows = _TR.findall(t.group(0))
        for i, r in enumerate(rows):
            txt = text_of(r)
            if word.lower() in txt.lower() and any(
                re.search(rf"(?<![\d,.]){re.escape(p)}(?![\d,]|\.\d)", txt)
                for p in printed
            ):
                header = " / ".join(text_of(h) for h in rows[:3])
                before = text_of(doc[max(0, t.start() - 4000) : t.start()])[-400:]
                return {"row": txt, "header": header, "context": before}
    return None


def is_printed(value, row: str) -> bool:
    """The check that lets an agent's number be shown: it must appear, as a whole number, in the source row."""
    if value is None or pd.isna(value):
        return False
    return any(
        re.search(rf"(?<![\d,.]){re.escape(f)}(?![\d,]|\.\d)", row)
        for f in forms(float(value))
    )


def numbers(row: str) -> list[float]:
    out = []
    for m in _NUM.findall(row):
        s = m.strip("()$ ").replace(",", "")
        try:
            out.append(float(s))
        except ValueError:
            continue
    return [n for n in out if n >= 100]  # drops rates, years and footnote marks


def baseline(row: str, scale: float) -> dict:
    """Naive: the last three large numbers are principal, cost and fair value, in that order."""
    n = numbers(row)[-3:]
    vals = [None] * (3 - len(n)) + [v * scale for v in n]
    return dict(zip(FIELDS, vals))


def guess_scale(context: str, header: str) -> float:
    s = f"{context} {header}".lower()
    return 1000.0 if "thousand" in s else 1e6 if "million" in s else 1.0


def grade(got, truth) -> str:
    if got is None or pd.isna(got):
        return "missing"
    if truth == 0:
        return "correct" if abs(got) < 1 else "wrong"
    r = got / truth
    if abs(r - 1) <= 0.005:
        return "correct"
    if any(abs(r - k) <= 0.005 * k for k in (1000, 0.001, 1e6, 1e-6)):
        return "wrong unit"
    return "wrong"


def sample(loans: pd.DataFrame, n: int) -> pd.DataFrame:
    latest = loans[loans.period == loans.period.max()]
    latest = latest[
        latest.principal.notna() & latest.cost.notna() & latest.fair_value.notna()
    ]
    filers = (
        latest.drop_duplicates("cik")
        .sample(min(12, latest.cik.nunique()), random_state=SEED)
        .cik
    )
    pool = latest[latest.cik.isin(filers)]
    return pool.groupby("cik", group_keys=False).apply(
        lambda d: d.sample(min(len(d), max(1, n // len(filers))), random_state=SEED)
    )


def ask(client, found: dict) -> tuple[dict, float]:
    from erm.match.judge import MODEL, cost_usd

    msg = client.messages.create(
        model=MODEL,
        max_tokens=400,
        system=SYSTEM,
        output_config=OUTPUT_CONFIG,
        messages=[
            {
                "role": "user",
                "content": f"<before_table>{found['context']}</before_table>\n<header>{found['header']}</header>\n<row>{found['row']}</row>",
            }
        ],
    )
    text = next((b.text for b in msg.content if b.type == "text"), "{}")
    try:
        out = json.loads(text)
    except ValueError:
        out = dict.fromkeys(FIELDS)
    return out, cost_usd(MODEL, msg.usage) or 0.05


def run(loans: pd.DataFrame, n: int, live: bool) -> dict:
    client = None
    if live:
        from erm.api import default_client

        client = default_client()
        if client is None:
            raise SystemExit("No ANTHROPIC_API_KEY in .env")
    grades = {"baseline": {f: [] for f in FIELDS}, "claude": {f: [] for f in FIELDS}}
    located, spent = 0, 0.0
    detail = []
    checks = {"passed_and_right": 0, "passed_but_wrong": 0, "blocked": 0}
    for r in sample(loans, n).itertuples():
        word = max(r.company.split(), key=len)
        try:
            found = find_row(fetch(r.inlineurl), word, r.fair_value)
        except (
            OSError,
            ValueError,
        ):  # a filing that won't download is counted as not located
            found = None
        if not found:
            continue
        located += 1
        b = baseline(found["row"], guess_scale(found["context"], found["header"]))
        for f in FIELDS:
            grades["baseline"][f].append(grade(b[f], getattr(r, f)))
        if client and spent < COST_CAP_USD:
            c, usd = ask(client, found)
            spent += usd
            for f in FIELDS:
                g = grade(c.get(f), getattr(r, f))
                grades["claude"][f].append(g)
                if not is_printed(c.get(f), found["row"]):
                    checks["blocked"] += 1
                else:
                    checks[
                        "passed_and_right" if g == "correct" else "passed_but_wrong"
                    ] += 1
            detail.append(
                {
                    "row": found["row"][:300],
                    "unit": c.get("unit"),
                    **{f"tag_{f}": getattr(r, f) for f in FIELDS},
                    **{f"claude_{f}": c.get(f) for f in FIELDS},
                }
            )
    summary = {
        "answer_key": "Values the filer tagged in XBRL (SEC BDC data set), same filing and row",
        "rows_sampled": n,
        "rows_located_in_filing": located,
        "usd_spent": round(spent, 3),
        "printed_check_on_claude_values": checks,
        "results": {
            m: {
                f: pd.Series(g).value_counts().to_dict() for f, g in fields.items() if g
            }
            for m, fields in grades.items()
        },
    }
    if detail:  # rows hold company names: local only, under data/lab/
        Path("data/lab").mkdir(parents=True, exist_ok=True)
        pd.DataFrame(detail).to_csv("data/lab/extraction_rows.csv", index=False)
    if live:  # a dry run must not overwrite the saved Claude results the app shows
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "extraction.json").write_text(json.dumps(summary, indent=1))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--loans", default="data/lab/loans.parquet")
    ap.add_argument("--rows", type=int, default=60)
    ap.add_argument("--live", action="store_true")
    a = ap.parse_args()
    print(json.dumps(run(pd.read_parquet(a.loans), a.rows, a.live), indent=1))


if __name__ == "__main__":
    main()
