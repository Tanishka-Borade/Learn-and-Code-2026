"""Stores backup schedules and prints the command that can launch them."""

import sys
from pathlib import Path

from saferestore.database import Database
from saferestore.exceptions import InvalidPathError
from saferestore.models import ScheduleRecord

FREQUENCY_DAILY = "daily"
FREQUENCY_WEEKLY = "weekly"
PLACEHOLDER_SCHEDULE_ID = 0
DEFAULT_WEEKDAY = 1
ALLOWED_FREQUENCIES = (FREQUENCY_DAILY, FREQUENCY_WEEKLY)
WEEKDAY_NAMES = {
    1: "MON",
    2: "TUE",
    3: "WED",
    4: "THU",
    5: "FRI",
    6: "SAT",
    7: "SUN",
}


class ScheduleFormatter:
    """Saves a schedule and builds the Task Scheduler or cron command."""

    def __init__(self, database: Database, project_directory: Path) -> None:
        self._database = database
        self._project_directory = project_directory

    def save(
        self,
        source_id: int,
        frequency: str,
        time_of_day: str,
        weekday: int = DEFAULT_WEEKDAY,
    ) -> ScheduleRecord:
        """Save a daily or weekly schedule for one source."""
        self._database.get_source(source_id)
        normalized = frequency.strip().lower()
        if normalized not in ALLOWED_FREQUENCIES:
            raise InvalidPathError("Frequency must be daily or weekly.")
        self._require_time(time_of_day)
        self._require_weekday(weekday)
        self._database.save_schedule(
            ScheduleRecord(
                PLACEHOLDER_SCHEDULE_ID,
                source_id,
                normalized,
                time_of_day,
                weekday,
                True,
            )
        )
        matches = self._database.find_schedule(source_id)
        return matches[0]

    def commands(self, source_id: int) -> tuple[str, str]:
        """Return the Windows Task Scheduler command and the Linux cron line."""
        matches = self._database.find_schedule(source_id)
        if not matches:
            raise InvalidPathError(f"Source {source_id} has no saved schedule.")
        schedule = matches[0]
        python_exe = sys.executable
        script = self._project_directory / "main.py"
        backup_args = f'"{python_exe}" "{script}" --backup-source {source_id}'
        windows = self._windows_command(schedule, backup_args)
        cron = self._cron_line(schedule, backup_args)
        return windows, cron

    def _windows_command(self, schedule: ScheduleRecord, backup_args: str) -> str:
        if schedule.frequency == FREQUENCY_DAILY:
            return (
                "schtasks /Create /TN SafeRestoreBackup "
                f"/SC DAILY /ST {schedule.time_of_day} "
                f'/TR "{backup_args}"'
            )
        day_name = WEEKDAY_NAMES[schedule.weekday]
        return (
            "schtasks /Create /TN SafeRestoreBackup "
            f"/SC WEEKLY /D {day_name} /ST {schedule.time_of_day} "
            f'/TR "{backup_args}"'
        )

    def _cron_line(self, schedule: ScheduleRecord, backup_args: str) -> str:
        hour, minute = schedule.time_of_day.split(":")
        weekday = "*" if schedule.frequency == FREQUENCY_DAILY else str(schedule.weekday)
        return f"{minute} {hour} * * {weekday} {backup_args}"

    def _require_time(self, time_of_day: str) -> None:
        parts = time_of_day.split(":")
        if len(parts) != 2 or not parts[0].isdigit() or not parts[1].isdigit():
            raise InvalidPathError("Time must use HH:MM.")
        hour = int(parts[0])
        minute = int(parts[1])
        if hour > 23 or minute > 59:
            raise InvalidPathError("Time must use HH:MM.")

    def _require_weekday(self, weekday: int) -> None:
        if weekday not in WEEKDAY_NAMES:
            raise InvalidPathError("Weekday must be a number from 1 to 7.")
