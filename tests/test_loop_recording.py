"""The saved end-to-end loop run (tracker/recordings/early-warning-loop.json): the order of calls, the person's turn
before any mark, only the allowed tools, and nothing secret in the file."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tracker import record_loop

ROOT = Path(__file__).resolve().parents[1]
REC = json.loads(record_loop.RECORDING.read_text())


def _calls() -> list[str]:
    return [s["tool"] for s in REC["steps"] if s["type"] == "tool_call"]


def test_claude_reads_the_tracker_then_asks_what_changed():
    calls = _calls()
    assert calls.index("mcp__tracker__get_portfolio") < calls.index(
        "mcp__lender-watch__what_changed"
    )
    sent = next(
        s
        for s in REC["steps"]
        if s["type"] == "tool_call" and s["tool"].endswith("what_changed")
    )
    assert len(sent["input"]["companies"]) == 6  # the whole list in one call
    assert all("investment_size_usd_m" in c for c in sent["input"]["companies"])


def test_a_mark_comes_only_after_the_person_says_it():
    users = [i for i, s in enumerate(REC["steps"]) if s["type"] == "user"]
    marks = [
        i
        for i, s in enumerate(REC["steps"])
        if s["type"] == "tool_call" and s["tool"].endswith("mark_alert")
    ]
    assert len(users) == 2 and marks and all(m > users[1] for m in marks)
    assert "scripted demo verdict" in REC["steps"][users[1]]["text"]


def test_judge_decided_the_small_position_and_the_person_overrode_it():
    by = {(m["verdict"], m["decided_by"]) for m in REC["marks_saved"]}
    assert ("early_warning", "judge") in by and ("not_stressed", "person") in by
    assert len({m["alert_id"] for m in REC["marks_saved"]}) == 1


def test_only_allowed_tools_and_no_errors():
    assert set(_calls()) <= set(record_loop.TOOLS)
    assert not any(
        s.get("is_error") for s in REC["steps"] if s["type"] == "tool_result"
    )
    assert REC["outcome"] == "success"


def test_every_change_claude_reports_carries_a_filing_link():
    result = next(
        s
        for s in REC["steps"]
        if s["type"] == "tool_result" and s["tool"].endswith("what_changed")
    )
    assert "https://www.sec.gov/" in result["text"]


def test_no_key_and_no_local_paths_in_the_recording():
    text = record_loop.RECORDING.read_text()
    assert (
        "/Users/" not in text
        and "ANTHROPIC_API_KEY" not in text
        and "sk-ant" not in text
    )
    # The repo's key scan reads a diff on stdin: feed every line as if added, as the pre-commit hook does.
    as_diff = "".join(f"+{line}\n" for line in text.splitlines())
    scan = subprocess.run(
        ["bash", str(ROOT / "scripts/scan-secrets.sh")],
        input=as_diff,
        capture_output=True,
        text=True,
        check=True,
    )
    assert scan.stdout.strip() == "0"


def test_replay_needs_no_network():
    text = record_loop.replay_loop(REC)
    assert text.startswith("You: ") and "Marks saved in the demo's own store:" in text
