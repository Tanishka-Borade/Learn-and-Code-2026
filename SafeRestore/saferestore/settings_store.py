"""Loads and saves user settings in a JSON file."""

import json
from pathlib import Path

from saferestore.exceptions import SettingsError

DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_SCAN_INTERVAL_SECONDS = "3"
DEFAULT_QUIET_PERIOD_SECONDS = "2"
DEFAULT_EMAIL_MODE = "digest"
DEFAULT_DIGEST_INTERVAL_MINUTES = "30"
DEFAULT_DIGEST_EVENT_LIMIT = "200"
DEFAULT_SMTP_PORT = "587"
DEFAULT_DAILY_SUMMARY_HOUR = "18"

SETTING_DEFAULTS = {
    "log_level": DEFAULT_LOG_LEVEL,
    "scan_interval_seconds": DEFAULT_SCAN_INTERVAL_SECONDS,
    "quiet_period_seconds": DEFAULT_QUIET_PERIOD_SECONDS,
    "email_mode": DEFAULT_EMAIL_MODE,
    "digest_interval_minutes": DEFAULT_DIGEST_INTERVAL_MINUTES,
    "digest_event_limit": DEFAULT_DIGEST_EVENT_LIMIT,
    "smtp_host": "",
    "smtp_port": DEFAULT_SMTP_PORT,
    "smtp_username": "",
    "smtp_sender": "",
    "smtp_recipient": "",
    "daily_summary_hour": DEFAULT_DAILY_SUMMARY_HOUR,
}

LOG_LEVEL_KEY = "log_level"


class SettingsStore:
    """Reads and writes the settings file."""

    def __init__(self, settings_path: Path) -> None:
        self._settings_path = settings_path

    def load(self) -> dict[str, str]:
        """Return saved settings, creating defaults when the file is absent."""
        if not self._settings_path.exists():
            defaults = dict(SETTING_DEFAULTS)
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

    def update(self, changes: dict[str, str]) -> dict[str, str]:
        """Save changed keys and return the full settings."""
        settings = self.load()
        settings.update(changes)
        self.save(settings)
        return settings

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
        settings = dict(SETTING_DEFAULTS)
        for key, value in loaded.items():
            settings[str(key)] = str(value)
        return settings
