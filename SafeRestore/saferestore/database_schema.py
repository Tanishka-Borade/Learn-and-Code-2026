"""SQLite table definitions and report queries used only by Database."""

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
    CREATE TABLE IF NOT EXISTS backup_outcomes (
        id INTEGER PRIMARY KEY,
        backup_run_id INTEGER NOT NULL,
        relative_path TEXT NOT NULL,
        result TEXT NOT NULL,
        message TEXT NOT NULL,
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
    """
    CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY,
        source_id INTEGER NOT NULL,
        file_id INTEGER NOT NULL,
        event_type TEXT NOT NULL,
        relative_path TEXT NOT NULL,
        occurred_at TEXT NOT NULL,
        result TEXT NOT NULL,
        message TEXT NOT NULL,
        severity TEXT NOT NULL,
        FOREIGN KEY (source_id) REFERENCES sources(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS notification_queue (
        id INTEGER PRIMARY KEY,
        event_id INTEGER NOT NULL,
        severity TEXT NOT NULL,
        created_at TEXT NOT NULL,
        sent INTEGER NOT NULL,
        sent_at TEXT NOT NULL,
        FOREIGN KEY (event_id) REFERENCES events(id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS notification_cooldowns (
        problem_type TEXT PRIMARY KEY,
        last_sent_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS schedules (
        id INTEGER PRIMARY KEY,
        source_id INTEGER NOT NULL UNIQUE,
        frequency TEXT NOT NULL,
        time_of_day TEXT NOT NULL,
        weekday INTEGER NOT NULL,
        enabled INTEGER NOT NULL,
        FOREIGN KEY (source_id) REFERENCES sources(id)
    )
    """,
)

RECENT_CHECKS_SQL = """
SELECT files.relative_path, verifications.result, verifications.checked_at
FROM verifications
JOIN versions ON versions.id = verifications.version_id
JOIN files ON files.id = versions.file_id
ORDER BY verifications.id DESC
LIMIT ?
"""

RECENT_RESTORES_SQL = """
SELECT files.relative_path, restores.result, restores.restored_at
FROM restores
JOIN versions ON versions.id = restores.version_id
JOIN files ON files.id = versions.file_id
ORDER BY restores.id DESC
LIMIT ?
"""
