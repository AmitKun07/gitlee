# Gitlee Advanced Analytics & Developer Intelligence

This document describes the metric formulas, data availability boundaries, coverage guarantees, and deterministic rule-based insights implemented in **Phase 1C.5**.

---

## 1. Data Availability Matrix

| Domain | Persisted Source | Coverage & Behavior | Known Limitation |
|---|---|---|---|
| GitHub Contributions | `github_activities` (`contribution_type='total'`) | Daily local contribution totals when synced via GraphQL | Requires `GITHUB_TOKEN`; missing/unsynced periods are marked `unavailable`, never `0` |
| GitHub Public Events | `github_events` | Recent public event counts (`event_type`, `repo_name`) | Bounded recent Events API stream; kept strictly separate from calendar contributions |
| GitHub Languages | *Not persisted* | Reported cleanly as `unavailable` | Never fabricated from public events |
| LeetCode Submissions | `leetcode_submissions` | Persisted status, language, and timestamps normalized to developer timezone | Public `recentSubmissionList` (~20 latest items/sync) does not cover lifetime submissions |
| LeetCode Solved Totals | `leetcode_profiles` | Easy / Medium / Hard / Total solved & ranking at last sync | Cumulative snapshot; does not provide per-day historical solve dates |
| Unified Daily Activity | `daily_activities` | Combined daily counts & intensity in developer IANA timezone | Reflects only currently linked & synced providers |

---

## 2. Core Analytics Metrics (`backend/app/core/analytics_metrics.py`)

- **Total Recorded Activity**: `sum(github_count + leetcode_count)` over persisted `daily_activities` inside `[from_date, to_date]`.
- **Active Days**: Count of dates in `[from_date, to_date]` with `total_activity > 0`.
- **Observed Coverage Bounds**: Intersection of `[from_date, to_date]` with union of synced provider bounds (`[obs_start, obs_end]`). If no synced provider intersects the requested period, `observed_coverage_days = 0`, and ratios/inactivity gaps return `null` rather than counting unknown history as inactive.
- **Active Day Ratio**: `active_days_in_coverage / observed_coverage_days` (`[0.0, 1.0]`).
- **Weekly Consistency Ratio**: `active_weeks_in_coverage / observed_weeks_in_coverage` using Monday–Sunday weeks intersecting `[obs_start, obs_end]`.
- **Monthly Consistency Ratio**: `active_months_in_coverage / observed_months_in_coverage` using `YYYY-MM` calendar months intersecting `[obs_start, obs_end]`.
- **Longest Inactivity Gap**: Longest contiguous run of zero-activity dates strictly inside `[obs_start, obs_end]`.

---

## 3. Developer Intelligence Engine (`backend/app/intelligence/`)

The engine runs five pure analyzers (`consistency`, `github`, `leetcode`, `trends`, `balance`) and three rule modules (`consistency_rules`, `development_rules`, `problem_solving_rules`).

### Controlled Insight Categories
- `consistency`
- `github_activity`
- `leetcode_activity`
- `problem_solving`
- `development_trend`
- `platform_balance`
- `improvement`

### Fairness & Epistemic Rules
1. **No Composite Developer Score**: Dimensions (`consistency`, `github_engineering`, `problem_solving`, `platform_balance`) are reported independently with status and caveats.
2. **Prior-Period Comparability Guard**: Trend comparisons evaluate `[from_date, to_date]` against the immediately preceding equal-length window; if `previous_covered_days == 0`, the comparison returns `comparable: false` (`insufficient_data`) instead of emitting false `+100%` spikes.
3. **Traceable Evidence**: Every `InsightItem` carries raw `evidence`, exact `period`, `data_quality` (`high` | `partial` | `limited`), and optional `recommended_action`.
4. **AI-Ready Grounded Context**: Every report emits a compact `ai_ready_context` dictionary (`schema_version: "1.0"`) ready for downstream summarization or MCP exposure without requiring external LLM API calls.
