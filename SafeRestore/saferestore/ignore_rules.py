"""Decides which files a backup scan must skip."""

import fnmatch
import os
from pathlib import Path

TEMPORARY_PATTERNS = ("~$*", "*.tmp", "*.swp", "*.partial")
WINDOWS_HIDDEN_ATTRIBUTE = 0x2


class IgnoreRules:
    """Skips temporary files, hidden files, symbolic links, and chosen folders."""

    def __init__(self, ignored_roots: tuple[Path, ...]) -> None:
        self._ignored_roots = tuple(root.resolve() for root in ignored_roots)

    def should_ignore_file(self, file_path: Path) -> bool:
        """Return True when the file must not be backed up."""
        if file_path.is_symlink():
            return True
        if self._is_under_ignored_root(file_path):
            return True
        if self._matches_temporary_name(file_path.name):
            return True
        return self._is_hidden(file_path)

    def should_ignore_directory(self, directory_path: Path) -> bool:
        """Return True when the folder and everything inside it must be skipped."""
        if directory_path.is_symlink():
            return True
        if self._is_under_ignored_root(directory_path):
            return True
        return directory_path.name.startswith(".")

    def _is_under_ignored_root(self, path: Path) -> bool:
        resolved = path.resolve()
        for ignored_root in self._ignored_roots:
            if resolved == ignored_root or ignored_root in resolved.parents:
                return True
        return False

    def _matches_temporary_name(self, file_name: str) -> bool:
        return any(
            fnmatch.fnmatch(file_name, pattern) for pattern in TEMPORARY_PATTERNS
        )

    def _is_hidden(self, file_path: Path) -> bool:
        if file_path.name.startswith("."):
            return True
        if os.name != "nt":
            return False
        return self._has_windows_hidden_attribute(file_path)

    def _has_windows_hidden_attribute(self, file_path: Path) -> bool:
        try:
            attributes = file_path.stat().st_file_attributes
        except OSError:
            return False
        return bool(attributes & WINDOWS_HIDDEN_ATTRIBUTE)
