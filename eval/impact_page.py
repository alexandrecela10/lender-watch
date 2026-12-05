"""The one-page view of the adoption and impact report: one static HTML file that opens offline, with no server.

Called by `make impact` (eval/impact.py), from the same data as report.md, so the two can't disagree. The page loads
nothing from outside. Its only script works out hours from the minutes typed into the box.
"""

from __future__ import annotations

from html import escape

from eval.impact import (
    BUILDER,
    DEMO,
    FLAGS_VIEW,
    QUERIES,
    REAL,
    TREE,
    TREE_HEAD,
    funnel,
    hours_saved,
)

MAX_RUNS = 12  # the latest runs in the quality table

CSS = """
/* VOICE work: shown to a colleague in two minutes
   IDEA a ruled planning sheet, one finding and the evidence under it
   PICTURE the funnel, full width, with its counts
   COLOUR stone ground, white panels, black marks, brick for the demo warning and the last step
   TYPE system grotesk, four sizes
   LAYOUT finding and funnel first, worth and quality side by side, then how it is counted; one column on a phone */
:root{color-scheme:light dark;--bg:light-dark(#e7e4df,#171513);--panel:light-dark(#fff,#22201d);
--ink:light-dark(#141312,#f1eeea);--soft:light-dark(#5a5650,#b5afa7);--line:light-dark(#cfcac2,#3d3934);
--mark:light-dark(#141312,#d9d3ca);--accent:light-dark(#b8321b,#ff8166);--track:light-dark(#efece7,#2e2b27)}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 "Helvetica Neue",Helvetica,Arial,sans-serif}
.demo{background:#b8321b;color:#fff;padding:12px max(5vw,16px);font-weight:700;position:sticky;top:0;z-index:1}
main{max-width:1120px;margin:0 auto;padding:32px max(3vw,16px) 48px}
h1{font-size:clamp(30px,4.4vw,46px);line-height:1.06;letter-spacing:-.02em;margin:0 0 12px;text-wrap:balance;max-width:22ch}
h2{font-size:21px;line-height:1.25;margin:0 0 4px}
p{margin:0 0 12px;max-width:68ch}
.soft{color:var(--soft);font-size:14px}
section{background:var(--panel);padding:24px;margin-top:20px}
.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}
.bar{display:grid;grid-template-columns:11em minmax(0,1fr) 2.5em;gap:14px;align-items:center;margin-top:14px}
.bar b{font-size:24px;font-variant-numeric:tabular-nums}
.track{background:var(--track);height:34px}
.fill{background:var(--mark);height:100%}
.bar:last-of-type .fill{background:var(--accent)}
dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(10em,1fr));gap:16px;margin:20px 0 0;border-top:1px solid var(--line);padding-top:16px}
dt{color:var(--soft);font-size:14px}dd{margin:0;font-size:21px;font-weight:700}
label{display:block;font-weight:700;margin:16px 0 6px}
input{font:inherit;font-size:21px;width:6em;min-height:44px;padding:6px 10px;border:2px solid var(--ink);background:var(--panel);color:var(--ink)}
input:focus-visible,summary:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
output{display:block;font-size:clamp(28px,4vw,40px);font-weight:700;line-height:1.1;margin:16px 0 4px}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:15px}
th,td{text-align:left;vertical-align:top;padding:9px 12px 9px 0;border-bottom:1px solid var(--line)}
th{font-size:14px;color:var(--soft);font-weight:400}
.n{text-align:right;font-variant-numeric:tabular-nums}
td.n,.day{white-space:nowrap}
summary{cursor:pointer;font-weight:700;padding:10px 0}
code,pre{font:13px/1.5 ui-monospace,Menlo,monospace;overflow-wrap:anywhere;white-space:pre-wrap}
@media(max-width:760px){.two{grid-template-columns:minmax(0,1fr);gap:0}.bar{grid-template-columns:minmax(0,1fr) 2.5em}
.bar span{grid-column:1/-1;margin-bottom:-8px}section{padding:18px}}
@media(max-width:600px){.stack thead{display:none}.stack tr{display:block;padding:10px 0;border-bottom:1px solid var(--line)}
.stack td{display:block;border:0;padding:3px 0}.stack td::before{content:attr(data-l) ": ";color:var(--soft)}}
"""

# The same formula as impact.hours_saved, so the presenter can type a listener's own number.
SCRIPT = """
{
  const box = document.getElementById("minutes"), out = document.getElementById("hours"), n = Number(box.dataset.flags);
  const show = () => { const m = Number(box.value);
    out.textContent = box.value !== "" && m > 0 ? (n * m / 60).toFixed(1) + " hours" : "Not calculated"; };
  box.addEventListener("input", show); show();
}
"""


def _cost(t: dict) -> str:
    if not t["judged"]:
        return "no AI used"
    return "unknown" if t["cost_per_100"] is None else f"${t['cost_per_100']:.2f}"


def _headline(data: dict) -> tuple[str, str]:
    real, built = data["groups"][REAL], data["groups"][BUILDER]
    if not real["runs"]:
        return (
            "Nobody uses Lender Watch yet",
            (
                f"Real runs: 0. The {built['runs']} runs on record come from building and testing it. The page below "
                "shows what we'll measure from the first real user, on scripted demo data."
            ),
        )
    return (
        f"People gave a verdict on {real['flags_with_verdict']} of {real['flags_shown']} flags",
        f"Since {data['real_since']}: {real['runs']} runs and {real['names']} names checked, repeats counted.",
    )


