"""Groups queued events into digests, alerts, and a daily summary."""

from datetime import datetime, timedelta
from pathlib import Path

from saferestore.database import Database
from saferestore.event_journal import SEVERITY_CRITICAL
from saferestore.exceptions import NotificationError
from saferestore.models import QueuedNotification
from saferestore.notifiers import Notifier
from saferestore.version_store import TIMESTAMP_FORMAT

MODE_OFF = "off"
MODE_DIGEST = "digest"
MODE_CRITICAL = "critical"
COOLDOWN_MINUTES = 15
DIGEST_SUBJECT = "SafeRestore digest"
ALERT_SUBJECT = "SafeRestore alert"
DAILY_SUBJECT = "SafeRestore daily summary"


class NotificationDispatcher:
    """Decides when queued events become a digest, alert, or daily summary."""

    def __init__(
        self,
        database: Database,
        notifiers: tuple[Notifier, ...],
        email_mode: str,
        digest_interval_minutes: int,
        digest_event_limit: int,
        daily_summary_hour: int,
        email_notifiers: tuple[Notifier, ...] = (),
    ) -> None:
        self._database = database
        self._notifiers = notifiers
        self._email_notifiers = email_notifiers
        self._email_mode = email_mode
        self._digest_interval = timedelta(minutes=digest_interval_minutes)
        self._digest_event_limit = digest_event_limit
        self._daily_summary_hour = daily_summary_hour
        self._last_digest_at = datetime.now()
        self._last_daily_summary_date = ""

    def process(self, now: datetime) -> list[str]:
        """Send due notifications and return the subjects that were sent."""
        sent_subjects: list[str] = []
        sent_subjects.extend(self._send_critical_alerts(now))
        sent_subjects.extend(self._send_digest_if_due(now))
        sent_subjects.extend(self._send_daily_summary_if_due(now))
        return sent_subjects

    def group_digest(self, notifications: list[QueuedNotification]) -> str:
        """Return a short digest grouped by event type and folder."""
        groups: dict[tuple[str, str], int] = {}
        for item in notifications:
            folder = self._folder_name(item.relative_path)
            key = (item.event_type, folder)
            groups[key] = groups.get(key, 0) + 1
        lines = [
            f"{count} {event_type.lower()} in {folder}"
            for (event_type, folder), count in sorted(groups.items())
        ]
        return "\n".join(lines)

    def _send_critical_alerts(self, now: datetime) -> list[str]:
        critical = [
            item
            for item in self._database.list_unsent_notifications()
            if item.severity == SEVERITY_CRITICAL
        ]
        sent: list[str] = []
        for item in critical:
            if not self._cooldown_elapsed(item.event_type, now):
                continue
            include_email = self._email_mode in {MODE_DIGEST, MODE_CRITICAL}
            if self._deliver(ALERT_SUBJECT, item.message, include_email):
                self._database.mark_notifications_sent(
                    (item.notification_id,), now.strftime(TIMESTAMP_FORMAT)
                )
                self._database.save_cooldown(
                    item.event_type, now.strftime(TIMESTAMP_FORMAT)
                )
                sent.append(ALERT_SUBJECT)
        return sent

    def _send_digest_if_due(self, now: datetime) -> list[str]:
        unsent = [
            item
            for item in self._database.list_unsent_notifications()
            if item.severity != SEVERITY_CRITICAL
        ]
        if not unsent:
            return []
        due_by_time = now - self._last_digest_at >= self._digest_interval
        due_by_size = len(unsent) >= self._digest_event_limit
        due_immediately = self._email_mode == MODE_OFF
        if not due_by_time and not due_by_size and not due_immediately:
            return []
        body = self.group_digest(unsent)
        include_email = self._email_mode == MODE_DIGEST
        if not self._deliver(DIGEST_SUBJECT, body, include_email):
            return []
        ids = tuple(item.notification_id for item in unsent)
        self._database.mark_notifications_sent(ids, now.strftime(TIMESTAMP_FORMAT))
        self._last_digest_at = now
        return [DIGEST_SUBJECT]

    def _send_daily_summary_if_due(self, now: datetime) -> list[str]:
        today = now.strftime("%Y-%m-%d")
        if now.hour < self._daily_summary_hour:
            return []
        if self._last_daily_summary_date == today:
            return []
        start = (now - timedelta(days=1)).strftime(TIMESTAMP_FORMAT)
        event_count = self._database.count_events_since(start)
        body = (
            f"Events recorded in the last day: {event_count}\n"
            f"Versions stored: {self._database.count_versions()}\n"
            f"Failed events: {self._database.count_failed_events()}\n"
            f"Storage used: {self._database.stored_bytes()} bytes"
        )
        include_email = self._email_mode == MODE_DIGEST
        if not self._deliver(DAILY_SUBJECT, body, include_email):
            return []
        self._last_daily_summary_date = today
        return [DAILY_SUBJECT]

    def _cooldown_elapsed(self, problem_type: str, now: datetime) -> bool:
        previous = self._database.cooldown_sent_at(problem_type)
        if not previous:
            return True
        last_sent = datetime.strptime(previous[0], TIMESTAMP_FORMAT)
        return now - last_sent >= timedelta(minutes=COOLDOWN_MINUTES)

    def _deliver(self, subject: str, body: str, include_email: bool) -> bool:
        delivered = True
        targets = list(self._notifiers)
        if include_email:
            targets.extend(self._email_notifiers)
        for notifier in targets:
            try:
                notifier.send(subject, body)
            except NotificationError:
                delivered = False
        return delivered

    def _folder_name(self, relative_path: str) -> str:
        parent = Path(relative_path).parent.as_posix()
        if parent in {"", "."}:
            return "source root"
        return parent
