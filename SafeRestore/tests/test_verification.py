import unittest
from pathlib import Path

from tests.support import TestWorkspace


class IntegrityVerifierTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = TestWorkspace()
        self.workspace.write_source_file("report.txt", "original")
        self.source_id, _destination_id = self.workspace.register_default_pair()
        self.workspace.backup.create_backup(self.source_id)

    def tearDown(self) -> None:
        self.workspace.close()

    def test_verify_accepts_untouched_backup(self) -> None:
        results = self.workspace.verifier.verify_source(self.source_id)
        rows = self.workspace.database._query(
            "SELECT backup_run_id FROM verifications ORDER BY id DESC LIMIT 1"
        )

        self.assertEqual("ok", results[0].result)
        self.assertIsNotNone(rows[0]["backup_run_id"])

    def test_verify_detects_corrupted_stored_file(self) -> None:
        file_id = self.workspace.versions.list_files(self.source_id)[0].file_id
        stored_path = Path(self.workspace.versions.latest_version(file_id).stored_path)
        stored_path.write_text("tampered", encoding="utf-8")

        results = self.workspace.verifier.verify_source(self.source_id)

        self.assertEqual("mismatch", results[0].result)

    def test_verify_detects_missing_stored_file(self) -> None:
        file_id = self.workspace.versions.list_files(self.source_id)[0].file_id
        stored_path = Path(self.workspace.versions.latest_version(file_id).stored_path)
        stored_path.unlink()

        results = self.workspace.verifier.verify_source(self.source_id)

        self.assertEqual("missing", results[0].result)


if __name__ == "__main__":
    unittest.main()
