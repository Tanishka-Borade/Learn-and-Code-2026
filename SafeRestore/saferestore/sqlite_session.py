"""Opens one SQLite connection and runs statements on it."""

import sqlite3
from pathlib import Path

from saferestore.exceptions import StorageError


class SqliteSession:
    """Owns a SQLite connection, WAL mode, and short transactions."""

    def __init__(self, database_path: Path) -> None:
        self._database_path = database_path
        self._connection: sqlite3.Connection | None = None

    def open(self) -> None:
        """Open the connection and apply SafeRestore pragmas."""
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self._connection = sqlite3.connect(self._database_path)
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.execute("PRAGMA journal_mode = WAL")
            self._connection.execute("PRAGMA busy_timeout = 5000")
        except sqlite3.Error as error:
            raise StorageError(
                f"Could not open database {self._database_path}: {error}"
            ) from error

    def close(self) -> None:
        """Close the connection if it is open."""
        if self._connection is None:
            return
        self._connection.close()
        self._connection = None

    def execute(self, sql: str, parameters: tuple = ()) -> sqlite3.Cursor:
        """Run one write statement inside a transaction."""
        connection = self._require_connection()
        try:
            with connection:
                return connection.execute(sql, parameters)
        except sqlite3.Error as error:
            raise StorageError(f"Database write failed: {error}") from error

    def query(self, sql: str, parameters: tuple = ()) -> list[sqlite3.Row]:
        """Run one read statement and return every row."""
        connection = self._require_connection()
        try:
            cursor = connection.execute(sql, parameters)
            return list(cursor.fetchall())
        except sqlite3.Error as error:
            raise StorageError(f"Database read failed: {error}") from error

    def execute_script(self, statements: tuple[str, ...]) -> None:
        """Run each schema statement inside one transaction."""
        connection = self._require_connection()
        try:
            with connection:
                for statement in statements:
                    connection.execute(statement)
        except sqlite3.Error as error:
            raise StorageError(f"Could not create tables: {error}") from error

    def _require_connection(self) -> sqlite3.Connection:
        if self._connection is None:
            raise StorageError("Database is not open.")
        return self._connection
