import asyncio
import hashlib
import secrets
from collections import deque
from datetime import UTC, datetime
from time import monotonic

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError

COOKIE = "logmind_session"


def utc_now() -> datetime:
    # SQLite DATETIME stores naive values. All writes and comparisons use UTC.
    return datetime.now(UTC).replace(tzinfo=None)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Passwords:
    def __init__(self) -> None:
        self.hasher = PasswordHasher(type=Type.ID, memory_cost=32768, time_cost=3, parallelism=1)
        self.slots = asyncio.Semaphore(2)
        self.dummy: str | None = None

    async def hash(self, password: str) -> str:
        async with self.slots:
            return await asyncio.to_thread(self.hasher.hash, password)

    async def verify(self, encoded: str | None, password: str) -> bool:
        if encoded is None and self.dummy is None:
            self.dummy = await self.hash(secrets.token_urlsafe())
        async with self.slots:
            try:
                await asyncio.to_thread(self.hasher.verify, encoded or self.dummy, password)
                return encoded is not None
            except VerifyMismatchError:
                return False


class AttemptWindow:
    """Single-worker sliding window for a local instance behind one loopback proxy."""

    def __init__(self, limit: int = 20) -> None:
        self.limit = limit
        self.times: deque[float] = deque()

    def allow(self) -> bool:
        now = monotonic()
        while self.times and self.times[0] <= now - 60:
            self.times.popleft()
        if len(self.times) >= self.limit:
            return False
        self.times.append(now)
        return True
