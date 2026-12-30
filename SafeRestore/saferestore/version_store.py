"""Chooses version file paths and records stored versions."""

from datetime import datetime
from pathlib import Path

from saferestore.database import Database
from saferestore.exceptions import RecordNotFoundError
from saferestore.models import FileRecord, SourceRecord, VersionRecord

VERSION_NUMBER_WIDTH = 4
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S"
FILE_NAME_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%S"
STATUS_SYNCED = "Synced"
STATUS_PENDING = "Pending"
STATUS_FAILED = "Failed"
PLACEHOLDER_VERSION_ID = 0


class VersionStore:
    """Builds version paths on disk and reads or writes version records."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def ensure_file(self, source_id: int, relative_path: str) -> FileRecord:
        """Return the file record, creating it when this path is new."""
        existing = self._database.find_file(source_id, relative_path)
        if existing:
            return existing[0]
        file_id = self._database.insert_file(
            source_id, relative_path, STATUS_PENDING, self.now()
        )
        return self._database.get_file(file_id)

    def latest_versions(self, file_id: int) -> list[VersionRecord]:
        """Return the latest version in a list, or an empty list if none exists."""
        try:
            return [self._database.latest_version(file_id)]
        except RecordNotFoundError:
            return []

    def next_version_number(self, file_id: int) -> int:
        """Return the next version number for a file."""
        latest = self.latest_versions(file_id)
        if not latest:
            return 1
        return latest[0].version_no + 1

    def build_stored_path(
        self,
        destination_path: Path,
        source: SourceRecord,
        relative_path: str,
        version_no: int,
    ) -> Path:
        """Return the destination path for one new file version."""
        source_folder = self._source_folder_name(source)
        relative = Path(relative_path)
        version_name = self._version_file_name(relative.name, version_no)
        return (
            destination_path
            / source_folder
            / "versions"
            / relative.parent
            / relative.name
            / version_name
        )

    def record_version(
        self,
        file_id: int,
        backup_run_id: int,
        version_no: int,
        stored_path: Path,
        size_bytes: int,
        sha256: str,
    ) -> VersionRecord:
        """Save a completed version and mark the file as synced."""
        created_at = self.now()
        version_id = self._database.insert_version(
            VersionRecord(
                version_id=PLACEHOLDER_VERSION_ID,
                file_id=file_id,
                backup_run_id=backup_run_id,
                version_no=version_no,
                stored_path=str(stored_path),
                size_bytes=size_bytes,
                sha256=sha256,
                created_at=created_at,
            )
        )
        self._database.update_file_status(file_id, STATUS_SYNCED, created_at)
        return self._database.get_version(version_id)

    def mark_failed(self, file_id: int) -> None:
        """Mark a file as failed without creating a version."""
        self._database.update_file_status(file_id, STATUS_FAILED, self.now())

    def list_files(self, source_id: int) -> list[FileRecord]:
        """Return tracked files for a source."""
        return self._database.list_files(source_id)

    def latest_version(self, file_id: int) -> VersionRecord:
        """Return the newest stored version of a file."""
        return self._database.latest_version(file_id)

    def list_versions(self, file_id: int) -> list[VersionRecord]:
        """Return every stored version of a file, oldest first."""
        return self._database.list_versions(file_id)

    def version_numbered(self, file_id: int, version_no: int) -> VersionRecord:
        """Return one stored version, or raise if that number does not exist."""
        matches = self._database.find_version(file_id, version_no)
        if not matches:
            raise RecordNotFoundError(f"File {file_id} has no version {version_no}.")
        return matches[0]

    def mark_status(self, file_id: int, status: str) -> None:
        """Update the live status of a tracked file."""
        self._database.update_file_status(file_id, status, self.now())

    def now(self) -> str:
        return datetime.now().strftime(TIMESTAMP_FORMAT)

    def _source_folder_name(self, source: SourceRecord) -> str:
        folder_name = Path(source.source_path).name or "source"
        return f"source_{source.source_id}_{folder_name}"

    def _version_file_name(self, original_name: str, version_no: int) -> str:
        stamp = datetime.now().strftime(FILE_NAME_TIMESTAMP_FORMAT)
        padded = str(version_no).zfill(VERSION_NUMBER_WIDTH)
        suffix = Path(original_name).suffix
        return f"v{padded}__{stamp}{suffix}"
