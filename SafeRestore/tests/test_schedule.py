import unittest

from saferestore.schedule_formatter import ScheduleFormatter
from tests.support import TestWorkspace


class ScheduleFormatterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = TestWorkspace()
        self.source_id, _destination_id = self.workspace.register_default_pair()
        self.formatter = ScheduleFormatter(
            self.workspace.database, self.workspace.data_directory
        )

    def tearDown(self) -> None:
        self.workspace.close()

    def test_weekly_schedule_uses_the_chosen_weekday(self) -> None:
        self.formatter.save(self.source_id, "weekly", "09:15", 5)

        windows, cron = self.formatter.commands(self.source_id)

        self.assertIn("/D FRI", windows)
        self.assertTrue(cron.startswith("15 09 * * 5 "))


if __name__ == "__main__":
    unittest.main()
