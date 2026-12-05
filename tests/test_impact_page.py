"""Milestone M3: the one-page view says the same as the report, loads nothing from outside, and labels demo data."""

from __future__ import annotations

import re

from eval import impact, impact_page

QUALITY = {"precision": 1.0, "recall": 0.936, "pairs": 1028}
COUNTS = dict.fromkeys(impact.QUERIES, 0)


def data(shown: str, minutes: float | None = None, **counts) -> dict:
    groups = {g: dict(COUNTS) for g in (impact.REAL, impact.BUILDER, impact.DEMO)}
    groups[shown] |= counts
    return {
        "made_on": "2026-12-04",
        "groups": groups,
        "shown": shown,
        "minutes": minutes,
        "real_since": "2026-12-01" if shown == impact.REAL else None,
        "hours": impact.hours_saved(counts["flags_with_verdict"], minutes),
        "trend": [
            {
                "at": "2026-11-07T20:20:14Z",
                "judged": judged,
                "review_share": 0.5,
                "cost_per_100": cost,
                "grp": impact.BUILDER,
            }
            for judged, cost in ((False, 0.0), (True, 1.823), (True, None))
        ],
        "quality": QUALITY,
    }


FLAGS = {
    "runs": 5,
    "flags_shown": 4,
    "flags_looked_at": 3,
    "flags_with_verdict": 2,
    "decisions_changed": 1,
    "confirmed": 1,
}


def test_demo_data_is_labelled_and_never_headlined_as_use():
    page = impact_page.render(data(impact.DEMO, **FLAGS))
    assert "Demo data. In sections marked (demo), a script made the clicks" in page
    assert "<h1>Nobody uses Lender Watch yet</h1>" in page
    assert "What happens to each flag (demo)" in page
    assert "the result is not a saving" in page


def test_real_use_has_no_demo_label():
    page = impact_page.render(data(impact.REAL, **FLAGS))
    assert "<h1>People gave a verdict on 2 of 4 flags</h1>" in page
    assert "emo data" not in page and "(demo)" not in page


def test_the_funnel_shows_each_count_to_scale():
    page = impact_page.render(data(impact.DEMO, **FLAGS))
    assert re.findall(r"width:([\d.]+%)\"></div></div><b>(\d+)</b>", page) == [
        ("100.0%", "4"),
        ("75.0%", "3"),
        ("50.0%", "2"),
        ("25.0%", "1"),
    ]


def test_the_assumption_is_always_on_screen():
    empty = impact_page.render(data(impact.DEMO, **FLAGS))
    assert "Not calculated" in empty and "Assumption, unobserved." in empty
    filled = impact_page.render(data(impact.REAL, 30.0, **FLAGS))
    assert 'value="30"' in filled and "1.0 hours" in filled
    assert "Assumption, unobserved." in filled
    based = data(impact.DEMO, 15.0, **FLAGS) | {"minutes_basis": "Nobody has timed it."}
    assert "15 minutes: Nobody has timed it. Type your own" in impact_page.render(based)


def test_cost_says_when_there_was_no_judge_or_no_price():
    page = impact_page.render(data(impact.DEMO, **FLAGS))
    assert re.findall(r">(no AI used|\$[\d.]+|unknown)</td>", page) == [
        "no AI used",
        "$1.82",
        "unknown",
    ]


def test_the_page_loads_nothing_from_outside():
    page = impact_page.render(data(impact.DEMO, **FLAGS))
    assert not re.search(r"https?://|<link|<img|src=|@import|url\(", page)


def test_an_empty_funnel_still_renders():
    page = impact_page.render(data(impact.DEMO, flags_with_verdict=0))
    assert page.count("width:0.0%") == 4
