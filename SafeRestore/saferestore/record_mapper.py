"""Turns SQLite rows into records. Only Database reads those rows."""

import sqlite3

from saferestore.models import (
    BackupOutcomeRecord,
    BackupRunRecord,
    DestinationRecord,
    EventRecord,
    FileRecord,
    QueuedNotification,
    ScheduleRecord,
    SourceRecord,
    VersionRecord,
)


def destination_from_row(row: sqlite3.Row) -> DestinationRecord:
    return DestinationRecord(
        destination_id=row["id"],
        path=row["path"],
        destination_type=row["type"],
        status=row["status"],
        last_checked=row["last_checked"],
    )


def source_from_row(row: sqlite3.Row) -> SourceRecord:
    return SourceRecord(
        source_id=row["id"],
        source_path=row["source_path"],
        destination_id=row["destination_id"],
        mode=row["mode"],
        keep_last_n=row["keep_last_n"],
        min_version_gap_seconds=row["min_version_gap_seconds"],
        max_age_days=row["max_age_days"],
        deleted_keep_days=row["deleted_keep_days"],
        active=bool(row["active"]),
    )


def backup_run_from_row(row: sqlite3.Row) -> BackupRunRecord:
    return BackupRunRecord(
        backup_run_id=row["id"],
        source_id=row["source_id"],
        start_time=row["start_time"],
        end_time=row["end_time"],
        status=row["status"],
        copied_count=row["copied_count"],
        skipped_count=row["skipped_count"],
        failed_count=row["failed_count"],
    )


def file_from_row(row: sqlite3.Row) -> FileRecord:
    return FileRecord(
        file_id=row["id"],
        source_id=row["source_id"],
        relative_path=row["relative_path"],
        current_status=row["current_status"],
        last_synced=row["last_synced"],
    )


def notification_from_row(row: sqlite3.Row) -> QueuedNotification:
    return QueuedNotification(
        notification_id=row["id"],
        event_id=row["event_id"],
        severity=row["severity"],
        created_at=row["created_at"],
        sent=bool(row["sent"]),
        event_type=row["event_type"],
        relative_path=row["relative_path"],
        source_id=row["source_id"],
        message=row["message"],
    )


def schedule_from_row(row: sqlite3.Row) -> ScheduleRecord:
    return ScheduleRecord(
        schedule_id=row["id"],
        source_id=row["source_id"],
        frequency=row["frequency"],
        time_of_day=row["time_of_day"],
        weekday=int(row["weekday"]),
        enabled=bool(row["enabled"]),
    )


def backup_outcome_from_row(row: sqlite3.Row) -> BackupOutcomeRecord:
    return BackupOutcomeRecord(
        backup_run_id=row["backup_run_id"],
        relative_path=row["relative_path"],
        result=row["result"],
        message=row["message"],
    )


def event_from_row(row: sqlite3.Row) -> EventRecord:
    return EventRecord(
        event_id=row["id"],
        source_id=row["source_id"],
        file_id=row["file_id"],
        event_type=row["event_type"],
        relative_path=row["relative_path"],
        occurred_at=row["occurred_at"],
        result=row["result"],
        message=row["message"],
        severity=row["severity"],
    )


def version_from_row(row: sqlite3.Row) -> VersionRecord:
    return VersionRecord(
        version_id=row["id"],
        file_id=row["file_id"],
        backup_run_id=row["backup_run_id"],
        version_no=row["version_no"],
        stored_path=row["stored_path"],
        size_bytes=row["size_bytes"],
        sha256=row["sha256"],
        created_at=row["created_at"],
    )
