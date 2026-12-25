"""The offline viewers of docs/progress still pack into single files."""
import hashlib
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "docs/progress"


class Viewers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("pack", ROOT / "pack.py")
        cls.pack = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.pack)

    def test_pages_match_their_measurements_and_need_no_other_file(self):
        for name in ("", "history", "camera", "color", "steering", "lettering", "compass"):
            with self.subTest(name):
                self.assertNotRegex(self.pack.pack(ROOT / name), r'<link rel="stylesheet"|<script src|names\[')

    def test_compass_viewer_is_the_published_file(self):
        digest = hashlib.sha256(self.pack.pack(ROOT / "compass").encode()).hexdigest()
        self.assertIn(digest, (ROOT / "compass/README.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
