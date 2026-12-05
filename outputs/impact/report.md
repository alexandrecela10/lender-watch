# Lender Watch: adoption and impact

Made by `make impact` on 2026-12-04. Don't edit by hand.

**Nobody uses it yet.** No start date for real use is set in `evals/impact.yaml`, so real runs are 0. Impact is unobserved.

## Recorded runs

| | Real use | Builder runs (building and testing) |
|---|---|---|
| Runs | 0 | 7 |
| Names checked, repeats counted | 0 | 42 |
| Names a person must settle | 0 | 20 |
| Flags shown, each counted once | 0 | 0 |
| Flags with a person's verdict | 0 | 0 |
| Flags that changed a decision | 0 | 0 |

Flags and verdicts are recorded from 2026-12-04. Earlier runs have none.

## What happens to a flag

**DEMO DATA.** A script ran the real tool on the public demo lists and made the clicks. No person did this, so these numbers say the measuring works. They say nothing about adoption.

![What happened to each flag](funnel.png)

- **North star:** 2 of 4 (50%) flags got a person's verdict.
- **Verdicts:** 1 real warning, 1 not a concern.
- **Decisions changed:** 1 of 2 (50%) verdicts, as the person said.
- **Behind it:** 5 runs, 30 names checked with repeats. Possible matches answered: 1.

## What it could be worth

Hours saved = flags with a person's verdict × minutes per manual check ÷ 60.

| Input | Value | Where it comes from |
|---|---|---|
| Flags with a person's verdict | 2 demo flags | Query `flags_with_verdict` |
| Minutes per manual check | 15 | **Assumption, unobserved.** 10 minutes to find the company's loans, plus 5 to check the matches. An estimate. Nobody has timed it. |
| Hours saved | 0.5 (demo, not a saving) | Formula. An estimate, never measured |

- It counts only flags a person gave a verdict on. A flag nobody read saved nobody time.
- It's a gross figure. The time spent using the tool isn't measured, so it isn't taken off.
- A check that found no flag also saves time. It isn't counted, so that part of the estimate is low.

## Quality and cost

![Quality and cost by run](quality-cost.png)

- **Offline test:** precision 1.000, recall 0.936 on 1,028 pairs. Claude made the labels, not a person.
- **AI judge in builder runs:** 24 calls, $0.11, $1.82 per 100 names, from 6 names. Too few to quote as a rate.
- The judge is off by default. With it off, more names go to a person and the cost is $0.

## The metrics tree

| Layer | Question | Leading metric (moves first) | Lagging metric (proves it) | Must not get worse |
|---|---|---|---|---|
| Adoption | Do people use it? | Lists checked per week | Flags with a person's verdict, share of flags shown (**north star**) | Demo or test runs counted as use: 0 |
| Quality | Is it right? | Names a person must settle, share | Confirmed flags, share of verdicts | Precision at least 0.97, recall at least 0.90 (`make evals`) |
| Cost | What does it cost? | AI judge dollars per 100 names | AI judge dollars per flag with a verdict | No call to the judge unless someone turns it on |
| Impact | Was it worth it? | Hours saved, by the formula | Flags that changed a decision, share of verdicts | No hours shown without the assumption beside them |

Not computed yet: lists checked per week, and judge dollars per flag with a verdict. Both need real use.

## How each number is computed

Each query runs once per group: `real`, `builder` or `demo`. `flags` is the view at the end.

| Number | Meaning | Query |
|---|---|---|
| `runs` | Lists or companies checked, one per request | `SELECT count(*) FROM runs WHERE grp = :grp AND names_in > 0` |
| `sessions` | Separate sittings. Not people: there is no login | `SELECT count(DISTINCT session_id) FROM runs WHERE grp = :grp AND names_in > 0` |
| `names` | Names checked, repeats counted | `SELECT coalesce(sum(names_in), 0) FROM runs WHERE grp = :grp` |
| `needing_review` | Names the tool could not settle alone, repeats counted | `SELECT coalesce(sum(names_needing_review), 0) FROM runs WHERE grp = :grp` |
| `flags_shown` | Flags a person was shown, each counted once | `SELECT count(*) FROM flags WHERE grp = :grp` |
| `flags_looked_at` | Of those, opened or given a verdict | `SELECT count(*) FROM flags WHERE grp = :grp AND looked_at` |
| `flags_with_verdict` | Of those, a person said real warning or not a concern | `SELECT count(*) FROM flags WHERE grp = :grp AND verdict IS NOT NULL` |
| `confirmed` | Latest verdict is a real warning | `SELECT count(*) FROM flags WHERE grp = :grp AND verdict = 'confirmed'` |
| `dismissed` | Latest verdict is not a concern | `SELECT count(*) FROM flags WHERE grp = :grp AND verdict = 'dismissed'` |
| `decisions_changed` | The person said it changed what they plan to do | `SELECT count(*) FROM flags WHERE grp = :grp AND verdict IS NOT NULL AND decision = 'decision_changed'` |
| `matches_answered` | Possible matches a person answered, each counted once | `SELECT count(DISTINCT output_id) FROM events WHERE grp = :grp AND event IN ('match_same', 'match_different')` |
| `judge_calls` | Live calls to the AI judge for name matches | `SELECT coalesce(sum(judge_calls), 0) FROM runs WHERE grp = :grp` |
| `judge_cost` | What those calls cost in dollars. Empty when any call had no known price | `SELECT CASE WHEN count(*) = count(judge_cost_usd) THEN coalesce(sum(judge_cost_usd), 0) END FROM runs WHERE grp = :grp` |
| `names_with_judge` | Names in runs where the AI judge answered at least once. A run with the judge on and no answer is left out: its $0 would make the judge look cheaper | `SELECT coalesce(sum(names_in), 0) FROM runs WHERE grp = :grp AND judge_calls > 0` |

```sql
CREATE VIEW flags AS
SELECT grp, output_id,
       max(event IN ('opened', 'confirmed', 'dismissed')) AS looked_at,
       (SELECT event FROM events v WHERE v.grp = e.grp AND v.output_id = e.output_id
         AND event IN ('confirmed', 'dismissed') ORDER BY seq DESC LIMIT 1) AS verdict,
       (SELECT event FROM events v WHERE v.grp = e.grp AND v.output_id = e.output_id
         AND event IN ('decision_changed', 'decision_unchanged') ORDER BY seq DESC LIMIT 1) AS decision
FROM events e GROUP BY grp, output_id HAVING max(event = 'shown')
```