def _bars(m: dict) -> str:
    steps = funnel(m)
    top = max(n for _, n in steps) or 1
    return "".join(
        f'<div class="bar"><span>{escape(label)}</span><div class="track">'
        f'<div class="fill" style="width:{n / top:.1%}"></div></div><b>{n}</b></div>'
        for label, n in steps
    )


def _runs(trend: list[dict]) -> str:
    if not trend:
        return "<p>No runs recorded.</p>"
    first = max(len(trend) - MAX_RUNS, 0)
    rows = "".join(
        f'<tr><td class="day">{escape(t["at"][:10])}</td><td class="n">{t["review_share"]:.0%}</td>'
        f'<td class="n">{_cost(t)}</td></tr>'
        for t in trend[first:]
    )
    return (
        '<table><thead><tr><th>Run</th><th class="n">Names a person must settle</th>'
        f'<th class="n">AI cost per 100 names</th></tr></thead><tbody>{rows}</tbody></table>'
    )


def render(data: dict) -> str:
    """The whole page as one HTML document."""
    demo = data["shown"] == DEMO
    m, q = data["groups"][data["shown"]], data["quality"]
    title, under = _headline(data)
    banner = (
        '<div class="demo" role="note">Demo data. In sections marked (demo), a script made the clicks on public companies. No person did.</div>'
        if demo
        else ""
    )
    hours = hours_saved(m["flags_with_verdict"], data["minutes"])
    if data["minutes"] is None:
        basis = "No estimate is set. Type one to see the formula work."
    elif data.get("minutes_basis"):
        basis = f"{data['minutes']:g} minutes: {data['minutes_basis']} Type your own number to change it."
    else:
        basis = "The minutes are an estimate, not a measurement."
    who = "real use" if any(t["grp"] == REAL for t in data["trend"]) else "builder runs"
    tree = "".join(
        "<tr>"
        + "".join(
            f'<td data-l="{escape(h)}">{escape(c).replace("**north star**", "<b>north star</b>").replace("`", "")}</td>'
            for h, c in zip(TREE_HEAD, row, strict=True)
        )
        + "</tr>"
        for row in TREE
    )
    head = "".join(f"<th>{escape(h)}</th>" for h in TREE_HEAD)
    queries = "".join(
        f'<tr><td data-l="Number"><code>{k}</code></td><td data-l="Meaning">{escape(what)}</td><td data-l="Query"><code>{escape(sql)}</code></td></tr>'
        for k, (what, sql) in QUERIES.items()
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lender Watch impact</title><style>{CSS}</style></head><body>
{banner}<main>
<h1>{escape(title)}</h1>
<p>{escape(under)}</p>
<section>
<h2>What happens to each flag{" (demo)" if demo else ""}</h2>
<p class="soft">A flag is one company in one quarter. Showing it again doesn't count twice.</p>
{_bars(m)}
<dl><div><dt>North star: flags with a verdict</dt><dd>{m["flags_with_verdict"]} of {m["flags_shown"]}</dd></div>
<div><dt>Real warnings</dt><dd>{m["confirmed"]} of {m["flags_with_verdict"]} verdicts</dd></div>
<div><dt>Names checked, repeats counted</dt><dd>{m["names"]}</dd></div></dl>
</section>
<div class="two">
<section>
<h2>What it could be worth{" (demo)" if demo else ""}</h2>
<p>Flags with a verdict × minutes per manual check ÷ 60.</p>
<label for="minutes">Minutes to check one company by hand</label>
<input id="minutes" type="number" min="1" step="1" inputmode="decimal" data-flags="{m["flags_with_verdict"]}" value="{"" if data["minutes"] is None else f"{data['minutes']:g}"}">
<output id="hours" for="minutes">{"Not calculated" if hours is None else f"{hours:.1f} hours"}</output>
<p><b>Assumption, unobserved.</b> {escape(basis)}</p>
<p class="soft">{"These are demo flags, so the result is not a saving. " if demo else ""}Time spent using the tool isn't taken off.</p>
</section>
<section>
<h2>Quality and cost ({who})</h2>
<p class="soft">Offline test: precision {q["precision"]:.3f}, recall {q["recall"]:.3f} on {q["pairs"]:,} pairs. Claude made the labels, not a person. An AI judge settles unclear names only when someone turns it on.</p>
<div class="scroll">{_runs(data["trend"])}</div>
</section>
</div>
<section>
<h2>One metric that moves first, one that proves it</h2>
<table class="stack"><thead><tr>{head}</tr></thead><tbody>{tree}</tbody></table>
</section>
<section><details><summary>How each number is counted</summary>
<table class="stack"><thead><tr><th>Number</th><th>Meaning</th><th>Query</th></tr></thead><tbody>{queries}</tbody></table>
<pre>{escape(FLAGS_VIEW)}</pre></details></section>
<p class="soft" style="margin-top:20px">Made by <code>make impact</code> on {escape(data["made_on"])}. Counts and dates only, no company names.</p>
</main><script>{SCRIPT}</script></body></html>
"""
