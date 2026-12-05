"""The Lender Watch tools, written once for both servers.

The local server (erm/mcp_server.py) and the hosted service (erm/service.py) register the same tools with the
same descriptions, so Claude sees one product wherever it meets it. The tool-choice eval reads these descriptions too.
The owner of each answer is set by the server, never by the caller.
"""

from __future__ import annotations

import json
from collections.abc import Callable

from mcp.server.apps import Apps
from mcp_types import CallToolResult, TextContent

from erm import assist, telemetry
from erm.api import Engine
from erm.connectors.bdc import PROFILE

SERVER_NAME = "lender-watch"

CHECK_LENDERS = """Check what lenders report about a list of companies: Lender Watch.

Use it when someone asks what lenders say about companies, whether any portfolio companies show stress in their
debt, or asks to check, match or reconcile company names against lender filings. Also use it, after asking, when a
lookup on company names (XLOOKUP, VLOOKUP, INDEX MATCH, a merge) returns #N/A or misses rows, because lenders write
names differently.

`companies`: up to {max_names} items, each {{name, sector?, sponsor?}}. `as_of`: a quarter-end date such as
2026-03-31, or leave it out for the latest quarter.

Returns first a short table, worst first: flag, value, change, quarter and filing link per company. Show it as it
is. Then one row per company as JSON: flag, the name lenders use, value as % of the amount owed, change in a quarter, every
loan with its lender, filing link and filing row, and `to_confirm` for names a person must settle. Every row says its
quarter (`as_of`), data version and rule version.

Report only numbers returned here, name the lender and filing beside each, and never decide a `to_confirm` item
yourself. Values are lenders' own estimates, not market prices. Banks don't publish loans, so "Not flagged" covers
only lenders that do."""

CONFIRM_MATCH = """Record a person's answer on an unclear match from check_lenders: is this filing's company the same
as theirs? Call it only after the person has said yes or no. Their answer is saved for them, beats every automated
answer, and they are never asked again. `name` is their company, `mention_key` comes from the `to_confirm` item,
`same` is true or false."""

CHECK_LENDERS_IN_FILE = """Check what lenders report about the companies in a .xlsx or .csv on this computer, and
write a copy beside it ending in _lenders.xlsx: the same sheet with lender columns added, plus one row per loan with
its filing link. The original is not changed. Use when the person points to a file rather than pasting names."""


FLAG_ORDER = {"Flagged": 0, "Worth a look": 1, "Not flagged": 2}


def _rank(row: dict) -> tuple:
    """Worst first: flag level, then the lowest value. Rows without numbers go last, open matches before none."""
    if row["value_pct"] is None:
        return (3, 0 if row["to_confirm"] else 1, 0.0)
    return (FLAG_ORDER.get(row["flag"], 3), 0, row["value_pct"])


def ranked(rows: list[dict]) -> list[int]:
    """Row positions, worst first. The text table and the chat table both use this order."""
    return sorted(range(len(rows)), key=lambda i: _rank(rows[i]))


def _cell(value: object) -> str:
    return str(value).replace("|", "/").replace("\n", " ")


