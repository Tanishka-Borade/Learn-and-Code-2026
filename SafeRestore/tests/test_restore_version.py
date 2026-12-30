import unittest
from pathlib import Path

from tests.support import AcceptOverwrite, TestWorkspace


class ChosenVersionRestoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = TestWorkspace()
        self.workspace.write_source_file("notes.txt", "first")
        self.source_id, _destination_id = self.workspace.register_default_pair()
        self.workspace.backup.create_backup(self.source_id)
        self.workspace.write_source_file("notes.txt", "second")
        self.workspace.backup.create_backup(self.source_id)

    def tearDown(self) -> None:
        self.workspace.close()

    def test_restore_chosen_older_version(self) -> None:
        result = self.workspace.restorer.restore_chosen_version(
            self.source_id,
            "notes.txt",
            1,
            self.workspace.restore_path,
            AcceptOverwrite(),
        )

        self.assertEqual(1, result.version_no)
        self.assertEqual(
            "first",
            Path(result.target_path).read_text(encoding="utf-8"),
        )


if __name__ == "__main__":
    unittest.main()
