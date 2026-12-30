"""Fail closed on an incomplete or changed local simulation bundle."""
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from replay import measure, verify


class LabReplay(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.data = self.root / "row.json"
        self.data.write_bytes(b"{}")
        self.file = self.root / "SHA256SUMS"
        self.line = sha256(b"{}").hexdigest() + "  row.json\n"
        self.file.write_text(self.line, encoding="utf8")

    def test_content(self):
        self.assertEqual(verify(self.root), 1)
        self.data.write_bytes(b"[]")
        with self.assertRaisesRegex(ValueError, "Bad hash"):
            verify(self.root)

    def test_unlisted(self):
        (self.root / "additional.log").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "file list"):
            verify(self.root)

    def test_duplicates_and_traversal(self):
        for text in ("", self.line * 2, self.line.replace("row.json", "../outside")):
            with self.subTest(text=text):
                self.file.write_text(text, encoding="utf8")
                with self.assertRaises(ValueError):
                    verify(self.root)

    def test_missing_launch(self):
        root = self.root / "sim11_compare_sandbox_200"
        (root / "001-vanilla-sandbox").mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "Too few"):
            measure(self.root)


if __name__ == "__main__":
    unittest.main()
