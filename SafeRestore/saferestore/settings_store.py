"""Loads and saves user settings in a JSON file."""

import json
from pathlib import Path

from saferestore.exceptions import SettingsError

DEFAULT_LOG_LEVEL = "INFO"
LOG_LEVEL_KEY = "log_level"


class SettingsStore:
    """Reads and writes the settings file."""

    def __init__(self, settings_path: Path) -> None:
        self._settings_path = settings_path

    def load(self) -> dict[str, str]:
        """Return saved settings, creating defaults when the file is absent."""
        if not self._settings_path.exists():
            defaults = {LOG_LEVEL_KEY: DEFAULT_LOG_LEVEL}
            self.save(defaults)
            return defaults
        return self._read_settings()

    def save(self, settings: dict[str, str]) -> None:
        """Write settings to disk."""
        try:
            self._settings_path.parent.mkdir(parents=True, exist_ok=True)
            with self._settings_path.open("w", encoding="utf-8") as settings_file:
                json.dump(settings, settings_file, indent=2)
        except OSError as error:
            raise SettingsError(
                f"Could not save settings to {self._settings_path}: {error}"
            ) from error

    def _read_settings(self) -> dict[str, str]:
        try:
            with self._settings_path.open("r", encoding="utf-8") as settings_file:
                loaded = json.load(settings_file)
        except (OSError, json.JSONDecodeError) as error:
            raise SettingsError(
                f"Could not read settings from {self._settings_path}: {error}"
            ) from error
        if not isinstance(loaded, dict):
            raise SettingsError(
                f"Settings file {self._settings_path} must contain a JSON object."
            )
        log_level = loaded.get(LOG_LEVEL_KEY, DEFAULT_LOG_LEVEL)
        return {LOG_LEVEL_KEY: str(log_level)}
