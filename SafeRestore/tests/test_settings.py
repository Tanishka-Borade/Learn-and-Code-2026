import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from saferestore.settings_store import LOG_LEVEL_KEY, SettingsStore


class SettingsStoreTests(unittest.TestCase):
    def test_load_creates_default_settings_file(self) -> None:
        with TemporaryDirectory() as folder:
            settings_path = Path(folder) / "settings.json"
            store = SettingsStore(settings_path)

            settings = store.load()

            self.assertEqual("INFO", settings[LOG_LEVEL_KEY])
            self.assertEqual("digest", settings["email_mode"])
            self.assertTrue(settings_path.is_file())


if __name__ == "__main__":
    unittest.main()
