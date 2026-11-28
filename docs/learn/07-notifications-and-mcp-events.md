# 07. Notifications and MCP Events: what exists, and who supports it

Stream B of `plans/portfolio-risk-loop.md`, research for step 3 of `intent/tell-me-what-changed.md`. Written 2026-11-28.
Evidence: public pages read on 2026-11-28, listed under Sources. Nothing here was tried in a client.

## Decision first

**Email stays the alert channel. MCP Events waits.** The Events extension is final as a design, but no Claude client is shown supporting it, and no official SDK has shipped it. Revisit when the client matrix shows a Claude client with Events, or the Python SDK releases it.

## The idea in everyday words

- **Today an MCP server only answers.** Claude asks, the server replies. Lender Watch can't say "something happened" on its own.
- **Notifications** are small messages from server to client inside an open connection, such as "my list of tools changed". They only reach a client that is connected at that moment.
- **MCP Events** is an extension for news that happens while nobody is connected. A client subscribes once; the server later delivers each event by webhook, push or polling.
- **Example.** New lender data lands on a Sunday. With Events, the subscribed assistant would get "3 alerts on list demo" without anyone asking. Without it, the analyst learns only from the email, or when they next ask Claude.

## What the specification says today

| Fact | Source |
|---|---|
| The core spec of 2026-07-28 moved change notifications to one `subscriptions/listen` stream that clients opt into per type | MCP blog, 2026-07-28 |
| Events is an extension, SEP-3415, created 2026-10-05, status "Final" | SEP-3415 page |
| Accepted on 11 November 2026 | Solace blog (the SEP page gives no date) |
| The extension itself is published as Beta, id `io.modelcontextprotocol/events` | SEP-3415 page, rust-sdk issue 1488 |
| A server adds `events/list`, `events/subscribe`, `events/unsubscribe`, and signs webhook deliveries | DEV Community walkthrough (secondary) |
| No official SDK had released support by 26 November 2026 | Solace blog |

## Which clients support it

From the official extension client matrix, read 2026-11-28:

| Client | Events | What that means |
|---|---|---|
| ChatGPT | Partial | Webhook delivery only |
| Claude (web), Claude Desktop, Claude Code | No mark shown | Not confirmed |
| VS Code (GitHub Copilot), Cursor | No mark shown | Not confirmed |

Caveat: the cells came through empty when fetched, as HTML and as markdown. Blank may mean "not supported" or a check mark the fetch dropped. The page also says most listed implementations predate SEP-3415 reaching Final.

## What this means for the loop

- **Step 2 is the product for now:** `erm.watch` plus the email digest.
- **"In Claude" still works without Events.** The saved runs and `changes.compare` can sit behind a tool the analyst calls ("what changed since last quarter?"). That tool belongs in `erm/lender_tools.py`, stream A's file, so it is a proposal, not built here.
- **When Events arrives,** the same `changes.compare` output becomes the event payload. Only the delivery changes, which is why the comparison is plain code with no client in it.
- **Names leave the machine with every channel.** Email and webhook both carry company names. The demo uses public names and one recipient.

## One thing that went wrong

The search results disagreed on status: one guide said Events was a draft still in review (dated October), others said final in November. A summary of the SEP page even contradicted the page's own header. The fix was to read the header verbatim and cite the date only where a source states it. Lesson: for anything moving month to month, quote the primary source and date your reading.

## Sources

- [The 2026-07-28 Specification (MCP blog)](https://blog.modelcontextprotocol.io/posts/2026-07-28/)
- [SEP-3415: Events extension](https://modelcontextprotocol.io/seps/3415-events-extension)
- [Extension client matrix](https://modelcontextprotocol.io/extensions/client-matrix)
- [MCP clients](https://modelcontextprotocol.io/clients)
- [MCP Events: how servers call agents back (Solace, 26 Nov 2026)](https://solace.com/blog/mcp-events-what-stands-behind-them/)
- [rust-sdk issue 1488: Implement SEP-3415](https://github.com/modelcontextprotocol/rust-sdk/issues/1488)
- [What is MCP Events? (Hookdeck)](https://hookdeck.com/webhooks/guides/what-are-mcp-events)
- [MCP Events explained (DEV Community)](https://dev.to/hassann/mcp-events-explained-build-and-test-a-webhook-emitting-mcp-server-chatgpt-can-subscribe-to-4od8)
- [OpenAI: MCP events for plugins](https://developers.openai.com/plugins/build/mcp-events)
