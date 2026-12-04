import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from release_version import read_version


class ReleaseVersionTests(unittest.TestCase):
    def read_config(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "release.xcconfig"
            path.write_text(text, encoding="utf-8")
            return read_version(path)

    def test_returns_full_version(self):
        self.assertEqual(self.read_config("MARKETING_VERSION = 12.0.30\n"), "12.0.30")

    def test_rejects_missing_invalid_or_ambiguous_version(self):
        for text in (
            "", "MARKETING_VERSION = 02.2.1", "MARKETING_VERSION = 2.2",
            "MARKETING_VERSION = 2.2.1-beta.1",
            "MARKETING_VERSION = 2.2.1\nMARKETING_VERSION = 2.2.2",
        ):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.read_config(text)
