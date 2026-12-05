"""Record, or replay, the whole early-warning loop with Claude and two MCP servers.

Turn 1: "what changed at Demo Fund III?" Claude reads the portfolio from the tracker, then asks Lender Watch what
changed since last quarter. Lender Watch routes each alert under the review policy, and Claude as judge (a separate
call inside Lender Watch) settles the small position.
Turn 2: a scripted analyst gives a verdict on one alert. Claude records it with mark_alert.

Record (Claude Agent SDK; about $0.05 for Claude plus a few cents of judge calls):
    uv run --with claude-agent-sdk python -m tracker.record_loop --env-file /path/to/.env --data /path/to/data
Replay the saved run, no network, no key:
    uv run python -m tracker.record_loop --replay

The turn-2 verdict is scripted and says so. Lender Watch runs with its own copy of the saved answers in a temporary
folder (LW_STATE_DIR), so the scripted verdict never reaches a real store or the golden set. The saved file keeps no
key, no environment and no session id.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from tracker.record_demo import ROOT, result_text

RECORDING = Path(__file__).with_name("recordings") / "early-warning-loop.json"
MODEL = "claude-sonnet-5-5"
FIRST = "What changed at the companies in my portfolio Demo Fund III since last quarter? I want the early warnings."
SECOND = (
    "Mark the Anaplan alert as not stressed: the lower value comes from one lender's amended term loan, "
    "not from trouble at the company. (This is a scripted demo verdict, not a real analyst's.)"
)
TURNS = [FIRST, SECOND]
TOOLS = [
    "mcp__tracker__list_portfolios",
    "mcp__tracker__get_portfolio",
    "mcp__lender-watch__check_lenders",
    "mcp__lender-watch__what_changed",
    "mcp__lender-watch__mark_alert",
]


def servers(state: str, holdings: str, python: str = sys.executable) -> dict:
    lw_env = {"LW_STATE_DIR": state, "LW_HOLDINGS": holdings, "LW_ALERT_JUDGE": "1"}
    if os.environ.get("ANTHROPIC_API_KEY"):
        lw_env["ANTHROPIC_API_KEY"] = os.environ[
            "ANTHROPIC_API_KEY"
        ]  # for the judge; never saved
    return {
        "tracker": {"command": python, "args": ["-m", "tracker.server"]},
        "lender-watch": {
            "command": python,
            "args": ["-m", "erm.mcp_server"],
            "env": lw_env,
        },
    }


async def record(model: str, budget: float, data: Path) -> dict:
    from claude_agent_sdk import (
        AssistantMessage,
        ClaudeAgentOptions,
        ClaudeSDKClient,
        ResultMessage,
        TextBlock,
        ToolResultBlock,
        ToolUseBlock,
        UserMessage,
    )

    state = Path(tempfile.mkdtemp(prefix="lw-demo-"))
    shutil.copy(data / "decisions.sqlite", state / "decisions.sqlite")
    options = ClaudeAgentOptions(
        tools=[],
        allowed_tools=TOOLS,
        mcp_servers=servers(str(state), str(data / "holdings_clean.parquet")),
        strict_mcp_config=True,
        setting_sources=[],
        env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"},
        permission_mode="dontAsk",
        model=model,
        max_turns=12,
        max_budget_usd=budget,
        cwd=str(ROOT),
    )
    steps: list[dict] = []
    names: dict[str, str] = {}
    totals = {"cost_usd": 0.0, "turns": 0, "duration_s": 0.0}
    outcome = None
    async with ClaudeSDKClient(options=options) as client:
        for question in TURNS:
            steps.append({"type": "user", "text": question})
            await client.query(question)
            async for msg in client.receive_response():
                if isinstance(msg, AssistantMessage):
                    for b in msg.content:
                        if isinstance(b, TextBlock) and b.text.strip():
                            steps.append({"type": "text", "text": b.text})
                        elif isinstance(b, ToolUseBlock):
                            names[b.id] = b.name
                            steps.append(
                                {"type": "tool_call", "tool": b.name, "input": b.input}
                            )
                elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
                    for b in msg.content:
                        if isinstance(b, ToolResultBlock):
                            steps.append(
                                {
                                    "type": "tool_result",
                                    "tool": names.get(b.tool_use_id, "unknown"),
                                    "is_error": bool(b.is_error),
                                    "text": result_text(b.content),
                                }
                            )
                elif isinstance(msg, ResultMessage):
                    outcome = msg.subtype
                    totals["turns"] += msg.num_turns
                    totals["cost_usd"] = msg.total_cost_usd or totals["cost_usd"]
                    totals["duration_s"] += round(msg.duration_ms / 1000, 1)
    marks = _marks(state)
    shutil.rmtree(state, ignore_errors=True)
    return {
        "recorded_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "how": "Claude Agent SDK, two turns, the second a scripted verdict. "
        "Replay: uv run python -m tracker.record_loop --replay",
        "model": model,
        "turns_asked": TURNS,
        "question": TURNS[0],
        "servers": {
            "tracker": "python -m tracker.server",
            "lender-watch": "python -m erm.mcp_server",
        },
        "allowed_tools": TOOLS,
        "steps": steps,
        "marks_saved": marks,
        "outcome": outcome,
        **totals,
        "cost_note": "Claude's turns only; the judge's own calls inside Lender Watch are extra (a few cents).",
    }


def _marks(state: Path) -> list[dict]:
    """The marks the run saved in its temporary store: who decided what, by alert id. No names."""
    from erm.store import Store

    return [
        {"alert_id": m.alert_id, "verdict": m.verdict, "decided_by": m.decided_by}
        for m in Store(state / "decisions.sqlite").marks("local")
    ]


def replay_loop(rec: dict, width: int = 900) -> str:
    """The saved run in order: each of your turns, then Claude's tool calls and answers."""
    out = []
    for s in rec["steps"]:
        if s["type"] == "user":
            out.append(f"You: {s['text']}")
        elif s["type"] == "tool_call":
            out.append(f"-> {s['tool']} {json.dumps(s['input'])}")
        elif s["type"] == "tool_result":
            text = s["text"] if len(s["text"]) <= width else s["text"][:width] + " ..."
            out.append(f"<- {s['tool']}{' (error)' if s['is_error'] else ''}: {text}")
        else:
            out.append(f"Claude: {s['text']}")
        out.append("")
    out.append("Marks saved in the demo's own store:")
    out += [
        f"  {m['alert_id']}: {m['verdict']} by {m['decided_by']}"
        for m in rec.get("marks_saved", [])
    ]
    out.append(
        f"{rec.get('outcome')}, {rec.get('turns')} turns, ${rec.get('cost_usd') or 0:.2f} as the SDK reports it"
    )
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--replay", action="store_true")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--budget", type=float, default=2.0, help="stop above this, USD")
    ap.add_argument(
        "--data",
        type=Path,
        default=ROOT / "data",
        help="folder with holdings_clean.parquet",
    )
    ap.add_argument(
        "--env-file",
        type=Path,
        default=None,
        help=".env with the key, read but never printed",
    )
    ap.add_argument("--out", type=Path, default=RECORDING)
    a = ap.parse_args()
    if a.replay:
        print(replay_loop(json.loads(a.out.read_text())))
        return
    if a.env_file:
        from dotenv import load_dotenv

        load_dotenv(a.env_file)
    rec = asyncio.run(record(a.model, a.budget, a.data))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {a.out}: {len(rec['steps'])} steps, ${rec['cost_usd']:.2f}")


if __name__ == "__main__":
    main()
