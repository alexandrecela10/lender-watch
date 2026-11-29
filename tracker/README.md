# Portfolio tracker (stand-in)

A stand-in for the system a firm uses to track what it owns, so an assistant can fetch a portfolio instead of you pasting names. It is its own small MCP server. It holds two portfolios of public company names. **Investment sizes are synthetic**: made up for the demo, not anyone's real position. Every answer says so.

The engine in `erm/` never reads this folder. The assistant reads a portfolio here, then hands the list to Lender Watch.

| Tool | Input | Returns |
|---|---|---|
| `list_portfolios` | nothing | id, name and number of companies for each portfolio. No company names. |
| `get_portfolio` | `portfolio_id` (`demo-fund-i` or `demo-fund-ii`) | one item per company: `name`, `sponsor`, `sector`, `investment_size_usd_m` (synthetic), plus `synthetic_fields` and `note` |

`demo-fund-i` is `data/demo/sample_list.csv`. `demo-fund-ii` is six public sponsor-backed software companies that appear in BDC filings. `demo-fund-iii` has the same names as Fund I plus Proofpoint, with a small Anaplan position, for the end-to-end loop demo (`docs/demo-early-warning-loop.md`). Data: `tracker/portfolios.json`.

## Run it

```bash
uv run python -m tracker.server
```

It prints nothing and waits: it talks MCP over stdin and stops when stdin closes. Logs go to stderr with portfolio ids and counts, never company names.

## Connect both servers in Claude Desktop

1. Lender Watch needs `data/holdings_clean.parquet` in the repo you point to. Its first check on a machine builds a search index (about 100 seconds) and saves it to `data/index.pkl`. Later starts take seconds.
2. In Claude Desktop, open Settings, then Developer, then Edit Config. This opens `~/Library/Application Support/Claude/claude_desktop_config.json` on a Mac.
3. Add both servers. Replace `/path/to/EntityReconciliationMachine` with the repo's full path, and `uv` with the output of `which uv` if Claude Desktop can't find it.

```json
{
  "mcpServers": {
    "portfolio-tracker": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/EntityReconciliationMachine", "python", "-m", "tracker.server"]
    },
    "lender-watch": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/EntityReconciliationMachine", "python", "-m", "erm.mcp_server"]
    }
  }
}
```

4. Quit Claude Desktop fully and open it again. The tools menu in a new chat should list `list_portfolios`, `get_portfolio`, `check_lenders`, `confirm_match`, `check_lenders_in_file`, `what_changed`, `mark_alert`, and the prototype's four tools (`get_measure`, `read_letter`, `confirm_event`, `explain_change`).
5. Ask: "Check my portfolio Demo Fund I against lender filings for early warnings." Claude should call `get_portfolio`, then `check_lenders` once with all six names. You paste nothing.

No key is needed for either server. Lender Watch only calls Anthropic when you set `ERM_USE_JUDGE=1` in its `env`.

If a server doesn't appear, the logs are in `~/Library/Logs/Claude/mcp-server-portfolio-tracker.log` and `mcp-server-lender-watch.log`.

## The recorded run

`tracker/recordings/check-portfolio.json` is one run of that question through the Claude Agent SDK, with no person in the loop. Replay it with no network and no key:

```bash
uv run python -m tracker.record_demo --replay
```

Record it again (calls Anthropic, about $0.10 to $0.40, needs the Claude Code CLI signed in):

```bash
uv run --with claude-agent-sdk python -m tracker.record_demo
```
