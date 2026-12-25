"""How many questions a visitor may ask in a day.

Counted by IP address and by session, so clearing one doesn't reset the other.
Counts are kept in Valkey and also in this process's memory: if Valkey is down,
or stops part way through a day, the limit still applies.
"""

import ipaddress
import logging
import uuid
from datetime import UTC, date, datetime

from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

# Long enough that a day's counts outlive the day.
EXPIRE_SECONDS = 48 * 60 * 60
# Visitors choose session IDs, so what is held in memory needs a ceiling.
MAX_MEMORY_KEYS = 100_000


def connect(url: str) -> Redis:
    """Doesn't connect yet. It gives up quickly, since a visitor is waiting."""
    return Redis.from_url(
        url, socket_connect_timeout=0.5, socket_timeout=0.5, retry=Retry(NoBackoff(), 0)
    )


def _network(address: str) -> str:
    """One IPv6 user has a whole /64 to pick addresses from, so it counts as one."""
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return address
    if parsed.version == 4:
        return address
    return str(ipaddress.ip_network(f"{address}/64", strict=False))


class RateLimiter:
    def __init__(self, valkey: Redis, daily_limit: int) -> None:
        self.valkey = valkey
        self.daily_limit = daily_limit
        self.day: date | None = None
        self.memory: dict[str, int] = {}

    async def allow(
        self, owner_id: uuid.UUID, address: str, session_id: str, today: date | None = None
    ) -> bool:
        """Count this question, and say whether it is within the limit."""
        today = today or datetime.now(UTC).date()
        if today != self.day:
            self.day, self.memory = today, {}
        prefix = f"rate:{today}:{owner_id}"
        # The address first: once it is over, new session IDs aren't recorded.
        for key in (f"{prefix}:ip:{_network(address)}", f"{prefix}:session:{session_id}"):
            if await self._count(key) > self.daily_limit:
                return False
        return True

    async def _count(self, key: str) -> int:
        """Add one, and return the higher of the two counts."""
        local = None
        if key in self.memory or len(self.memory) < MAX_MEMORY_KEYS:
            local = self.memory[key] = self.memory.get(key, 0) + 1
        try:
            async with self.valkey.pipeline() as pipeline:
                pipeline.incr(key)
                pipeline.expire(key, EXPIRE_SECONDS)
                shared, _ = await pipeline.execute()
        except (RedisError, OSError):
            logger.warning("Valkey is unreachable, so limits are counted in memory")
            # With nowhere left to count, the question is refused.
            return self.daily_limit + 1 if local is None else local
        return max(shared, local or 0)
