"""The filmed replay (tracker/film_loop.py) shows only what the recording holds, and says it is a replay."""

from __future__ import annotations

import json

import pytest

from tracker import film_loop
from tracker.record_loop import RECORDING

REC = json.loads(RECORDING.read_text())


def test_page_says_replay_and_what_is_made_up():
    pytest.importorskip("markdown")
    html = film_loop.page(REC)
    assert "Replay" in html and REC["recorded_at"][:10] in html
    assert "made up for the demo" in html


def test_page_shows_every_answer_and_tool_call_from_the_recording():
    pytest.importorskip("markdown")
    html = film_loop.page(REC)
    calls = [s for s in REC["steps"] if s["type"] == "tool_call"]
    assert html.count('data-type="tool"') == len(calls)
    assert html.count('data-type="text"') == sum(
        s["type"] == "text" for s in REC["steps"]
    )
    assert "<table>" in html and "https://www.sec.gov/" in html


def test_tool_labels_and_summaries_carry_no_company_list():
    assert (
        film_loop._tool_label("mcp__lender-watch__what_changed")
        == "Lender Watch · what_changed"
    )
    step = {"input": {"companies": [{"name": "A"}, {"name": "B"}], "list_id": "f"}}
    assert film_loop._summary(step).startswith("2 companies")
