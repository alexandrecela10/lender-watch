"""The saved run of Claude using both servers: it fetched the list itself, sent it whole, and holds no secrets."""

from __future__ import annotations

import json
import re
import subprocess

from tracker import record_demo, server

ROOT = record_demo.ROOT
REC = json.loads(record_demo.RECORDING.read_text())
CALLS = [s for s in REC["steps"] if s["type"] == "tool_call"]


def test_the_run_finished_without_a_person():
    assert REC["outcome"] == "success"
    assert REC["question"] == record_demo.QUESTION
    assert not any(s.get("is_error") for s in REC["steps"])


def test_tracker_first_then_one_check_with_the_whole_list():
    tools = [c["tool"] for c in CALLS]
    first_check = tools.index("mcp__lender-watch__check_lenders")
    assert "mcp__tracker__get_portfolio" in tools[:first_check]
    assert tools.count("mcp__lender-watch__check_lenders") == 1
    sent = [c["name"] for c in CALLS[first_check]["input"]["companies"]]
    expected = [c["name"] for c in server.get_portfolio("demo-fund-i")["companies"]]
    assert sorted(sent) == sorted(expected)


def test_only_the_three_allowed_tools_were_called():
    assert {c["tool"] for c in CALLS} <= set(record_demo.TOOLS)


def test_no_secrets_or_local_paths_in_any_recording():
    files = sorted(record_demo.RECORDING.parent.glob("*.json"))
    # the fetched run and the pasted run of lesson note 04, and the end-to-end loop (tracker/record_loop.py)
    assert len(files) == 3
    for f in files:
        text = f.read_text()
        # The repo's own key scan (the one the pre-commit hook runs), fed every line as if added.
        as_diff = "".join(f"+{line}\n" for line in text.splitlines())
        scan = subprocess.run(
            ["bash", str(ROOT / "scripts/scan-secrets.sh")],
            input=as_diff,
            capture_output=True,
            text=True,
            check=True,
        )
        assert scan.stdout.strip() == "0"
        assert not re.search(r"Bearer |session_id", text, re.I)
        assert "/Users/" not in text and "\\Users\\" not in text


def test_pasted_run_called_no_tracker_tool():
    pasted = json.loads(
        (record_demo.RECORDING.parent / "check-pasted.json").read_text()
    )
    tools = [s["tool"] for s in pasted["steps"] if s["type"] == "tool_call"]
    assert tools == ["mcp__lender-watch__check_lenders"]


def test_replay_needs_no_network():
    out = record_demo.replay(REC)
    assert out.startswith(f"Question: {record_demo.QUESTION}")
    assert "-> mcp__tracker__get_portfolio" in out
    assert "-> mcp__lender-watch__check_lenders" in out
