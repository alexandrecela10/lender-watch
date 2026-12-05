"""Adoption and impact report: is anyone using Lender Watch, what do they do with its flags, what could it be worth?

Reads the run records and action events in data/metrics.sqlite (ERM_METRICS_PATH picks the file). Every number comes
from one query in QUERIES, and the report prints them. Writes to outputs/impact/: report.md, two charts, and
index.html, the one-page view (eval/impact_page.py).

    make impact                 (or: uv run python -m eval.impact)
    make impact MINUTES=<n>     try a value for the one assumption, without saving it

Three groups, never added together:
- real: after `real_use_since` in evals/impact.yaml, with a tag a person can produce. Empty until the date is set.
- builder: every other record in the metrics file. Building and testing the tool is not adoption.
- demo: made by eval/impact_demo.py in its own file and tagged `demo`. Always labelled.

Only counts, dates and random ids are read, so no company name can reach the report.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import yaml

from erm.telemetry import METRICS_PATH

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "evals" / "impact.yaml"
OUT = ROOT / "outputs" / "impact"
DEMO_DB = ROOT / "data" / "demo_usage.sqlite"
REAL, BUILDER, DEMO = "real", "builder", "demo"

BLUE, ORANGE, INK, MUTED, GRID = "#2a78d6", "#eb6834", "#191919", "#666666", "#e4e4e4"

RUN_COLUMNS = (
    "request_id, session_id, source, started_at, judge_on, status, names_in, names_matched,"
    " names_needing_review, judge_calls, judge_cost_usd"
)

# One row per flag that was shown: one company, one quarter, one person, however often it appeared.
FLAGS_VIEW = """CREATE VIEW flags AS
SELECT grp, output_id,
       max(event IN ('opened', 'confirmed', 'dismissed')) AS looked_at,
       (SELECT event FROM events v WHERE v.grp = e.grp AND v.output_id = e.output_id
         AND event IN ('confirmed', 'dismissed') ORDER BY seq DESC LIMIT 1) AS verdict,
       (SELECT event FROM events v WHERE v.grp = e.grp AND v.output_id = e.output_id
         AND event IN ('decision_changed', 'decision_unchanged') ORDER BY seq DESC LIMIT 1) AS decision
