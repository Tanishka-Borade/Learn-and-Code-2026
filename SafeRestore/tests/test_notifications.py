import unittest
from datetime import datetime, timedelta

from saferestore.event_journal import SEVERITY_CRITICAL, SEVERITY_INFO, EventJournal
from saferestore.notification_dispatcher import (
    ALERT_SUBJECT,
    DIGEST_SUBJECT,
    NotificationDispatcher,
)
from saferestore.notifiers import Notifier
from tests.support import TestWorkspace


class FakeNotifier(Notifier):
    def __init__(self) -> None:
        self.messages: list[tuple[str, str]] = []

    def send(self, subject: str, body: str) -> None:
        self.messages.append((subject, body))


class NotificationDispatcherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = TestWorkspace()
        self.source_id, _destination_id = self.workspace.register_default_pair()
        self.journal = EventJournal(self.workspace.database, self.workspace.versions)
        self.notifier = FakeNotifier()

    def tearDown(self) -> None:
        self.workspace.close()

    def test_digest_groups_events_by_type_and_folder(self) -> None:
        dispatcher = self._dispatcher("digest", digest_interval_minutes=0)
        self.journal.record(
            self.source_id, "docs/a.txt", "BACKUP", "copied", "a", SEVERITY_INFO
        )
        self.journal.record(
            self.source_id, "docs/b.txt", "BACKUP", "copied", "b", SEVERITY_INFO
        )

        subjects = dispatcher.process(datetime.now())

        self.assertEqual([DIGEST_SUBJECT], subjects)
        self.assertIn("2 backup in docs", self.notifier.messages[0][1])
        self.assertEqual([], self.workspace.database.list_unsent_notifications())

    def test_critical_alert_respects_cooldown(self) -> None:
        dispatcher = self._dispatcher("critical", digest_interval_minutes=30)
        now = datetime.now()
        self.journal.record(
            self.source_id, "a.txt", "BACKUP", "failed", "first", SEVERITY_CRITICAL
        )
        dispatcher.process(now)
        self.journal.record(
            self.source_id, "a.txt", "BACKUP", "failed", "second", SEVERITY_CRITICAL
        )

        subjects = dispatcher.process(now + timedelta(minutes=5))

        self.assertEqual([], subjects)
        self.assertEqual(1, len(self.notifier.messages))
        self.assertEqual(ALERT_SUBJECT, self.notifier.messages[0][0])

    def test_off_mode_still_delivers_to_console_notifier(self) -> None:
        dispatcher = self._dispatcher("off", digest_interval_minutes=30)
        self.journal.record(
            self.source_id, "a.txt", "BACKUP", "copied", "a", SEVERITY_INFO
        )

        subjects = dispatcher.process(datetime.now())

        self.assertEqual([DIGEST_SUBJECT], subjects)
        self.assertEqual(1, len(self.notifier.messages))

    def test_critical_mode_still_delivers_digest_to_local_notifier(self) -> None:
        email_notifier = FakeNotifier()
        dispatcher = NotificationDispatcher(
            self.workspace.database,
            (self.notifier,),
            "critical",
            0,
            200,
            24,
            (email_notifier,),
        )
        self.journal.record(
            self.source_id, "a.txt", "BACKUP", "copied", "a", SEVERITY_INFO
        )

        subjects = dispatcher.process(datetime.now())

        self.assertEqual([DIGEST_SUBJECT], subjects)
        self.assertEqual(1, len(self.notifier.messages))
        self.assertEqual([], email_notifier.messages)

    def test_failed_send_leaves_digest_unsent(self) -> None:
        dispatcher = NotificationDispatcher(
            self.workspace.database,
            (FailingNotifier(),),
            "digest",
            0,
            200,
            18,
        )
        self.journal.record(
            self.source_id, "a.txt", "BACKUP", "copied", "a", SEVERITY_INFO
        )

        subjects = dispatcher.process(datetime.now())

        self.assertEqual([], subjects)
        self.assertEqual(1, len(self.workspace.database.list_unsent_notifications()))

    def _dispatcher(
        self, email_mode: str, digest_interval_minutes: int
    ) -> NotificationDispatcher:
        return NotificationDispatcher(
            self.workspace.database,
            (self.notifier,),
            email_mode,
            digest_interval_minutes,
            200,
            24,
        )


class FailingNotifier(Notifier):
    def send(self, subject: str, body: str) -> None:
        from saferestore.exceptions import NotificationError

        raise NotificationError("smtp failed")


if __name__ == "__main__":
    unittest.main()
