import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from saferestore.exceptions import InvalidPathError
from saferestore.file_copier import FileCopier


class FileCopierTests(unittest.TestCase):
    def test_copy_creates_destination_file(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.txt"
            destination = root / "out" / "source.txt"
            source.write_text("copied", encoding="utf-8")

            FileCopier().copy_file(source, destination)

            self.assertEqual("copied", destination.read_text(encoding="utf-8"))
            self.assertFalse(destination.with_name("source.txt.partial").exists())

    def test_copy_raises_when_source_is_missing(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            missing = root / "missing.txt"
            destination = root / "out.txt"

            with self.assertRaises(InvalidPathError):
                FileCopier().copy_file(missing, destination)


if __name__ == "__main__":
    unittest.main()
