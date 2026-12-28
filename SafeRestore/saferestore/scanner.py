"""Walks a source folder and lists the files that may be backed up."""

import os
from pathlib import Path

from saferestore.exceptions import InvalidPathError
from saferestore.ignore_rules import IgnoreRules
from saferestore.models import ScannedFile


class FileScanner:
    """Builds the list of backup candidates under one source folder."""

    def __init__(self, ignore_rules: IgnoreRules) -> None:
        self._ignore_rules = ignore_rules

    def scan(self, source_path: Path) -> list[ScannedFile]:
        """Return files under source_path that are not ignored."""
        if source_path.is_file():
            return self._scan_one_file(source_path.parent, source_path)
        if not source_path.is_dir():
            raise InvalidPathError(f"Source folder does not exist: {source_path}")
        scanned_files: list[ScannedFile] = []
        for directory, folder_names, file_names in os.walk(
            source_path, followlinks=False
        ):
            current_directory = Path(directory)
            self._drop_ignored_directories(current_directory, folder_names)
            scanned_files.extend(
                self._scan_files(source_path, current_directory, file_names)
            )
        scanned_files.sort(key=lambda scanned: scanned.relative_path)
        return scanned_files

    def _drop_ignored_directories(
        self, current_directory: Path, folder_names: list[str]
    ) -> None:
        kept_names = [
            name
            for name in folder_names
            if not self._ignore_rules.should_ignore_directory(current_directory / name)
        ]
        # os.walk only skips a folder when this same list is edited in place.
        folder_names[:] = kept_names

    def _scan_files(
        self,
        source_path: Path,
        current_directory: Path,
        file_names: list[str],
    ) -> list[ScannedFile]:
        scanned_files: list[ScannedFile] = []
        for file_name in file_names:
            scanned_files.extend(
                self._scan_one_file(source_path, current_directory / file_name)
            )
        return scanned_files

    def _scan_one_file(self, source_path: Path, file_path: Path) -> list[ScannedFile]:
        if self._ignore_rules.should_ignore_file(file_path):
            return []
        try:
            file_stat = file_path.stat()
        except OSError:
            return []
        relative_path = file_path.relative_to(source_path).as_posix()
        return [
            ScannedFile(
                relative_path=relative_path,
                absolute_path=str(file_path),
                size_bytes=file_stat.st_size,
                modified_time=file_stat.st_mtime,
            )
        ]
