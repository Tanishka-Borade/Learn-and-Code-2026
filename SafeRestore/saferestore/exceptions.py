"""Custom errors raised by SafeRestore."""


class SafeRestoreError(Exception):
    """Base error for failures the application knows how to report."""


class InvalidPathError(SafeRestoreError):
    """Raised when a path is missing, unreadable, or not a folder."""


class SourceDestinationOverlapError(SafeRestoreError):
    """Raised when a source and its destination contain each other."""


class DestinationUnavailableError(SafeRestoreError):
    """Raised when the backup destination cannot be used."""


class RecordNotFoundError(SafeRestoreError):
    """Raised when a requested source, destination, file, or version is absent."""


class DuplicateRecordError(SafeRestoreError):
    """Raised when the same source or destination is registered twice."""


class RestoreDeclinedError(SafeRestoreError):
    """Raised when the user refuses to overwrite an existing file."""


class ChecksumMismatchError(SafeRestoreError):
    """Raised when a file's SHA-256 does not match the recorded checksum."""


class SettingsError(SafeRestoreError):
    """Raised when the settings file cannot be read or written."""


class StorageError(SafeRestoreError):
    """Raised when the database cannot complete an operation."""


class NotificationError(SafeRestoreError):
    """Raised when a notification cannot be delivered."""


class InsufficientSpaceError(SafeRestoreError):
    """Raised when the destination does not have enough free space."""
