"""Copies a file through a temporary name so a half copy is never kept."""

import os
import shutil
import time
from pathlib import Path

from saferestore.exceptions import DestinationUnavailableError, InvalidPathError

PARTIAL_SUFFIX = ".partial"
COPY_ATTEMPTS = 3
RETRY_PAUSE_SECONDS = 0.2


class FileCopier:
    """Copies one file to a destination path without leaving a partial result."""

    def copy_file(self, source_path: Path, destination_path: Path) -> None:
        """Copy source_path to destination_path, retrying a locked or busy file."""
        for attempt in range(1, COPY_ATTEMPTS + 1):
            try:
                self._copy_once(source_path, destination_path)
                return
            except (InvalidPathError, DestinationUnavailableError):
                if attempt == COPY_ATTEMPTS or not source_path.exists():
                    raise
                time.sleep(RETRY_PAUSE_SECONDS)

    def _copy_once(self, source_path: Path, destination_path: Path) -> None:
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = destination_path.with_name(
            destination_path.name + PARTIAL_SUFFIX
        )
        try:
            shutil.copy2(source_path, temporary_path)
            os.replace(temporary_path, destination_path)
        except OSError as error:
            self._remove_temporary_file(temporary_path)
            raise self._copy_error(source_path, destination_path, error) from error

    def _remove_temporary_file(self, temporary_path: Path) -> None:
        try:
            if temporary_path.exists():
                temporary_path.unlink()
        except OSError:
            # The original copy error is the one the caller must see.
            return

    def _copy_error(
        self, source_path: Path, destination_path: Path, error: OSError
    ) -> Exception:
        if not source_path.exists():
            return InvalidPathError(f"Source file disappeared: {source_path}")
        if not Path(destination_path.anchor).exists():
            return DestinationUnavailableError(
                f"Destination drive is unavailable for {destination_path}: {error}"
            )
        return InvalidPathError(
            f"Could not copy {source_path} to {destination_path}: {error}"
        )
