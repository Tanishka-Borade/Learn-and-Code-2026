"""Path checks shared by folder registration and destination management."""

from pathlib import Path

from saferestore.exceptions import InvalidPathError, SourceDestinationOverlapError

ALLOWED_DESTINATION_TYPES = ("local", "external", "onedrive")


def resolved_existing_directory(path_text: str) -> Path:
    """Return the resolved folder path, or raise if it is not a usable folder."""
    folder_path = Path(path_text).expanduser()
    if not folder_path.exists():
        raise InvalidPathError(f"Folder does not exist: {folder_path}")
    if not folder_path.is_dir():
        raise InvalidPathError(f"Path is not a folder: {folder_path}")
    return folder_path.resolve()


def resolved_existing_source(path_text: str) -> Path:
    """Return a resolved source folder or file path."""
    source_path = Path(path_text).expanduser()
    if not source_path.exists():
        raise InvalidPathError(f"Source does not exist: {source_path}")
    if not source_path.is_dir() and not source_path.is_file():
        raise InvalidPathError(f"Path is not a folder or file: {source_path}")
    return source_path.resolve()


def source_file_path(source_path_text: str, relative_path: str) -> Path:
    """Return the source file for a registered folder or a registered file."""
    source_path = Path(source_path_text)
    if source_path.is_dir():
        return source_path / relative_path
    nested_path = source_path / relative_path
    if nested_path.exists():
        return nested_path
    return source_path


def reject_overlapping_paths(source_path: Path, destination_path: Path) -> None:
    """Raise when the source and destination are the same or contain each other."""
    if source_path == destination_path:
        raise SourceDestinationOverlapError(
            f"Source and destination are the same folder: {source_path}"
        )
    if (
        destination_path in source_path.parents
        or source_path in destination_path.parents
    ):
        raise SourceDestinationOverlapError(
            "Source and destination must not contain each other: "
            f"{source_path} and {destination_path}"
        )


def require_destination_type(destination_type: str) -> str:
    """Return a known destination type, or raise if the type is not allowed."""
    normalized = destination_type.strip().lower()
    if normalized not in ALLOWED_DESTINATION_TYPES:
        allowed = ", ".join(ALLOWED_DESTINATION_TYPES)
        raise InvalidPathError(
            f"Destination type must be one of: {allowed}. Received: {destination_type}"
        )
    return normalized
