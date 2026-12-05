"""What a person does with an answer: one row per event in the action_events table, next to run_metrics.

A flag is one company in one quarter for one person. Showing it three times is still one flag, because every event
about it carries the same `output_id`. That id is a random UUID. The decision store (erm/store.py) remembers which
flag it belongs to, through a keyed hash, so the metrics file holds no name and nothing made from a name.

Example: KnowBe4 is flagged in the app and later in chat, then the analyst says "early warning". The file gets
shown, shown, confirmed, all under one id: one flag, one verdict. With a new id each time it would read as two
flags with one verdict, and the share acted on would be half the truth.

A failed write logs `metrics_write_failed` and never stops the person's work.
"""

from __future__ import annotations

import datetime as dt
import logging
import sqlite3
import uuid

from erm import telemetry
from erm.store import Store
from erm.textparse import core

SHOWN, OPENED = "shown", "opened"
CONFIRMED, DISMISSED = "confirmed", "dismissed"
DECISION_CHANGED, DECISION_UNCHANGED = "decision_changed", "decision_unchanged"
MATCH_SAME, MATCH_DIFFERENT = "match_same", "match_different"
FLAG_EVENTS = (
    SHOWN,
    OPENED,
    CONFIRMED,
    DISMISSED,
    DECISION_CHANGED,
    DECISION_UNCHANGED,
)
MATCH_EVENTS = (MATCH_SAME, MATCH_DIFFERENT)

# The engine's flag levels and the labels people see, both accepted.
LEVELS = {
    "flagged": "flagged",
    "Flagged": "flagged",
    "worth_a_look": "worth_a_look",
    "Worth a look": "worth_a_look",
}

CREATE = (
    "CREATE TABLE IF NOT EXISTS action_events (event_id TEXT PRIMARY KEY, output_id TEXT NOT NULL,"
    " request_id TEXT, session_id TEXT, source TEXT, at TEXT, event TEXT, flag_level TEXT)"
)

log = logging.getLogger("erm.actions")


def _write(events: list[tuple[str, str, str | None]], source: str | None) -> None:
    """(output_id, event, flag_level) for each event, all in one transaction."""
    ids = telemetry.current()
    request_id = ids["request_id"] or str(uuid.uuid4())
    source = source or ids["source"]
    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    path = telemetry.current_metrics_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as con:
        con.execute(CREATE)
        con.executemany(
            "INSERT INTO action_events VALUES (?,?,?,?,?,?,?,?)",
            [
                (
                    str(uuid.uuid4()),
                    oid,
                    request_id,
                    ids["session_id"],
                    source,
                    now,
                    event,
                    level,
                )
                for oid, event, level in events
            ],
        )


def flags_shown(
    store: Store,
    owner: str,
    flags: list[tuple[str, str, str | None]],
    source: str | None = None,
) -> None:
    """Record the flags a person was just shown. `flags` is (company, quarter, level); rows with no flag are skipped.
    Does nothing outside a run, like telemetry.count, unless the caller names its `source`."""
    if not (source or telemetry.current()["source"]):
        return
    flagged = [(n, q, LEVELS[lv]) for n, q, lv in flags if lv in LEVELS]
    if not flagged:
        return
    try:
        _write(
            [
                (store.output_id(owner, "flag", core(n), q), SHOWN, lv)
                for n, q, lv in flagged
            ],
            source,
        )
    except (sqlite3.Error, OSError) as e:
        log.warning("metrics_write_failed", extra={"error_type": type(e).__name__})


def on_flag(
    store: Store,
    owner: str,
    name: str,
    quarter: str,
    event: str,
    source: str | None = None,
) -> None:
    """Record what a person did with one flag: opened, confirmed, dismissed, or whether it changed their decision."""
    if event not in FLAG_EVENTS:
        raise ValueError(f"unknown event: {event}")
    _one(store, owner, ("flag", core(name), quarter), event, source)


def on_match(store: Store, owner: str, pair_id: str, same: bool) -> None:
    """Record a person's answer on a possible match. Does nothing outside a run, like telemetry.count."""
    if telemetry.current()["request_id"]:
        _one(
            store,
            owner,
            ("match", pair_id),
            MATCH_SAME if same else MATCH_DIFFERENT,
            None,
        )


def _one(
    store: Store, owner: str, ref: tuple[str, ...], event: str, source: str | None
) -> None:
    with telemetry.request():
        try:
            _write([(store.output_id(owner, *ref), event, None)], source)
            log.info("action_recorded", extra={"action": event})
        except (sqlite3.Error, OSError) as e:
            log.warning("metrics_write_failed", extra={"error_type": type(e).__name__})
