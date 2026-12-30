"""Builds history summaries and optional CSV exports."""

import csv
from pathlib import Path

from saferestore.database import Database
from saferestore.exceptions import InvalidPathError
from saferestore.models import BackupRunRecord, SourceRecord

REPORT_ROW_LIMIT = 20
CSV_HEADERS = (
    "run_id",
    "source_id",
    "start_time",
    "end_time",
    "status",
    "copied",
    "skipped",
    "failed",
)


class ReportBuilder:
    """Collects backup history rows and writes them to CSV when asked."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def backup_history(self) -> list[BackupRunRecord]:
        """Return backup runs, newest first."""
        return self._database.list_backup_runs()

    def history_rows(self) -> list[tuple[str, ...]]:
        """Return history rows with destination and status."""
        rows: list[tuple[str, ...]] = []
        for run in self.backup_history():
            source = self._database.get_source(run.source_id)
            destination = self._database.get_destination(source.destination_id)
            rows.append(
                (
                    str(run.backup_run_id),
                    str(run.source_id),
                    destination.path,
                    run.start_time,
                    run.status,
                    str(run.copied_count),
                    str(run.skipped_count),
                    str(run.failed_count),
                )
            )
        return rows

    def outcome_rows(self, backup_run_id: int) -> list[tuple[str, str, str]]:
        """Return file-level results for one backup run."""
        return [
            (item.relative_path, item.result, item.message)
            for item in self._database.list_backup_outcomes(backup_run_id)
        ]

    def sources(self) -> list[SourceRecord]:
        """Return registered sources for report labels."""
        return self._database.list_sources()

    def summary_lines(self) -> list[str]:
        """Return a short history summary."""
        runs = self.backup_history()
        if not runs:
            return ["No backups have been created yet."]
        copied = sum(run.copied_count for run in runs)
        skipped = sum(run.skipped_count for run in runs)
        failed = sum(run.failed_count for run in runs)
        lines = [
            f"Backup runs: {len(runs)}",
            f"Files copied: {copied}",
            f"Files skipped: {skipped}",
            f"Files failed: {failed}",
            f"Latest run status: {runs[0].status}",
            f"Versions stored: {self._database.count_versions()}",
            f"Storage used: {self._database.stored_bytes()} bytes",
        ]
        lines.extend(self._event_lines())
        lines.extend(self._check_lines())
        lines.extend(self._restore_lines())
        return lines

    def _event_lines(self) -> list[str]:
        events = self._database.list_recent_events(REPORT_ROW_LIMIT)
        if not events:
            return ["Live events: none"]
        return [
            (
                f"Event {item.occurred_at}: {item.event_type} "
                f"{item.relative_path} {item.result}"
            )
            for item in events
        ]

    def _check_lines(self) -> list[str]:
        checks = self._database.list_recent_checks(REPORT_ROW_LIMIT)
        if not checks:
            return ["Verification results: none"]
        return [
            f"Verify {checked_at}: {relative_path} {result}"
            for relative_path, result, checked_at in checks
        ]

    def _restore_lines(self) -> list[str]:
        restores = self._database.list_recent_restores(REPORT_ROW_LIMIT)
        if not restores:
            return ["Restore history: none"]
        return [
            f"Restore {restored_at}: {relative_path} {result}"
            for relative_path, result, restored_at in restores
        ]

    def export_history_csv(self, csv_path: Path) -> Path:
        """Write backup history to csv_path and return that path."""
        try:
            csv_path.parent.mkdir(parents=True, exist_ok=True)
            with csv_path.open("w", encoding="utf-8", newline="") as csv_file:
                writer = csv.writer(csv_file)
                writer.writerow(CSV_HEADERS)
                for run in self.backup_history():
                    writer.writerow(self._csv_row(run))
        except OSError as error:
            raise InvalidPathError(
                f"Could not write report {csv_path}: {error}"
            ) from error
        return csv_path

    def _csv_row(self, run: BackupRunRecord) -> tuple[str, ...]:
        return (
            str(run.backup_run_id),
            str(run.source_id),
            run.start_time,
            run.end_time,
            run.status,
            str(run.copied_count),
            str(run.skipped_count),
            str(run.failed_count),
        )
