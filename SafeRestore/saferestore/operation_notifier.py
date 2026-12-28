"""Records finished operations and asks the dispatcher to deliver notices."""

from datetime import datetime

from saferestore.backup_service import RESULT_FAILED
from saferestore.event_journal import SEVERITY_CRITICAL, SEVERITY_INFO, EventJournal
from saferestore.models import BackupResult, RestoreResult, VerificationResult
from saferestore.notification_dispatcher import NotificationDispatcher

EVENT_BACKUP = "BACKUP"
EVENT_VERIFY = "VERIFY"
EVENT_RESTORE = "RESTORE"
EVENT_SCHEDULE = "SCHEDULE"


class OperationNotifier:
    """Queues a summary event after a backup, verification, restore, or schedule."""

    def __init__(
        self, journal: EventJournal, dispatcher: NotificationDispatcher
    ) -> None:
        self._journal = journal
        self._dispatcher = dispatcher

    def backup_finished(self, source_id: int, result: BackupResult) -> None:
        """Record a finished backup and deliver any due notice."""
        self._record_backup(source_id, result, EVENT_BACKUP)

    def schedule_finished(self, source_id: int, result: BackupResult) -> None:
        """Record a finished scheduled backup and deliver any due notice."""
        self._record_backup(source_id, result, EVENT_SCHEDULE)

    def verify_finished(
        self, source_id: int, results: list[VerificationResult]
    ) -> None:
        """Record a finished verification and deliver any due notice."""
        failed = [item for item in results if item.result != "ok"]
        severity = SEVERITY_CRITICAL if failed else SEVERITY_INFO
        result = "failed" if failed else "ok"
        message = (
            f"Verification found {len(failed)} problem(s)."
            if failed
            else f"Verified {len(results)} file(s)."
        )
        self._journal.record(source_id, "", EVENT_VERIFY, result, message, severity)
        self._dispatcher.process(datetime.now())

    def restore_finished(
        self, source_id: int, results: list[RestoreResult]
    ) -> None:
        """Record a finished restore and deliver any due notice."""
        failed = [item for item in results if item.result == RESULT_FAILED]
        severity = SEVERITY_CRITICAL if failed else SEVERITY_INFO
        result = "failed" if failed else "restored"
        message = (
            f"Restore failed for {len(failed)} file(s)."
            if failed
            else f"Restored {len(results)} file(s)."
        )
        self._journal.record(source_id, "", EVENT_RESTORE, result, message, severity)
        self._dispatcher.process(datetime.now())

    def _record_backup(
        self, source_id: int, result: BackupResult, event_type: str
    ) -> None:
        run = result.run
        failed = run.failed_count > 0
        severity = SEVERITY_CRITICAL if failed else SEVERITY_INFO
        message = (
            f"Backup {run.backup_run_id} {run.status}: "
            f"copied {run.copied_count}, skipped {run.skipped_count}, "
            f"failed {run.failed_count}."
        )
        self._journal.record(
            source_id, "", event_type, run.status, message, severity
        )
        self._dispatcher.process(datetime.now())
