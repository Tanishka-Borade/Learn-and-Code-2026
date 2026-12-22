"""Plain records passed between the database and the rest of the application."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DestinationRecord:
    destination_id: int
    path: str
    destination_type: str
    status: str
    last_checked: str


@dataclass(frozen=True)
class SourceRecord:
    source_id: int
    source_path: str
    destination_id: int
    mode: str
    keep_last_n: int
    min_version_gap_seconds: int
    max_age_days: int
    deleted_keep_days: int
    active: bool


@dataclass(frozen=True)
class BackupRunRecord:
    backup_run_id: int
    source_id: int
    start_time: str
    end_time: str
    status: str
    copied_count: int
    skipped_count: int
    failed_count: int


@dataclass(frozen=True)
class FileRecord:
    file_id: int
    source_id: int
    relative_path: str
    current_status: str
    last_synced: str


@dataclass(frozen=True)
class VersionRecord:
    version_id: int
    file_id: int
    backup_run_id: int
    version_no: int
    stored_path: str
    size_bytes: int
    sha256: str
    created_at: str


@dataclass(frozen=True)
class ScannedFile:
    relative_path: str
    absolute_path: str
    size_bytes: int


@dataclass(frozen=True)
class FileOutcome:
    relative_path: str
    result: str
    message: str


@dataclass(frozen=True)
class BackupResult:
    run: BackupRunRecord
    outcomes: tuple[FileOutcome, ...]
    free_bytes: int


@dataclass(frozen=True)
class VerificationResult:
    relative_path: str
    version_no: int
    stored_path: str
    result: str
    message: str


@dataclass(frozen=True)
class RestoreResult:
    relative_path: str
    target_path: str
    version_no: int
    result: str
    message: str
