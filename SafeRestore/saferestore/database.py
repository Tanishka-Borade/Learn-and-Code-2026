"""SQLite access. This is the only module that contains SQL."""

import sqlite3
from pathlib import Path

from saferestore.exceptions import RecordNotFoundError, StorageError
from saferestore.models import (
    BackupRunRecord,
    DestinationRecord,
    FileRecord,
    SourceRecord,
    VersionRecord,
)

SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS destinations (
        id INTEGER PRIMARY KEY,
        path TEXT NOT NULL UNIQUE,
        type TEXT NOT NULL,
        status TEXT NOT NULL,
        last_checked TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sources (
        id INTEGER PRIMARY KEY,
        source_path TEXT NOT NULL UNIQUE,
        destination_id INTEGER NOT NULL,
        mode TEXT NOT NULL,
        keep_last_n INTEGER NOT NULL,
        min_version_gap_seconds INTEGER NOT NULL,
        max_age_days INTEGER NOT NULL,
        deleted_keep_days INTEGER NOT NULL,
        active INTEGER NOT NULL,
        FOREIGN KEY (destination_id) REFERENCES destinations(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS backup_runs (
        id INTEGER PRIMARY KEY,
        source_id INTEGER NOT NULL,
        start_time TEXT NOT NULL,
        end_time TEXT NOT NULL,
        status TEXT NOT NULL,
        copied_count INTEGER NOT NULL,
        skipped_count INTEGER NOT NULL,
        failed_count INTEGER NOT NULL,
        FOREIGN KEY (source_id) REFERENCES sources(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS files (
        id INTEGER PRIMARY KEY,
        source_id INTEGER NOT NULL,
        relative_path TEXT NOT NULL,
        current_status TEXT NOT NULL,
        last_synced TEXT NOT NULL,
        UNIQUE (source_id, relative_path),
        FOREIGN KEY (source_id) REFERENCES sources(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS versions (
        id INTEGER PRIMARY KEY,
        file_id INTEGER NOT NULL,
        backup_run_id INTEGER NOT NULL,
        version_no INTEGER NOT NULL,
        stored_path TEXT NOT NULL,
        size_bytes INTEGER NOT NULL,
        sha256 TEXT NOT NULL,
        created_at TEXT NOT NULL,
        UNIQUE (file_id, version_no),
        FOREIGN KEY (file_id) REFERENCES files(id),
        FOREIGN KEY (backup_run_id) REFERENCES backup_runs(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS verifications (
        id INTEGER PRIMARY KEY,
        backup_run_id INTEGER,
        version_id INTEGER NOT NULL,
        checked_at TEXT NOT NULL,
        result TEXT NOT NULL,
        target_path TEXT NOT NULL,
        message TEXT NOT NULL,
        FOREIGN KEY (version_id) REFERENCES versions(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS restores (
        id INTEGER PRIMARY KEY,
        version_id INTEGER NOT NULL,
        restored_at TEXT NOT NULL,
        result TEXT NOT NULL,
        target_path TEXT NOT NULL,
        overwrite_confirmed INTEGER NOT NULL,
        FOREIGN KEY (version_id) REFERENCES versions(id)
    )
    """,
)


class Database:
    """Opens SQLite, creates tables, and runs parameterized queries."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path
        self._connection: sqlite3.Connection | None = None

    def open(self) -> None:
        """Open the database and create tables when they do not exist."""
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._connection = sqlite3.connect(self._database_path)
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.execute("PRAGMA journal_mode = WAL")
            self._create_tables()
        except sqlite3.Error as error:
            raise StorageError(
                f"Could not open database {self._database_path}: {error}"
            ) from error

    def close(self) -> None:
        """Close the database connection."""
        if self._connection is None:
            return
        self._connection.close()
        self._connection = None

    def insert_destination(
        self, path: str, destination_type: str, status: str, last_checked: str
    ) -> int:
        cursor = self._execute(
            """
            INSERT INTO destinations (path, type, status, last_checked)
            VALUES (?, ?, ?, ?)
            """,
            (path, destination_type, status, last_checked),
        )
        return int(cursor.lastrowid)

    def list_destinations(self) -> list[DestinationRecord]:
        rows = self._query("SELECT * FROM destinations ORDER BY id")
        return [self._destination_from_row(row) for row in rows]

    def get_destination(self, destination_id: int) -> DestinationRecord:
        rows = self._query(
            "SELECT * FROM destinations WHERE id = ?", (destination_id,)
        )
        if not rows:
            raise RecordNotFoundError(f"Destination {destination_id} was not found.")
        return self._destination_from_row(rows[0])

    def find_destination_by_path(self, path: str) -> list[DestinationRecord]:
        rows = self._query("SELECT * FROM destinations WHERE path = ?", (path,))
        return [self._destination_from_row(row) for row in rows]

    def update_destination_status(
        self, destination_id: int, status: str, last_checked: str
    ) -> None:
        self._execute(
            """
            UPDATE destinations
            SET status = ?, last_checked = ?
            WHERE id = ?
            """,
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
        return [self._source_from_row(row) for row in rows]

    def get_source(self, source_id: int) -> SourceRecord:
        rows = self._query("SELECT * FROM sources WHERE id = ?", (source_id,))
        if not rows:
            raise RecordNotFoundError(f"Source {source_id} was not found.")
        return self._source_from_row(rows[0])

    def find_source_by_path(self, source_path: str) -> list[SourceRecord]:
        rows = self._query(
            "SELECT * FROM sources WHERE source_path = ?", (source_path,)
        )
        return [self._source_from_row(row) for row in rows]

    def insert_backup_run(
        self, source_id: int, start_time: str, status: str
    ) -> int:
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
        rows = self._query(
            "SELECT * FROM backup_runs WHERE id = ?", (backup_run_id,)
        )
        if not rows:
            raise RecordNotFoundError(f"Backup run {backup_run_id} was not found.")
        return self._backup_run_from_row(rows[0])

    def list_backup_runs(self) -> list[BackupRunRecord]:
        rows = self._query("SELECT * FROM backup_runs ORDER BY id DESC")
        return [self._backup_run_from_row(row) for row in rows]

    def insert_file(
        self, source_id: int, relative_path: str, current_status: str, last_synced: str
    ) -> int:
        cursor = self._execute(
            """
            INSERT INTO files (source_id, relative_path, current_status, last_synced)
            VALUES (?, ?, ?, ?)
            """,
            (source_id, relative_path, current_status, last_synced),
        )
        return int(cursor.lastrowid)

    def find_file(self, source_id: int, relative_path: str) -> list[FileRecord]:
        rows = self._query(
            """
            SELECT * FROM files
            WHERE source_id = ? AND relative_path = ?
            """,
            (source_id, relative_path),
        )
        return [self._file_from_row(row) for row in rows]

    def get_file(self, file_id: int) -> FileRecord:
        rows = self._query("SELECT * FROM files WHERE id = ?", (file_id,))
        if not rows:
            raise RecordNotFoundError(f"File {file_id} was not found.")
        return self._file_from_row(rows[0])

    def list_files(self, source_id: int) -> list[FileRecord]:
        rows = self._query(
            "SELECT * FROM files WHERE source_id = ? ORDER BY relative_path",
            (source_id,),
        )
        return [self._file_from_row(row) for row in rows]

    def update_file_status(
        self, file_id: int, current_status: str, last_synced: str
    ) -> None:
        self._execute(
            """
            UPDATE files
            SET current_status = ?, last_synced = ?
            WHERE id = ?
            """,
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
            """
            SELECT * FROM versions
            WHERE file_id = ?
            ORDER BY version_no DESC
            LIMIT 1
            """,
            (file_id,),
        )
        if not rows:
            raise RecordNotFoundError(f"File {file_id} has no stored version.")
        return self._version_from_row(rows[0])

    def list_versions(self, file_id: int) -> list[VersionRecord]:
        rows = self._query(
            """
            SELECT * FROM versions
            WHERE file_id = ?
            ORDER BY version_no
            """,
            (file_id,),
        )
        return [self._version_from_row(row) for row in rows]

    def get_version(self, version_id: int) -> VersionRecord:
        rows = self._query("SELECT * FROM versions WHERE id = ?", (version_id,))
        if not rows:
            raise RecordNotFoundError(f"Version {version_id} was not found.")
        return self._version_from_row(rows[0])

    def insert_verification(
        self,
        version_id: int,
        checked_at: str,
        result: str,
        target_path: str,
        message: str,
    ) -> None:
        self._execute(
            """
            INSERT INTO verifications (
                version_id, checked_at, result, target_path, message
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (version_id, checked_at, result, target_path, message),
        )

    def insert_restore(
        self,
        version_id: int,
        restored_at: str,
        result: str,
        target_path: str,
        overwrite_confirmed: bool,
    ) -> None:
        self._execute(
            """
            INSERT INTO restores (
                version_id, restored_at, result, target_path, overwrite_confirmed
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                version_id,
                restored_at,
                result,
                target_path,
                int(overwrite_confirmed),
            ),
        )

    def _create_tables(self) -> None:
        connection = self._require_connection()
        with connection:
            for statement in SCHEMA_STATEMENTS:
                connection.execute(statement)

    def _execute(self, sql: str, parameters: tuple = ()) -> sqlite3.Cursor:
        connection = self._require_connection()
        try:
            with connection:
                return connection.execute(sql, parameters)
        except sqlite3.Error as error:
            raise StorageError(f"Database write failed: {error}") from error

    def _query(self, sql: str, parameters: tuple = ()) -> list[sqlite3.Row]:
        connection = self._require_connection()
        try:
            cursor = connection.execute(sql, parameters)
            return list(cursor.fetchall())
        except sqlite3.Error as error:
            raise StorageError(f"Database read failed: {error}") from error

    def _require_connection(self) -> sqlite3.Connection:
        if self._connection is None:
            raise StorageError("Database is not open.")
        return self._connection

    def _destination_from_row(self, row: sqlite3.Row) -> DestinationRecord:
        return DestinationRecord(
            destination_id=row["id"],
            path=row["path"],
            destination_type=row["type"],
            status=row["status"],
            last_checked=row["last_checked"],
        )

    def _source_from_row(self, row: sqlite3.Row) -> SourceRecord:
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

    def _backup_run_from_row(self, row: sqlite3.Row) -> BackupRunRecord:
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

    def _file_from_row(self, row: sqlite3.Row) -> FileRecord:
        return FileRecord(
            file_id=row["id"],
            source_id=row["source_id"],
            relative_path=row["relative_path"],
            current_status=row["current_status"],
            last_synced=row["last_synced"],
        )

    def _version_from_row(self, row: sqlite3.Row) -> VersionRecord:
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
