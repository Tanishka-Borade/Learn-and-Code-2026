import time
import unittest

from saferestore.checksum import ChecksumCalculator
from saferestore.file_copier import FileCopier
from saferestore.live_watcher import LiveWatcher
from tests.support import TestWorkspace


class LiveWatcherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = TestWorkspace()
        self.source_id, _destination_id = self.workspace.register_default_pair()
        self.workspace.sources.update_retention(self.source_id, 10, 0, 30, 14)
        self.workspace.sources.set_mode(self.source_id, "live")
        self.watcher = LiveWatcher(
            self.workspace.data_directory / "test.db",
            self.workspace.data_directory,
            0.2,
            0.2,
            ChecksumCalculator(),
            FileCopier(),
            (),
            "off",
            30,
            200,
            24,
        )

    def tearDown(self) -> None:
        self.watcher.stop()
        self.workspace.close()

    def test_one_file_edit_is_backed_up_without_pausing(self) -> None:
        self.workspace.write_source_file("notes.txt", "first")
        self.workspace.backup.create_backup(self.source_id)
        self.watcher.start()
        self._wait_for_status("notes.txt", "Synced")

        self.workspace.write_source_file("notes.txt", "second")
        self._wait_for_detail("notes.txt", "synced")

        self.assertFalse(self.watcher.is_paused())
        file_id = self.workspace.versions.list_files(self.source_id)[0].file_id
        self.assertEqual(2, len(self.workspace.versions.list_versions(file_id)))

    def test_unbacked_file_is_copied_when_live_starts(self) -> None:
        self.workspace.write_source_file("notes.txt", "first")
        self.watcher.start()
        self._wait_for_status("notes.txt", "Pending")
        files = self.workspace.versions.list_files(self.source_id)
        self.assertEqual("Pending", files[0].current_status)

        self._wait_for_status("notes.txt", "Synced")
        file_id = self.workspace.versions.list_files(self.source_id)[0].file_id
        self.assertEqual(1, len(self.workspace.versions.list_versions(file_id)))

    def test_registered_file_edit_is_backed_up(self) -> None:
        self.watcher.stop()
        self.workspace.sources.set_mode(self.source_id, "manual")
        file_path = self.workspace.write_source_file("solo.txt", "one")
        destination_id = self.workspace.destinations.list_destinations()[
            0
        ].destination_id
        source = self.workspace.sources.register(str(file_path), destination_id)
        self.workspace.sources.update_retention(source.source_id, 10, 0, 30, 14)
        self.workspace.sources.set_mode(source.source_id, "live")
        self.workspace.backup.create_backup(source.source_id)
        self.watcher.start()
        self._wait_for_status("solo.txt", "Synced")

        file_path.write_text("two", encoding="utf-8")
        self._wait_for_detail("solo.txt", "synced")

        file_id = self.workspace.versions.list_files(source.source_id)[0].file_id
        self.assertEqual(2, len(self.workspace.versions.list_versions(file_id)))

    def test_mass_change_pauses_when_many_files_change(self) -> None:
        for name in ("a.txt", "b.txt", "c.txt", "d.txt"):
            self.workspace.write_source_file(name, "one")
        self.workspace.backup.create_backup(self.source_id)
        self.watcher.start()
        self._wait_for_status("a.txt", "Synced")
        self.watcher._scan_interval_seconds = 1.0
        time.sleep(1.1)

        self.workspace.write_source_file("a.txt", "two")
        self.workspace.write_source_file("b.txt", "two")
        deadline = time.time() + 5
        while time.time() < deadline and not self.watcher.is_paused():
            time.sleep(0.1)

        self.assertTrue(self.watcher.is_paused())

    def _wait_for_status(self, relative_path: str, status: str) -> None:
        deadline = time.time() + 5
        while time.time() < deadline:
            for item in self.watcher.statuses():
                if item.relative_path == relative_path and item.status == status:
                    return
            time.sleep(0.1)
        self.fail(f"{relative_path} did not reach {status}")

    def _wait_for_detail(self, relative_path: str, detail_part: str) -> None:
        deadline = time.time() + 5
        while time.time() < deadline:
            for item in self.watcher.statuses():
                if (
                    item.relative_path == relative_path
                    and item.status == "Synced"
                    and detail_part in item.detail
                    and item.detail != "synced"
                ):
                    return
            time.sleep(0.1)
        self.fail(f"{relative_path} did not show a new synced time")


if __name__ == "__main__":
    unittest.main()
