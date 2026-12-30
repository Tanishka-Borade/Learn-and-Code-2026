"""Checks stored backup files against the recorded SHA-256 checksums."""

from pathlib import Path

from saferestore.checksum import ChecksumCalculator
from saferestore.database import Database
from saferestore.exceptions import InvalidPathError, RecordNotFoundError
from saferestore.models import VerificationResult
from saferestore.version_store import VersionStore

RESULT_OK = "ok"
RESULT_MISSING = "missing"
RESULT_MISMATCH = "mismatch"
RESULT_UNREADABLE = "unreadable"


class IntegrityVerifier:
    """Compares each latest stored version with its recorded checksum."""

    def __init__(
        self,
        database: Database,
        version_store: VersionStore,
        checksum_calculator: ChecksumCalculator,
    ) -> None:
        self._database = database
        self._version_store = version_store
        self._checksum_calculator = checksum_calculator

    def verify_source(self, source_id: int) -> list[VerificationResult]:
        """Verify the latest version of every tracked file in a source."""
        self._database.get_source(source_id)
        results: list[VerificationResult] = []
        for file_record in self._version_store.list_files(source_id):
            results.append(
                self._verify_file(file_record.file_id, file_record.relative_path)
            )
        return results

    def _verify_file(self, file_id: int, relative_path: str) -> VerificationResult:
        try:
            version = self._version_store.latest_version(file_id)
        except RecordNotFoundError:
            return VerificationResult(
                relative_path, 0, "", RESULT_MISSING, "No stored version exists."
            )
        result = self._check_stored_file(version.stored_path, version.sha256)
        self._database.insert_verification(
            version.version_id,
            version.backup_run_id,
            self._version_store.now(),
            result.result,
            version.stored_path,
            result.message,
        )
        return VerificationResult(
            relative_path,
            version.version_no,
            version.stored_path,
            result.result,
            result.message,
        )

    def _check_stored_file(self, stored_path: str, expected_sha256: str):
        path = Path(stored_path)
        if not path.is_file():
            return _CheckOutcome(
                RESULT_MISSING, f"Stored file is missing: {stored_path}"
            )
        try:
            actual_sha256 = self._checksum_calculator.sha256_of(path)
        except InvalidPathError as error:
            return _CheckOutcome(RESULT_UNREADABLE, str(error))
        if actual_sha256 != expected_sha256:
            return _CheckOutcome(
                RESULT_MISMATCH,
                "Stored file checksum does not match the recorded checksum.",
            )
        return _CheckOutcome(RESULT_OK, "Stored file matches the recorded checksum.")


class _CheckOutcome:
    def __init__(self, result: str, message: str) -> None:
        self.result = result
        self.message = message
