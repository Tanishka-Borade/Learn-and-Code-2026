"""Builds the application objects and starts the window or the console menu."""

from pathlib import Path

from saferestore.app_paths import AppPaths, default_data_directory
from saferestore.backup_service import BackupService
from saferestore.backup_synchronizer import BackupSynchronizer
from saferestore.checksum import ChecksumCalculator
from saferestore.console_menu import ConsoleMenu
from saferestore.console_notices import ConsoleNoticeBoard
from saferestore.console_ui import ConsoleUI
from saferestore.database import Database
from saferestore.desktop_ui import DesktopApp
from saferestore.destination_catalog import DestinationCatalog
from saferestore.event_journal import EventJournal
from saferestore.file_copier import FileCopier
from saferestore.file_restorer import FileRestorer
from saferestore.integrity_verifier import IntegrityVerifier
from saferestore.live_watcher import LiveWatcher
from saferestore.logging_setup import configure_logging
from saferestore.notification_dispatcher import NotificationDispatcher
from saferestore.notifiers import ConsoleNotifier, EmailNotifier, LogNotifier, Notifier
from saferestore.operation_notifier import OperationNotifier
from saferestore.report_builder import ReportBuilder
from saferestore.retention import RetentionPolicy
from saferestore.schedule_formatter import ScheduleFormatter
from saferestore.settings_store import SettingsStore
from saferestore.source_catalog import SourceCatalog
from saferestore.version_store import VersionStore

PROJECT_DIRECTORY = Path(__file__).resolve().parent.parent


def run(data_directory: Path | None = None, use_console: bool = False) -> None:
    """Start SafeRestore with the given data directory, or the default one."""
    paths, settings, database = _open_application(data_directory)
    try:
        if use_console:
            _run_menu(database, paths, settings)
            return
        _run_window(database, paths, settings)
    finally:
        database.close()


def run_scheduled_backup(source_id: int, data_directory: Path | None = None) -> None:
    """Create one backup for a scheduled source and exit."""
    paths, settings, database = _open_application(data_directory)
    try:
        backup = _backup_service(database, paths.data_directory)
        result = backup.create_backup(source_id)
        notice_board = ConsoleNoticeBoard()
        dispatcher = _dispatcher(database, settings, notice_board)
        journal = EventJournal(database, VersionStore(database))
        OperationNotifier(journal, dispatcher).schedule_finished(source_id, result)
    finally:
        database.close()


def _open_application(data_directory: Path | None):
    paths = AppPaths(data_directory or default_data_directory())
    paths.ensure_exists()
    settings = SettingsStore(paths.settings_path).load()
    configure_logging(paths.log_path, settings["log_level"])
    database = Database(paths.database_path)
    database.open()
    return paths, settings, database


def _run_menu(database: Database, paths: AppPaths, settings: dict[str, str]) -> None:
    destination_catalog = DestinationCatalog(database)
    source_catalog = SourceCatalog(database, destination_catalog)
    version_store = VersionStore(database)
    checksum_calculator = ChecksumCalculator()
    file_copier = FileCopier()
    notice_board = ConsoleNoticeBoard()
    notifiers = _notifiers(notice_board)
    dispatcher = _dispatcher(database, settings, notice_board)
    operations = OperationNotifier(
        EventJournal(database, version_store), dispatcher
    )
    menu = ConsoleMenu(
        ConsoleUI(),
        destination_catalog,
        source_catalog,
        _backup_service(database, paths.data_directory),
        IntegrityVerifier(database, version_store, checksum_calculator),
        FileRestorer(database, version_store, file_copier, checksum_calculator),
        ReportBuilder(database),
        version_store,
        LiveWatcher(
            paths.database_path,
            paths.data_directory,
            float(settings["scan_interval_seconds"]),
            float(settings["quiet_period_seconds"]),
            checksum_calculator,
            file_copier,
            notifiers,
            settings["email_mode"],
            int(settings["digest_interval_minutes"]),
            int(settings["digest_event_limit"]),
            int(settings["daily_summary_hour"]),
            _email_notifiers(settings),
        ),
        RetentionPolicy(database, version_store),
        ScheduleFormatter(database, PROJECT_DIRECTORY),
        SettingsStore(paths.settings_path),
        dispatcher,
        BackupSynchronizer(
            _backup_service(database, paths.data_directory),
            RetentionPolicy(database, version_store),
        ),
        notice_board,
        operations,
    )
    menu.run()


def _run_window(database: Database, paths: AppPaths, settings: dict[str, str]) -> None:
    destination_catalog = DestinationCatalog(database)
    source_catalog = SourceCatalog(database, destination_catalog)
    version_store = VersionStore(database)
    checksum_calculator = ChecksumCalculator()
    file_copier = FileCopier()
    notice_board = ConsoleNoticeBoard()
    notifiers = _notifiers(notice_board)
    dispatcher = _dispatcher(database, settings, notice_board)
    operations = OperationNotifier(
        EventJournal(database, version_store), dispatcher
    )
    window = DesktopApp(
        destination_catalog,
        source_catalog,
        _backup_service(database, paths.data_directory),
        IntegrityVerifier(database, version_store, checksum_calculator),
        FileRestorer(database, version_store, file_copier, checksum_calculator),
        ReportBuilder(database),
        version_store,
        LiveWatcher(
            paths.database_path,
            paths.data_directory,
            float(settings["scan_interval_seconds"]),
            float(settings["quiet_period_seconds"]),
            checksum_calculator,
            file_copier,
            notifiers,
            settings["email_mode"],
            int(settings["digest_interval_minutes"]),
            int(settings["digest_event_limit"]),
            int(settings["daily_summary_hour"]),
            _email_notifiers(settings),
        ),
        RetentionPolicy(database, version_store),
        ScheduleFormatter(database, PROJECT_DIRECTORY),
        SettingsStore(paths.settings_path),
        BackupSynchronizer(
            _backup_service(database, paths.data_directory),
            RetentionPolicy(database, version_store),
        ),
        notice_board,
        operations,
    )
    window.run()


def _backup_service(database: Database, data_directory: Path) -> BackupService:
    destination_catalog = DestinationCatalog(database)
    return BackupService(
        database,
        destination_catalog,
        VersionStore(database),
        ChecksumCalculator(),
        FileCopier(),
        data_directory,
    )


def _dispatcher(
    database: Database, settings: dict[str, str], notice_board: ConsoleNoticeBoard
) -> NotificationDispatcher:
    return NotificationDispatcher(
        database,
        _notifiers(notice_board),
        settings["email_mode"],
        int(settings["digest_interval_minutes"]),
        int(settings["digest_event_limit"]),
        int(settings["daily_summary_hour"]),
        _email_notifiers(settings),
    )


def _notifiers(notice_board: ConsoleNoticeBoard) -> tuple[Notifier, ...]:
    return (LogNotifier(), ConsoleNotifier(notice_board))


def _email_notifiers(settings: dict[str, str]) -> tuple[Notifier, ...]:
    if settings["email_mode"] == "off" or not settings["smtp_host"]:
        return ()
    return (
        EmailNotifier(
            settings["smtp_host"],
            int(settings["smtp_port"]),
            settings["smtp_username"],
            settings["smtp_sender"],
            settings["smtp_recipient"],
        ),
    )