def summary(result: dict) -> str:
    """The first lines Claude reads: a ranked Markdown table of what check_list returned.

    Only sorts and formats. Every number is copied from `result`, never computed here.
    """
    counts, rows = result["counts"], result["rows"]
    lines = [
        (
            f"Lender Watch, quarter ending {result['as_of']} "
            f"(change against {result['compared_with'] or 'no earlier quarter'}). "
            f"{counts['names']} names: {counts['flagged']} flagged, {counts['to_confirm']} matches to confirm, "
            f"{counts['no_source_found']} with no lender data."
        ),
        (
            "Worst first. Value is the lenders' own estimate as % of the amount owed, size-weighted. "
            "Show these numbers as they are."
        ),
        "",
        "| # | Company | Flag | Value | Change in a quarter | Quarter | To confirm | Filing |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for i, row in enumerate((rows[j] for j in ranked(rows)), start=1):
        has_numbers = row["value_pct"] is not None
        link = row["filing_url"] or next(
            (c["filing_url"] for c in row["to_confirm"] if c.get("filing_url")), None
        )
        change = row["change"]
        lines.append(
            "| "
            + " | ".join(
                _cell(c)
                for c in (
                    i,
                    row["name"],
                    row["flag"] if has_numbers else row["result"],
                    f"{row['value_pct']}%" if has_numbers else "",
                    ""
                    if not has_numbers
                    else "no earlier quarter"
                    if change is None
                    else f"{change:+} pts",
                    row["as_of"],
                    len(row["to_confirm"]) or "",
                    link or "none",
                )
            )
            + " |"
        )
    lines += [
        "",
        "Full rows follow as JSON: every loan with its lender, filing link and filing row.",
    ]
    return "\n".join(lines)


DEMO_NOTICE = (
    "Public demo of Lender Watch. The names you send left your computer and reached this server. Send only public "
    "company names. Nothing you send is saved, and answers on matches to confirm can't be recorded here: the person "
    "settles them in their own copy. Public SEC filings only."
)


def result_for_claude(result: dict, notice: str | None = None) -> CallToolResult:
    """The notice and the ranked table first, then the rows exactly as check_list made them.

    Some clients (Claude Code, observed 2026-11-28) pass the model only the structured content and drop the text
    blocks. So the structured content leads with `notice`, `summary` (the table, one line per item) and `ranked`
    (row positions, worst first, which the chat table uses). The text blocks repeat them for other clients.
    """
    text = summary(result)
    structured = {
        **({"notice": notice} if notice else {}),
        "summary": text.splitlines(),
        "ranked": ranked(result["rows"]),
        **result,
    }
    notes = [TextContent(type="text", text=notice)] if notice else []
    return CallToolResult(
        content=[
            *notes,
            TextContent(type="text", text=text),
            TextContent(
                type="text", text=json.dumps(structured, indent=2, default=str)
            ),
        ],
        structured_content=structured,
    )


# --- The table shown in chat (MCP Apps) --------------------------------------------------------------
# Clients that render MCP Apps (Claude Desktop, claude.ai) show TABLE_HTML in a sandboxed frame and pass it the
# tool's result. Clients that don't read the text table above. The page only lays out what the tool returned:
# no network calls, no numbers of its own. Spec: github.com/modelcontextprotocol/ext-apps, 2026-01-26.

TABLE_URI = "ui://lender-watch/table.html"

TABLE_HTML = """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lender Watch</title>
<style>
:root { --bg:#ffffff; --fg:#1f2328; --muted:#59636e; --line:#d1d9e0; --flag:#b42318; --look:#9a6700; --ok:#1a7f37; }
@media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {
  --bg:#1f2023; --fg:#e6e6e6; --muted:#a0a4ab; --line:#3a3d42; --flag:#ff8a80; --look:#e3b341; --ok:#56d364; } }
:root[data-theme="dark"] { --bg:#1f2023; --fg:#e6e6e6; --muted:#a0a4ab; --line:#3a3d42;
  --flag:#ff8a80; --look:#e3b341; --ok:#56d364; }
html, body { margin:0; background:var(--bg); color:var(--fg); font:14px/1.4 system-ui, sans-serif; }
main { padding:12px; }
p { margin:0 0 8px; color:var(--muted); }
table { border-collapse:collapse; width:100%; }
th, td { text-align:left; padding:6px 8px; border-bottom:1px solid var(--line); vertical-align:top; }
th { font-weight:600; color:var(--muted); font-size:12px; }
td.num { font-variant-numeric:tabular-nums; white-space:nowrap; }
.Flagged { color:var(--flag); font-weight:600; } .look { color:var(--look); font-weight:600; } .ok { color:var(--ok); }
a { color:inherit; }
@media (max-width: 520px) { .wide { display:none; } }
</style></head>
<body><main>
<p id="head">Waiting for Lender Watch...</p>
<table id="t" hidden><thead><tr><th>#</th><th>Company</th><th>Flag</th><th>Value</th><th>Change</th>
<th class="wide">Quarter</th><th class="wide">To confirm</th><th>Filing</th></tr></thead><tbody></tbody></table>
<p id="foot"></p>
</main>
<script>
let seq = 0; const waiting = {};
const send = (m) => window.parent.postMessage(Object.assign({ jsonrpc: "2.0" }, m), "*");
const ask = (method, params) => new Promise((done) => { const id = ++seq; waiting[id] = done;
  send({ id: id, method: method, params: params }); });
const resize = () => send({ method: "ui/notifications/size-changed", params: {
  width: document.documentElement.scrollWidth, height: document.documentElement.scrollHeight } });
const cell = (tr, text, cls) => { const td = tr.insertCell(); td.textContent = text == null ? "" : String(text);
  if (cls) td.className = cls; return td; };
// JSON drops a trailing ".0"; put it back so the page shows the same characters as the text table.
const num = (v) => Number.isInteger(v) ? v.toFixed(1) : String(v);
const flagClass = (f) => f === "Flagged" ? "Flagged" : f === "Worth a look" ? "look" : f === "Not flagged" ? "ok" : "";

function show(result) {
  const data = result.structuredContent;
  if (!data || !data.rows) { document.getElementById("head").textContent =
    (result.content && result.content[0] && result.content[0].text) || "No result."; resize(); return; }
  const rows = data.rows, c = data.counts;
  const order = data.ranked || rows.map((_, i) => i);
  document.getElementById("head").textContent = "Quarter ending " + data.as_of + ", change against " +
    (data.compared_with || "no earlier quarter") + ". " + c.names + " names: " + c.flagged + " flagged, " +
    c.to_confirm + " matches to confirm, " + c.no_source_found + " with no lender data. Worst first.";
  const body = document.querySelector("#t tbody"); body.textContent = "";
  order.forEach((i, n) => {
    const r = rows[i], has = r.value_pct !== null && r.value_pct !== undefined, tr = body.insertRow();
    cell(tr, n + 1);
    cell(tr, r.name).title = r.listed_as ? "Lenders call it " + r.listed_as : "";
    cell(tr, has ? r.flag : r.result, flagClass(has ? r.flag : "")).title = r.what_it_shows || "";
    cell(tr, has ? num(r.value_pct) + "%" : "", "num");
    cell(tr, !has ? "" : r.change === null ? "no earlier quarter" : (r.change > 0 ? "+" : "") + num(r.change) + " pts", "num");
    cell(tr, r.as_of, "num wide");
    cell(tr, r.to_confirm.length || "", "num wide");
    const url = r.filing_url || (r.to_confirm.find((x) => x.filing_url) || {}).filing_url;
    const td = cell(tr, url ? "" : "none");
    if (url) { const a = document.createElement("a"); a.href = url; a.textContent = "filing";
      a.target = "_blank"; a.rel = "noopener";
      a.addEventListener("click", (e) => { e.preventDefault(); ask("ui/open-link", { url: url }); });
      td.appendChild(a); }
  });
  document.getElementById("t").hidden = false;
  document.getElementById("foot").textContent = "Values are lenders' own estimates as % of the amount owed, " +
    "size-weighted, from SEC filings. " + (data.flag_rule || "");
  resize();
}

window.addEventListener("message", (e) => {
  const m = e.data; if (!m || m.jsonrpc !== "2.0") return;
  if (m.id != null && waiting[m.id] && !m.method) { waiting[m.id](m.result); delete waiting[m.id]; return; }
  if (m.method === "ping" || m.method === "ui/resource-teardown") { send({ id: m.id, result: {} }); return; }
  if (m.method === "ui/notifications/host-context-changed" && m.params && m.params.theme) {
    document.documentElement.dataset.theme = m.params.theme; return; }
  if (m.method === "ui/notifications/tool-result") show(m.params || {});
});

ask("ui/initialize", { appInfo: { name: "Lender Watch table", version: "1.0.0" },
  appCapabilities: { availableDisplayModes: ["inline"] }, protocolVersion: "2026-01-26" })
  .then((r) => { const t = r && r.hostContext && r.hostContext.theme; if (t) document.documentElement.dataset.theme = t; });
send({ method: "ui/notifications/initialized", params: {} });
resize();
</script></body></html>
"""


def table_app() -> Apps:
    """The MCP Apps extension with the table page. Pass it to MCPServer(extensions=[...]) before calling register()."""
    apps = Apps()
    apps.add_html_resource(
        TABLE_URI,
        TABLE_HTML,
        name="Lender Watch table",
        description="The check_lenders result as a table, worst first, with a filing link on every row.",
        prefers_border=True,
    )
    return apps


def register(
    mcp,
    engine: Callable[[], Engine],
    owner: Callable[[], str],
    source: str,
    max_names: int,
    with_file_tool: bool = False,
    with_confirm: bool = True,
    notice: str | None = None,
    with_loop: bool = False,
    runs_dir: str | None = None,
) -> None:
    """Add the tools to an MCP server. `owner` returns the signed-in person's id for the current call.

    `with_confirm=False` leaves out the tool that saves a person's answer (the public demo has no sign-in).
    `notice` goes first in every check_lenders answer.
    `with_loop=True` adds what_changed and mark_alert (erm/alert_tools.py); the local server only, for now.
    """

    @mcp.tool(
        name="check_lenders",
        description=CHECK_LENDERS.format(max_names=max_names),
        meta={"ui": {"resourceUri": TABLE_URI}},
    )
    def check_lenders(
        companies: list[dict], as_of: str | None = None
    ) -> CallToolResult:
        return result_for_claude(
            assist.check_list(
                engine(),
                companies,
                PROFILE,
                as_of=as_of,
                owner=owner(),
                source=source,
                max_names=max_names,
                record_shown=with_confirm,  # the public demo saves nothing
            ),
            notice,
        )

    if with_confirm and with_loop:
        # The loop's tools save runs and marks: local server only for now, never in the public demo.
        from erm import alert_tools

        alert_tools.register(
            mcp,
            engine=engine,
            owner=owner,
            source=source,
            max_names=max_names,
            judge_client=alert_tools.judge_client_from_env(),
            **({"runs_dir": runs_dir} if runs_dir else {}),
        )

    if with_confirm:

        @mcp.tool(name="confirm_match", description=CONFIRM_MATCH)
        def confirm_match(
            name: str, mention_key: str, same: bool, reason: str = ""
        ) -> dict:
            e = engine()
            with telemetry.run(f"{source}_answer", judge_on=False):
                return e.answer(name, mention_key, same, reason, owner=owner())

    if with_file_tool:

        @mcp.tool(name="check_lenders_in_file", description=CHECK_LENDERS_IN_FILE)
        def check_lenders_in_file(
            path: str,
            name_column: str,
            sector_column: str | None = None,
            sponsor_column: str | None = None,
        ) -> dict:
            from pathlib import Path

            src = Path(path).expanduser()
            if src.suffix.lower() not in (".xlsx", ".xls", ".csv"):
                raise ValueError("Only .xlsx, .xls and .csv files can be read.")
            out = src.with_name(f"{src.stem}_lenders.xlsx")
            e = engine()
            with telemetry.run(source, judge_on=e.client is not None):
                table = e.enrich_table(
                    src, name_column, out, sector_column, sponsor_column
                )
            return {"written_to": str(out), "rows": len(table)}
