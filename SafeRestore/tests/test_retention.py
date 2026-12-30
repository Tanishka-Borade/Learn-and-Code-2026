import unittest
from datetime import datetime, timedelta
from pathlib import Path

from saferestore.retention import RetentionPolicy
from tests.support import TestWorkspace


class RetentionPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = TestWorkspace()
        self.workspace.write_source_file("notes.txt", "v1")
        self.source_id, _destination_id = self.workspace.register_default_pair()
        self.policy = RetentionPolicy(self.workspace.database, self.workspace.versions)

    def tearDown(self) -> None:
        self.workspace.close()

    def test_keeps_only_newest_versions_when_over_limit(self) -> None:
        self._create_versions(3)
        self.workspace.sources.update_retention(self.source_id, 2, 60, 30, 14)

        self.policy.apply(self.source_id, datetime.now())
        file_id = self.workspace.versions.list_files(self.source_id)[0].file_id
        versions = self.workspace.versions.list_versions(file_id)

        self.assertEqual(2, len(versions))
        self.assertEqual(2, versions[0].version_no)
        self.assertEqual(3, versions[1].version_no)
        archive = Path(versions[0].stored_path).parent / "old_versions.zip"
        self.assertTrue(archive.is_file())

    def test_keeps_newest_version_even_when_older_than_max_age(self) -> None:
        self.workspace.backup.create_backup(self.source_id)
        self.workspace.sources.update_retention(self.source_id, 10, 60, 1, 14)
        future = datetime.now() + timedelta(days=5)

        self.policy.apply(self.source_id, future)
        file_id = self.workspace.versions.list_files(self.source_id)[0].file_id
        versions = self.workspace.versions.list_versions(file_id)

        self.assertEqual(1, len(versions))

    def test_keeps_deleted_file_versions_during_protection_period(self) -> None:
        self.workspace.backup.create_backup(self.source_id)
        (self.workspace.source_path / "notes.txt").unlink()
        self.workspace.sources.update_retention(self.source_id, 10, 60, 30, 14)

        self.policy.apply(self.source_id, datetime.now())
        file_id = self.workspace.versions.list_files(self.source_id)[0].file_id
        versions = self.workspace.versions.list_versions(file_id)

        self.assertEqual(1, len(versions))
        self.assertTrue(Path(versions[0].stored_path).is_file())

    def _create_versions(self, count: int) -> None:
        for index in range(count):
            self.workspace.write_source_file("notes.txt", f"version {index}")
            self.workspace.backup.create_backup(self.source_id)


if __name__ == "__main__":
    unittest.main()
