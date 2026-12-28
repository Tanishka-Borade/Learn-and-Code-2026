"""Compares two folder snapshots and reports file changes."""

from pathlib import Path

from saferestore.checksum import ChecksumCalculator
from saferestore.exceptions import InvalidPathError
from saferestore.models import ChangeEvent, ScannedFile

EVENT_CREATED = "CREATED"
EVENT_MODIFIED = "MODIFIED"
EVENT_DELETED = "DELETED"
EVENT_RENAMED = "RENAMED"


class ChangeDetector:
    """Finds created, modified, deleted, and renamed files between snapshots."""

    def __init__(self, checksum_calculator: ChecksumCalculator) -> None:
        self._checksum_calculator = checksum_calculator

    def detect(
        self,
        previous_files: dict[str, ScannedFile],
        current_files: dict[str, ScannedFile],
    ) -> list[ChangeEvent]:
        """Return the changes between the previous and current snapshots."""
        created = self._created_files(previous_files, current_files)
        deleted = self._deleted_files(previous_files, current_files)
        renamed, leftover_deleted, leftover_created = self._match_renames(
            deleted, created
        )
        modified = self._modified_files(previous_files, current_files)
        return renamed + leftover_deleted + leftover_created + modified

    def snapshot_map(self, scanned_files: list[ScannedFile]) -> dict[str, ScannedFile]:
        """Index scanned files by relative path."""
        return {scanned.relative_path: scanned for scanned in scanned_files}

    def _created_files(
        self,
        previous_files: dict[str, ScannedFile],
        current_files: dict[str, ScannedFile],
    ) -> list[ScannedFile]:
        return [
            current_files[path] for path in current_files if path not in previous_files
        ]

    def _deleted_files(
        self,
        previous_files: dict[str, ScannedFile],
        current_files: dict[str, ScannedFile],
    ) -> list[ScannedFile]:
        return [
            previous_files[path] for path in previous_files if path not in current_files
        ]

    def _modified_files(
        self,
        previous_files: dict[str, ScannedFile],
        current_files: dict[str, ScannedFile],
    ) -> list[ChangeEvent]:
        events: list[ChangeEvent] = []
        for path, current in current_files.items():
            previous = previous_files.get(path)
            if previous is None:
                continue
            if self._looks_changed(previous, current):
                events.append(self._event(EVENT_MODIFIED, current, ""))
        return events

    def _looks_changed(self, previous: ScannedFile, current: ScannedFile) -> bool:
        return (
            previous.size_bytes != current.size_bytes
            or previous.modified_time != current.modified_time
        )

    def _match_renames(
        self, deleted: list[ScannedFile], created: list[ScannedFile]
    ) -> tuple[list[ChangeEvent], list[ChangeEvent], list[ChangeEvent]]:
        renamed: list[ChangeEvent] = []
        unmatched_created = list(created)
        leftover_deleted: list[ChangeEvent] = []
        for old_file in deleted:
            match = self._find_rename_match(old_file, unmatched_created)
            if match is None:
                leftover_deleted.append(self._event(EVENT_DELETED, old_file, ""))
                continue
            unmatched_created.remove(match)
            renamed.append(self._event(EVENT_RENAMED, match, old_file.relative_path))
        leftover_created = [
            self._event(EVENT_CREATED, new_file, "") for new_file in unmatched_created
        ]
        return renamed, leftover_deleted, leftover_created

    def _find_rename_match(
        self, old_file: ScannedFile, candidates: list[ScannedFile]
    ) -> ScannedFile | None:
        for candidate in candidates:
            if self._same_rename_signature(old_file, candidate):
                return candidate
        return None

    def _same_rename_signature(
        self, old_file: ScannedFile, new_file: ScannedFile
    ) -> bool:
        if old_file.size_bytes != new_file.size_bytes:
            return False
        if old_file.modified_time != new_file.modified_time:
            return False
        return self._checksums_match(old_file, new_file)

    def _checksums_match(self, old_file: ScannedFile, new_file: ScannedFile) -> bool:
        new_path = Path(new_file.absolute_path)
        if not new_path.is_file():
            return False
        try:
            new_checksum = self._checksum_calculator.sha256_of(new_path)
        except InvalidPathError:
            return False
        old_path = Path(old_file.absolute_path)
        if old_path.is_file():
            try:
                return self._checksum_calculator.sha256_of(old_path) == new_checksum
            except InvalidPathError:
                return False
        # The old path is already gone, so size and modified time are the match.
        return True

    def _event(
        self, event_type: str, scanned: ScannedFile, previous_path: str
    ) -> ChangeEvent:
        return ChangeEvent(
            event_type=event_type,
            relative_path=scanned.relative_path,
            previous_path=previous_path,
            size_bytes=scanned.size_bytes,
            modified_time=scanned.modified_time,
        )
