"""Console menu. Reads input and calls application services. No business logic."""

from datetime import datetime
from pathlib import Path

from saferestore.backup_service import BackupService
from saferestore.backup_synchronizer import BackupSynchronizer
from saferestore.console_notices import ConsoleNoticeBoard
from saferestore.console_ui import ConsoleUI
from saferestore.destination_catalog import DestinationCatalog
from saferestore.exceptions import SafeRestoreError
from saferestore.file_restorer import FileRestorer
from saferestore.integrity_verifier import IntegrityVerifier
from saferestore.live_watcher import LiveWatcher
from saferestore.models import (
    BackupResult,
    DestinationRecord,
    LiveFileStatus,
    SourceRecord,
)
from saferestore.notification_dispatcher import NotificationDispatcher
from saferestore.operation_notifier import OperationNotifier
from saferestore.report_builder import ReportBuilder
from saferestore.retention import RetentionPolicy
from saferestore.schedule_formatter import ScheduleFormatter
from saferestore.settings_store import SettingsStore
from saferestore.source_catalog import SourceCatalog
from saferestore.version_store import VersionStore

RESTORE_STAMP_FORMAT = "%Y%m%d_%H%M%S"
MODE_LIVE = "live"
MODE_MANUAL = "manual"
MENU_EXIT = "14"


