import re
from datetime import date
from typing import Literal

ProviderName = Literal["github", "leetcode"]
ActivityType = Literal["none", "github", "leetcode", "both"]

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]+$")
MAX_RANGE_DAYS = 731


def validate_slug(value: str) -> str:
    """Validate and normalize a Gitlee developer slug."""
    cleaned = value.strip().lower()
    if not cleaned or len(cleaned) > 100 or not SLUG_PATTERN.match(cleaned):
        raise ValueError(
            "Developer slug must be 1-100 lowercase alphanumeric characters or hyphens"
        )
    return cleaned


def validate_provider_username(value: str, provider_label: str = "provider") -> str:
    """Validate a GitHub or LeetCode username for safe URL path interpolation."""
    cleaned = value.strip()
    if not cleaned or len(cleaned) > 100 or not USERNAME_PATTERN.match(cleaned):
        raise ValueError(
            f"Invalid {provider_label} username '{value}': must be 1-100 characters "
            "(letters, digits, '.', '_', '-')"
        )
    return cleaned


def validate_optional_iso_date(value: str | None, field_name: str) -> date | None:
    """Parse an optional YYYY-MM-DD date string with an actionable error message."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        raise ValueError(f"{field_name} must be a valid YYYY-MM-DD date string, not empty")
    try:
        return date.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be formatted as YYYY-MM-DD (got '{value}')") from exc


def validate_date_range(
    start_date_str: str | None,
    end_date_str: str | None,
    *,
    max_days: int = MAX_RANGE_DAYS,
) -> tuple[date | None, date | None]:
    """Validate optional start/end date ordering and maximum span matching backend rules."""
    start = validate_optional_iso_date(start_date_str, "start_date")
    end = validate_optional_iso_date(end_date_str, "end_date")
    if start is not None and end is not None:
        if start > end:
            raise ValueError("start_date must be on or before end_date")
        if (end - start).days > max_days:
            raise ValueError(f"Date range must not exceed {max_days} days")
    return start, end
