"""Slows down password guessing.

Failures are counted by address, and by address with email, never by email
alone: otherwise anyone could lock an owner out. Counts live in this process.
"""

import time

WINDOW_SECONDS = 15 * 60
MAX_PER_ADDRESS_AND_EMAIL = 5
MAX_PER_ADDRESS = 20
# Visitors choose the emails, so what is held in memory needs a ceiling.
MAX_KEYS = 10_000


class LoginThrottle:
    def __init__(self, clock=time.monotonic, *, enabled: bool = True) -> None:
        self.enabled = enabled
        self.clock = clock
        self.failures: dict[str, list[float]] = {}

    def _limits(self, address: str, email: str) -> list[tuple[str, int]]:
        return [
            (address, MAX_PER_ADDRESS),
            (f"{address} {email.strip().lower()}", MAX_PER_ADDRESS_AND_EMAIL),
        ]

    def _recent(self, key: str) -> list[float]:
        cutoff = self.clock() - WINDOW_SECONDS
        recent = [at for at in self.failures.get(key, []) if at > cutoff]
        if recent:
            self.failures[key] = recent
        else:
            self.failures.pop(key, None)
        return recent

    def blocked(self, address: str, email: str) -> bool:
        return self.enabled and any(
            len(self._recent(key)) >= limit for key, limit in self._limits(address, email)
        )

    def failed(self, address: str, email: str) -> None:
        if len(self.failures) >= MAX_KEYS:
            self.failures.pop(next(iter(self.failures)))
        for key, _ in self._limits(address, email):
            self.failures[key] = [*self._recent(key), self.clock()]

    def succeeded(self, address: str, email: str) -> None:
        self.failures.pop(self._limits(address, email)[1][0], None)
