import argparse
import asyncio
import json
import sys
from typing import Literal

from app.cache.redis import redis_manager
from app.db.session import AsyncSessionLocal, close_database
from app.services.maintenance import (
    run_cleanup_expired_sessions,
    run_enqueue_tracked_syncs,
    run_refresh_periodic_analytics,
)


async def _run(
    command: Literal["cleanup-sessions", "sync-tracked", "refresh-analytics"],
    provider: Literal["all", "github", "leetcode"],
    limit: int,
) -> dict[str, object]:
    try:
        async with AsyncSessionLocal() as session:
            if command == "cleanup-sessions":
                return await run_cleanup_expired_sessions(session)
            if command == "sync-tracked":
                return await run_enqueue_tracked_syncs(
                    session, provider=provider, limit=limit
                )
            return await run_refresh_periodic_analytics(session, limit=limit)
    finally:
        await redis_manager.close()
        await close_database()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gitlee scheduled maintenance CLI")
    parser.add_argument(
        "command",
        choices=["cleanup-sessions", "sync-tracked", "refresh-analytics"],
    )
    parser.add_argument(
        "--provider",
        choices=["all", "github", "leetcode"],
        default="all",
    )
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args(argv)

    result = asyncio.run(_run(args.command, args.provider, args.limit))
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
