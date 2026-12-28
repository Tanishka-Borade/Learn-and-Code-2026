"""Runs a full backup: scan, copy changed files, checksum, and record results."""

import logging
from datetime import datetime
from pathlib import Path

from saferestore.checksum import ChecksumCalculator
from saferestore.database import Database
from saferestore.destination_catalog import DestinationCatalog
from saferestore.exceptions import (
    InsufficientSpaceError,
    InvalidPathError,
    SafeRestoreError,
)
from saferestore.file_copier import FileCopier
from saferestore.ignore_rules import IgnoreRules
from saferestore.models import BackupResult, FileOutcome, ScannedFile, SourceRecord
from saferestore.path_rules import source_file_path
from saferestore.scanner import FileScanner
from saferestore.version_store import TIMESTAMP_FORMAT, VersionStore

LOGGER_NAME = "saferestore"
RESULT_COPIED = "copied"
RESULT_SKIPPED = "skipped"
RESULT_FAILED = "failed"
RESULT_PENDING = "pending"
STATUS_RUNNING = "running"
STATUS_SUCCESS = "success"
STATUS_PARTIAL = "partial"
STATUS_FAILED = "failed"


class BackupService:
    """Creates a full backup of one registered source folder or file."""

    def __init__(
        self,
        database: Database,
        destination_catalog: DestinationCatalog,
        version_store: VersionStore,
        checksum_calculator: ChecksumCalculator,
        file_copier: FileCopier,
        data_directory: Path,
    ) -> None:
        self._database = database
        self._destination_catalog = destination_catalog
        self._version_store = version_store
        self._checksum_calculator = checksum_calculator
        self._file_copier = file_copier
        self._data_directory = data_directory
        self._logger = logging.getLogger(LOGGER_NAME)

    def create_backup(self, source_id: int) -> BackupResult:
        """Back up every eligible file in the source and record the run."""
        source = self._database.get_source(source_id)
        destination = self._destination_catalog.require_available(source.destination_id)
        free_bytes = self._destination_catalog.free_bytes(source.destination_id)
        started_at = self._version_store.now()
        backup_run_id = self._database.insert_backup_run(
            source_id, started_at, STATUS_RUNNING
        )
        outcomes = self._back_up_files(source, Path(destination.path), backup_run_id)
        run = self._finish_run(backup_run_id, outcomes)
        self._record_outcomes(backup_run_id, outcomes)
        self._logger.info(
            "Backup %s for source %s finished as %s: copied=%s skipped=%s failed=%s",
            backup_run_id,
            source_id,
            run.status,
            run.copied_count,
            run.skipped_count,
            run.failed_count,
        )
        return BackupResult(run=run, outcomes=tuple(outcomes), free_bytes=free_bytes)

    def backup_changed_file(self, source_id: int, relative_path: str) -> FileOutcome:
        """Back up one changed file, waiting if the minimum version gap is open."""
        source = self._database.get_source(source_id)
        destination = self._destination_catalog.require_available(source.destination_id)
        source_file = source_file_path(source.source_path, relative_path)
        scanned_file = self._scanned_file(source_file, relative_path)
        file_record = self._version_store.ensure_file(source_id, relative_path)
        if self._gap_is_open(source, file_record.file_id):
            return FileOutcome(
                relative_path,
                RESULT_PENDING,
                "Waiting for the minimum version gap.",
            )
        backup_run_id = self._start_live_run(source_id)
        outcome = self._back_up_one_file(
            source, Path(destination.path), backup_run_id, scanned_file
        )
        self._finish_run(backup_run_id, [outcome])
        self._record_outcomes(backup_run_id, [outcome])
        return outcome

    def _back_up_files(
        self, source: SourceRecord, destination_path: Path, backup_run_id: int
    ) -> list[FileOutcome]:
        scanner = self._scanner_for(source, destination_path)
        outcomes: list[FileOutcome] = []
        for scanned_file in scanner.scan(Path(source.source_path)):
            outcomes.append(
                self._back_up_one_file(
                    source, destination_path, backup_run_id, scanned_file
                )
            )
        return outcomes

    def _scanner_for(self, source: SourceRecord, destination_path: Path) -> FileScanner:
        ignore_rules = IgnoreRules((destination_path, self._data_directory))
        return FileScanner(ignore_rules)

    def _back_up_one_file(
        self,
        source: SourceRecord,
        destination_path: Path,
        backup_run_id: int,
        scanned_file: ScannedFile,
    ) -> FileOutcome:
        try:
            return self._copy_or_skip(
                source, destination_path, backup_run_id, scanned_file
            )
        except SafeRestoreError as error:
            return self._record_failure(source.source_id, scanned_file, str(error))

    def _copy_or_skip(
        self,
        source: SourceRecord,
        destination_path: Path,
        backup_run_id: int,
        scanned_file: ScannedFile,
    ) -> FileOutcome:
        source_file = Path(scanned_file.absolute_path)
        source_checksum = self._checksum_calculator.sha256_of(source_file)
        file_record = self._version_store.ensure_file(
            source.source_id, scanned_file.relative_path
        )
        if self._checksum_matches_latest(file_record.file_id, source_checksum):
            return FileOutcome(
                scanned_file.relative_path,
                RESULT_SKIPPED,
                "Checksum matches the latest stored version.",
            )
        self._store_new_version(
            source,
            destination_path,
            backup_run_id,
            scanned_file,
            file_record.file_id,
            source_checksum,
        )
        return FileOutcome(
            scanned_file.relative_path, RESULT_COPIED, "Stored a new version."
        )

    def _checksum_matches_latest(self, file_id: int, source_checksum: str) -> bool:
        latest = self._version_store.latest_versions(file_id)
        if not latest:
            return False
        return latest[0].sha256 == source_checksum

    def _store_new_version(
        self,
        source: SourceRecord,
        destination_path: Path,
        backup_run_id: int,
        scanned_file: ScannedFile,
        file_id: int,
        source_checksum: str,
    ) -> None:
        version_no = self._version_store.next_version_number(file_id)
        stored_path = self._version_store.build_stored_path(
            destination_path, source, scanned_file.relative_path, version_no
        )
        self._require_free_space(source.destination_id, scanned_file.size_bytes)
        self._file_copier.copy_file(Path(scanned_file.absolute_path), stored_path)
        stored_checksum = self._checksum_calculator.sha256_of(stored_path)
        if stored_checksum != source_checksum:
            stored_path.unlink(missing_ok=True)
            raise SafeRestoreError(
                f"Stored copy of {scanned_file.relative_path} does not match the source."
            )
        self._version_store.record_version(
            file_id,
            backup_run_id,
            version_no,
            stored_path,
            stored_path.stat().st_size,
            stored_checksum,
        )

    def _record_failure(
        self, source_id: int, scanned_file: ScannedFile, message: str
    ) -> FileOutcome:
        file_record = self._version_store.ensure_file(
            source_id, scanned_file.relative_path
        )
        self._version_store.mark_failed(file_record.file_id)
        self._logger.error(
            "Backup failed for %s: %s", scanned_file.relative_path, message
        )
        return FileOutcome(scanned_file.relative_path, RESULT_FAILED, message)

    def _finish_run(self, backup_run_id: int, outcomes: list[FileOutcome]):
        copied_count = self._count(outcomes, RESULT_COPIED)
        skipped_count = self._count(outcomes, RESULT_SKIPPED)
        failed_count = self._count(outcomes, RESULT_FAILED)
        status = self._status_for(copied_count, skipped_count, failed_count)
        self._database.finish_backup_run(
            backup_run_id,
            self._version_store.now(),
            status,
            copied_count,
            skipped_count,
            failed_count,
        )
        return self._database.get_backup_run(backup_run_id)

    def _scanned_file(self, source_file: Path, relative_path: str) -> ScannedFile:
        try:
            file_stat = source_file.stat()
        except OSError as error:
            raise InvalidPathError(
                f"Source file cannot be read: {source_file}"
            ) from error
        return ScannedFile(
            relative_path=relative_path,
            absolute_path=str(source_file),
            size_bytes=file_stat.st_size,
            modified_time=file_stat.st_mtime,
        )

    def _gap_is_open(self, source: SourceRecord, file_id: int) -> bool:
        latest = self._version_store.latest_versions(file_id)
        if not latest:
            return False
        created = datetime.strptime(latest[0].created_at, TIMESTAMP_FORMAT)
        elapsed = datetime.now() - created
        return elapsed.total_seconds() < source.min_version_gap_seconds

    def _start_live_run(self, source_id: int) -> int:
        return self._database.insert_backup_run(
            source_id, self._version_store.now(), STATUS_RUNNING
        )

    def _require_free_space(self, destination_id: int, file_size: int) -> None:
        free_bytes = self._destination_catalog.free_bytes(destination_id)
        if free_bytes >= file_size:
            return
        raise InsufficientSpaceError(
            f"Not enough free space. Available: {free_bytes} bytes, needed: {file_size} bytes."
        )

    def _record_outcomes(
        self, backup_run_id: int, outcomes: list[FileOutcome]
    ) -> None:
        for outcome in outcomes:
            self._database.insert_backup_outcome(
                backup_run_id,
                outcome.relative_path,
                outcome.result,
                outcome.message,
            )

    def _count(self, outcomes: list[FileOutcome], result: str) -> int:
        return sum(1 for outcome in outcomes if outcome.result == result)

    def _status_for(
        self, copied_count: int, skipped_count: int, failed_count: int
    ) -> str:
        if failed_count == 0:
            return STATUS_SUCCESS
        if copied_count == 0 and skipped_count == 0:
            return STATUS_FAILED
        return STATUS_PARTIAL
