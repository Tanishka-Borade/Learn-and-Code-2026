"""Holds console notices so the watcher thread does not print over the menu."""

import threading

MAX_NOTICES = 8


class ConsoleNoticeBoard:
    """Stores recent console notification lines."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._notices: list[str] = []

    def add(self, notice: str) -> None:
        """Keep one notice, dropping the oldest when the board is full."""
        with self._lock:
            self._notices.append(notice)
            self._notices = self._notices[-MAX_NOTICES:]

    def recent(self) -> list[str]:
        """Return a copy of the notices currently on the board."""
        with self._lock:
            return list(self._notices)
