"""Chooses the local folder that holds the database, settings, and log."""

import os
from pathlib import Path

APPLICATION_FOLDER_NAME = "SafeRestore"
DATABASE_FILE_NAME = "saferestore.db"
SETTINGS_FILE_NAME = "settings.json"
LOG_FILE_NAME = "saferestore.log"


def default_data_directory() -> Path:
    """Return a local, non-synced folder for application data."""
    if os.name == "nt":
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            return Path(local_app_data) / APPLICATION_FOLDER_NAME
    return Path.home() / ".saferestore"


class AppPaths:
    """Paths for one SafeRestore data directory."""

    def __init__(self, data_directory: Path) -> None:
        self.data_directory = data_directory
        self.database_path = data_directory / DATABASE_FILE_NAME
        self.settings_path = data_directory / SETTINGS_FILE_NAME
        self.log_path = data_directory / LOG_FILE_NAME

    def ensure_exists(self) -> None:
        self.data_directory.mkdir(parents=True, exist_ok=True)
