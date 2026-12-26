"""Phase 1's record is present and well-formed; the formats it claims are tested in test_brp/test_luac/test_bintbl."""
import unittest
from pathlib import Path

RE = Path(__file__).resolve().parents[1] / "docs" / "re"


class Recon(unittest.TestCase):
    def test_notes(self):
        for name in ("README.md", "disc.md", "text.md", "graphics.md"):
            self.assertIn("\n", (RE / name).read_text(encoding="utf-8"), name)

    def test_graphics_survey_rows(self):
        lines = (RE / "graphics.tsv").read_text(encoding="utf-8").splitlines()
        self.assertGreater(len(lines), 700)
        self.assertEqual({len(line.split("\t")) for line in lines}, {7})


if __name__ == "__main__":
    unittest.main()
