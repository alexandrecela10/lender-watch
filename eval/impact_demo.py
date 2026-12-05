"""Scripted demo traffic for the impact report: the real tools on the public demo lists, with scripted answers.

It exists to show the report before anyone uses the tool. Every record is tagged `demo` and goes to its own file, so it
can never mix with real run records. The answers were written here in advance. They are nobody's opinion.
No network: the judge is off, and the engine, the saved answers and the runs are temporary copies.

    uv run python -m eval.impact_demo [--out data/demo_usage.sqlite]
"""

from __future__ import annotations

import argparse
import json
import os
import tempfile
import uuid
from pathlib import Path

from erm import actions, lender_tools, runs, telemetry
from erm.assist import MAX_NAMES
from erm.store import LOCAL
from eval.impact import DEMO, DEMO_DB

PORTFOLIOS = runs.ROOT / "tracker" / "portfolios.json"
# (company, verdict, did it change the decision). Scripted.
VERDICTS = (("KnowBe4", "early_warning", True), ("Anaplan", "not_stressed", False))


class Tools(dict):
    """Collects the functions an MCP server would register, so the script calls the same code Claude calls."""

    def tool(self, name: str, **_kw):
        return lambda fn: self.setdefault(name, fn)


def make(out: Path = DEMO_DB, engine=None) -> Path:
    """Rebuild the demo file from scratch. Returns its path."""
    out.unlink(missing_ok=True)
    before = {k: os.environ.get(k) for k in ("ERM_METRICS_PATH", "LW_ALERT_JUDGE")}
    session = telemetry.current()["session_id"]
    os.environ["ERM_METRICS_PATH"] = str(out)
    os.environ["LW_ALERT_JUDGE"] = "0"
    try:
        _script(engine or runs.public_engine())
    finally:
        telemetry.set_session(session)
        for k, v in before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    return out


def _script(engine) -> None:
    funds = {
        p["id"]: p["companies"]
        for p in json.loads(PORTFOLIOS.read_text())["portfolios"]
    }
    tools = Tools()
    lender_tools.register(
        tools,
        engine=lambda: engine,
        owner=lambda: LOCAL,
        source=DEMO,
        max_names=MAX_NAMES,
        with_loop=True,
        runs_dir=tempfile.mkdtemp(),
    )

    # Sitting 1: check the first fund.
    telemetry.set_session(str(uuid.uuid4()))
    tools["check_lenders"](funds["demo-fund-i"])

    # Sitting 2: ask what changed there, and give a verdict on two alerts.
    telemetry.set_session(str(uuid.uuid4()))
    found = tools["what_changed"](funds["demo-fund-i"], "demo-fund-i")
    alerts = {c["company"]: c["alert_id"] for c in found["changed_at_company"]}
    for company, verdict, changed in VERDICTS:
        tools["mark_alert"](
            alerts[company], verdict, "Scripted demo.", changed_decision=changed
        )

    # Sitting 3: check the second fund, open its worst flag and leave it, then answer one possible match.
    telemetry.set_session(str(uuid.uuid4()))
    second = tools["check_lenders"](funds["demo-fund-ii"]).structured_content
    rows = [second["rows"][i] for i in second["ranked"]]
    worst = next(r for r in rows if r["flag"] in actions.LEVELS)
    actions.on_flag(
        engine.store, LOCAL, worst["name"], worst["as_of"], actions.OPENED, source=DEMO
    )
    name, item = next((r["name"], c) for r in rows for c in r["to_confirm"])
    tools["confirm_match"](name, item["mention_key"], False, "Scripted demo.")

    # Sitting 4: check the first fund again. Same flags, so the number of flags must not move.
    telemetry.set_session(str(uuid.uuid4()))
    tools["check_lenders"](funds["demo-fund-i"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=DEMO_DB)
    print(f"Wrote {make(ap.parse_args().out)}")


if __name__ == "__main__":
    main()
