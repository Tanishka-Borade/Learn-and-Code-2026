"""Compares a source with its stored versions and copies what differs."""

from datetime import datetime

from saferestore.backup_service import BackupService
from saferestore.models import BackupResult
from saferestore.retention import RetentionPolicy


class BackupSynchronizer:
    """Brings stored versions up to date with the current source files."""

    def __init__(
        self, backup_service: BackupService, retention_policy: RetentionPolicy
    ) -> None:
        self._backup_service = backup_service
        self._retention_policy = retention_policy

    def synchronize(self, source_id: int) -> BackupResult:
        """Copy changed or missing files, then apply retention rules."""
        result = self._backup_service.create_backup(source_id)
        self._retention_policy.apply(source_id, datetime.now())
        return result
