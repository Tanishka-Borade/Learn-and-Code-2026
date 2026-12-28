"""Watches registered folders and backs up files after they become quiet."""

import logging
import threading
import time
from datetime import datetime
from pathlib import Path

from saferestore.backup_service import RESULT_FAILED, RESULT_PENDING, BackupService
from saferestore.change_detector import (
    EVENT_DELETED,
    EVENT_RENAMED,
    ChangeDetector,
)
from saferestore.checksum import ChecksumCalculator
from saferestore.database import Database
from saferestore.debouncer import Debouncer, SystemClock
from saferestore.destination_catalog import DestinationCatalog
from saferestore.event_journal import SEVERITY_CRITICAL, SEVERITY_INFO, EventJournal
from saferestore.exceptions import (
    DestinationUnavailableError,
    InsufficientSpaceError,
    SafeRestoreError,
)
from saferestore.file_copier import FileCopier
from saferestore.ignore_rules import IgnoreRules
from saferestore.models import ChangeEvent, LiveFileStatus, ScannedFile
from saferestore.notification_dispatcher import NotificationDispatcher
from saferestore.notifiers import Notifier
from saferestore.retention import RetentionPolicy
from saferestore.scanner import FileScanner
from saferestore.version_store import VersionStore

LOGGER_NAME = "saferestore"
STATUS_SYNCED = "Synced"
STATUS_FAILED = "Failed"
STATUS_PAUSED = "Paused"
MAX_LIVE_RETRIES = 3
MODE_LIVE = "live"
RETENTION_EVERY_CYCLES = 20
MASS_CHANGE_MIN_FILES = 20
MASS_CHANGE_MIN_WATCHED = 4
MASS_CHANGE_RATIO = 0.30
STATUS_PENDING = "Pending"
STATUS_SYNCING = "Syncing"


def is_mass_change(changed_count: int, watched_count: int) -> bool:
    """Return True when too many files changed in one scan."""
    if changed_count >= MASS_CHANGE_MIN_FILES:
        return True
    if watched_count < MASS_CHANGE_MIN_WATCHED:
        return False
    return changed_count / watched_count >= MASS_CHANGE_RATIO


