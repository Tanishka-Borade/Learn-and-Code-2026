"""Restores backed-up files and checks the restored checksum."""

from pathlib import Path
from typing import Protocol

from saferestore.checksum import ChecksumCalculator
from saferestore.database import Database
from saferestore.exceptions import (
    ChecksumMismatchError,
    InvalidPathError,
    RecordNotFoundError,
    RestoreDeclinedError,
    SafeRestoreError,
)
from saferestore.file_copier import FileCopier
from saferestore.models import FileRecord, RestoreResult, VersionRecord
from saferestore.version_store import VersionStore

RESULT_RESTORED = "restored"
RESULT_FAILED = "failed"
LATEST_VERSION = 0


class OverwriteConfirmer(Protocol):
    """Asks whether an existing file may be replaced."""

    def confirm_overwrite(self, target_path: Path) -> bool:
        """Return True when the existing target may be overwritten."""


class FileRestorer:
    """Restores the latest version of a file or of every file in a source."""

    def __init__(
        self,
        database: Database,
        version_store: VersionStore,
        file_copier: FileCopier,
        checksum_calculator: ChecksumCalculator,
    ) -> None:
        self._database = database
        self._version_store = version_store
        self._file_copier = file_copier
        self._checksum_calculator = checksum_calculator

    def restore_file(
        self,
        source_id: int,
        relative_path: str,
        target_directory: Path,
        confirmer: OverwriteConfirmer,
    ) -> RestoreResult:
        """Restore one file's latest version into target_directory."""
        return self.restore_chosen_version(
            source_id, relative_path, LATEST_VERSION, target_directory, confirmer
        )

    def restore_chosen_version(
        self,
        source_id: int,
        relative_path: str,
        version_no: int,
        target_directory: Path,
        confirmer: OverwriteConfirmer,
    ) -> RestoreResult:
        """Restore one version. Version 0 means the latest stored version."""
        file_record = self._require_file(source_id, relative_path)
        version = self._chosen_version(file_record.file_id, version_no)
        return self._restore_version(file_record, version, target_directory, confirmer)

    def restore_source(
        self,
        source_id: int,
        target_directory: Path,
        confirmer: OverwriteConfirmer,
    ) -> list[RestoreResult]:
        """Restore the latest version of every tracked file in a source."""
        self._database.get_source(source_id)
        results: list[RestoreResult] = []
        for file_record in self._version_store.list_files(source_id):
            results.append(
                self._restore_tracked_file(file_record, target_directory, confirmer)
            )
        return results

    def _restore_tracked_file(
        self,
        file_record: FileRecord,
        target_directory: Path,
        confirmer: OverwriteConfirmer,
    ) -> RestoreResult:
        try:
            version = self._version_store.latest_version(file_record.file_id)
            return self._restore_version(
                file_record, version, target_directory, confirmer
            )
        except SafeRestoreError as error:
            return self._failed_result(file_record, target_directory, str(error))

    def _restore_version(
        self,
        file_record: FileRecord,
        version: VersionRecord,
        target_directory: Path,
        confirmer: OverwriteConfirmer,
    ) -> RestoreResult:
        target_path = target_directory / Path(file_record.relative_path)
        overwrite_confirmed = self._confirm_if_needed(target_path, confirmer)
        self._copy_and_validate(version, target_path)
        self._database.insert_restore(
            version.version_id,
            self._version_store.now(),
            RESULT_RESTORED,
            str(target_path),
            overwrite_confirmed,
        )
        return RestoreResult(
            file_record.relative_path,
            str(target_path),
            version.version_no,
            RESULT_RESTORED,
            "Restored file matches the recorded checksum.",
        )

    def _confirm_if_needed(
        self, target_path: Path, confirmer: OverwriteConfirmer
    ) -> bool:
        if not target_path.exists():
            return False
        if confirmer.confirm_overwrite(target_path):
            return True
        raise RestoreDeclinedError(
            f"Restore cancelled; file was not overwritten: {target_path}"
        )

    def _copy_and_validate(self, version: VersionRecord, target_path: Path) -> None:
        stored_path = Path(version.stored_path)
        if not stored_path.is_file():
            raise InvalidPathError(f"Stored version is missing: {stored_path}")
        target_path.parent.mkdir(parents=True, exist_ok=True)
        self._file_copier.copy_file(stored_path, target_path)
        restored_checksum = self._checksum_calculator.sha256_of(target_path)
        if restored_checksum == version.sha256:
            return
        target_path.unlink(missing_ok=True)
        self._database.insert_restore(
            version.version_id,
            self._version_store.now(),
            RESULT_FAILED,
            str(target_path),
            False,
        )
        raise ChecksumMismatchError(
            f"Restored file {target_path} does not match the recorded checksum."
        )

    def _chosen_version(self, file_id: int, version_no: int) -> VersionRecord:
        if version_no == LATEST_VERSION:
            return self._version_store.latest_version(file_id)
        return self._version_store.version_numbered(file_id, version_no)

    def _require_file(self, source_id: int, relative_path: str) -> FileRecord:
        normalized = Path(relative_path).as_posix()
        matches = self._database.find_file(source_id, normalized)
        if not matches:
            raise RecordNotFoundError(
                f"File {normalized} is not tracked for source {source_id}."
            )
        return matches[0]

    def _failed_result(
        self, file_record: FileRecord, target_directory: Path, message: str
    ) -> RestoreResult:
        return RestoreResult(
            file_record.relative_path,
            str(target_directory / file_record.relative_path),
            0,
            RESULT_FAILED,
            message,
        )
