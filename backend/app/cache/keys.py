from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class CacheTTL:
    """Centralized Redis TTL policies (in seconds) for Gitlee."""

    profile_seconds: int = 900
    activity_seconds: int = 300
    calendar_seconds: int = 300
    statistics_seconds: int = 900
    comparison_seconds: int = 300
    analytics_seconds: int = 300
    intelligence_seconds: int = 300
    ai_context_seconds: int = 300
    ai_conversation_seconds: int = 86400
    public_share_seconds: int = 300
    sync_lock_seconds: int = 120


class CacheKeys:
    """Namespaced Redis cache key builders supporting strict session isolation."""

    PREFIX = "gitlee:v1"

    @classmethod
    def _scope(cls, session_id: UUID | str | None) -> str:
        if session_id is None:
            return cls.PREFIX
        return f"{cls.PREFIX}:session:{session_id}"

    @classmethod
    def session_pattern(cls, session_id: UUID | str) -> str:
        return f"{cls.PREFIX}:session:{session_id}:*"

    @classmethod
    def session_touch(cls, session_id: UUID | str) -> str:
        return f"{cls.PREFIX}:session:{session_id}:touched"

    @classmethod
    def developer_profile(cls, slug: str, *, session_id: UUID | str | None = None) -> str:
        return f"{cls._scope(session_id)}:profile:{slug.lower()}"

    @classmethod
    def developer_profile_by_id(
        cls, profile_id: UUID | str, *, session_id: UUID | str | None = None
    ) -> str:
        return f"{cls._scope(session_id)}:profile:id:{profile_id}"

    @classmethod
    def profile_lookup(
        cls, provider: str, username: str, *, session_id: UUID | str | None = None
    ) -> str:
        return f"{cls._scope(session_id)}:profile:lookup:{provider.lower()}:{username.lower()}"

    @classmethod
    def github_profile(cls, username: str, *, session_id: UUID | str | None = None) -> str:
        return f"{cls._scope(session_id)}:github:profile:{username.lower()}"

    @classmethod
    def github_contributions(
        cls,
        username: str,
        start_date: str = "all",
        end_date: str = "all",
        *,
        session_id: UUID | str | None = None,
    ) -> str:
        return (
            f"{cls._scope(session_id)}:github:contributions:"
            f"{username.lower()}:{start_date}:{end_date}"
        )

    @classmethod
    def github_activity(
        cls, username: str, limit: int = 30, *, session_id: UUID | str | None = None
    ) -> str:
        return f"{cls._scope(session_id)}:github:activity:{username.lower()}:{limit}"

    @classmethod
    def leetcode_profile(cls, username: str, *, session_id: UUID | str | None = None) -> str:
        return f"{cls._scope(session_id)}:leetcode:profile:{username.lower()}"

    @classmethod
    def leetcode_statistics(cls, username: str, *, session_id: UUID | str | None = None) -> str:
        return f"{cls._scope(session_id)}:leetcode:statistics:{username.lower()}"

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
        *,
        session_id: UUID | str | None = None,
    ) -> str:
        diff_key = (difficulty or "all").lower()
        status_key = (status or "all").lower()
        return (
            f"{cls._scope(session_id)}:leetcode:submissions:{username.lower()}:"
            f"{limit}:{offset}:{diff_key}:{status_key}:{start_date}:{end_date}"
        )

    @classmethod
    def leetcode_activity(cls, username: str, *, session_id: UUID | str | None = None) -> str:
        return f"{cls._scope(session_id)}:leetcode:activity:{username.lower()}"

    @classmethod
    def activity_calendar(
        cls,
        username: str,
        timezone_name: str = "UTC",
        start_date: str | None = None,
        end_date: str | None = None,
        *,
        session_id: UUID | str | None = None,
    ) -> str:
        base = f"{cls._scope(session_id)}:activity:calendar:{username.lower()}:{timezone_name}"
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
        *,
        session_id: UUID | str | None = None,
    ) -> str:
        return (
            f"{cls._scope(session_id)}:activity:summary:{username.lower()}:"
            f"{timezone_name}:{start_date or 'all'}:{end_date or 'all'}"
        )

    @classmethod
    def activity_streaks(
        cls,
        username: str,
        timezone_name: str = "UTC",
        reference_date: str | None = None,
        *,
        session_id: UUID | str | None = None,
    ) -> str:
        return (
            f"{cls._scope(session_id)}:activity:streaks:{username.lower()}:"
            f"{timezone_name}:{reference_date or 'today'}"
        )

    @classmethod
    def activity_coverage(
        cls,
        username: str,
        start_date: str | None = None,
        end_date: str | None = None,
        *,
        session_id: UUID | str | None = None,
    ) -> str:
        return (
            f"{cls._scope(session_id)}:activity:coverage:{username.lower()}:"
            f"{start_date or 'all'}:{end_date or 'all'}"
        )

    @classmethod
    def activity_pattern(cls, username: str, *, session_id: UUID | str | None = None) -> str:
        return f"{cls._scope(session_id)}:activity:*:{username.lower()}:*"

    @classmethod
    def comparison(
        cls,
        slug_a: str,
        slug_b: str,
        mode: str,
        from_date: str,
        to_date: str,
        *,
        session_id: UUID | str | None = None,
    ) -> str:
        return (
            f"{cls._scope(session_id)}:comparison:{slug_a.lower()}:{slug_b.lower()}:"
            f"{mode.lower()}:{from_date}:{to_date}"
        )

    @classmethod
    def comparison_patterns(
        cls, slug: str, *, session_id: UUID | str | None = None
    ) -> tuple[str, str]:
        normalized = slug.lower()
        scope = cls._scope(session_id)
        return (
            f"{scope}:comparison:{normalized}:*",
            f"{scope}:comparison:*:{normalized}:*",
        )

    @classmethod
    def analytics_overview(
        cls, slug: str, from_date: str, to_date: str, *, session_id: UUID | str | None = None
    ) -> str:
        return f"{cls._scope(session_id)}:analytics:overview:{slug.lower()}:{from_date}:{to_date}"

    @classmethod
    def analytics_trends(
        cls, slug: str, from_date: str, to_date: str, *, session_id: UUID | str | None = None
    ) -> str:
        return f"{cls._scope(session_id)}:analytics:trends:{slug.lower()}:{from_date}:{to_date}"

    @classmethod
    def analytics_consistency(
        cls, slug: str, from_date: str, to_date: str, *, session_id: UUID | str | None = None
    ) -> str:
        return (
            f"{cls._scope(session_id)}:analytics:consistency:{slug.lower()}:{from_date}:{to_date}"
        )

    @classmethod
    def analytics_github(
        cls, slug: str, from_date: str, to_date: str, *, session_id: UUID | str | None = None
    ) -> str:
        return f"{cls._scope(session_id)}:analytics:github:{slug.lower()}:{from_date}:{to_date}"

    @classmethod
    def analytics_leetcode(
        cls, slug: str, from_date: str, to_date: str, *, session_id: UUID | str | None = None
    ) -> str:
        return f"{cls._scope(session_id)}:analytics:leetcode:{slug.lower()}:{from_date}:{to_date}"

    @classmethod
    def analytics_pattern(cls, slug: str, *, session_id: UUID | str | None = None) -> str:
        return f"{cls._scope(session_id)}:analytics:*:{slug.lower()}:*"

    @classmethod
    def intelligence_insights(
        cls, slug: str, from_date: str, to_date: str, *, session_id: UUID | str | None = None
    ) -> str:
        return (
            f"{cls._scope(session_id)}:intelligence:insights:{slug.lower()}:{from_date}:{to_date}"
        )

    @classmethod
    def intelligence_profile(
        cls, slug: str, from_date: str, to_date: str, *, session_id: UUID | str | None = None
    ) -> str:
        return f"{cls._scope(session_id)}:intelligence:profile:{slug.lower()}:{from_date}:{to_date}"

    @classmethod
    def intelligence_pattern(cls, slug: str, *, session_id: UUID | str | None = None) -> str:
        return f"{cls._scope(session_id)}:intelligence:*:{slug.lower()}:*"

    @classmethod
    def ai_context(
        cls, slug: str, from_date: str, to_date: str, *, session_id: UUID | str | None = None
    ) -> str:
        return f"{cls._scope(session_id)}:ai:context:{slug.lower()}:{from_date}:{to_date}"

    @classmethod
    def ai_rate_limit(cls, key_scope: str, *, session_id: UUID | str | None = None) -> str:
        return f"{cls._scope(session_id)}:ai:ratelimit:{key_scope.lower()}"

    @classmethod
    def ai_conversation(
        cls, slug: str, conversation_id: str, *, session_id: UUID | str | None = None
    ) -> str:
        return f"{cls._scope(session_id)}:ai:conv:item:{slug.lower()}:{conversation_id}"

    @classmethod
    def ai_conversation_index(cls, slug: str, *, session_id: UUID | str | None = None) -> str:
        return f"{cls._scope(session_id)}:ai:conv:index:{slug.lower()}"

    @classmethod
    def ai_pattern(cls, slug: str, *, session_id: UUID | str | None = None) -> str:
        return f"{cls._scope(session_id)}:ai:*:{slug.lower()}:*"

    @classmethod
    def sync_lock(
        cls, provider: str, username: str, *, session_id: UUID | str | None = None
    ) -> str:
        return f"{cls._scope(session_id)}:sync:lock:{provider.lower()}:{username.lower()}"

    @classmethod
    def public_share(cls, share_token: str) -> str:
        return f"{cls.PREFIX}:public:share:{share_token}"

    @classmethod
    def public_share_pattern(cls, share_token: str) -> str:
        return f"{cls.PREFIX}:public:share:{share_token}*"
