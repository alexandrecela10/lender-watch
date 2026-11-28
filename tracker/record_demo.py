"""Record, or replay, Claude using two MCP servers: the portfolio tracker, then Lender Watch.

Record (calls Anthropic through the Claude Agent SDK, which drives the Claude Code CLI; about $0.10 to $0.40):
    uv run --with claude-agent-sdk python -m tracker.record_demo
Replay the saved run, no network, no key:
    uv run python -m tracker.record_demo --replay

Nobody types during the run. Claude gets one question and only three tools: list_portfolios, get_portfolio and
check_lenders. No built-in tools, no user or project settings. The saved file keeps the question, every tool call
with its input and result, Claude's answer, and the cost. It keeps no key, no environment and no session id.
Lender Watch needs data/holdings_clean.parquet; its first start on a machine builds an index (about 100 seconds).
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORDING = Path(__file__).with_name("recordings") / "check-portfolio.json"
QUESTION = "Check my portfolio Demo Fund I against lender filings for early warnings."
MODEL = "claude-sonnet-5-5"
TOOLS = [
    "mcp__tracker__list_portfolios",
    "mcp__tracker__get_portfolio",
    "mcp__lender-watch__check_lenders",
]


def servers(python: str = sys.executable) -> dict:
    """The same two servers a person adds to Claude Desktop (see tracker/README.md)."""
    return {
        "tracker": {"command": python, "args": ["-m", "tracker.server"]},
        "lender-watch": {"command": python, "args": ["-m", "erm.mcp_server"]},
    }


def result_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(c.get("text", "") for c in content if isinstance(c, dict))
    return json.dumps(content)


async def record(question: str, model: str, budget: float) -> dict:
    from claude_agent_sdk import (
        AssistantMessage,
        ClaudeAgentOptions,
        ResultMessage,
        TextBlock,
        ToolResultBlock,
        ToolUseBlock,
        UserMessage,
        query,
    )

    options = ClaudeAgentOptions(
        tools=[],  # no built-in tools: only the two servers
        allowed_tools=TOOLS,
        mcp_servers=servers(),
        strict_mcp_config=True,
        setting_sources=[],
        # The CLI's own memory of past sessions still loads without this, and changes the answer's style.
        env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"},
        permission_mode="dontAsk",
        model=model,
        max_turns=8,
        max_budget_usd=budget,
        cwd=str(ROOT),
    )
    steps: list[dict] = []
    names: dict[str, str] = {}
    summary: dict = {}
    async for msg in query(prompt=question, options=options):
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
            summary = {
                "outcome": msg.subtype,
                "turns": msg.num_turns,
                "cost_usd": msg.total_cost_usd,
                "duration_s": round(msg.duration_ms / 1000, 1),
            }
    return {
        "recorded_at": dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "how": "Claude Agent SDK, no person in the loop. Replay: uv run python -m tracker.record_demo --replay",
        "model": model,
        "question": question,
        "servers": {k: " ".join(["python", *v["args"]]) for k, v in servers().items()},
        "allowed_tools": TOOLS,
        "steps": steps,
        **summary,
    }


def replay(rec: dict, width: int = 600) -> str:
    """The saved run as a person would read it. Long tool results are cut to `width` characters."""
    out = [f"Question: {rec['question']}", ""]
    for s in rec["steps"]:
        if s["type"] == "tool_call":
            out.append(f"-> {s['tool']} {json.dumps(s['input'])}")
        elif s["type"] == "tool_result":
            text = s["text"] if len(s["text"]) <= width else s["text"][:width] + " ..."
            out.append(f"<- {s['tool']}{' (error)' if s['is_error'] else ''}: {text}")
        else:
            out.append(f"Claude: {s['text']}")
        out.append("")
    out.append(
        f"{rec.get('outcome')}, {rec.get('turns')} turns, ${rec.get('cost_usd') or 0:.2f}"
    )
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--replay", action="store_true", help="print the saved run")
    ap.add_argument("--question", default=QUESTION)
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--budget", type=float, default=1.0, help="stop above this, USD")
    ap.add_argument("--out", type=Path, default=RECORDING)
    a = ap.parse_args()
    if a.replay:
        print(replay(json.loads(a.out.read_text())))
        return
    rec = asyncio.run(record(a.question, a.model, a.budget))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(rec, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote {a.out}: {len(rec['steps'])} steps")


if __name__ == "__main__":
    main()
