"""Simple desktop window for SafeRestore. Uses only the Python standard library."""

import tkinter as tk
from collections.abc import Callable
from tkinter import filedialog, messagebox, ttk

from saferestore.backup_service import BackupService
from saferestore.backup_synchronizer import BackupSynchronizer
from saferestore.console_notices import ConsoleNoticeBoard
from saferestore.desktop_dialogs import ask_choice
from saferestore.desktop_pages import DesktopPages
from saferestore.destination_catalog import DestinationCatalog
from saferestore.exceptions import SafeRestoreError
from saferestore.file_restorer import FileRestorer
from saferestore.integrity_verifier import IntegrityVerifier
from saferestore.live_watcher import LiveWatcher
from saferestore.models import BackupResult
from saferestore.operation_notifier import OperationNotifier
from saferestore.report_builder import ReportBuilder
from saferestore.retention import RetentionPolicy
from saferestore.schedule_formatter import ScheduleFormatter
from saferestore.settings_store import SettingsStore
from saferestore.source_catalog import SourceCatalog
from saferestore.version_store import VersionStore

REFRESH_MS = 1000
MODE_MANUAL = "manual"
MODE_LIVE = "live"
DESTINATION_TYPES = ("local", "external", "onedrive")
BACKUP_MODES = (MODE_MANUAL, MODE_LIVE)


