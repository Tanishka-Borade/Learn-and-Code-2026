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
    modified_time: float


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


@dataclass(frozen=True)
class ChangeEvent:
    event_type: str
    relative_path: str
    previous_path: str
    size_bytes: int
    modified_time: float


@dataclass(frozen=True)
class LiveFileStatus:
    relative_path: str
    status: str
    detail: str


@dataclass(frozen=True)
class EventRecord:
    event_id: int
    source_id: int
    file_id: int
    event_type: str
    relative_path: str
    occurred_at: str
    result: str
    message: str
    severity: str


@dataclass(frozen=True)
class QueuedNotification:
    notification_id: int
    event_id: int
    severity: str
    created_at: str
    sent: bool
    event_type: str
    relative_path: str
    source_id: int
    message: str


@dataclass(frozen=True)
class ScheduleRecord:
    schedule_id: int
    source_id: int
    frequency: str
    time_of_day: str
    weekday: int
    enabled: bool


@dataclass(frozen=True)
class BackupOutcomeRecord:
    backup_run_id: int
    relative_path: str
    result: str
    message: str
