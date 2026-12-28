import os
import time
import unittest

from saferestore.change_detector import (
    EVENT_CREATED,
    EVENT_DELETED,
    EVENT_MODIFIED,
    EVENT_RENAMED,
    ChangeDetector,
)
from saferestore.checksum import ChecksumCalculator
from saferestore.ignore_rules import IgnoreRules
from saferestore.scanner import FileScanner
from tests.support import TestWorkspace


class ChangeDetectorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = TestWorkspace()
        self.scanner = FileScanner(IgnoreRules(()))
        self.detector = ChangeDetector(ChecksumCalculator())

    def tearDown(self) -> None:
        self.workspace.close()

    def test_detects_created_file(self) -> None:
        previous = self._snapshot()
        self.workspace.write_source_file("new.txt", "created")

        events = self.detector.detect(previous, self._snapshot())

        self.assertEqual(EVENT_CREATED, events[0].event_type)
        self.assertEqual("new.txt", events[0].relative_path)

    def test_detects_modified_file(self) -> None:
        self.workspace.write_source_file("notes.txt", "one")
        previous = self._snapshot()
        time.sleep(0.05)
        self.workspace.write_source_file("notes.txt", "two")

        events = self.detector.detect(previous, self._snapshot())

        self.assertEqual(EVENT_MODIFIED, events[0].event_type)

    def test_detects_deleted_file(self) -> None:
        file_path = self.workspace.write_source_file("gone.txt", "bye")
        previous = self._snapshot()
        file_path.unlink()

        events = self.detector.detect(previous, self._snapshot())

        self.assertEqual(EVENT_DELETED, events[0].event_type)

    def test_detects_renamed_file(self) -> None:
        original = self.workspace.write_source_file("old.txt", "same")
        previous = self._snapshot()
        renamed = self.workspace.source_path / "new.txt"
        original.replace(renamed)
        os.utime(
            renamed,
            (previous["old.txt"].modified_time, previous["old.txt"].modified_time),
        )

        events = self.detector.detect(previous, self._snapshot())

        self.assertEqual(EVENT_RENAMED, events[0].event_type)
        self.assertEqual("old.txt", events[0].previous_path)
        self.assertEqual("new.txt", events[0].relative_path)

    def _snapshot(self) -> dict:
        scanned = self.scanner.scan(self.workspace.source_path)
        return self.detector.snapshot_map(scanned)


if __name__ == "__main__":
    unittest.main()