class DesktopApp(DesktopPages):
    """Shows buttons for the SafeRestore actions and prints results in the window."""

    def __init__(
        self,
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
        synchronizer: BackupSynchronizer,
        notice_board: ConsoleNoticeBoard,
        operations: OperationNotifier,
    ) -> None:
        self._destinations = destination_catalog
        self._sources = source_catalog
        self._backup = backup_service
        self._verifier = integrity_verifier
        self._restorer = file_restorer
        self._reports = report_builder
        self._versions = version_store
        self._live = live_watcher
        self._retention = retention_policy
        self._schedules = schedule_formatter
        self._settings = settings_store
        self._synchronizer = synchronizer
        self._notices = notice_board
        self._operations = operations
        self._root = tk.Tk()
        self._root.title("SafeRestore")
        self._root.geometry("980x680")
        self._source_choice = tk.StringVar()
        self._destination_choice = tk.StringVar()
        self._build()
        self._refresh_lists()
        self._refresh_live()

    def run(self) -> None:
        """Open the window until the user closes it."""
        self._root.protocol("WM_DELETE_WINDOW", self._close)
        self._root.mainloop()

    def _build(self) -> None:
        left = ttk.Frame(self._root, padding=8)
        left.pack(side=tk.LEFT, fill=tk.Y)
        ttk.Label(left, text="Source").pack(anchor=tk.W)
        self._source_box = ttk.Combobox(
            left, textvariable=self._source_choice, width=42, state="readonly"
        )
        self._source_box.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(left, text="Destination").pack(anchor=tk.W)
        self._destination_box = ttk.Combobox(
            left, textvariable=self._destination_choice, width=42, state="readonly"
        )
        self._destination_box.pack(fill=tk.X, pady=(0, 8))
        actions = (
            ("Add destination", self._add_destination),
            ("Show destinations", self._show_destinations),
            ("Register source", self._register_source),
            ("Create backup", self._create_backup),
            ("Start live protection", self._start_live),
            ("Pause live", self._pause_live),
            ("Resume live", self._resume_live),
            ("Stop live", self._stop_live),
            ("Show history", self._show_history),
            ("Show versions", self._show_versions),
            ("Edit retention", self._edit_retention),
            ("Verify backup", self._verify),
            ("Restore files", self._restore),
            ("Save schedule", self._save_schedule),
            ("Email and timing", self._save_settings),
            ("Synchronize", self._synchronize),
            ("Show report", self._show_report),
        )
        for label, command in actions:
            ttk.Button(left, text=label, command=command).pack(fill=tk.X, pady=1)
        right = ttk.Frame(self._root, padding=8)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)
        ttk.Label(right, text="Live status").pack(anchor=tk.W)
        self._live_text = tk.Text(right, height=12, wrap=tk.WORD)
        self._live_text.pack(fill=tk.X)
        ttk.Label(right, text="Results").pack(anchor=tk.W)
        self._result_text = tk.Text(right, wrap=tk.WORD)
        self._result_text.pack(fill=tk.BOTH, expand=True)
        self._show(
            "Add a destination, register a source, then create a backup.\n"
            "Pick the source from the list before using the other buttons."
        )

    def _add_destination(self) -> None:
        path = filedialog.askdirectory(title="Choose a destination folder")
        if not path:
            return
        kind = ask_choice(
            self._root,
            "Destination type",
            "Choose the destination type",
            DESTINATION_TYPES,
        )
        if kind is None:
            return
        self._run(lambda: self._saved_destination(path, kind))

    def _saved_destination(self, path: str, kind: str) -> str:
        destination = self._destinations.register(path, kind)
        free_bytes = self._destinations.free_bytes(destination.destination_id)
        self._refresh_lists()
        return (
            f"Saved destination {destination.destination_id}: {destination.path}\n"
            f"Free space: {free_bytes} bytes"
        )

    def _show_destinations(self) -> None:
        destinations = self._destinations.list_destinations()
        if not destinations:
            self._show("No destinations registered.")
            return
        lines = ["Id | Path | Type | Status"]
        for destination in destinations:
            refreshed = self._destinations.refresh_status(destination.destination_id)
            lines.append(
                f"{refreshed.destination_id} | {refreshed.path} | "
                f"{refreshed.destination_type} | {refreshed.status}"
            )
        self._show("\n".join(lines))

    def _register_source(self) -> None:
        if not self._destinations.list_destinations():
            messagebox.showinfo("Destination", "Add a destination first.")
            return
        path = filedialog.askdirectory(title="Choose a source folder")
        if not path and messagebox.askyesno("Source", "Choose a single file instead?"):
            path = filedialog.askopenfilename(title="Choose a source file")
        if not path:
            return
        destination_id = self._selected_destination_id()
        if destination_id is None:
            return
        self._run(lambda: self._saved_source(path, destination_id))

    def _saved_source(self, path: str, destination_id: int) -> str:
        source = self._sources.register(path, destination_id)
        self._refresh_lists()
        message = f"Registered source {source.source_id}: {source.source_path}"
        if messagebox.askyesno("Preferences", "Set retention and backup mode now?"):
            message += "\n" + self._edit_retention_for(source.source_id)
            mode = ask_choice(
                self._root, "Backup mode", "Choose manual or live", BACKUP_MODES
            )
            if mode is not None:
                self._sources.set_mode(source.source_id, mode)
                message += f"\nBackup mode saved: {mode}."
        return message

    def _create_backup(self) -> None:
        source_id = self._selected_source_id()
        if source_id is None:
            return
        self._run(
            lambda: self._backup_message(
                source_id, self._backup.create_backup(source_id)
            )
        )

    def _synchronize(self) -> None:
        source_id = self._selected_source_id()
        if source_id is None:
            return
        self._run(
            lambda: self._backup_message(
                source_id, self._synchronizer.synchronize(source_id)
            )
        )

    def _backup_message(self, source_id: int, result: BackupResult) -> str:
        self._operations.backup_finished(source_id, result)
        run = result.run
        lines = [
            (
                f"Backup {run.backup_run_id} {run.status}: "
                f"copied {run.copied_count}, skipped {run.skipped_count}, "
                f"failed {run.failed_count}."
            )
        ]
        lines.extend(
            f"{item.relative_path} | {item.result} | {item.message}"
            for item in result.outcomes
        )
        lines.extend(self._notices.recent())
        return "\n".join(lines)

    def _start_live(self) -> None:
        source_id = self._selected_source_id()
        if source_id is None:
            return

        def start() -> str:
            self._sources.set_mode(source_id, MODE_LIVE)
            self._live.start()
            return "Live protection started. Edit a source file and watch the status."

        self._run(start)

    def _pause_live(self) -> None:
        self._live.pause()
        self._show("Live protection paused.")

    def _resume_live(self) -> None:
        self._live.resume()
        self._show("Live protection resumed. Paused changes will be backed up.")

    def _stop_live(self) -> None:
        source_id = self._selected_source_id()
        if source_id is None:
            return
        self._sources.set_mode(source_id, MODE_MANUAL)
        self._live.stop()
        self._show("Live protection stopped.")

    def _selected_source_id(self) -> int | None:
        return self._selected_id(self._source_choice.get(), "source")

    def _selected_destination_id(self) -> int | None:
        return self._selected_id(self._destination_choice.get(), "destination")

    def _selected_id(self, choice: str, label: str) -> int | None:
        if not choice:
            messagebox.showinfo("SafeRestore", f"Select a {label} first.")
            return None
        return int(choice.split(" | ", 1)[0])

    def _refresh_lists(self) -> None:
        source_choices = [
            f"{source.source_id} | {source.source_path}"
            for source in self._sources.list_sources()
        ]
        destination_choices = [
            f"{destination.destination_id} | {destination.path}"
            for destination in self._destinations.list_destinations()
        ]
        self._source_box["values"] = source_choices
        self._destination_box["values"] = destination_choices
        if source_choices and self._source_choice.get() not in source_choices:
            self._source_choice.set(source_choices[-1])
        if (
            destination_choices
            and self._destination_choice.get() not in destination_choices
        ):
            self._destination_choice.set(destination_choices[-1])

    def _refresh_live(self) -> None:
        lines = []
        if self._live.is_paused():
            lines.append("[||] live protection paused")
        for item in self._live.statuses():
            if item.relative_path == "*":
                continue
            lines.append(f"{item.status}: {item.relative_path} - {item.detail}")
        lines.extend(self._notices.recent())
        self._live_text.delete("1.0", tk.END)
        self._live_text.insert(
            tk.END, "\n".join(lines) or "Live protection is not showing files yet."
        )
        self._root.after(REFRESH_MS, self._refresh_live)

    def _run(self, action: Callable[[], str]) -> None:
        try:
            self._show(action())
        except (SafeRestoreError, ValueError) as error:
            messagebox.showerror("SafeRestore", str(error))

    def _show(self, message: str) -> None:
        self._result_text.delete("1.0", tk.END)
        self._result_text.insert(tk.END, message)

    def _close(self) -> None:
        self._live.stop()
        self._root.destroy()
