import unittest

from saferestore.backup_synchronizer import BackupSynchronizer
from saferestore.retention import RetentionPolicy
from tests.support import TestWorkspace


class BackupSynchronizerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = TestWorkspace()
        self.workspace.write_source_file("notes.txt", "first")
        self.source_id, _destination_id = self.workspace.register_default_pair()
        self.synchronizer = BackupSynchronizer(
            self.workspace.backup,
            RetentionPolicy(self.workspace.database, self.workspace.versions),
        )

    def tearDown(self) -> None:
        self.workspace.close()

    def test_synchronize_copies_a_changed_file(self) -> None:
        self.workspace.backup.create_backup(self.source_id)
        self.workspace.write_source_file("notes.txt", "second")

        result = self.synchronizer.synchronize(self.source_id)
        file_id = self.workspace.versions.list_files(self.source_id)[0].file_id
        versions = self.workspace.versions.list_versions(file_id)

        self.assertEqual(1, result.run.copied_count)
        self.assertEqual(2, len(versions))


if __name__ == "__main__":
    unittest.main()
