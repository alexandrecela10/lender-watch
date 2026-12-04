"""The scheduled run: after each lender data refresh, check the list again, save the run, and send only what changed.

Safe to run as often as you like (hourly from cron or launchd). It checks the list only when something it depends on
moved since the last saved run for that list: the lender data (`data_version`), the flag rule (`rule_version`) or
the list itself (`list_hash`). Otherwise it does nothing and says so.

    uv run python -m erm.watch data/demo/sample_list.csv --list-id demo [--public] [--send]

Without --send the digest goes to data/outbox/. With --send it also goes by email, if every SMTP setting is in .env.
Logs carry run ids and counts, never company names.
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
from collections.abc import Callable
from pathlib import Path

from erm import changes as changes_mod
from erm import digest, runs

log = logging.getLogger("erm.watch")


def _stale(
    previous: dict | None, data_version: str, rule_version: str, lh: str
) -> str | None:
    """Why a new run is needed, or None when the last run still holds."""
    if previous is None:
        return "first run for this list"
    if previous["data_version"] != data_version:
        return "new lender data"
    if previous["rule_version"] != rule_version:
        return "new flag rule"
    if previous["list_hash"] != lh:
        return "the list changed"
    return None


def run_after_refresh(
    check: Callable[[list[dict]], dict],
    rows: list[dict],
    list_id: str,
    data_version: str,
    rule_version: str,
    runs_dir: Path | str = runs.RUNS_DIR,
    outbox: Path | str = digest.OUTBOX,
    send: bool = False,
    env: dict | None = None,
    smtp=None,
    now: dt.datetime | None = None,
    review: Callable[[dict, dict], dict] | None = None,
) -> dict:
    """One scheduled pass. `check(rows)` returns a check_list result; the engine stays outside, so tests need none.

    Returns what happened as counts and paths, without company names.
    """
    previous = runs.latest_run(runs_dir, list_id)
    lh = runs.list_hash([r["name"] for r in rows])
    why = _stale(previous, data_version, rule_version, lh)
    if why is None:
        log.info("no new data", extra={"list_id": list_id})
        return {
            "status": "no_new_data",
            "list_id": list_id,
            "last_run": previous["run_id"],
        }

    new = runs.make_run(check(rows), list_id, ran_at=now)
    run_path = runs.save_run(new, runs_dir)
    out = {
        "status": "ran",
        "why": why,
        "list_id": list_id,
        "run_id": new["run_id"],
        "run_path": str(run_path),
        "digest_path": None,
        "sent": False,
    }
    if previous is None:
        log.info("first run saved, nothing to compare", extra={"run_id": new["run_id"]})
        return {**out, "changes": None}

    found = changes_mod.compare(previous, new)
    out["changes"] = found["counts"]
    if not digest.has_changes(found):
        log.info("ran, nothing changed", extra={"run_id": new["run_id"]})
        return out

    verdicts = review(found, new) if review else None
    if verdicts:
        out["review"] = verdicts["counts"]
    msg = digest.build(found, verdicts)
    out["digest_path"] = str(digest.write_outbox(msg, outbox))
    if send:
        config = digest.smtp_config(env if env is not None else {})
        if config is None:
            out["not_sent"] = "SMTP settings missing in .env, digest kept in the outbox"
        else:
            digest.send(msg, config, **({"smtp": smtp} if smtp else {}))
            out["sent"] = True
    log.info(
        "ran, changes found",
        extra={"run_id": new["run_id"], **found["counts"], "sent": out["sent"]},
    )
    return out


def read_sizes(path: Path | str, portfolio: str | None) -> dict[str, float | None]:
    """Company name to investment size (US$m) from a tracker portfolios.json. Unknown sizes go to a person."""
    import json

    data = json.loads(Path(path).read_text())
    found = [p for p in data["portfolios"] if portfolio in (None, p["id"])]
    if not found:
        raise ValueError(f"No portfolio {portfolio!r} in {Path(path).name}.")
    return {
        c["name"]: c.get("investment_size_usd_m") for p in found for c in p["companies"]
    }


def _reviewer(a, env: dict):
    """The review step for the scheduled run. Claude judges only with LW_ALERT_JUDGE=1 and a key."""
    from erm import alert_judge, alert_review
    from erm.store import Store

    sizes = read_sizes(a.sizes, a.portfolio)
    judge = None
    if alert_judge.enabled(env):
        from erm.api import default_client

        client = default_client()
        judge = alert_judge.make_judge(client) if client else None
    store = Store(a.store)
    return lambda found, new: alert_review.review(found, new, sizes, store, judge=judge)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        description="Check a list after a data refresh and report what changed."
    )
    ap.add_argument("list_path")
    ap.add_argument("--list-id", required=True)
    ap.add_argument(
        "--public", action="store_true", help="use the public sample in data/public/"
    )
    ap.add_argument("--runs-dir", default=str(runs.RUNS_DIR))
    ap.add_argument("--outbox", default=str(digest.OUTBOX))
    ap.add_argument(
        "--sizes",
        default=None,
        help="investment sizes for the review policy: a tracker portfolios.json (with --portfolio)",
    )
    ap.add_argument("--portfolio", default=None, help="portfolio id inside --sizes")
    ap.add_argument(
        "--store",
        default=str(runs.ROOT / "data/decisions.sqlite"),
        help="where marks on alerts are saved",
    )
    ap.add_argument(
        "--send",
        action="store_true",
        help="also email the digest, if .env has SMTP settings",
    )
    a = ap.parse_args(argv)

    import os

    from erm import assist, telemetry
    from erm.connectors.bdc import PROFILE

    telemetry.configure()
    env = dict(os.environ)
    if a.send:
        from dotenv import dotenv_values

        env.update({k: v for k, v in dotenv_values(".env").items() if v is not None})
    engine = runs.public_engine() if a.public else runs.full_engine()
    result = run_after_refresh(
        lambda rows: assist.check_list(
            engine, rows, PROFILE, source="watch", record_shown=False
        ),
        runs.read_list(a.list_path),
        a.list_id,
        data_version=engine.data_version,
        rule_version=PROFILE.rule_version,
        runs_dir=a.runs_dir,
        outbox=a.outbox,
        send=a.send,
        env=env,
        review=_reviewer(a, env) if a.sizes else None,
    )
    if result["status"] == "no_new_data":
        print(f"No new lender data since run {result['last_run']}. Nothing to do.")
        return
    print(f"Saved run {result['run_id']} ({result['why']}).")
    if result.get("changes") is None:
        print("First run for this list, so nothing to compare yet.")
    elif result["digest_path"]:
        print(f"Digest written to {result['digest_path']}.")
        if result.get("review"):
            r = result["review"]
            print(
                f"Review: {r['person']} to a person, {r['judge']} to Claude, {r['wait']} waiting, "
                f"{r['check']} of Claude's for a person to check."
            )
        print(
            "Emailed."
            if result["sent"]
            else result.get("not_sent", "Not emailed (no --send).")
        )
    else:
        print("Nothing changed.")


if __name__ == "__main__":
    main()
