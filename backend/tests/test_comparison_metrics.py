from datetime import date, datetime

from app.core.comparison_metrics import (
    align_time_series,
    compare_numeric_metric,
    detect_coverage_warnings,
)
from app.schemas.activity import ActivityCoverageSchema, ProviderCoverageItem


def test_compare_numeric_metric_positive_negative_tie_and_zero_denominator() -> None:
    pos = compare_numeric_metric(
        metric="total_solved",
        label="Total solved",
        unit="problems",
        developer_a_value=150,
        developer_b_value=100,
        status_a="available",
        status_b="available",
    )
    assert pos.difference == 50
    assert pos.difference_percentage == 50.0
    assert pos.outcome == "developer_a"
    assert pos.status == "available"

    neg = compare_numeric_metric(
        metric="followers",
        label="Followers",
        unit="followers",
        developer_a_value=20,
        developer_b_value=80,
        status_a="available",
        status_b="available",
    )
    assert neg.difference == -60
    assert neg.difference_percentage == -75.0
    assert neg.outcome == "developer_b"

    tied = compare_numeric_metric(
        metric="public_repos",
        label="Public repositories",
        unit="repositories",
        developer_a_value=12,
        developer_b_value=12,
        status_a="available",
        status_b="available",
    )
    assert tied.difference == 0
    assert tied.difference_percentage == 0.0
    assert tied.outcome == "tie"

    zero_base = compare_numeric_metric(
        metric="recorded_contributions",
        label="Recorded contributions",
        unit="contributions",
        developer_a_value=10,
        developer_b_value=0,
        status_a="available",
        status_b="available",
    )
    assert zero_base.difference == 10
    assert zero_base.difference_percentage is None
    assert zero_base.outcome == "developer_a"
    assert "undefined" in (zero_base.explanation or "")


def test_compare_numeric_metric_lower_is_better_and_unavailable_states() -> None:
    rank = compare_numeric_metric(
        metric="ranking",
        label="Global ranking",
        unit="rank",
        developer_a_value=120,
        developer_b_value=450,
        status_a="available",
        status_b="available",
        higher_is_better=False,
    )
    assert rank.outcome == "developer_a"
    assert rank.difference == -330

    missing = compare_numeric_metric(
        metric="recorded_contributions",
        label="Recorded contributions",
        unit="contributions",
        developer_a_value=50,
        developer_b_value=None,
        status_a="available",
        status_b="unavailable",
    )
    assert missing.status == "unavailable"
    assert missing.outcome == "not_comparable"
    assert missing.difference is None
    assert missing.difference_percentage is None

    partial = compare_numeric_metric(
        metric="recorded_submissions",
        label="Recorded submissions",
        unit="submissions",
        developer_a_value=14,
        developer_b_value=7,
        status_a="available",
        status_b="partial",
    )
    assert partial.status == "partial"
    assert partial.outcome == "developer_a"


def test_align_time_series_distinguishes_zero_in_coverage_from_outside_coverage() -> None:
    points = align_time_series(
        from_date=date(2026, 12, 1),
        to_date=date(2026, 12, 4),
        series_a={date(2026, 12, 2): 5},
        series_b={date(2026, 12, 3): 4},
        covered_a_start=date(2026, 12, 1),
        covered_a_end=date(2026, 12, 4),
        covered_b_start=date(2026, 12, 3),
        covered_b_end=date(2026, 12, 4),
        connected_a=True,
        connected_b=True,
    )
    assert [(p.date.day, p.developer_a, p.developer_b) for p in points] == [
        (1, 0, None),
        (2, 5, None),
        (3, 0, 4),
        (4, 0, 0),
    ]


def test_detect_coverage_warnings_for_disparate_coverage_and_timezones() -> None:
    cov_a = ActivityCoverageSchema(
        github=ProviderCoverageItem(
            connected=True,
            synced=True,
            coverage_start=date(2026, 1, 1),
            coverage_end=date(2026, 12, 19),
            history_complete=True,
        ),
        leetcode=ProviderCoverageItem(
            connected=True,
            synced=True,
            last_synced_at=datetime(2026, 12, 19),
            coverage_start=date(2026, 12, 18),
            coverage_end=date(2026, 12, 19),
            history_complete=False,
        ),
    )
    cov_b = ActivityCoverageSchema(
        github=ProviderCoverageItem(
            connected=True,
            synced=True,
            coverage_start=date(2026, 12, 1),
            coverage_end=date(2026, 12, 19),
            history_complete=False,
        ),
        leetcode=ProviderCoverageItem(connected=False, synced=False, history_complete=False),
    )
    diff_tz, note, warnings = detect_coverage_warnings(
        slug_a="amit",
        slug_b="bob",
        tz_a="Asia/Kolkata",
        tz_b="UTC",
        cov_a=cov_a,
        cov_b=cov_b,
    )
    assert diff_tz is True
    assert "Asia/Kolkata" in note
    assert any("Timezones differ" in w for w in warnings)
    assert any("completeness differs" in w for w in warnings)
    assert any("spans differ significantly" in w for w in warnings)
    assert any("Only one developer has a connected LeetCode" in w for w in warnings)
