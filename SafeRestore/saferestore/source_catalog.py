"""Registers source folders that SafeRestore will back up."""

from saferestore.database import Database
from saferestore.destination_catalog import DestinationCatalog
from saferestore.exceptions import DuplicateRecordError
from saferestore.models import SourceRecord
from saferestore.path_rules import (
    reject_overlapping_paths,
    resolved_existing_directory,
    resolved_existing_source,
)

MODE_MANUAL = "manual"
DEFAULT_KEEP_LAST_N = 10
DEFAULT_MIN_VERSION_GAP_SECONDS = 60
DEFAULT_MAX_AGE_DAYS = 30
DEFAULT_DELETED_KEEP_DAYS = 14
PLACEHOLDER_SOURCE_ID = 0


class SourceCatalog:
    """Registers source folders and links each one to a destination."""

    def __init__(
        self, database: Database, destination_catalog: DestinationCatalog
    ) -> None:
        self._database = database
        self._destination_catalog = destination_catalog

    def register(self, path_text: str, destination_id: int) -> SourceRecord:
        """Register a source folder against an existing destination."""
        source_path = resolved_existing_source(path_text)
        destination = self._destination_catalog.require_available(destination_id)
        overlap_path = source_path if source_path.is_dir() else source_path.parent
        reject_overlapping_paths(
            overlap_path, resolved_existing_directory(destination.path)
        )
        if self._database.find_source_by_path(str(source_path)):
            raise DuplicateRecordError(f"Source is already registered: {source_path}")
        source_id = self._database.insert_source(
            self._new_source(str(source_path), destination_id)
        )
        return self._database.get_source(source_id)

    def list_sources(self) -> list[SourceRecord]:
        """Return every registered source folder."""
        return self._database.list_sources()

    def get_source(self, source_id: int) -> SourceRecord:
        """Return one registered source folder."""
        return self._database.get_source(source_id)

    def set_mode(self, source_id: int, mode: str) -> SourceRecord:
        """Save whether the source uses manual or live backup."""
        self._database.get_source(source_id)
        self._database.update_source_mode(source_id, mode)
        return self._database.get_source(source_id)

    def update_retention(
        self,
        source_id: int,
        keep_last_n: int,
        min_version_gap_seconds: int,
        max_age_days: int,
        deleted_keep_days: int,
    ) -> SourceRecord:
        """Save retention rules for one source."""
        self._database.update_source_retention(
            source_id,
            keep_last_n,
            min_version_gap_seconds,
            max_age_days,
            deleted_keep_days,
        )
        return self._database.get_source(source_id)

    def _new_source(self, source_path: str, destination_id: int) -> SourceRecord:
        return SourceRecord(
            source_id=PLACEHOLDER_SOURCE_ID,
            source_path=source_path,
            destination_id=destination_id,
            mode=MODE_MANUAL,
            keep_last_n=DEFAULT_KEEP_LAST_N,
            min_version_gap_seconds=DEFAULT_MIN_VERSION_GAP_SECONDS,
            max_age_days=DEFAULT_MAX_AGE_DAYS,
            deleted_keep_days=DEFAULT_DELETED_KEEP_DAYS,
            active=True,
        )
