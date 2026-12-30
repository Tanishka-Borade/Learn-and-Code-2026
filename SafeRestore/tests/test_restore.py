import unittest
from pathlib import Path

from saferestore.exceptions import RestoreDeclinedError
from tests.support import AcceptOverwrite, DeclineOverwrite, TestWorkspace


class FileRestorerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = TestWorkspace()
        self.workspace.write_source_file("docs/notes.txt", "restore me")
        self.source_id, _destination_id = self.workspace.register_default_pair()
        self.workspace.backup.create_backup(self.source_id)

    def tearDown(self) -> None:
        self.workspace.close()

    def test_restore_writes_file_to_separate_folder(self) -> None:
        result = self.workspace.restorer.restore_file(
            self.source_id,
            "docs/notes.txt",
            self.workspace.restore_path,
            AcceptOverwrite(),
        )
        restored = Path(result.target_path)

        self.assertEqual("restored", result.result)
        self.assertEqual("restore me", restored.read_text(encoding="utf-8"))
        self.assertNotEqual(self.workspace.source_path, restored.parent.parent)

    def test_restore_refuses_overwrite_when_declined(self) -> None:
        existing = self.workspace.restore_path / "docs" / "notes.txt"
        existing.parent.mkdir(parents=True)
        existing.write_text("keep me", encoding="utf-8")

        with self.assertRaises(RestoreDeclinedError):
            self.workspace.restorer.restore_file(
                self.source_id,
                "docs/notes.txt",
                self.workspace.restore_path,
                DeclineOverwrite(),
            )

        self.assertEqual("keep me", existing.read_text(encoding="utf-8"))

    def test_restore_overwrites_when_confirmed(self) -> None:
        existing = self.workspace.restore_path / "docs" / "notes.txt"
        existing.parent.mkdir(parents=True)
        existing.write_text("old copy", encoding="utf-8")

        result = self.workspace.restorer.restore_file(
            self.source_id,
            "docs/notes.txt",
            self.workspace.restore_path,
            AcceptOverwrite(),
        )

        self.assertEqual("restored", result.result)
        self.assertEqual(
            "restore me",
            Path(result.target_path).read_text(encoding="utf-8"),
        )

    def test_folder_restore_recovers_every_tracked_file(self) -> None:
        results = self.workspace.restorer.restore_source(
            self.source_id,
            self.workspace.restore_path,
            AcceptOverwrite(),
        )
        restored = self.workspace.restore_path / "docs" / "notes.txt"

        self.assertEqual("restored", results[0].result)
        self.assertEqual("restore me", restored.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