class LiveWatcher:
    """Runs scan, detect, debounce, and backup on a background thread."""

    def __init__(
        self,
        database_path: Path,
        data_directory: Path,
        scan_interval_seconds: float,
        quiet_period_seconds: float,
        checksum_calculator: ChecksumCalculator,
        file_copier: FileCopier,
        notifiers: tuple[Notifier, ...],
        email_mode: str,
        digest_interval_minutes: int,
        digest_event_limit: int,
        daily_summary_hour: int,
        email_notifiers: tuple[Notifier, ...] = (),
    ) -> None:
        self._database_path = database_path
        self._data_directory = data_directory
        self._scan_interval_seconds = scan_interval_seconds
        self._quiet_period_seconds = quiet_period_seconds
        self._checksum_calculator = checksum_calculator
        self._file_copier = file_copier
        self._notifiers = notifiers
        self._email_notifiers = email_notifiers
        self._email_mode = email_mode
        self._digest_interval_minutes = digest_interval_minutes
        self._digest_event_limit = digest_event_limit
        self._daily_summary_hour = daily_summary_hour
        self._debouncers: dict[int, Debouncer] = {}
        self._thread: threading.Thread | None = None
        self._stop_requested = threading.Event()
        self._paused = threading.Event()
        self._lock = threading.Lock()
        self._statuses: dict[str, LiveFileStatus] = {}
        self._snapshots: dict[int, dict[str, ScannedFile]] = {}
        self._retry_counts: dict[str, int] = {}
        self._cycle_count = 0
        self._reset_snapshots = False
        self._logger = logging.getLogger(LOGGER_NAME)

    def start(self) -> None:
        """Start the background watcher if it is not already running."""
        if self.is_running():
            return
        self._stop_requested.clear()
        self._paused.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Ask the watcher to stop and wait for the thread to finish."""
        self._stop_requested.set()
        if self._thread is not None:
            self._thread.join(timeout=self._scan_interval_seconds + 2)
        self._thread = None

    def pause(self) -> None:
        """Pause live backup without stopping the thread."""
        self._paused.set()
        self._set_global_status(STATUS_PAUSED, "Live protection paused")

    def resume(self) -> None:
        """Resume watching and back up changes made while paused."""
        self._reset_snapshots = True
        self._paused.clear()

    def is_running(self) -> bool:
        """Return True when the watcher thread is alive."""
        return self._thread is not None and self._thread.is_alive()

    def is_paused(self) -> bool:
        """Return True when live backup is paused."""
        return self._paused.is_set()

    def statuses(self) -> list[LiveFileStatus]:
        """Return a copy of the current live file statuses."""
        with self._lock:
            return list(self._statuses.values())

    def _run(self) -> None:
        database = Database(self._database_path)
        database.open()
        dispatcher = NotificationDispatcher(
            database,
            self._notifiers,
            self._email_mode,
            self._digest_interval_minutes,
            self._digest_event_limit,
            self._daily_summary_hour,
            self._email_notifiers,
        )
        try:
            self._watch_until_stopped(database, dispatcher)
        finally:
            database.close()

    def _watch_until_stopped(
        self, database: Database, dispatcher: NotificationDispatcher
    ) -> None:
        services = self._services(database)
        while not self._stop_requested.is_set():
            if self._paused.is_set():
                time.sleep(self._scan_interval_seconds)
                continue
            self._scan_live_sources(services)
            dispatcher.process(datetime.now())
            self._cycle_count += 1
            time.sleep(self._scan_interval_seconds)

    def _services(self, database: Database) -> dict:
        destination_catalog = DestinationCatalog(database)
        version_store = VersionStore(database)
        return {
            "database": database,
            "destinations": destination_catalog,
            "versions": version_store,
            "detector": ChangeDetector(self._checksum_calculator),
            "backup": BackupService(
                database,
                destination_catalog,
                version_store,
                self._checksum_calculator,
                self._file_copier,
                self._data_directory,
            ),
            "retention": RetentionPolicy(database, version_store),
            "journal": EventJournal(database, version_store),
        }

    def _scan_live_sources(self, services: dict) -> None:
        sources = [
            source
            for source in services["database"].list_sources()
            if source.mode == MODE_LIVE and source.active
        ]
        reset_snapshots = self._reset_snapshots
        self._reset_snapshots = False
        for source in sources:
            self._scan_one_source(services, source.source_id, reset_snapshots)

    def _scan_one_source(
        self, services: dict, source_id: int, reset_snapshots: bool
    ) -> None:
        source = services["database"].get_source(source_id)
        try:
            destination = services["destinations"].require_available(
                source.destination_id
            )
        except DestinationUnavailableError as error:
            self.pause()
            services["journal"].record(
                source_id,
                "",
                "DESTINATION",
                "failed",
                str(error),
                SEVERITY_CRITICAL,
            )
            return
        scanner = FileScanner(
            IgnoreRules((Path(destination.path), self._data_directory))
        )
        current = services["detector"].snapshot_map(
            scanner.scan(Path(source.source_path))
        )
        previous = self._snapshots.get(source_id, {})
        debouncer = self._debouncer_for(source_id)
        if reset_snapshots:
            self._backup_paused_source(services, source_id)
            with self._lock:
                self._statuses.clear()
            previous = {}
        if previous and not self._handle_changes(
            services, debouncer, source_id, previous, current
        ):
            return
        self._seed_statuses(services, source_id, current, debouncer)
        self._snapshots[source_id] = current
        self._process_ready_files(services, debouncer, source_id)
        if self._cycle_count % RETENTION_EVERY_CYCLES == 0:
            services["retention"].apply(source_id, datetime.now())

    def _debouncer_for(self, source_id: int) -> Debouncer:
        if source_id not in self._debouncers:
            self._debouncers[source_id] = Debouncer(
                self._quiet_period_seconds, SystemClock()
            )
        return self._debouncers[source_id]

    def _handle_changes(
        self,
        services: dict,
        debouncer: Debouncer,
        source_id: int,
        previous: dict[str, ScannedFile],
        current: dict[str, ScannedFile],
    ) -> bool:
        events = services["detector"].detect(previous, current)
        if is_mass_change(len(events), max(len(previous), len(current))):
            self._pause_for_mass_change(services, source_id, len(events))
            return False
        for event in events:
            self._handle_event(services, debouncer, source_id, event)
        return True

    def _backup_paused_source(self, services: dict, source_id: int) -> None:
        services["backup"].create_backup(source_id)

    def _seed_statuses(
        self,
        services: dict,
        source_id: int,
        current: dict[str, ScannedFile],
        debouncer: Debouncer,
    ) -> None:
        with self._lock:
            known = set(self._statuses)
        for relative_path in current:
            if relative_path in known:
                continue
            if self._has_stored_version(services, source_id, relative_path):
                self._store_status(
                    services, source_id, relative_path, STATUS_SYNCED, "synced"
                )
                continue
            debouncer.note_change(relative_path)
            self._store_status(
                services, source_id, relative_path, STATUS_PENDING, "pending"
            )

    def _has_stored_version(
        self, services: dict, source_id: int, relative_path: str
    ) -> bool:
        matches = services["database"].find_file(source_id, relative_path)
        if not matches:
            return False
        return bool(services["versions"].latest_versions(matches[0].file_id))

    def _pause_for_mass_change(
        self, services: dict, source_id: int, changed_count: int
    ) -> None:
        self.pause()
        services["journal"].record(
            source_id,
            "",
            "MASS_CHANGE",
            "paused",
            f"{changed_count} files changed in one scan. Live backup paused.",
            SEVERITY_CRITICAL,
        )

    def _handle_event(
        self,
        services: dict,
        debouncer: Debouncer,
        source_id: int,
        event: ChangeEvent,
    ) -> None:
        if event.event_type == EVENT_DELETED:
            self._record_deletion(services, source_id, event)
            return
        debouncer.note_change(event.relative_path)
        self._store_status(
            services, source_id, event.relative_path, STATUS_PENDING, "pending"
        )
        message = f"{event.event_type.lower()} detected"
        if event.event_type == EVENT_RENAMED:
            message = f"Renamed from {event.previous_path}"
        services["journal"].record(
            source_id,
            event.relative_path,
            event.event_type,
            "pending",
            message,
            SEVERITY_INFO,
        )

    def _record_deletion(
        self, services: dict, source_id: int, event: ChangeEvent
    ) -> None:
        services["journal"].record(
            source_id,
            event.relative_path,
            EVENT_DELETED,
            "kept",
            "Source file deleted; stored versions were kept.",
            SEVERITY_INFO,
        )
        self._store_status(
            services,
            source_id,
            event.relative_path,
            STATUS_SYNCED,
            "deleted; versions kept",
        )

    def _process_ready_files(
        self, services: dict, debouncer: Debouncer, source_id: int
    ) -> None:
        for relative_path in debouncer.ready_paths():
            self._backup_ready_file(services, debouncer, source_id, relative_path)

    def _backup_ready_file(
        self,
        services: dict,
        debouncer: Debouncer,
        source_id: int,
        relative_path: str,
    ) -> None:
        self._store_status(
            services, source_id, relative_path, STATUS_SYNCING, "syncing"
        )
        try:
            outcome = services["backup"].backup_changed_file(source_id, relative_path)
        except InsufficientSpaceError as error:
            self._pause_for_low_space(services, source_id, str(error))
            return
        except SafeRestoreError as error:
            self._mark_failed(services, debouncer, source_id, relative_path, str(error))
            return
        if outcome.result == RESULT_PENDING:
            self._store_status(
                services, source_id, relative_path, STATUS_PENDING, "pending"
            )
            return
        debouncer.forget(relative_path)
        self._retry_counts.pop(relative_path, None)
        if outcome.result == RESULT_FAILED:
            self._mark_failed(
                services, debouncer, source_id, relative_path, outcome.message
            )
            return
        synced_at = datetime.now().strftime("%H:%M:%S")
        self._store_status(
            services,
            source_id,
            relative_path,
            STATUS_SYNCED,
            f"synced {synced_at}",
        )
        services["journal"].record(
            source_id,
            relative_path,
            "BACKUP",
            outcome.result,
            outcome.message,
            SEVERITY_INFO,
        )

    def _mark_failed(
        self,
        services: dict,
        debouncer: Debouncer,
        source_id: int,
        relative_path: str,
        message: str,
    ) -> None:
        retries = self._retry_counts.get(relative_path, 0) + 1
        self._retry_counts[relative_path] = retries
        self._store_status(
            services,
            source_id,
            relative_path,
            STATUS_FAILED,
            f"failed (retry {retries}/{MAX_LIVE_RETRIES})",
        )
        severity = SEVERITY_CRITICAL if retries >= MAX_LIVE_RETRIES else SEVERITY_INFO
        services["journal"].record(
            source_id, relative_path, "BACKUP", "failed", message, severity
        )
        if retries < MAX_LIVE_RETRIES:
            debouncer.note_change(relative_path)
            return
        debouncer.forget(relative_path)
        self._logger.error("Live backup failed for %s: %s", relative_path, message)

    def _pause_for_low_space(
        self, services: dict, source_id: int, message: str
    ) -> None:
        self.pause()
        services["journal"].record(
            source_id,
            "",
            "SPACE",
            "failed",
            message,
            SEVERITY_CRITICAL,
        )

    def _store_status(
        self,
        services: dict | None,
        source_id: int,
        relative_path: str,
        status: str,
        detail: str,
    ) -> None:
        with self._lock:
            self._statuses[relative_path] = LiveFileStatus(
                relative_path, status, detail
            )
        if services is None or relative_path == "*":
            return
        file_record = services["versions"].ensure_file(source_id, relative_path)
        services["versions"].mark_status(file_record.file_id, status)

    def _set_global_status(self, status: str, detail: str) -> None:
        self._store_status(None, 0, "*", status, detail)
