"""Records backup events and places them on the notification queue."""

from saferestore.database import Database
from saferestore.models import EventRecord
from saferestore.version_store import VersionStore

SEVERITY_INFO = "info"
SEVERITY_WARNING = "warning"
SEVERITY_CRITICAL = "critical"
PLACEHOLDER_EVENT_ID = 0
PLACEHOLDER_FILE_ID = 0


class EventJournal:
    """Saves an event and queues it for a later digest or alert."""

    def __init__(self, database: Database, version_store: VersionStore) -> None:
        self._database = database
        self._version_store = version_store

    def record(
        self,
        source_id: int,
        relative_path: str,
        event_type: str,
        result: str,
        message: str,
        severity: str,
    ) -> EventRecord:
        """Store one event and queue a notification for it."""
        file_id = self._file_id(source_id, relative_path)
        occurred_at = self._version_store.now()
        event = EventRecord(
            event_id=PLACEHOLDER_EVENT_ID,
            source_id=source_id,
            file_id=file_id,
            event_type=event_type,
            relative_path=relative_path,
            occurred_at=occurred_at,
            result=result,
            message=message,
            severity=severity,
        )
        event_id = self._database.insert_event(event)
        self._database.insert_notification(event_id, severity, occurred_at)
        return EventRecord(
            event_id=event_id,
            source_id=source_id,
            file_id=file_id,
            event_type=event_type,
            relative_path=relative_path,
            occurred_at=occurred_at,
            result=result,
            message=message,
            severity=severity,
        )

    def _file_id(self, source_id: int, relative_path: str) -> int:
        if not relative_path:
            return PLACEHOLDER_FILE_ID
        matches = self._database.find_file(source_id, relative_path)
        if not matches:
            return PLACEHOLDER_FILE_ID
        return matches[0].file_id
