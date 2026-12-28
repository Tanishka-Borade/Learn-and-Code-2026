import unittest

from saferestore.exceptions import (
    DuplicateRecordError,
    SourceDestinationOverlapError,
)
from tests.support import TestWorkspace


class RegistrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.workspace = TestWorkspace()

    def tearDown(self) -> None:
        self.workspace.close()

    def test_registers_source_and_destination(self) -> None:
        source_id, destination_id = self.workspace.register_default_pair()

        sources = self.workspace.sources.list_sources()
        destinations = self.workspace.destinations.list_destinations()

        self.assertEqual(1, len(sources))
        self.assertEqual(source_id, sources[0].source_id)
        self.assertEqual(destination_id, destinations[0].destination_id)

    def test_rejects_destination_inside_source(self) -> None:
        nested_destination = self.workspace.source_path / "backup"
        nested_destination.mkdir()
        destination = self.workspace.destinations.register(
            str(nested_destination), "local"
        )

        with self.assertRaises(SourceDestinationOverlapError):
            self.workspace.sources.register(
                str(self.workspace.source_path), destination.destination_id
            )

    def test_rejects_duplicate_source(self) -> None:
        self.workspace.register_default_pair()
        destination_id = self.workspace.destinations.list_destinations()[
            0
        ].destination_id

        with self.assertRaises(DuplicateRecordError):
            self.workspace.sources.register(
                str(self.workspace.source_path), destination_id
            )

    def test_registers_a_single_file_source(self) -> None:
        destination = self.workspace.destinations.register(
            str(self.workspace.destination_path), "local"
        )
        file_path = self.workspace.write_source_file("solo.txt", "one file")

        source = self.workspace.sources.register(
            str(file_path), destination.destination_id
        )
        result = self.workspace.backup.create_backup(source.source_id)

        self.assertEqual(1, result.run.copied_count)
        self.assertEqual("solo.txt", result.outcomes[0].relative_path)

    def test_allows_two_sources_to_share_one_destination(self) -> None:
        destination = self.workspace.destinations.register(
            str(self.workspace.destination_path), "local"
        )
        second_source = self.workspace.source_path.parent / "source_two"
        second_source.mkdir()

        first = self.workspace.sources.register(
            str(self.workspace.source_path), destination.destination_id
        )
        second = self.workspace.sources.register(
            str(second_source), destination.destination_id
        )

        self.assertNotEqual(first.source_id, second.source_id)
        self.assertEqual(first.destination_id, second.destination_id)


if __name__ == "__main__":
    unittest.main()
