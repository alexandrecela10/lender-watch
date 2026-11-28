# 03. Structured output and MCP Apps: a table, not paragraphs

Stream A, step 2. Date: 2026-11-28. Data: the public sample, `data/demo/sample_list.csv`.

## The idea in everyday words

A tool's answer can carry three things at once:

- **Text** (`content`). What Claude reads, and what any client can show.
- **Structured content** (`structuredContent`). The same answer as data, for code to read. Lender Watch's rows live here, unchanged, after the ranked table and order.
- **A page** (MCP Apps). The tool says "show this answer with my page" by pointing at a `ui://` address. A client that supports it loads the page in a sealed frame inside the chat and passes it the answer. A client that doesn't support it reads the text instead.

The page is a viewer, not a calculator. It lays out the rows the engine returned, in the order the engine chose (`ranked`, a list of row positions in the structured content). It makes no network call, so it can't fetch or change a number.

Example: KnowBe4 at 78.0%, down 11.3 points, with its filing link. In Claude Desktop the analyst sees that as row 1 of a table. Had the client not supported MCP Apps, the analyst would see the same row as row 1 of the text table from lesson 02, not a paragraph Claude wrote.

## Does Claude Desktop show it today? (checked 2026-11-28)

Yes, with one open bug.

| Fact | Source |
|---|---|
| The MCP Apps extension (`io.modelcontextprotocol/ui`) is stable, version 2026-01-26 | github.com/modelcontextprotocol/ext-apps, `specification/2026-01-26/apps.mdx` |
| Claude and Claude Desktop are listed as supporting clients | modelcontextprotocol.io/extensions/apps/overview |
| Launched 2026-01-26 on web, desktop and mobile, all plans | claude.com/blog/interactive-tools-in-claude; support.claude.com article 13454812 |
| Local servers in `claude_desktop_config.json` work; Anthropic's own example runs one with `npx` | claude.com/docs/connectors/building/mcp-apps/getting-started |
| Desktop asks once before showing a server's page ("Allow once" or "Always allow") | same page |
| A connector added by URL is called from Anthropic's servers, so `localhost` can't be reached | claude.com/docs/connectors/building/mcp-apps/quickstart |
| Claude Code calls the tool as text and doesn't render the page | same page |
| Team and Enterprise owners can turn the pages off | support.claude.com article 13454812 |
| All outside addresses are blocked unless the page declares them | claude.com/docs/connectors/building/mcp-apps/design-guidelines |
| Open bug: on some machines the tool runs and no page appears (open since 2026-05-27, reports up to 2026-11-23) | github.com/modelcontextprotocol/ext-apps/issues/671 |

So the text table from lesson 02 stays as the first text block. If the page doesn't appear, the analyst still gets the ranked table.

## The same question, without and with the step

Question: "Check my 6 portfolio companies for lender stress."

**Without.** Claude Desktop shows Claude's reply, built from the text table. How Claude lays it out is up to Claude.

**With.** The tool list now carries `"_meta": {"ui": {"resourceUri": "ui://lender-watch/table.html"}}` on `check_lenders`. The server serves that page as `text/html;profile=mcp-app`. The page, loaded in a stand-in host that speaks the same messages as Claude (`ui/initialize`, then `ui/notifications/tool-result` with the real result), shows (real output, read from the page):

```
1 | KnowBe4 | Flagged | 78.0% | -11.3 pts
2 | Exabeam | Flagged | 86.2% | -3.1 pts
3 | Anaplan | Worth a look | 98.3% | -0.4 pts
4 | Apex Group | Not flagged | 94.8% | +3.6 pts
5 | Foundation | Not flagged | 98.7% | no earlier quarter
6 | Not A Real Company Xyzzy | No public lender found |  |
```

Each row also shows the quarter, the names left to confirm and a "filing" link. Clicking the link asks the host to open it (`ui/open-link`); the stand-in host received the filing's sec.gov address.

Not yet observed: the page inside Claude Desktop itself. The stand-in host follows the spec's messages; Claude Desktop is the real test, in the recorded demo.

## One thing that went wrong

The page first showed "78%" where the text table showed "78.0%". JSON has one number type, so `78.0` arrives in the browser as `78`. Two views of the same engine number disagreed by one character. The fix puts back the trailing ".0" for whole numbers only, so both views show the same characters. A smaller surprise: the Python SDK leaves the server's `extensions` capability out of its answer for protocol 2025-11-25 and older. That doesn't matter for Claude, which decides from the tool's `_meta`, but a test that expected the capability failed until it was removed.
