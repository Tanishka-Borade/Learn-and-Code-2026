"""Applies version retention rules without removing the newest version."""

import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from saferestore.database import Database
from saferestore.models import FileRecord, SourceRecord, VersionRecord
from saferestore.path_rules import source_file_path
from saferestore.version_store import TIMESTAMP_FORMAT, VersionStore


class RetentionPolicy:
    """Removes old versions according to keep-count, age, and deletion rules."""

    def __init__(self, database: Database, version_store: VersionStore) -> None:
        self._database = database
        self._version_store = version_store

    def apply(self, source_id: int, now: datetime) -> list[str]:
        """Delete versions that the source retention rules no longer keep."""
        source = self._database.get_source(source_id)
        removed: list[str] = []
        for file_record in self._version_store.list_files(source_id):
            removed.extend(self._apply_to_file(source, file_record, now))
        return removed

    def _apply_to_file(
        self, source: SourceRecord, file_record: FileRecord, now: datetime
    ) -> list[str]:
        versions = self._database.list_versions(file_record.file_id)
        if not versions:
            return []
        if self._source_file_missing(source, file_record):
            return self._clean_deleted_file(source, versions, now)
        return self._clean_kept_file(source, versions, now)

    def _source_file_missing(
        self, source: SourceRecord, file_record: FileRecord
    ) -> bool:
        source_file = source_file_path(source.source_path, file_record.relative_path)
        return not source_file.is_file()

    def _clean_deleted_file(
        self, source: SourceRecord, versions: list[VersionRecord], now: datetime
    ) -> list[str]:
        newest = versions[-1]
        if self._age_days(newest, now) < source.deleted_keep_days:
            return []
        return [self._remove_version(version) for version in versions]

    def _clean_kept_file(
        self, source: SourceRecord, versions: list[VersionRecord], now: datetime
    ) -> list[str]:
        newest = versions[-1]
        removable = [
            version
            for version in versions
            if version.version_id != newest.version_id
            and self._should_remove(version, versions, newest, source, now)
        ]
        return [self._remove_version(version) for version in removable]

    def _should_remove(
        self,
        version: VersionRecord,
        versions: list[VersionRecord],
        newest: VersionRecord,
        source: SourceRecord,
        now: datetime,
    ) -> bool:
        if self._age_days(version, now) > source.max_age_days:
            return True
        newer_count = sum(
            1 for item in versions if item.version_no > version.version_no
        )
        return newer_count >= source.keep_last_n

    def _age_days(self, version: VersionRecord, now: datetime) -> float:
        created = datetime.strptime(version.created_at, TIMESTAMP_FORMAT)
        age = now - created
        return age / timedelta(days=1)

    def _remove_version(self, version: VersionRecord) -> str:
        stored_path = Path(version.stored_path)
        if stored_path.is_file():
            self._compress_version(stored_path)
            stored_path.unlink()
        self._database.delete_version(version.version_id)
        return version.stored_path

    def _compress_version(self, stored_path: Path) -> None:
        archive_path = stored_path.parent / "old_versions.zip"
        with zipfile.ZipFile(
            archive_path, "a", compression=zipfile.ZIP_DEFLATED
        ) as archive:
            archive.write(stored_path, arcname=stored_path.name)
