import unittest

from saferestore.live_watcher import is_mass_change


class MassChangeTests(unittest.TestCase):
    def test_twenty_changed_files_is_a_mass_change(self) -> None:
        self.assertTrue(is_mass_change(20, 100))

    def test_thirty_percent_of_files_is_a_mass_change(self) -> None:
        self.assertTrue(is_mass_change(3, 10))

    def test_small_edit_is_not_a_mass_change(self) -> None:
        self.assertFalse(is_mass_change(1, 10))

    def test_one_file_folder_edit_is_not_a_mass_change(self) -> None:
        self.assertFalse(is_mass_change(1, 1))


if __name__ == "__main__":
    unittest.main()
