"""Holds changed files until they have stopped changing."""

import time
from typing import Protocol


class Clock(Protocol):
    """Supplies the current time used to measure a quiet period."""

    def monotonic(self) -> float:
        """Return a monotonic timestamp in seconds."""


class SystemClock:
    """Reads the real monotonic clock."""

    def monotonic(self) -> float:
        return time.monotonic()


class Debouncer:
    """Releases a file only after it has been quiet for the configured period."""

    def __init__(self, quiet_period_seconds: float, clock: Clock) -> None:
        self._quiet_period_seconds = quiet_period_seconds
        self._clock = clock
        self._last_change_at: dict[str, float] = {}

    def note_change(self, relative_path: str) -> None:
        """Record that the file changed just now."""
        self._last_change_at[relative_path] = self._clock.monotonic()

    def ready_paths(self) -> list[str]:
        """Return files whose quiet period has finished."""
        now = self._clock.monotonic()
        ready = [
            path
            for path, changed_at in self._last_change_at.items()
            if now - changed_at >= self._quiet_period_seconds
        ]
        ready.sort()
        return ready

    def forget(self, relative_path: str) -> None:
        """Stop tracking a file after it has been handled."""
        self._last_change_at.pop(relative_path, None)

    def pending_paths(self) -> list[str]:
        """Return files that are still waiting for the quiet period."""
        pending = [
            path for path in self._last_change_at if path not in self.ready_paths()
        ]
        pending.sort()
        return pending
