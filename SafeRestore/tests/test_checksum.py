import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from saferestore.checksum import ChecksumCalculator


class ChecksumCalculatorTests(unittest.TestCase):
    def test_sha256_matches_hashlib_for_file_contents(self) -> None:
        with TemporaryDirectory() as folder:
            file_path = Path(folder) / "notes.txt"
            file_path.write_text("safe restore", encoding="utf-8")
            expected = hashlib.sha256(b"safe restore").hexdigest()

            actual = ChecksumCalculator().sha256_of(file_path)

            self.assertEqual(expected, actual)


if __name__ == "__main__":
    unittest.main()
