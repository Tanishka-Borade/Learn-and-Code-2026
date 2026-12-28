"""Registers backup destinations and checks that they are still usable."""

import shutil
from datetime import datetime
from pathlib import Path

from saferestore.database import Database
from saferestore.exceptions import (
    DestinationUnavailableError,
    DuplicateRecordError,
    InvalidPathError,
)
from saferestore.models import DestinationRecord
from saferestore.path_rules import (
    require_destination_type,
    resolved_existing_directory,
)

STATUS_AVAILABLE = "available"
STATUS_MISSING = "missing"
TIMESTAMP_FORMAT = "%Y-%m-%dT%H:%M:%S"


class DestinationCatalog:
    """Stores destination folders and reports whether each one can be used."""

    def __init__(self, database: Database) -> None:
        self._database = database

    def register(self, path_text: str, destination_type: str) -> DestinationRecord:
        """Add a destination folder and return the saved record."""
        destination_path = resolved_existing_directory(path_text)
        normalized_type = require_destination_type(destination_type)
        if self._database.find_destination_by_path(str(destination_path)):
            raise DuplicateRecordError(
                f"Destination is already registered: {destination_path}"
            )
        destination_id = self._database.insert_destination(
            str(destination_path),
            normalized_type,
            STATUS_AVAILABLE,
            self._now(),
        )
        return self._database.get_destination(destination_id)

    def list_destinations(self) -> list[DestinationRecord]:
        """Return every registered destination."""
        return self._database.list_destinations()

    def refresh_status(self, destination_id: int) -> DestinationRecord:
        """Check the destination folder and save whether it is available."""
        destination = self._database.get_destination(destination_id)
        status = STATUS_AVAILABLE if Path(destination.path).is_dir() else STATUS_MISSING
        self._database.update_destination_status(destination_id, status, self._now())
        return self._database.get_destination(destination_id)

    def require_available(self, destination_id: int) -> DestinationRecord:
        """Return the destination, or raise if its folder is missing."""
        destination = self.refresh_status(destination_id)
        if destination.status != STATUS_AVAILABLE:
            raise DestinationUnavailableError(
                f"Destination folder is missing: {destination.path}"
            )
        return destination

    def free_bytes(self, destination_id: int) -> int:
        """Return free space in bytes at the destination."""
        destination = self.require_available(destination_id)
        try:
            return shutil.disk_usage(destination.path).free
        except OSError as error:
            raise InvalidPathError(
                f"Could not read free space at {destination.path}: {error}"
            ) from error

    def _now(self) -> str:
        return datetime.now().strftime(TIMESTAMP_FORMAT)