class ConsoleMenu:
    """Displays the console menu and forwards choices to services."""

    def __init__(
        self,
        ui: ConsoleUI,
        destination_catalog: DestinationCatalog,
        source_catalog: SourceCatalog,
        backup_service: BackupService,
        integrity_verifier: IntegrityVerifier,
        file_restorer: FileRestorer,
        report_builder: ReportBuilder,
        version_store: VersionStore,
        live_watcher: LiveWatcher,
        retention_policy: RetentionPolicy,
        schedule_formatter: ScheduleFormatter,
        settings_store: SettingsStore,
        dispatcher: NotificationDispatcher,
        synchronizer: BackupSynchronizer,
        notice_board: ConsoleNoticeBoard,
        operations: OperationNotifier,
    ) -> None:
        self._ui = ui
        self._destination_catalog = destination_catalog
        self._source_catalog = source_catalog
        self._backup_service = backup_service
        self._integrity_verifier = integrity_verifier
        self._file_restorer = file_restorer
        self._report_builder = report_builder
        self._version_store = version_store
        self._live_watcher = live_watcher
        self._retention_policy = retention_policy
        self._schedule_formatter = schedule_formatter
        self._settings_store = settings_store
        self._dispatcher = dispatcher
        self._synchronizer = synchronizer
        self._notice_board = notice_board
        self._operations = operations

    def run(self) -> None:
        """Show the menu until the user chooses Exit."""
        while True:
            self._show_menu()
            choice = self._ui.ask("Choose an option").rstrip(".")
            if choice == MENU_EXIT:
                self._live_watcher.stop()
                self._ui.show_message("Goodbye.")
                return
            self._handle_choice(choice)

    def _show_menu(self) -> None:
        self._ui.show_title("SafeRestore")
        self._ui.show_message("1. Register a folder or file for backup")
        self._ui.show_message("2. Create a new backup")
        self._ui.show_message("3. Start Live Protection")
        self._ui.show_message("4. View live status and pending changes")
        self._ui.show_message("5. View backup history")
        self._ui.show_message("6. Manage file versions and retention")
        self._ui.show_message("7. Verify backup integrity")
        self._ui.show_message("8. Restore files")
        self._ui.show_message("9. Manage backup destinations")
        self._ui.show_message("10. Configure backup schedule")
        self._ui.show_message("11. Configure email notifications")
        self._ui.show_message("12. Synchronize backup")
        self._ui.show_message("13. View backup report")
        self._ui.show_message("14. Exit")

    def _handle_choice(self, choice: str) -> None:
        actions = {
            "1": self._register_source,
            "2": self._create_backup,
            "3": self._start_live,
            "4": self._view_live_status,
            "5": self._view_history,
            "6": self._manage_versions,
            "7": self._verify_backup,
            "8": self._restore_files,
            "9": self._manage_destinations,
            "10": self._configure_schedule,
            "11": self._configure_email,
            "12": self._synchronize_backup,
            "13": self._view_report,
        }
        action = actions.get(choice)
        if action is None:
            self._ui.show_error("Unknown option.")
            return
        try:
            action()
        except SafeRestoreError as error:
            self._ui.show_error(str(error))

    def _register_source(self) -> None:
        self._ensure_destination_exists()
        self._show_destinations()
        destination_id = self._read_int("Destination id")
        source_path = self._ui.ask("Source folder or file path")
        source = self._source_catalog.register(source_path, destination_id)
        self._ui.show_message(
            f"Registered source {source.source_id}: {source.source_path}"
        )
        self._set_registration_preferences(source)

    def _create_backup(self) -> None:
        source = self._choose_source()
        free_bytes = self._destination_catalog.free_bytes(source.destination_id)
        self._ui.show_message(
            f"Free space at destination: {self._ui.format_size(free_bytes)}"
        )
        result = self._backup_service.create_backup(source.source_id)
        self._operations.backup_finished(source.source_id, result)
        self._show_backup_result(result)
        self._show_notices()

    def _start_live(self) -> None:
        source = self._choose_source()
        self._source_catalog.set_mode(source.source_id, MODE_LIVE)
        self._live_watcher.start()
        self._ui.show_message("Live protection started.")
        self._watch_live_screen()
        self._offer_live_control()

    def _view_live_status(self) -> None:
        if not self._live_watcher.is_running():
            self._ui.show_message("Start Live Protection first.")
            return
        self._watch_live_screen()

    def _watch_live_screen(self) -> None:
        if self._live_watcher.is_paused():
            self._ui.show_message("Live protection is paused.")
        self._ui.watch_live_status(self._live_status_lines)

    def _live_status_lines(self) -> list[str]:
        lines = [self._status_line(item) for item in self._live_watcher.statuses()]
        lines.extend(self._notice_board.recent())
        return lines

    def _status_line(self, item: LiveFileStatus) -> str:
        marks = {
            "Synced": "[OK]",
            "Pending": "[..]",
            "Syncing": "[->]",
            "Failed": "[!!]",
            "Paused": "[||]",
        }
        mark = marks.get(item.status, "[..]")
        if item.relative_path == "*":
            return f"{mark} live protection paused"
        return f"{mark} {item.relative_path} - {item.detail}"

    def _offer_live_control(self) -> None:
        self._ui.show_message("Live protection is still running in the background.")
        if not self._ui.confirm("Open live controls?"):
            return
        self._control_live()

    def _synchronize_backup(self) -> None:
        source = self._choose_source()
        result = self._synchronizer.synchronize(source.source_id)
        self._operations.backup_finished(source.source_id, result)
        self._show_backup_result(result)
        self._show_notices()

    def _control_live(self) -> None:
        self._ui.show_message("1. Pause  2. Resume  3. Stop")
        choice = self._ui.ask("Live option")
        if choice == "1":
            self._live_watcher.pause()
            self._ui.show_message("Live protection paused.")
            return
        if choice == "2":
            self._live_watcher.resume()
            self._ui.show_message(
                "Live protection resumed. Paused changes will be backed up."
            )
            return
        if choice == "3":
            source = self._choose_source()
            self._source_catalog.set_mode(source.source_id, MODE_MANUAL)
            self._live_watcher.stop()
            self._ui.show_message("Live protection stopped.")
            return
        self._ui.show_error("Unknown live option.")

    def _view_history(self) -> None:
        runs = self._report_builder.backup_history()
        if not runs:
            self._ui.show_message("No backup history yet.")
            return
        headers = ("Run", "Source", "Destination", "Started", "Status", "Copied", "Skipped", "Failed")
        self._ui.show_table("Backup history", headers, self._report_builder.history_rows())
        run_text = self._ui.ask("Run id for file results, or press Enter to skip")
        if not run_text:
            return
        if not run_text.isdigit():
            raise SafeRestoreError("Run id must be a number.")
        outcomes = self._report_builder.outcome_rows(int(run_text))
        if not outcomes:
            self._ui.show_message("No file results stored for that run.")
            return
        self._ui.show_table("File results", ("File", "Result", "Message"), outcomes)

    def _manage_versions(self) -> None:
        source = self._choose_source()
        self._show_tracked_files(source.source_id)
        relative_path = self._ui.ask(
            "Relative file path, or press Enter to edit retention"
        )
        if not relative_path:
            self._edit_retention(source)
            return
        file_record = self._require_tracked_file(source.source_id, relative_path)
        versions = self._version_store.list_versions(file_record.file_id)
        rows = [
            (str(item.version_no), item.created_at, item.sha256[:12], item.stored_path)
            for item in versions
        ]
        self._ui.show_table("Versions", ("No", "Created", "SHA-256", "Path"), rows)
        if self._ui.confirm("Apply retention cleanup now?"):
            removed = self._retention_policy.apply(source.source_id, datetime.now())
            self._ui.show_message(f"Removed {len(removed)} old versions.")

    def _set_registration_preferences(self, source: SourceRecord) -> None:
        if not self._ui.confirm("Set retention and backup mode now?"):
            return
        self._edit_retention(source)
        mode = self._ui.ask("Backup mode [manual/live]").lower()
        if mode not in {MODE_MANUAL, MODE_LIVE}:
            raise SafeRestoreError("Backup mode must be manual or live.")
        self._source_catalog.set_mode(source.source_id, mode)
        self._ui.show_message(f"Backup mode saved: {mode}.")

    def _edit_retention(self, source: SourceRecord) -> None:
        keep_last_n = self._read_int("Keep last N versions")
        gap = self._read_int("Minimum version gap in seconds")
        max_age = self._read_int("Maximum age in days")
        deleted_keep = self._read_int("Keep deleted-file versions for days")
        updated = self._source_catalog.update_retention(
            source.source_id, keep_last_n, gap, max_age, deleted_keep
        )
        self._ui.show_message(
            f"Retention saved: keep {updated.keep_last_n}, gap {updated.min_version_gap_seconds}s."
        )

    def _verify_backup(self) -> None:
        source = self._choose_source()
        results = self._integrity_verifier.verify_source(source.source_id)
        self._operations.verify_finished(source.source_id, results)
        if not results:
            self._ui.show_message("No backed-up files to verify.")
            return
        rows = [
            (item.relative_path, str(item.version_no), item.result, item.message)
            for item in results
        ]
        self._ui.show_table(
            "Integrity check",
            ("File", "Version", "Result", "Message"),
            rows,
        )
        self._show_notices()

    def _restore_files(self) -> None:
        source = self._choose_source()
        target_directory = self._choose_restore_directory(source)
        scope = self._ui.ask("Restore one file or the whole folder? [file/folder]")
        if scope == "file":
            self._restore_one_file(source, target_directory)
            return
        if scope == "folder":
            self._restore_folder(source, target_directory)
            return
        self._ui.show_error("Please answer file or folder.")

    def _manage_destinations(self) -> None:
        self._ui.show_message("1. Add destination")
        self._ui.show_message("2. List destinations")
        choice = self._ui.ask("Destination option")
        if choice == "1":
            self._add_destination()
            return
        if choice == "2":
            self._show_destinations()
            return
        self._ui.show_error("Unknown destination option.")

    def _configure_schedule(self) -> None:
        source = self._choose_source()
        frequency = self._ui.ask("Frequency [daily/weekly]")
        time_of_day = self._ui.ask("Time [HH:MM]")
        weekday = 1
        if frequency.strip().lower() == "weekly":
            weekday = self._read_int("Weekday [1=Monday ... 7=Sunday]")
        self._schedule_formatter.save(
            source.source_id, frequency, time_of_day, weekday
        )
        windows, cron = self._schedule_formatter.commands(source.source_id)
        self._ui.show_message("Windows Task Scheduler command:")
        self._ui.show_message(windows)
        self._ui.show_message("Linux cron line:")
        self._ui.show_message(cron)

    def _configure_email(self) -> None:
        mode = self._ui.ask("Email mode [off/digest/critical]")
        settings = self._settings_store.load()
        settings["email_mode"] = mode
        settings["scan_interval_seconds"] = self._ui.ask("Scan interval seconds")
        settings["quiet_period_seconds"] = self._ui.ask("Quiet period seconds")
        if mode != "off":
            settings["smtp_host"] = self._ui.ask("SMTP host")
            settings["smtp_port"] = self._ui.ask("SMTP port")
            settings["smtp_username"] = self._ui.ask("SMTP username")
            settings["smtp_sender"] = self._ui.ask("Sender email")
            settings["smtp_recipient"] = self._ui.ask("Recipient email")
            settings["digest_interval_minutes"] = self._ui.ask(
                "Digest interval minutes"
            )
        self._settings_store.save(settings)
        self._ui.show_message(
            "Email settings saved. Set SAFERESTORE_SMTP_PASSWORD before sending. "
            "Restart SafeRestore to apply the new mode."
        )
        self._dispatcher.process(datetime.now())

    def _view_report(self) -> None:
        for line in self._report_builder.summary_lines():
            self._ui.show_message(line)
        if not self._ui.confirm("Export history to CSV?"):
            return
        csv_path = Path(self._ui.ask("CSV file path"))
        written = self._report_builder.export_history_csv(csv_path)
        self._ui.show_message(f"Report written to {written}")

    def _add_destination(self) -> DestinationRecord:
        path_text = self._ui.ask("Destination folder path")
        destination_type = self._ui.ask("Type [local/external/onedrive]")
        destination = self._destination_catalog.register(path_text, destination_type)
        free_bytes = self._destination_catalog.free_bytes(destination.destination_id)
        self._ui.show_message(
            f"Saved destination {destination.destination_id}. "
            f"Free space: {self._ui.format_size(free_bytes)}"
        )
        return destination

    def _ensure_destination_exists(self) -> None:
        if self._destination_catalog.list_destinations():
            return
        self._ui.show_message("No destination is registered yet. Add one first.")
        self._add_destination()

    def _show_destinations(self) -> None:
        destinations = self._destination_catalog.list_destinations()
        if not destinations:
            self._ui.show_message("No destinations registered.")
            return
        rows = []
        for destination in destinations:
            refreshed = self._destination_catalog.refresh_status(
                destination.destination_id
            )
            rows.append(
                (
                    str(refreshed.destination_id),
                    refreshed.path,
                    refreshed.destination_type,
                    refreshed.status,
                )
            )
        self._ui.show_table("Destinations", ("Id", "Path", "Type", "Status"), rows)

    def _choose_source(self) -> SourceRecord:
        sources = self._source_catalog.list_sources()
        if not sources:
            raise SafeRestoreError("Register a source folder or file first.")
        rows = [
            (str(source.source_id), source.source_path, str(source.destination_id))
            for source in sources
        ]
        self._ui.show_table("Sources", ("Id", "Path", "Destination"), rows)
        source_id = self._read_int("Source id")
        return self._source_catalog.get_source(source_id)

    def _choose_restore_directory(self, source: SourceRecord) -> Path:
        destination = self._destination_catalog.require_available(source.destination_id)
        stamp = datetime.now().strftime(RESTORE_STAMP_FORMAT)
        default_directory = Path(destination.path) / "restores" / stamp
        typed = self._ui.ask(f"Restore folder (press Enter for {default_directory})")
        if typed:
            return Path(typed).expanduser()
        return default_directory

    def _restore_one_file(self, source: SourceRecord, target_directory: Path) -> None:
        self._show_tracked_files(source.source_id)
        relative_path = self._ui.ask("Relative file path")
        version_text = self._ui.ask("Version number (press Enter for latest)")
        version_no = int(version_text) if version_text.isdigit() else 0
        result = self._file_restorer.restore_chosen_version(
            source.source_id,
            relative_path,
            version_no,
            target_directory,
            self._ui,
        )
        self._operations.restore_finished(source.source_id, [result])
        self._ui.show_message(
            f"{result.relative_path}: {result.result} -> {result.target_path}"
        )
        self._show_notices()

    def _restore_folder(self, source: SourceRecord, target_directory: Path) -> None:
        results = self._file_restorer.restore_source(
            source.source_id, target_directory, self._ui
        )
        self._operations.restore_finished(source.source_id, results)
        rows = [
            (item.relative_path, item.result, item.target_path, item.message)
            for item in results
        ]
        self._ui.show_table(
            "Restore results",
            ("File", "Result", "Target", "Message"),
            rows,
        )
        self._show_notices()

    def _show_tracked_files(self, source_id: int) -> None:
        files = self._version_store.list_files(source_id)
        rows = [(item.relative_path, item.current_status) for item in files]
        self._ui.show_table("Tracked files", ("File", "Status"), rows)

    def _require_tracked_file(self, source_id: int, relative_path: str):
        matches = [
            item
            for item in self._version_store.list_files(source_id)
            if item.relative_path == Path(relative_path).as_posix()
        ]
        if not matches:
            raise SafeRestoreError(f"File {relative_path} is not tracked.")
        return matches[0]

    def _show_backup_result(self, result: BackupResult) -> None:
        run = result.run
        self._ui.show_message(
            f"Backup {run.backup_run_id} {run.status}: "
            f"copied {run.copied_count}, skipped {run.skipped_count}, "
            f"failed {run.failed_count}."
        )
        rows = [
            (outcome.relative_path, outcome.result, outcome.message)
            for outcome in result.outcomes
        ]
        if rows:
            self._ui.show_table("File results", ("File", "Result", "Message"), rows)

    def _show_notices(self) -> None:
        for notice in self._notice_board.recent():
            self._ui.show_message(notice)

    def _read_int(self, prompt: str) -> int:
        text = self._ui.ask(prompt)
        if not text.isdigit():
            raise SafeRestoreError(f"{prompt} must be a number.")
        return int(text)
