from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CacheTTL:
    """Centralized Redis TTL policies (in seconds) for Gitlee."""

    profile_seconds: int = 900
    activity_seconds: int = 300
    calendar_seconds: int = 300
    statistics_seconds: int = 900
    sync_lock_seconds: int = 120


class CacheKeys:
    """Namespaced Redis cache key builders using the Gitlee prefix."""

    PREFIX = "gitlee:v1"

    @classmethod
    def developer_profile(cls, slug: str) -> str:
        return f"{cls.PREFIX}:profile:{slug.lower()}"

    @classmethod
    def developer_profile_by_id(cls, profile_id: UUID | str) -> str:
        return f"{cls.PREFIX}:profile:id:{profile_id}"

    @classmethod
    def profile_lookup(cls, provider: str, username: str) -> str:
        return f"{cls.PREFIX}:profile:lookup:{provider.lower()}:{username.lower()}"

    @classmethod
    def github_profile(cls, username: str) -> str:
        return f"{cls.PREFIX}:github:profile:{username.lower()}"

    @classmethod
    def github_contributions(
        cls, username: str, start_date: str = "all", end_date: str = "all"
    ) -> str:
        return f"{cls.PREFIX}:github:contributions:{username.lower()}:{start_date}:{end_date}"

    @classmethod
    def github_activity(cls, username: str, limit: int = 30) -> str:
        return f"{cls.PREFIX}:github:activity:{username.lower()}:{limit}"

    @classmethod
    def leetcode_profile(cls, username: str) -> str:
        return f"{cls.PREFIX}:leetcode:profile:{username.lower()}"

    @classmethod
    def leetcode_statistics(cls, username: str) -> str:
        return f"{cls.PREFIX}:leetcode:statistics:{username.lower()}"

    @classmethod
    def leetcode_submissions(
        cls,
        username: str,
        limit: int = 20,
        offset: int = 0,
        difficulty: str | None = None,
        status: str | None = None,
        start_date: str = "all",
        end_date: str = "all",
    ) -> str:
        diff_key = (difficulty or "all").lower()
        status_key = (status or "all").lower()
        return (
            f"{cls.PREFIX}:leetcode:submissions:{username.lower()}:"
            f"{limit}:{offset}:{diff_key}:{status_key}:{start_date}:{end_date}"
        )

    @classmethod
    def leetcode_activity(cls, username: str) -> str:
        return f"{cls.PREFIX}:leetcode:activity:{username.lower()}"

    @classmethod
    def activity_calendar(
        cls,
        username: str,
        timezone_name: str = "UTC",
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> str:
        base = f"{cls.PREFIX}:activity:calendar:{username.lower()}:{timezone_name}"
        if start_date is None and end_date is None:
            return base
        return f"{base}:{start_date or 'all'}:{end_date or 'all'}"

    @classmethod
    def activity_summary(
        cls,
        username: str,
        timezone_name: str = "UTC",
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> str:
        return (
            f"{cls.PREFIX}:activity:summary:{username.lower()}:"
            f"{timezone_name}:{start_date or 'all'}:{end_date or 'all'}"
        )

    @classmethod
    def activity_streaks(
        cls,
        username: str,
        timezone_name: str = "UTC",
        reference_date: str | None = None,
    ) -> str:
        return (
            f"{cls.PREFIX}:activity:streaks:{username.lower()}:"
            f"{timezone_name}:{reference_date or 'today'}"
        )

    @classmethod
    def activity_coverage(
        cls,
        username: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> str:
        return (
            f"{cls.PREFIX}:activity:coverage:{username.lower()}:"
            f"{start_date or 'all'}:{end_date or 'all'}"
        )

    @classmethod
    def activity_pattern(cls, username: str) -> str:
        return f"{cls.PREFIX}:activity:*:{username.lower()}:*"

    @classmethod
    def sync_lock(cls, provider: str, username: str) -> str:
        return f"{cls.PREFIX}:sync:lock:{provider.lower()}:{username.lower()}"
