"""History, versions, restore, schedule, settings, and report screens."""

import tkinter as tk
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

from saferestore.console_notices import ConsoleNoticeBoard
from saferestore.desktop_dialogs import WindowOverwrite, ask_choice, ask_int, ask_text
from saferestore.exceptions import SafeRestoreError
from saferestore.file_restorer import FileRestorer
from saferestore.integrity_verifier import IntegrityVerifier
from saferestore.operation_notifier import OperationNotifier
from saferestore.report_builder import ReportBuilder
from saferestore.retention import RetentionPolicy
from saferestore.schedule_formatter import ScheduleFormatter
from saferestore.settings_store import SettingsStore
from saferestore.source_catalog import SourceCatalog
from saferestore.version_store import VersionStore

EMAIL_MODES = ("off", "digest", "critical")


class DesktopPages:
    """Screens that ask follow-up questions after a source is selected."""

    _root: tk.Tk
    _reports: ReportBuilder
    _versions: VersionStore
    _retention: RetentionPolicy
    _sources: SourceCatalog
    _verifier: IntegrityVerifier
    _operations: OperationNotifier
    _notices: ConsoleNoticeBoard
    _restorer: FileRestorer
    _schedules: ScheduleFormatter
    _settings: SettingsStore

    def _show(self, message: str) -> None:
        """Show one result message in the window."""

    def _run(self, action: Callable[[], str]) -> None:
        """Run one window action and show its result or error."""

    def _selected_source_id(self) -> int | None:
        """Return the selected source id, or None when none is selected."""


    def _show_history(self) -> None:
        rows = self._reports.history_rows()
        if not rows:
            self._show("No backup history yet.")
            return
        lines = [
            "Run | Source | Destination | Started | Status | Copied | Skipped | Failed"
        ]
        lines.extend(" | ".join(row) for row in rows)
        run_id = ask_int(
            self._root, "File results", "Run id, or Cancel to skip", required=False
        )
        if run_id is not None:
            outcomes = self._reports.outcome_rows(run_id)
            lines.append("File results")
            if outcomes:
                lines.extend(" | ".join(row) for row in outcomes)
            else:
                lines.append("No file results stored for that run.")
        self._show("\n".join(lines))

    def _show_versions(self) -> None:
        source_id = self._selected_source_id()
        if source_id is None:
            return
        files = self._versions.list_files(source_id)
        if not files:
            self._show("No tracked files yet. Create a backup first.")
            return
        self._show(
            "\n".join(
                f"{item.relative_path} | {item.current_status}" for item in files
            )
        )
        relative_path = ask_text(
            self._root, "Versions", "Relative file path, for example notes.txt"
        )
        if not relative_path:
            return

        def show() -> str:
            matches = [
                item
                for item in self._versions.list_files(source_id)
                if item.relative_path == Path(relative_path).as_posix()
            ]
            if not matches:
                raise SafeRestoreError(f"File {relative_path} is not tracked.")
            versions = self._versions.list_versions(matches[0].file_id)
            lines = [f"{matches[0].relative_path} status {matches[0].current_status}"]
            lines.extend(
                f"v{item.version_no} {item.created_at} {item.sha256[:12]} "
                f"{item.stored_path}"
                for item in versions
            )
            if messagebox.askyesno("Retention", "Apply retention cleanup now?"):
                removed = self._retention.apply(source_id, datetime.now())
                lines.append(f"Removed {len(removed)} old versions.")
            return "\n".join(lines)

        self._run(show)

    def _edit_retention(self) -> None:
        source_id = self._selected_source_id()
        if source_id is None:
            return
        self._run(lambda: self._edit_retention_for(source_id))

    def _edit_retention_for(self, source_id: int) -> str:
        source = self._sources.get_source(source_id)
        keep_last_n = ask_int(
            self._root, "Retention", "Keep last N versions", source.keep_last_n
        )
        gap = ask_int(
            self._root,
            "Retention",
            "Minimum version gap in seconds",
            source.min_version_gap_seconds,
        )
        max_age = ask_int(
            self._root, "Retention", "Maximum age in days", source.max_age_days
        )
        deleted_keep = ask_int(
            self._root,
            "Retention",
            "Keep deleted-file versions for days",
            source.deleted_keep_days,
        )
        if (
            keep_last_n is None
            or gap is None
            or max_age is None
            or deleted_keep is None
        ):
            return "Retention was not changed."
        updated = self._sources.update_retention(
            source_id, keep_last_n, gap, max_age, deleted_keep
        )
        return (
            f"Retention saved: keep {updated.keep_last_n}, "
            f"gap {updated.min_version_gap_seconds}s."
        )

    def _verify(self) -> None:
        source_id = self._selected_source_id()
        if source_id is None:
            return

        def verify() -> str:
            results = self._verifier.verify_source(source_id)
            self._operations.verify_finished(source_id, results)
            if not results:
                return "No backed-up files to verify."
            lines = [
                f"{item.relative_path} | {item.version_no} | {item.result} | "
                f"{item.message}"
                for item in results
            ]
            lines.extend(self._notices.recent())
            return "\n".join(lines)

        self._run(verify)

    def _restore(self) -> None:
        source_id = self._selected_source_id()
        if source_id is None:
            return
        target = filedialog.askdirectory(title="Choose a restore folder")
        if not target:
            return
        whole_folder = messagebox.askyesno(
            "Restore", "Restore the whole folder? No restores one file."
        )

        def restore() -> str:
            confirmer = WindowOverwrite()
            if whole_folder:
                results = self._restorer.restore_source(
                    source_id, Path(target), confirmer
                )
            else:
                relative_path = ask_text(self._root, "Restore", "Relative file path")
                version_text = ask_text(
                    self._root, "Restore", "Version number, or blank for latest"
                )
                if not relative_path:
                    return "Restore cancelled."
                version_no = self._version_number(version_text)
                results = [
                    self._restorer.restore_chosen_version(
                        source_id,
                        relative_path,
                        version_no,
                        Path(target),
                        confirmer,
                    )
                ]
            self._operations.restore_finished(source_id, results)
            lines = [
                f"{item.relative_path}: {item.result} -> {item.target_path}"
                for item in results
            ]
            lines.extend(self._notices.recent())
            return "\n".join(lines)

        self._run(restore)

    def _version_number(self, version_text: str | None) -> int:
        if not version_text:
            return 0
        if not version_text.isdigit():
            raise SafeRestoreError("Version number must be a number.")
        return int(version_text)

    def _save_schedule(self) -> None:
        source_id = self._selected_source_id()
        if source_id is None:
            return
        frequency = ask_choice(
            self._root, "Schedule", "Choose daily or weekly", ("daily", "weekly")
        )
        time_of_day = ask_text(self._root, "Schedule", "Time HH:MM", "18:00")
        if not frequency or not time_of_day:
            return
        weekday = 1
        if frequency == "weekly":
            chosen = ask_int(
                self._root, "Schedule", "Weekday 1=Monday ... 7=Sunday", 1
            )
            if chosen is None:
                return
            weekday = chosen

        def save() -> str:
            self._schedules.save(source_id, frequency, time_of_day, weekday)
            windows, cron = self._schedules.commands(source_id)
            return f"Windows command:\n{windows}\n\nLinux cron:\n{cron}"

        self._run(save)

    def _save_settings(self) -> None:
        settings = self._settings.load()
        mode = ask_choice(self._root, "Settings", "Email mode", EMAIL_MODES)
        scan = ask_text(
            self._root,
            "Settings",
            "Scan interval seconds",
            settings["scan_interval_seconds"],
        )
        quiet = ask_text(
            self._root,
            "Settings",
            "Quiet period seconds",
            settings["quiet_period_seconds"],
        )
        if mode is None or not scan or not quiet:
            return
        try:
            self._checked_seconds(scan, "Scan interval")
            self._checked_seconds(quiet, "Quiet period")
        except SafeRestoreError as error:
            messagebox.showerror("SafeRestore", str(error))
            return
        settings["email_mode"] = mode
        settings["scan_interval_seconds"] = scan
        settings["quiet_period_seconds"] = quiet
        if mode != "off":
            host = ask_text(self._root, "Settings", "SMTP host", settings["smtp_host"])
            if host is None:
                return
            settings["smtp_host"] = host
        self._settings.save(settings)
        self._show(
            "Settings saved. Restart SafeRestore to apply live timing and email mode."
        )

    def _checked_seconds(self, text: str, label: str) -> None:
        try:
            value = float(text)
        except ValueError as error:
            raise SafeRestoreError(f"{label} must be a number.") from error
        if value <= 0:
            raise SafeRestoreError(f"{label} must be greater than zero.")

    def _show_report(self) -> None:
        self._show("\n".join(self._reports.summary_lines()))
        if not messagebox.askyesno("Report", "Export history to CSV?"):
            return
        csv_path = filedialog.asksaveasfilename(
            title="Save history CSV",
            defaultextension=".csv",
            filetypes=(("CSV files", "*.csv"),),
        )
        if not csv_path:
            return
        written = self._reports.export_history_csv(Path(csv_path))
        self._show(f"Report written to {written}")
