"""Console display using only the Python standard library."""

import os
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

if os.name == "nt":
    import msvcrt

BYTES_PER_KIBIBYTE = 1024
SIZE_UNITS = ("B", "KB", "MB", "GB", "TB")
LIVE_REFRESH_SECONDS = 0.4
LIVE_HEADERS = ("Status line",)


class ConsoleUI:
    """Shows menus, tables, and messages in plain text."""

    def show_title(self, title: str) -> None:
        """Show the application title."""
        print(f"=== {title} ===")

    def show_message(self, message: str) -> None:
        """Show a normal message."""
        print(message)

    def show_error(self, message: str) -> None:
        """Show an error message."""
        print(f"ERROR: {message}")

    def show_table(
        self, title: str, headers: tuple[str, ...], rows: Sequence[tuple[str, ...]]
    ) -> None:
        """Show a table of text rows."""
        print(title)
        print(" | ".join(headers))
        for row in rows:
            print(" | ".join(row))

    def watch_live_status(self, load_lines: Callable[[], list[str]]) -> None:
        """Refresh the live status screen until Enter or Ctrl+C."""
        self.show_message(
            "Watching saves. Press Ctrl+S in your editor, then wait for [OK]."
        )
        self.show_message("Press Enter or Ctrl+C to return to the menu.")
        try:
            self._watch_plain_status(load_lines)
        except KeyboardInterrupt:
            self.show_message("Returned to the menu. Live protection keeps running.")

    def ask(self, prompt: str) -> str:
        """Read one line of input."""
        return input(f"{prompt}: ").strip()

    def confirm(self, question: str) -> bool:
        """Ask a yes or no question. Only y or yes counts as yes."""
        answer = self.ask(f"{question} [y/n]").lower()
        return answer in {"y", "yes"}

    def confirm_overwrite(self, target_path: Path) -> bool:
        """Ask before replacing an existing file."""
        return self.confirm(f"Overwrite existing file {target_path}?")

    def format_size(self, size_bytes: int) -> str:
        """Return a short human-readable size."""
        size = float(size_bytes)
        unit_index = 0
        while size >= BYTES_PER_KIBIBYTE and unit_index < len(SIZE_UNITS) - 1:
            size /= BYTES_PER_KIBIBYTE
            unit_index += 1
        if unit_index == 0:
            return f"{int(size)} {SIZE_UNITS[unit_index]}"
        return f"{size:.1f} {SIZE_UNITS[unit_index]}"

    def _watch_plain_status(self, load_lines: Callable[[], list[str]]) -> None:
        while not self._enter_pressed():
            self._clear_plain_screen()
            self.show_table(
                "Live protection", LIVE_HEADERS, self._line_rows(load_lines())
            )
            time.sleep(LIVE_REFRESH_SECONDS)

    def _line_rows(self, lines: list[str]) -> list[tuple[str, ...]]:
        if not lines:
            return [("[..] waiting - save a file to see its status",)]
        return [(line,) for line in lines]

    def _clear_plain_screen(self) -> None:
        print("\n" * 2)

    def _enter_pressed(self) -> bool:
        if os.name == "nt":
            return self._windows_enter_pressed()
        return self._linux_enter_pressed()

    def _windows_enter_pressed(self) -> bool:
        if not msvcrt.kbhit():
            return False
        key = msvcrt.getwch()
        return key in {"\r", "\n"}

    def _linux_enter_pressed(self) -> bool:
        import select

        ready, _, _ = select.select([sys.stdin], [], [], 0)
        if not ready:
            return False
        sys.stdin.readline()
        return True
