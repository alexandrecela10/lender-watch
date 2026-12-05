Now: built, waiting for Alexandre's review | Next: the first real user | Blocked: nothing

**Answered, 2026-12-04.** Minutes to check one company by hand: 15, Claude's estimate at Alexandre's request. It's 10 to find the loans plus 5 to check the matches, as in the opportunity analysis. Nobody has timed it. To replace it, time one analyst and edit `evals/impact.yaml`.

# Progress: from usage logs to adoption and business impact

Source: `intent/adoption-and-impact.md`.

```mermaid
flowchart LR
  M0[M0 Baseline] --> M1[M1 Action events] --> M2[M2 Impact report] --> M3[M3 One-page view] --> M4[M4 Applied AI scenario]
  classDef done fill:#c8e6c9,color:#000
  classDef doing fill:#ffe0b2,color:#000
  classDef todo fill:#eeeeee,color:#000
  class M0,M1,M2,M3,M4 done
```

| Date | Milestone | What changed | Evidence | Learning note |
|---|---|---|---|---|
| 2026-12-04 | M0 Baseline | Wrote down what is measured on five rungs; found that tests look like real use | `490 passed in 463.15s`; `All checks passed!`; evals `PASS`; [baseline](M0-baseline.md) | [09](../learn/09-what-we-measure-today.md) |
| 2026-12-04 | M1 Action events | Flags shown, opened, confirmed and dismissed are recorded with random ids. The app asks two questions per flag. Tests no longer write to the real metrics file | `504 passed in 419.60s`; `All checks passed!`; [screenshot](img/M1-flag-question.png) | [10](../learn/10-recording-what-people-do.md) |
| 2026-12-04 | M2 Impact report | `make impact` writes the report and two charts. Real use is 0 until a start date is set. Hours saved waited for the minutes, set later the same day | `520 passed in 406.84s`; `All checks passed!`; [report](../../outputs/impact/report.md); [chart](img/M2-funnel.png) | [11](../learn/11-the-metrics-tree.md) |
| 2026-12-04 | M3 One-page view | `outputs/impact/index.html`: funnel, formula, quality, cost and metrics tree in one file that opens offline | `527 passed in 388.09s`; `All checks passed!`; [page](../../outputs/impact/index.html); [screenshot](img/M3-page.png) | [12](../learn/12-one-page-view.md) |
| 2026-12-04 | M4 Applied AI scenario | How a private equity fund would judge the tool, the metrics tree for any AI workflow, three ways the metrics lie | `527 passed in 388.09s`; `All checks passed!`; evals `PASS` | [scenario](../learn/applied-ai-in-a-pe-fund.md) |
| 2026-12-04 | After M4 | Independent check found app clicks saved under the wrong session. Fixed, with a test that failed before the fix. All 11 screen checks met | `528 passed in 372.62s`; `All checks passed!`; evals `PASS`; workbook 65 loans, 0 without a filing link | [10](../learn/10-recording-what-people-do.md) |
| 2026-12-04 | Minutes set | 15 minutes per manual check, shown with its source. The page gives 0.5 hours for 2 demo flags, labelled as not a saving | `529 passed in 380.73s`; `All checks passed!`; [report](../../outputs/impact/report.md) | [11](../learn/11-the-metrics-tree.md) |
