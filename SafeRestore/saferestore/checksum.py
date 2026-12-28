"""Calculates SHA-256 checksums by reading files in chunks."""

import hashlib
from pathlib import Path
from typing import BinaryIO

from saferestore.exceptions import InvalidPathError

CHECKSUM_CHUNK_BYTES = 1024 * 1024


class ChecksumCalculator:
    """Reads a file in chunks and returns its SHA-256 hex digest."""

    def sha256_of(self, file_path: Path) -> str:
        """Return the SHA-256 checksum of file_path."""
        digest = hashlib.sha256()
        try:
            with file_path.open("rb") as source_file:
                self._feed_chunks(digest, source_file)
        except OSError as error:
            raise InvalidPathError(
                f"Could not read {file_path} for checksum: {error}"
            ) from error
        return digest.hexdigest()

    def _feed_chunks(self, digest, source_file: BinaryIO) -> None:
        while True:
            chunk = source_file.read(CHECKSUM_CHUNK_BYTES)
            if not chunk:
                return
            digest.update(chunk)
