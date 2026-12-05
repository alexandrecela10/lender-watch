# M0 baseline: what we measure today

Checked 2026-12-04 at commit `1283d39`. No LP analyst or risk specialist has used the tool.

**Bottom line.** We can say the tool ran and what it cost. We can't say whether anyone acted on an answer. And a usage count today would count our own tests as people.

## The ladder

Each rung answers a harder question than the one above it.

| Rung | Question | Measured today | Not measured today |
|---|---|---|---|
| Usage | Did it run? | One row per run in `data/metrics.sqlite`: source, time, names in, duration (`erm/telemetry.py`) | Who ran it. Whether the run was a person, a test or a demo |
| Quality | Was it right? | `make evals`: precision 1.000, recall 0.936 on 1,028 pairs labelled by Claude. Names needing a person's review, per run | Accuracy against labels made by a person: 0 exist |
| Cost | What did it cost? | Judge calls and dollars per run. Alert judge calls are not in the run record | Cost per flag someone used |
| Action | Did a person do something with it? | Match answers and alert verdicts, each in the decision store | Flags shown, flags opened, flags ignored. So no share can be computed |
| Impact | Was it worth it? | Nothing | Time saved. Whether a decision changed |

## Real records on this computer

`data/metrics.sqlite` in the main checkout holds 7 runs, from 7 and 8 November 2026. All come from building the tool.

| Runs | Names checked (repeats counted) | Matched | Needing review | Flagged | Worth a look | Judge calls | Judge cost |
|---|---|---|---|---|---|---|---|
| 7 | 42 | 14 | 20 | 13 | 7 | 24 | $0.11 |

"Of the companies flagged, how many did someone open, confirm or dismiss?" has no answer. No such field exists.

## Does a newer Lender Watch already record actions?

Yes, in part. It's in this repo, on the latest `origin/main`. The main checkout is older and doesn't have it.

| Tool | What it records | What M1 still needs |
|---|---|---|
| `mark_alert` | A person's verdict on one alert, in the `marks` table (`erm/store.py`) | The flags nobody gave a verdict on. Without them there is no share |
| `confirm_match` | A person's yes or no on a possible match, in `decisions` | A count in the metrics file |
| `what_changed` | Two saved runs, in `data/runs/` | Which flags the person was shown |
| `get_measure`, `read_letter`, `confirm_event`, `explain_change` | Prototype on synthetic data | Nothing. Out of scope |

So M1 shrinks. It reuses `mark_alert` and `confirm_match`, and adds the missing half: flags shown, flags opened, and a verdict in the review app.

## Two problems found

1. **Tests look like people.** `make test` in a fresh copy of the repo wrote 245 rows to `data/metrics.sqlite`. No person was involved. 23 rows carry the tags `mcp`, `desk`, `service_api` or `service_mcp`, the same tags real use gets. They add 52 names and 22 flags. M1 fixes the cause. M2 counts nothing as real use until a start date is set.
2. **`mark_alert` logs an id made from a company name.** `erm/alert_tools.py` writes the alert id to the log, and that id is a hash that includes the name. `specs/instrumentation-state.json` forbids this. M1 removes it from the log line.
