"""The check_lenders answer Claude reads: a ranked table first, then the rows, with no number made up on the way.

Runs on a small hand-made result, so no engine and no outside call.
"""

import re

from erm import lender_tools

URL = "https://www.sec.gov/Archives/edgar/data/1/{}.htm"


def row(name, flag, value, change, to_confirm=0, url=None, result="Found"):
    return {
        "name": name,
        "result": result,
        "flag": flag,
        "value_pct": value,
        "change": change,
        "filing_url": url if url is not None else (URL.format(name) if value else None),
        "to_confirm": [
            {"mention_key": f"k{i}", "filing_url": URL.format(f"{name}-c{i}")}
            for i in range(to_confirm)
        ],
        "loans": [],
        "as_of": "2026-06-30",
    }


RESULT = {
    "rows": [
        row("Calm Co", "Not flagged", 98.7, None, to_confirm=1),
        row("Sinking Co", "Flagged", 78.0, -11.3),
        row("Nobody Co", "", None, None, result="No public lender found"),
        row("Open Co", "", None, None, to_confirm=1, result="Matches to confirm"),
        row("Wobbly Co", "Worth a look", 98.3, -0.4),
        row("Pipe | Co", "Flagged", 86.2, -3.1),
    ],
    "counts": {"names": 6, "flagged": 2, "to_confirm": 2, "no_source_found": 1},
    "as_of": "2026-06-30",
    "compared_with": "2026-03-31",
}


def table_rows(text):
    return [line for line in text.splitlines() if re.match(r"^\| \d+ \|", line)]


def test_worst_first():
    names = [r.split(" | ")[1] for r in table_rows(lender_tools.summary(RESULT))]
    assert names == [
        "Sinking Co",
        "Pipe / Co",
        "Wobbly Co",
        "Calm Co",
        "Open Co",
        "Nobody Co",
    ]


def test_first_line_states_quarter_and_counts():
    first = lender_tools.summary(RESULT).splitlines()[0]
    assert "2026-06-30" in first and "2026-03-31" in first
    assert "6 names: 2 flagged, 2 matches to confirm, 1 with no lender data" in first


def test_every_number_is_copied_from_the_rows():
    """Each value and change in the table appears in the result as it is. The summary only formats."""
    allowed = {str(r[k]) for r in RESULT["rows"] for k in ("value_pct", "change")}
    for line in table_rows(lender_tools.summary(RESULT)):
        cells = line.split(" | ")
        value, change = cells[3], cells[4]
        if value:
            assert value.rstrip("%") in allowed
        if change.endswith(" pts"):
            assert str(float(change[:-4])) in allowed


def test_every_value_sits_beside_a_filing_link():
    for line in table_rows(lender_tools.summary(RESULT)):
        cells = line.strip("| ").split(" | ")
        if cells[3]:
            assert cells[7].startswith("https://www.sec.gov/")
    open_row = next(
        r for r in table_rows(lender_tools.summary(RESULT)) if "Open Co" in r
    )
    assert URL.format("Open Co-c0") in open_row  # a name to confirm links its filing


def test_no_earlier_quarter_says_so():
    calm = next(r for r in table_rows(lender_tools.summary(RESULT)) if "Calm Co" in r)
    assert "no earlier quarter" in calm


def test_claude_reads_the_summary_first_and_gets_the_rows_unchanged():
    out = lender_tools.result_for_claude(RESULT)
    assert out.content[0].text == lender_tools.summary(RESULT)
    assert '"rows"' in out.content[1].text
    data = out.structured_content
    assert list(data)[:3] == ["summary", "ranked", "rows"]
    assert data["summary"] == lender_tools.summary(RESULT).splitlines()
    assert data["rows"] is RESULT["rows"] and data["counts"] is RESULT["counts"]


def test_structured_content_alone_carries_notice_and_order():
    """Claude Code shows the model only the structured content, so nothing may live only in the text blocks."""
    data = lender_tools.result_for_claude(
        RESULT, notice="Leaves your computer."
    ).structured_content
    assert list(data)[:3] == ["notice", "summary", "ranked"]
    assert data["notice"] == "Leaves your computer."
    assert [RESULT["rows"][i]["name"] for i in data["ranked"]][:2] == [
        "Sinking Co",
        "Pipe | Co",
    ]