FROM events e GROUP BY grp, output_id HAVING max(event = 'shown')"""

# name: (what it means in plain words, SQL). `:grp` is real, builder or demo.
QUERIES: dict[str, tuple[str, str]] = {
    "runs": (
        "Lists or companies checked, one per request",
        "SELECT count(*) FROM runs WHERE grp = :grp AND names_in > 0",
    ),
    "sessions": (
        "Separate sittings. Not people: there is no login",
        "SELECT count(DISTINCT session_id) FROM runs WHERE grp = :grp AND names_in > 0",
    ),
    "names": (
        "Names checked, repeats counted",
        "SELECT coalesce(sum(names_in), 0) FROM runs WHERE grp = :grp",
    ),
    "needing_review": (
        "Names the tool could not settle alone, repeats counted",
        "SELECT coalesce(sum(names_needing_review), 0) FROM runs WHERE grp = :grp",
    ),
    "flags_shown": (
        "Flags a person was shown, each counted once",
        "SELECT count(*) FROM flags WHERE grp = :grp",
    ),
    "flags_looked_at": (
        "Of those, opened or given a verdict",
        "SELECT count(*) FROM flags WHERE grp = :grp AND looked_at",
    ),
    "flags_with_verdict": (
        "Of those, a person said real warning or not a concern",
        "SELECT count(*) FROM flags WHERE grp = :grp AND verdict IS NOT NULL",
    ),
    "confirmed": (
        "Latest verdict is a real warning",
        "SELECT count(*) FROM flags WHERE grp = :grp AND verdict = 'confirmed'",
    ),
    "dismissed": (
        "Latest verdict is not a concern",
        "SELECT count(*) FROM flags WHERE grp = :grp AND verdict = 'dismissed'",
    ),
    "decisions_changed": (
        "The person said it changed what they plan to do",
        (
            "SELECT count(*) FROM flags WHERE grp = :grp AND verdict IS NOT NULL"
            " AND decision = 'decision_changed'"
        ),
    ),
    "matches_answered": (
        "Possible matches a person answered, each counted once",
        (
            "SELECT count(DISTINCT output_id) FROM events WHERE grp = :grp"
            " AND event IN ('match_same', 'match_different')"
        ),
    ),
    "judge_calls": (
        "Live calls to the AI judge for name matches",
        "SELECT coalesce(sum(judge_calls), 0) FROM runs WHERE grp = :grp",
    ),
    "judge_cost": (
        "What those calls cost in dollars. Empty when any call had no known price",
        (
            "SELECT CASE WHEN count(*) = count(judge_cost_usd) THEN coalesce(sum(judge_cost_usd), 0) END"
            " FROM runs WHERE grp = :grp"
        ),
    ),
    "names_with_judge": (
        "Names in runs where the AI judge answered at least once. A run with the judge on and no answer is left out: its $0 would make the judge look cheaper",
        "SELECT coalesce(sum(names_in), 0) FROM runs WHERE grp = :grp AND judge_calls > 0",
    ),
}


@dataclass(frozen=True)
class Config:
    minutes: float | None
    real_since: dt.date | None
    real_sources: frozenset[str]
    minutes_basis: str = ""  # where the saved minutes come from


def load_config(path: Path | str = CONFIG, minutes: float | None = None) -> Config:
    raw = yaml.safe_load(Path(path).read_text())
    m = minutes if minutes is not None else raw.get("minutes_per_manual_check")
    if m is not None and not float(m) > 0:
        raise ValueError("minutes_per_manual_check must be more than 0, or empty")
    since = raw.get("real_use_since")
    if since is not None and not isinstance(since, dt.date):
        raise ValueError("real_use_since must be a date, YYYY-MM-DD, or empty")
    # The saved basis explains the saved number only, so a number typed for one run drops it.
    basis = raw.get("minutes_basis") if minutes is None and m is not None else None
    return Config(
        float(m) if m is not None else None,
        since,
        frozenset(raw["real_sources"]),
        basis or "",
    )


def group(source: str | None, at: str, cfg: Config) -> str:
    """Which group one record belongs to. Anything not clearly real use is builder, never the other way round."""
    if source == DEMO or str(source).startswith(f"{DEMO}_"):
        return DEMO
    if cfg.real_since and source in cfg.real_sources and at[:10] >= str(cfg.real_since):
        return REAL
    return BUILDER


def _read(db: Path, sql: str) -> list[tuple]:
    if not db.exists():
        return []
    with sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True) as con:
        try:
            return con.execute(sql).fetchall()
        except sqlite3.OperationalError as e:
            if "no such table" in str(e):  # no event has been recorded yet
                return []
            raise


def load(dbs: list[Path], cfg: Config) -> sqlite3.Connection:
    """Every record of the given files, with its group, in one database in memory. The files are only read."""
    con = sqlite3.connect(":memory:")
    con.execute(f"CREATE TABLE runs ({RUN_COLUMNS}, grp)")
    con.execute(
        "CREATE TABLE events (seq INTEGER PRIMARY KEY, output_id, event, source, at, grp)"
    )
    for db in dbs:
        for r in _read(
            db, f"SELECT {RUN_COLUMNS} FROM run_metrics ORDER BY started_at, rowid"
        ):
            con.execute(
                f"INSERT INTO runs VALUES ({','.join('?' * len(r))},?)",
                (*r, group(r[2], r[3], cfg)),
            )
        for r in _read(
            db,
            "SELECT output_id, event, source, at FROM action_events ORDER BY at, rowid",
        ):
            con.execute(
                "INSERT INTO events (output_id, event, source, at, grp) VALUES (?,?,?,?,?)",
                (*r, group(r[2], r[3], cfg)),
            )
    con.execute(FLAGS_VIEW)
    return con


def measure(con: sqlite3.Connection, grp: str) -> dict:
    return {
        k: con.execute(sql, {"grp": grp}).fetchone()[0]
        for k, (_, sql) in QUERIES.items()
    }


def hours_saved(flags_with_verdict: int, minutes: float | None) -> float | None:
    """The one impact formula. None while the assumption is empty: no figure is better than an invented one."""
    return None if minutes is None else flags_with_verdict * minutes / 60


def run_trend(con: sqlite3.Connection) -> list[dict]:
    """Every run that counted names, except demo ones, oldest first: review share, and cost per 100 names."""
    rows = con.execute(
        "SELECT started_at, judge_calls, names_in, names_needing_review, judge_cost_usd, grp FROM runs"
        " WHERE grp != 'demo' AND names_in > 0 AND status = 'ok' ORDER BY started_at"
    ).fetchall()
    return [
        {
            "at": at,
            "judged": bool(calls),
            "review_share": review / n,
            "cost_per_100": None if cost is None else cost / n * 100,
            "grp": grp,
        }
        for at, calls, n, review, cost, grp in rows
    ]


def offline_quality() -> dict:
    """Precision and recall from the offline eval (`make evals`). Its labels were made by Claude, not a person."""
    from eval import offline
    from eval.compare import score

    d = offline.load()
    r = score(offline.predict(d), d)
    return {
        "precision": r["pair_precision"],
        "recall": r["pair_recall"],
        "pairs": len(d),
    }


def build(metrics: Path, demo: Path, cfg: Config, quality: dict | None = None) -> dict:
    """Everything the report and the page show, as plain data."""
    con = load([metrics, demo], cfg)
    groups = {g: measure(con, g) for g in (REAL, BUILDER, DEMO)}
    shown = REAL if groups[REAL]["runs"] else DEMO
    return {
        "made_on": dt.datetime.now(dt.UTC).date().isoformat(),
        "groups": groups,
        "shown": shown,  # the group the funnel draws
        "minutes": cfg.minutes,
        "minutes_basis": cfg.minutes_basis,
        "real_since": str(cfg.real_since) if cfg.real_since else None,
        "hours": hours_saved(groups[shown]["flags_with_verdict"], cfg.minutes),
        "trend": run_trend(con),
        "quality": quality if quality is not None else offline_quality(),
    }


def share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({part / whole:.0%})" if whole else "none to count"


def funnel(m: dict) -> list[tuple[str, int]]:
    return [
        ("Flags shown", m["flags_shown"]),
        ("Looked at", m["flags_looked_at"]),
        ("Given a verdict", m["flags_with_verdict"]),
        ("Changed a decision", m["decisions_changed"]),
    ]


# --- Charts ------------------------------------------------------------------------------------------


def _axes(ax) -> None:
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(length=0, colors=MUTED, labelsize=10)


def draw_funnel(data: dict, path: Path) -> None:
    from matplotlib.figure import Figure

    steps = funnel(data["groups"][data["shown"]])
    demo = data["shown"] == DEMO
    fig = Figure(figsize=(8, 3.6), dpi=150, facecolor="white", layout="constrained")
    ax = fig.add_subplot()
    ax.barh([s for s, _ in steps], [n for _, n in steps], color=BLUE, height=0.5)
    ax.invert_yaxis()
    top = max(n for _, n in steps) or 1
    for i, (_, n) in enumerate(steps):
        ax.text(
            n + top * 0.015,
            i,
            str(n),
            va="center",
            color=INK,
            fontsize=12,
            weight="bold",
        )
    ax.set_xlim(0, top * 1.1)
    ax.xaxis.set_visible(False)
    ax.spines["bottom"].set_visible(False)
    _axes(ax)
    ax.tick_params(axis="y", colors=INK, labelsize=11)
    title = "What happened to each flag"
    if demo:
        title = "DEMO DATA, scripted clicks, not real use\n" + title
    ax.set_title(title, loc="left", color=INK, fontsize=12, weight="bold", pad=12)
    fig.savefig(path)


def draw_trend(data: dict, path: Path) -> None:
    from matplotlib.figure import Figure
    from matplotlib.ticker import MaxNLocator, PercentFormatter

    trend = data["trend"]
    fig = Figure(figsize=(8, 5.4), dpi=150, facecolor="white", layout="constrained")
    top, bottom = fig.subplots(2, 1, sharex=True)
    who = "real use" if any(t["grp"] == REAL for t in trend) else "builder runs only"
    xs = range(1, len(trend) + 1)
    for judged, color, marker, label in (
        (False, BLUE, "o", "No AI judge"),
        (True, ORANGE, "s", "AI judge answered"),
    ):
        pts = [(x, t) for x, t in zip(xs, trend, strict=True) if t["judged"] is judged]
        top.scatter(
            [x for x, _ in pts],
            [t["review_share"] for _, t in pts],
            color=color,
            marker=marker,
            s=60,
            label=label,
        )
        if judged:
            paid = [(x, t) for x, t in pts if t["cost_per_100"] is not None]
            bottom.bar(
                [x for x, _ in paid],
                [t["cost_per_100"] for _, t in paid],
                color=color,
                width=0.35,
            )
            for x, t in paid:
                bottom.annotate(
                    f"${t['cost_per_100']:.2f}",
                    (x, t["cost_per_100"]),
                    xytext=(0, 4),
                    textcoords="offset points",
                    ha="center",
                    color=INK,
                    fontsize=10,
                )
    top.set_ylim(0, 1)
    bottom.set_yticks([])  # every bar carries its value
    top.yaxis.set_major_formatter(PercentFormatter(1))
    top.legend(frameon=False, fontsize=10, labelcolor=INK, loc="lower left", ncols=2)
    top.set_title(
        f"Quality: share of names a person must settle ({who})",
        loc="left",
        fontsize=12,
        weight="bold",
        color=INK,
    )
    bottom.set_title(
        "Cost: AI judge dollars per 100 names, where it answered",
        loc="left",
        fontsize=12,
        weight="bold",
        color=INK,
    )
    bottom.margins(y=0.25)
    bottom.set_xlabel("Run, oldest first", color=MUTED)
    bottom.xaxis.set_major_locator(MaxNLocator(integer=True))
    for ax in (top, bottom):
        _axes(ax)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.set_xlim(0.4, max(len(trend), 1) + 0.6)
        if not trend:
            ax.text(0.5, 0.5, "No runs recorded", transform=ax.transAxes, color=MUTED)
    fig.savefig(path)


# --- Report ------------------------------------------------------------------------------------------

DEMO_BANNER = (
    "**DEMO DATA.** A script ran the real tool on the public demo lists and made the clicks. No person did this, "
    "so these numbers say the measuring works. They say nothing about adoption."
)

# The metrics tree. The report and the page both read it.
TREE_HEAD = (
    "Layer",
    "Question",
    "Leading metric (moves first)",
    "Lagging metric (proves it)",
    "Must not get worse",
)
TREE = (
    (
        "Adoption",
        "Do people use it?",
        "Lists checked per week",
        "Flags with a person's verdict, share of flags shown (**north star**)",
        "Demo or test runs counted as use: 0",
    ),
    (
        "Quality",
        "Is it right?",
        "Names a person must settle, share",
        "Confirmed flags, share of verdicts",
        "Precision at least 0.97, recall at least 0.90 (`make evals`)",
    ),
    (
        "Cost",
        "What does it cost?",
        "AI judge dollars per 100 names",
        "AI judge dollars per flag with a verdict",
        "No call to the judge unless someone turns it on",
    ),
    (
        "Impact",
        "Was it worth it?",
        "Hours saved, by the formula",
        "Flags that changed a decision, share of verdicts",
        "No hours shown without the assumption beside them",
    ),
)

TREE_GAP = "Not computed yet: lists checked per week, and judge dollars per flag with a verdict. Both need real use."


def bottom_line(data: dict) -> str:
    real = data["groups"][REAL]
    if data["real_since"] is None:
        return (
            "**Nobody uses it yet.** No start date for real use is set in `evals/impact.yaml`, so real runs are 0. "
            "Impact is unobserved."
        )
    if not real["runs"]:
        return f"**Nobody has used it since {data['real_since']}.** Real runs: 0. Impact is unobserved."
    return (
        f"**Since {data['real_since']}, people checked {real['names']} names in {real['runs']} runs.** They gave a "
        f"verdict on {share(real['flags_with_verdict'], real['flags_shown'])} of the flags shown, and said "
        f"{real['decisions_changed']} changed a decision."
    )


def impact_lines(data: dict) -> list[str]:
    n = data["groups"][data["shown"]]["flags_with_verdict"]
    of = "demo flags" if data["shown"] == DEMO else "flags"
    lines = [
        "Hours saved = flags with a person's verdict × minutes per manual check ÷ 60.",
        "",
        "| Input | Value | Where it comes from |",
        "|---|---|---|",
        f"| Flags with a person's verdict | {n} {of} | Query `flags_with_verdict` |",
    ]
    if data["minutes"] is None:
        lines += [
            "| Minutes per manual check | **not set** | **Assumption, unobserved.** Alexandre to supply it in `evals/impact.yaml` |",
            "| Hours saved | **not calculated** | Waits for the assumption |",
        ]
    else:
        lines += [
            f"| Minutes per manual check | {data['minutes']:g} | {' '.join(filter(None, ['**Assumption, unobserved.**', data['minutes_basis']]))} |",
            f"| Hours saved | {data['hours']:.1f}{' (demo, not a saving)' if data['shown'] == DEMO else ''} | Formula. An estimate, never measured |",
        ]
    return lines + [
        "",
        "- It counts only flags a person gave a verdict on. A flag nobody read saved nobody time.",
        "- It's a gross figure. The time spent using the tool isn't measured, so it isn't taken off.",
        "- A check that found no flag also saves time. It isn't counted, so that part of the estimate is low.",
    ]


def report(data: dict) -> str:
    g, q = data["groups"], data["quality"]
    built, demo = g[BUILDER], g[data["shown"]]
    per_100 = (
        f"${built['judge_cost'] / built['names_with_judge'] * 100:.2f}"
        if built["names_with_judge"] and built["judge_cost"] is not None
        else "no priced run"
    )
    cost = "unknown" if built["judge_cost"] is None else f"${built['judge_cost']:.2f}"
    lines = [
        "# Lender Watch: adoption and impact",
        "",
        f"Made by `make impact` on {data['made_on']}. Don't edit by hand.",
        "",
        bottom_line(data),
        "",
        "## Recorded runs",
        "",
        "| | Real use | Builder runs (building and testing) |",
        "|---|---|---|",
        *(
            f"| {label} | {g[REAL][k]} | {built[k]} |"
            for label, k in (
                ("Runs", "runs"),
                ("Names checked, repeats counted", "names"),
                ("Names a person must settle", "needing_review"),
                ("Flags shown, each counted once", "flags_shown"),
                ("Flags with a person's verdict", "flags_with_verdict"),
                ("Flags that changed a decision", "decisions_changed"),
            )
        ),
        "",
        "Flags and verdicts are recorded from 2026-12-04. Earlier runs have none.",
        "",
        "## What happens to a flag",
        "",
    ]
    if data["shown"] == DEMO:
        lines += [DEMO_BANNER, ""]
    lines += [
        "![What happened to each flag](funnel.png)",
        "",
        f"- **North star:** {share(demo['flags_with_verdict'], demo['flags_shown'])} flags got a person's verdict.",
        f"- **Verdicts:** {demo['confirmed']} real warning, {demo['dismissed']} not a concern.",
        f"- **Decisions changed:** {share(demo['decisions_changed'], demo['flags_with_verdict'])} verdicts, as the person said.",
        f"- **Behind it:** {demo['runs']} runs, {demo['names']} names checked with repeats. Possible matches answered: {demo['matches_answered']}.",
        "",
        "## What it could be worth",
        "",
        *impact_lines(data),
        "",
        "## Quality and cost",
        "",
        "![Quality and cost by run](quality-cost.png)",
        "",
        f"- **Offline test:** precision {q['precision']:.3f}, recall {q['recall']:.3f} on {q['pairs']:,} pairs. Claude made the labels, not a person.",
        f"- **AI judge in builder runs:** {built['judge_calls']} calls, {cost}, {per_100} per 100 names, from {built['names_with_judge']} names. Too few to quote as a rate.",
        "- The judge is off by default. With it off, more names go to a person and the cost is $0.",
        "",
        "## The metrics tree",
        "",
        "| " + " | ".join(TREE_HEAD) + " |",
        "|---" * len(TREE_HEAD) + "|",
        *("| " + " | ".join(row) + " |" for row in TREE),
        "",
        TREE_GAP,
        "",
        "## How each number is computed",
        "",
        "Each query runs once per group: `real`, `builder` or `demo`. `flags` is the view at the end.",
        "",
        "| Number | Meaning | Query |",
        "|---|---|---|",
        *(f"| `{k}` | {what} | `{sql}` |" for k, (what, sql) in QUERIES.items()),
        "",
        "```sql",
        FLAGS_VIEW,
        "```",
        "",
    ]
    return "\n".join(lines)


def write(data: dict, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    from eval import impact_page  # it reads the names above, so it loads after them

    paths = [
        out / "index.html",
        out / "report.md",
        out / "funnel.png",
        out / "quality-cost.png",
    ]
    paths[0].write_text(impact_page.render(data))
    paths[1].write_text(report(data))
    draw_funnel(data, paths[2])
    draw_trend(data, paths[3])
    return paths


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--minutes", type=float, default=None)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    from eval import impact_demo

    cfg = load_config(minutes=a.minutes)
    metrics = Path(os.environ.get("ERM_METRICS_PATH", METRICS_PATH))
    print("Running the scripted demo on the public sample.")
    impact_demo.make(DEMO_DB)
    data = build(metrics, DEMO_DB, cfg)
    for p in write(data, a.out):
        print(f"Wrote {p}")
    print(bottom_line(data).replace("**", ""))


if __name__ == "__main__":
    main()
