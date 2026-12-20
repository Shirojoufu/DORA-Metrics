# Flaky test report

**Runs analysed:** 16 (11 on main, 5 from pull requests) · **Tests tracked:** 34 · **Flaky:** 0 (🔴 0 critical, 🟠 0 high, 🟡 0 medium, ⚪ 0 low) · **Consistently failing:** 0 · **Fixed flakes:** 0

## This run

main (merge of #31) · commit `8c710cc` · Count incidents as failures, add JSON output, and fix the Postgres 19 upgrade (#31)

All 34 tests passed.

## Flaky tests

No flaky tests detected: no test has both passed and failed on the same code.

## Trends

```mermaid
xychart-beta
    title "First-attempt pass rate (%), last 16 runs"
    x-axis "Run" [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
    y-axis "Pass rate" 0 --> 100
    line [100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0, 100.0]
```

```mermaid
xychart-beta
    title "Flaky failures per run, last 16 runs"
    x-axis "Run" [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
    y-axis "Flaky failures" 0 --> 1
    bar [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
```

```mermaid
xychart-beta
    title "Line coverage (%), last 16 runs"
    x-axis "Run" [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16]
    y-axis "Coverage" 0 --> 100
    line [89.82, 89.82, 89.82, 89.82, 89.82, 89.82, 89.82, 89.82, 89.82, 89.82, 89.82, 89.82, 89.82, 89.82, 93.39, 93.39]
```

<details><summary>Run key</summary>

| Run | Commit | Where | Date |
| --- | --- | --- | --- |
| 1 | `909826c` | PR #8 | 2026-10-22 |
| 2 | `62115d0` | PR #8 | 2026-10-22 |
| 3 | `cc5389e` | main (merge of #8) | 2026-10-22 |
| 4 | `6850eda` | PR #9 | 2026-10-22 |
| 5 | `dcfdd75` | main (merge of #9) | 2026-10-22 |
| 6 | `50dc8f3` | PR #10 | 2026-10-22 |
| 7 | `605187c` | main (merge of #10) | 2026-10-22 |
| 8 | `26da741` | main (merge of #12) | 2026-10-28 |
| 9 | `a62331b` | main (merge of #11) | 2026-10-28 |
| 10 | `5f368af` | main (merge of #20) | 2026-11-18 |
| 11 | `49a2d2e` | main (merge of #18) | 2026-11-18 |
| 12 | `a82ea64` | main (merge of #14) | 2026-11-18 |
| 13 | `d2e1ce3` | main (merge of #28) | 2026-12-20 |
| 14 | `4950890` | main (merge of #26) | 2026-12-20 |
| 15 | `2b2f7c6` | PR #31 | 2026-12-20 |
| 16 | `8c710cc` | main (merge of #31) | 2026-12-20 |

</details>

## Coverage

**Total:** 93.39% of 348 statements (+3.57 vs main at `4950890`) · **This change:** 97.0% of 100 changed statements covered

### Untested lines in this change

| File | Uncovered changed lines |
| --- | --- |
| `src/dora_metrics/cli.py` | 168-170 |

Changed files no test executed: `grafana/build_dashboard.py`

## Graph data

- `runs.csv`: one row per run: pass rate, failures, flaky failures, coverage, diff coverage
- `runs.json`: same as runs.csv, as JSON
- `test_outcomes.csv`: every test attempt in every run (long format, for heatmaps)
- `flaky_tests.json`: flaky and failing tests with stats, onset and per-run timeline
- `coverage_files.csv`: per-file coverage for the latest run with coverage
- `coverage_gaps.json`: files below threshold, never-executed files, uncovered changed lines
