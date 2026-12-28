import shutil
import unittest

from saferestore.exceptions import DestinationUnavailableError
from tests.support import TestWorkspace


class BackupServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = TestWorkspace()
        self.workspace.write_source_file("docs/notes.txt", "first version")
        self.source_id, _destination_id = self.workspace.register_default_pair()

    def tearDown(self) -> None:
        self.workspace.close()

    def test_backup_copies_file_and_records_checksum(self) -> None:
        result = self.workspace.backup.create_backup(self.source_id)

        files = self.workspace.versions.list_files(self.source_id)
        version = self.workspace.versions.latest_version(files[0].file_id)

        self.assertEqual("success", result.run.status)
        self.assertEqual(1, result.run.copied_count)
        self.assertEqual("docs/notes.txt", files[0].relative_path)
        self.assertEqual(64, len(version.sha256))
        self.assertTrue(version.stored_path)

    def test_second_backup_skips_unchanged_file(self) -> None:
        self.workspace.backup.create_backup(self.source_id)

        result = self.workspace.backup.create_backup(self.source_id)

        self.assertEqual(0, result.run.copied_count)
        self.assertEqual(1, result.run.skipped_count)

    def test_changed_file_creates_a_second_version(self) -> None:
        self.workspace.backup.create_backup(self.source_id)
        self.workspace.write_source_file("docs/notes.txt", "second version")

        result = self.workspace.backup.create_backup(self.source_id)
        file_id = self.workspace.versions.list_files(self.source_id)[0].file_id
        versions = self.workspace.database.list_versions(file_id)

        self.assertEqual(1, result.run.copied_count)
        self.assertEqual(2, len(versions))
        self.assertEqual(2, versions[1].version_no)

    def test_temporary_file_is_not_backed_up(self) -> None:
        self.workspace.write_source_file("docs/~$notes.txt", "lock")

        result = self.workspace.backup.create_backup(self.source_id)

        relative_paths = [outcome.relative_path for outcome in result.outcomes]
        self.assertEqual(["docs/notes.txt"], relative_paths)

    def test_backup_stops_when_destination_folder_is_missing(self) -> None:
        shutil.rmtree(self.workspace.destination_path)

        with self.assertRaises(DestinationUnavailableError):
            self.workspace.backup.create_backup(self.source_id)

    def test_history_lists_completed_backup(self) -> None:
        self.workspace.backup.create_backup(self.source_id)

        runs = self.workspace.database.list_backup_runs()

        self.assertEqual(1, len(runs))
        self.assertEqual(self.source_id, runs[0].source_id)
        outcomes = self.workspace.database.list_backup_outcomes(runs[0].backup_run_id)
        self.assertEqual("docs/notes.txt", outcomes[0].relative_path)
        self.assertEqual("copied", outcomes[0].result)


if __name__ == "__main__":
    unittest.main()
