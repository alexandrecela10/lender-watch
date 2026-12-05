"""Save and load a run: one check of a list against lender filings, kept so a later check can be compared with it.

A run is exactly what `assist.check_list` returns, plus four fields:
- `run_id`: unique, set when the run is made.
- `ran_at`: when it ran, UTC, ISO 8601.
- `list_id`: which list was checked (a tracker's list id, or "pasted").
- `list_hash`: a hash of the sorted names, so two runs on different lists are never compared as if they were one.

Runs are JSON files under data/runs/ (git-ignored, they hold company names). Nothing here logs a company name.

Make a run from the command line:
    uv run python -m erm.runs data/demo/sample_list.csv --list-id demo [--as-of 2026-03-31] [--out data/runs]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import logging
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS_DIR = ROOT / "data/runs"
RUN_FIELDS = ("run_id", "ran_at", "list_id", "list_hash")
CHECK_FIELDS = (
    "rows",
    "counts",
    "as_of",
    "compared_with",
    "data_version",
    "rule_version",
)

log = logging.getLogger("erm.runs")


def list_hash(names: list[str]) -> str:
    """Same names in any order, case or spacing give the same hash. Duplicates count once."""
    clean = sorted(
        {" ".join(str(n).split()).casefold() for n in names if str(n).strip()}
    )
    return hashlib.sha256("\n".join(clean).encode()).hexdigest()[:16]


def _utc(ran_at: dt.datetime | None) -> dt.datetime:
    ran_at = ran_at or dt.datetime.now(dt.UTC)
    return ran_at.astimezone(dt.UTC).replace(microsecond=0)


def make_run(
    result: dict,
    list_id: str,
    ran_at: dt.datetime | None = None,
    run_id: str | None = None,
) -> dict:
    """A run from one `check_list` result. The result itself is kept unchanged."""
    missing = [f for f in CHECK_FIELDS if f not in result]
    if missing:
        raise ValueError(f"Not a check_list result, missing: {', '.join(missing)}")
    when = _utc(ran_at)
    lh = list_hash([r["name"] for r in result["rows"]])
    return {
        "run_id": run_id or f"{when:%Y%m%dT%H%M%SZ}-{lh[:8]}-{uuid.uuid4().hex[:6]}",
        "ran_at": when.isoformat().replace("+00:00", "Z"),
        "list_id": str(list_id),
        "list_hash": lh,
        **result,
    }


def check_and_make_run(
    engine,
    rows: list[dict],
    list_id: str,
    as_of: str | None = None,
    ran_at: dt.datetime | None = None,
    source: str = "runs",
) -> dict:
    """Check a list ({name, sector?, sponsor?} each) and return it as a run."""
    from erm import assist
    from erm.connectors.bdc import PROFILE

    result = assist.check_list(
        engine, rows, PROFILE, as_of=as_of, source=source, record_shown=False
    )
    return make_run(result, list_id, ran_at=ran_at)


def save_run(run: dict, folder: Path | str = RUNS_DIR) -> Path:
    """Write the run as <run_id>.json. Refuses to overwrite a run already saved."""
    _check(run)
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{run['run_id']}.json"
    if path.exists():
        raise FileExistsError(f"Run {run['run_id']} is already saved.")
    path.write_text(json.dumps(run, indent=1, sort_keys=True, default=str) + "\n")
    log.info(
        "run saved",
        extra={
            "run_id": run["run_id"],
            "list_id": run["list_id"],
            "names": run["counts"]["names"],
        },
    )
    return path


def load_run(path_or_id: Path | str, folder: Path | str = RUNS_DIR) -> dict:
    """A saved run, from its file path or its run id."""
    path = Path(path_or_id)
    if not path.suffix:
        path = Path(folder) / f"{path_or_id}.json"
    run = json.loads(path.read_text())
    _check(run)
    return run


def list_runs(folder: Path | str = RUNS_DIR, list_id: str | None = None) -> list[dict]:
    """Saved runs, oldest first by `ran_at`, optionally for one list only."""
    folder = Path(folder)
    if not folder.exists():
        return []
    runs = [load_run(p) for p in sorted(folder.glob("*.json"))]
    if list_id is not None:
        runs = [r for r in runs if r["list_id"] == str(list_id)]
    return sorted(runs, key=lambda r: (r["ran_at"], r["run_id"]))


def latest_run(
    folder: Path | str = RUNS_DIR, list_id: str | None = None
) -> dict | None:
    runs = list_runs(folder, list_id)
    return runs[-1] if runs else None


def _check(run: dict) -> None:
    missing = [f for f in (*RUN_FIELDS, *CHECK_FIELDS) if f not in run]
    if missing:
        raise ValueError(f"Not a run, missing: {', '.join(missing)}")


def read_list(path: Path | str) -> list[dict]:
    """The {name, sector, sponsor} rows of a .csv or .xlsx list, first sheet with a name column."""
    from erm import assist

    for rows in assist.read_workbook(str(path)).values():
        found = assist.list_from_sheet(rows)
        if found:
            return found
    raise ValueError(f"No column of company names found in {Path(path).name}.")


def public_engine():
    """The engine on the public sample, with a private copy of the saved answers so the seed never changes."""
    import shutil
    import tempfile

    from erm.api import Engine

    folder = Path(tempfile.mkdtemp())
    shutil.copy(ROOT / "data/public/decisions.sqlite", folder / "decisions.sqlite")
    return Engine(
        holdings_path=str(ROOT / "data/public/holdings.parquet"),
        store_path=str(folder / "decisions.sqlite"),
        index_cache=str(Path(tempfile.gettempdir()) / "erm_index.pkl"),
    )


def full_engine():
    from erm.api import Engine

    return Engine()


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Check a list and save the run.")
    ap.add_argument("list_path")
    ap.add_argument("--list-id", required=True)
    ap.add_argument("--as-of", default=None)
    ap.add_argument("--out", default=str(RUNS_DIR))
    ap.add_argument(
        "--ran-at", default=None, help="ISO time, UTC; only for fixed fixtures"
    )
    ap.add_argument("--run-id", default=None, help="only for fixed fixtures")
    ap.add_argument(
        "--public",
        action="store_true",
        help="use the public sample in data/public/, as the test fixtures do",
    )
    a = ap.parse_args(argv)

    engine = public_engine() if a.public else full_engine()
    rows = read_list(a.list_path)
    result_run = check_and_make_run(
        engine,
        rows,
        a.list_id,
        as_of=a.as_of,
        ran_at=dt.datetime.fromisoformat(a.ran_at) if a.ran_at else None,
    )
    if a.run_id:
        result_run["run_id"] = a.run_id
    path = save_run(result_run, a.out)
    print(f"Saved run {result_run['run_id']} ({result_run['as_of']}) to {path}")


if __name__ == "__main__":
    main()
