"""SQLite access. Database is the only class that runs application SQL."""

import sqlite3
from pathlib import Path

from saferestore import record_mapper
from saferestore.database_schema import (
    RECENT_CHECKS_SQL,
    RECENT_RESTORES_SQL,
    SCHEMA_STATEMENTS,
)
from saferestore.exceptions import RecordNotFoundError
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
from saferestore.sqlite_session import SqliteSession


class Database:
    """Opens SQLite, creates tables, and runs parameterized queries."""

    def __init__(self, database_path: Path) -> None:
        self._session = SqliteSession(database_path)

    def open(self) -> None:
        """Open the database and create tables when they do not exist."""
        self._session.open()
        self._create_tables()
        self._migrate_schedule_weekday()

    def close(self) -> None:
        """Close the database connection."""
        self._session.close()

    def insert_destination(
        self, path: str, destination_type: str, status: str, last_checked: str
    ) -> int:
        cursor = self._execute(
            "INSERT INTO destinations (path, type, status, last_checked) VALUES (?, ?, ?, ?)",
            (path, destination_type, status, last_checked),
        )
        return int(cursor.lastrowid)

    def list_destinations(self) -> list[DestinationRecord]:
        rows = self._query("SELECT * FROM destinations ORDER BY id")
        return [record_mapper.destination_from_row(row) for row in rows]

    def get_destination(self, destination_id: int) -> DestinationRecord:
        rows = self._query("SELECT * FROM destinations WHERE id = ?", (destination_id,))
        if not rows:
            raise RecordNotFoundError(f"Destination {destination_id} was not found.")
        return record_mapper.destination_from_row(rows[0])

    def find_destination_by_path(self, path: str) -> list[DestinationRecord]:
        rows = self._query("SELECT * FROM destinations WHERE path = ?", (path,))
        return [record_mapper.destination_from_row(row) for row in rows]

    def update_destination_status(
        self, destination_id: int, status: str, last_checked: str
    ) -> None:
        self._execute(
            "UPDATE destinations SET status = ?, last_checked = ? WHERE id = ?",
            (status, last_checked, destination_id),
        )

    def insert_source(self, source: SourceRecord) -> int:
        cursor = self._execute(
            """
            INSERT INTO sources (
                source_path, destination_id, mode, keep_last_n,
                min_version_gap_seconds, max_age_days, deleted_keep_days, active
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                source.source_path,
                source.destination_id,
                source.mode,
                source.keep_last_n,
                source.min_version_gap_seconds,
                source.max_age_days,
                source.deleted_keep_days,
                int(source.active),
            ),
        )
        return int(cursor.lastrowid)

    def list_sources(self) -> list[SourceRecord]:
        rows = self._query("SELECT * FROM sources ORDER BY id")
        return [record_mapper.source_from_row(row) for row in rows]

    def get_source(self, source_id: int) -> SourceRecord:
        rows = self._query("SELECT * FROM sources WHERE id = ?", (source_id,))
        if not rows:
            raise RecordNotFoundError(f"Source {source_id} was not found.")
        return record_mapper.source_from_row(rows[0])

    def find_source_by_path(self, source_path: str) -> list[SourceRecord]:
        rows = self._query(
            "SELECT * FROM sources WHERE source_path = ?", (source_path,)
        )
        return [record_mapper.source_from_row(row) for row in rows]

    def insert_backup_run(self, source_id: int, start_time: str, status: str) -> int:
        cursor = self._execute(
            """
            INSERT INTO backup_runs (
                source_id, start_time, end_time, status,
                copied_count, skipped_count, failed_count
            )
            VALUES (?, ?, ?, ?, 0, 0, 0)
            """,
            (source_id, start_time, start_time, status),
        )
        return int(cursor.lastrowid)

    def finish_backup_run(
        self,
        backup_run_id: int,
        end_time: str,
        status: str,
        copied_count: int,
        skipped_count: int,
        failed_count: int,
    ) -> None:
        self._execute(
            """
            UPDATE backup_runs
            SET end_time = ?, status = ?, copied_count = ?,
                skipped_count = ?, failed_count = ?
            WHERE id = ?
            """,
            (
                end_time,
                status,
                copied_count,
                skipped_count,
                failed_count,
                backup_run_id,
            ),
        )

    def get_backup_run(self, backup_run_id: int) -> BackupRunRecord:
        rows = self._query("SELECT * FROM backup_runs WHERE id = ?", (backup_run_id,))
        if not rows:
            raise RecordNotFoundError(f"Backup run {backup_run_id} was not found.")
        return record_mapper.backup_run_from_row(rows[0])

    def insert_backup_outcome(
        self, backup_run_id: int, relative_path: str, result: str, message: str
    ) -> None:
        self._execute(
            "INSERT INTO backup_outcomes (backup_run_id, relative_path, result, message) VALUES (?, ?, ?, ?)",
            (backup_run_id, relative_path, result, message),
        )

    def list_backup_outcomes(self, backup_run_id: int) -> list[BackupOutcomeRecord]:
        rows = self._query(
            "SELECT backup_run_id, relative_path, result, message FROM backup_outcomes WHERE backup_run_id = ? ORDER BY id",
            (backup_run_id,),
        )
        return [record_mapper.backup_outcome_from_row(row) for row in rows]

    def list_backup_runs(self) -> list[BackupRunRecord]:
        rows = self._query("SELECT * FROM backup_runs ORDER BY id DESC")
        return [record_mapper.backup_run_from_row(row) for row in rows]

    def insert_file(
        self, source_id: int, relative_path: str, current_status: str, last_synced: str
    ) -> int:
        cursor = self._execute(
            "INSERT INTO files (source_id, relative_path, current_status, last_synced) VALUES (?, ?, ?, ?)",
            (source_id, relative_path, current_status, last_synced),
        )
        return int(cursor.lastrowid)

    def find_file(self, source_id: int, relative_path: str) -> list[FileRecord]:
        rows = self._query(
            "SELECT * FROM files WHERE source_id = ? AND relative_path = ?",
            (source_id, relative_path),
        )
        return [record_mapper.file_from_row(row) for row in rows]

    def get_file(self, file_id: int) -> FileRecord:
        rows = self._query("SELECT * FROM files WHERE id = ?", (file_id,))
        if not rows:
            raise RecordNotFoundError(f"File {file_id} was not found.")
        return record_mapper.file_from_row(rows[0])

    def list_files(self, source_id: int) -> list[FileRecord]:
        rows = self._query(
            "SELECT * FROM files WHERE source_id = ? ORDER BY relative_path",
            (source_id,),
        )
        return [record_mapper.file_from_row(row) for row in rows]

    def update_file_status(
        self, file_id: int, current_status: str, last_synced: str
    ) -> None:
        self._execute(
            "UPDATE files SET current_status = ?, last_synced = ? WHERE id = ?",
            (current_status, last_synced, file_id),
        )

    def insert_version(self, version: VersionRecord) -> int:
        cursor = self._execute(
            """
            INSERT INTO versions (
                file_id, backup_run_id, version_no, stored_path,
                size_bytes, sha256, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                version.file_id,
                version.backup_run_id,
                version.version_no,
                version.stored_path,
                version.size_bytes,
                version.sha256,
                version.created_at,
            ),
        )
        return int(cursor.lastrowid)

    def latest_version(self, file_id: int) -> VersionRecord:
        rows = self._query(
            "SELECT * FROM versions WHERE file_id = ? ORDER BY version_no DESC LIMIT 1",
            (file_id,),
        )
        if not rows:
            raise RecordNotFoundError(f"File {file_id} has no stored version.")
        return record_mapper.version_from_row(rows[0])

    def list_versions(self, file_id: int) -> list[VersionRecord]:
        rows = self._query(
            "SELECT * FROM versions WHERE file_id = ? ORDER BY version_no",
            (file_id,),
        )
        return [record_mapper.version_from_row(row) for row in rows]

    def get_version(self, version_id: int) -> VersionRecord:
        rows = self._query("SELECT * FROM versions WHERE id = ?", (version_id,))
        if not rows:
            raise RecordNotFoundError(f"Version {version_id} was not found.")
        return record_mapper.version_from_row(rows[0])

    def insert_verification(
        self,
        version_id: int,
        backup_run_id: int,
        checked_at: str,
        result: str,
        target_path: str,
        message: str,
    ) -> None:
        self._execute(
            """
            INSERT INTO verifications (
                backup_run_id, version_id, checked_at, result, target_path, message
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (backup_run_id, version_id, checked_at, result, target_path, message),
        )

    def update_source_mode(self, source_id: int, mode: str) -> None:
        self._execute(
            "UPDATE sources SET mode = ? WHERE id = ?",
            (mode, source_id),
        )

    def update_source_retention(
        self,
        source_id: int,
        keep_last_n: int,
        min_version_gap_seconds: int,
        max_age_days: int,
        deleted_keep_days: int,
    ) -> None:
        self._execute(
            """
            UPDATE sources
            SET keep_last_n = ?, min_version_gap_seconds = ?,
                max_age_days = ?, deleted_keep_days = ?
            WHERE id = ?
            """,
            (
                keep_last_n,
                min_version_gap_seconds,
                max_age_days,
                deleted_keep_days,
                source_id,
            ),
        )

    def find_version(self, file_id: int, version_no: int) -> list[VersionRecord]:
        rows = self._query(
            "SELECT * FROM versions WHERE file_id = ? AND version_no = ?",
            (file_id, version_no),
        )
        return [record_mapper.version_from_row(row) for row in rows]

    def delete_version(self, version_id: int) -> None:
        self._execute("DELETE FROM verifications WHERE version_id = ?", (version_id,))
        self._execute("DELETE FROM restores WHERE version_id = ?", (version_id,))
        self._execute("DELETE FROM versions WHERE id = ?", (version_id,))

    def insert_event(self, event: EventRecord) -> int:
        cursor = self._execute(
            """
            INSERT INTO events (
                source_id, file_id, event_type, relative_path,
                occurred_at, result, message, severity
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                event.source_id,
                event.file_id,
                event.event_type,
                event.relative_path,
                event.occurred_at,
                event.result,
                event.message,
                event.severity,
            ),
        )
        return int(cursor.lastrowid)

    def insert_notification(
        self, event_id: int, severity: str, created_at: str
    ) -> None:
        self._execute(
            "INSERT INTO notification_queue (event_id, severity, created_at, sent, sent_at) VALUES (?, ?, ?, 0, '')",
            (event_id, severity, created_at),
        )

    def list_unsent_notifications(self) -> list[QueuedNotification]:
        rows = self._query(
            """
            SELECT notification_queue.id, notification_queue.event_id,
                   notification_queue.severity, notification_queue.created_at,
                   notification_queue.sent, events.event_type,
                   events.relative_path, events.source_id, events.message
            FROM notification_queue
            JOIN events ON events.id = notification_queue.event_id
            WHERE notification_queue.sent = 0
            ORDER BY notification_queue.id
            """
        )
        return [record_mapper.notification_from_row(row) for row in rows]

    def mark_notifications_sent(
        self, notification_ids: tuple[int, ...], sent_at: str
    ) -> None:
        for notification_id in notification_ids:
            self._execute(
                "UPDATE notification_queue SET sent = 1, sent_at = ? WHERE id = ?",
                (sent_at, notification_id),
            )

    def cooldown_sent_at(self, problem_type: str) -> list[str]:
        rows = self._query(
            """
            SELECT last_sent_at FROM notification_cooldowns
            WHERE problem_type = ?
            """,
            (problem_type,),
        )
        return [str(row["last_sent_at"]) for row in rows]

    def save_cooldown(self, problem_type: str, last_sent_at: str) -> None:
        self._execute(
            """
            INSERT INTO notification_cooldowns (problem_type, last_sent_at)
            VALUES (?, ?)
            ON CONFLICT(problem_type) DO UPDATE SET last_sent_at = excluded.last_sent_at
            """,
            (problem_type, last_sent_at),
        )

    def save_schedule(self, schedule: ScheduleRecord) -> None:
        self._execute(
            """
            INSERT INTO schedules (
                source_id, frequency, time_of_day, weekday, enabled
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(source_id) DO UPDATE SET
                frequency = excluded.frequency,
                time_of_day = excluded.time_of_day,
                weekday = excluded.weekday,
                enabled = excluded.enabled
            """,
            (
                schedule.source_id,
                schedule.frequency,
                schedule.time_of_day,
                schedule.weekday,
                int(schedule.enabled),
            ),
        )

    def find_schedule(self, source_id: int) -> list[ScheduleRecord]:
        rows = self._query(
            "SELECT * FROM schedules WHERE source_id = ?",
            (source_id,),
        )
        return [record_mapper.schedule_from_row(row) for row in rows]

    def list_schedules(self) -> list[ScheduleRecord]:
        rows = self._query("SELECT * FROM schedules ORDER BY id")
        return [record_mapper.schedule_from_row(row) for row in rows]

    def count_events_since(self, occurred_at: str) -> int:
        rows = self._query(
            "SELECT COUNT(*) AS event_count FROM events WHERE occurred_at >= ?",
            (occurred_at,),
        )
        return int(rows[0]["event_count"])

    def list_recent_events(self, limit: int) -> list[EventRecord]:
        rows = self._query("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))
        return [record_mapper.event_from_row(row) for row in rows]

    def count_versions(self) -> int:
        rows = self._query("SELECT COUNT(*) AS version_count FROM versions")
        return int(rows[0]["version_count"])

    def count_failed_events(self) -> int:
        rows = self._query(
            "SELECT COUNT(*) AS failed_count FROM events WHERE result = ?",
            ("failed",),
        )
        return int(rows[0]["failed_count"])

    def stored_bytes(self) -> int:
        rows = self._query("SELECT COALESCE(SUM(size_bytes), 0) AS total FROM versions")
        return int(rows[0]["total"])

    def list_recent_checks(self, limit: int) -> list[tuple[str, str, str]]:
        rows = self._query(RECENT_CHECKS_SQL, (limit,))
        return [self._path_result_time(row, "checked_at") for row in rows]

    def list_recent_restores(self, limit: int) -> list[tuple[str, str, str]]:
        rows = self._query(RECENT_RESTORES_SQL, (limit,))
        return [self._path_result_time(row, "restored_at") for row in rows]

    def _path_result_time(
        self, row: sqlite3.Row, time_column: str
    ) -> tuple[str, str, str]:
        return (str(row["relative_path"]), str(row["result"]), str(row[time_column]))

    def insert_restore(
        self,
        version_id: int,
        restored_at: str,
        result: str,
        target_path: str,
        overwrite_confirmed: bool,
    ) -> None:
        self._execute(
            "INSERT INTO restores (version_id, restored_at, result, target_path, overwrite_confirmed) VALUES (?, ?, ?, ?, ?)",
            (version_id, restored_at, result, target_path, int(overwrite_confirmed)),
        )

    def _create_tables(self) -> None:
        self._session.execute_script(SCHEMA_STATEMENTS)

    def _migrate_schedule_weekday(self) -> None:
        names = {str(column["name"]) for column in self._query("PRAGMA table_info(schedules)")}
        if "weekday" not in names:
            self._execute("ALTER TABLE schedules ADD COLUMN weekday INTEGER NOT NULL DEFAULT 1")

    def _execute(self, sql: str, parameters: tuple = ()):
        return self._session.execute(sql, parameters)

    def _query(self, sql: str, parameters: tuple = ()):
        return self._session.query(sql, parameters)
