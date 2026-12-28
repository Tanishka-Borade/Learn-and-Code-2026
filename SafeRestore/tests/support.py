"""Shared temporary folders and wired services for unit tests."""

from pathlib import Path
from tempfile import TemporaryDirectory

from saferestore.backup_service import BackupService
from saferestore.checksum import ChecksumCalculator
from saferestore.database import Database
from saferestore.destination_catalog import DestinationCatalog
from saferestore.file_copier import FileCopier
from saferestore.file_restorer import FileRestorer
from saferestore.integrity_verifier import IntegrityVerifier
from saferestore.source_catalog import SourceCatalog
from saferestore.version_store import VersionStore


class AcceptOverwrite:
    def confirm_overwrite(self, target_path: Path) -> bool:
        return True


class DeclineOverwrite:
    def confirm_overwrite(self, target_path: Path) -> bool:
        return False


class TestWorkspace:
    """Creates isolated source, destination, and database folders."""

    def __init__(self) -> None:
        self._temporary_directory = TemporaryDirectory()
        root = Path(self._temporary_directory.name)
        self.source_path = root / "source"
        self.destination_path = root / "destination"
        self.data_directory = root / "data"
        self.restore_path = root / "restore"
        self.source_path.mkdir()
        self.destination_path.mkdir()
        self.data_directory.mkdir()
        self.restore_path.mkdir()
        self.database = Database(self.data_directory / "test.db")
        self.database.open()
        self.destinations = DestinationCatalog(self.database)
        self.sources = SourceCatalog(self.database, self.destinations)
        self.versions = VersionStore(self.database)
        checksum = ChecksumCalculator()
        copier = FileCopier()
        self.backup = BackupService(
            self.database,
            self.destinations,
            self.versions,
            checksum,
            copier,
            self.data_directory,
        )
        self.verifier = IntegrityVerifier(self.database, self.versions, checksum)
        self.restorer = FileRestorer(self.database, self.versions, copier, checksum)

    def write_source_file(self, relative_path: str, content: str) -> Path:
        file_path = self.source_path / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
        return file_path

    def register_default_pair(self) -> tuple[int, int]:
        destination = self.destinations.register(str(self.destination_path), "local")
        source = self.sources.register(
            str(self.source_path), destination.destination_id
        )
        return source.source_id, destination.destination_id

    def close(self) -> None:
        self.database.close()
        self._temporary_directory.cleanup()
