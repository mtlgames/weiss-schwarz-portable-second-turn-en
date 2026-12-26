import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import brp  # noqa: E402
import iso9660  # noqa: E402

ISO = ROOT / "rom" / "wsp2.iso"


class Index(unittest.TestCase):
    def test_synthetic(self):
        raw = struct.pack("<2I8I", 2, 2, 1, 5, 0, 2048, 10, 20, 7, 8)
        self.assertEqual(brp.index(raw), [(1, 0, 10, 7), (5, 2048, 20, 8)])
        with self.assertRaises(ValueError):
            brp.index(raw[:-4])

    def test_name_hash(self):
        # keys present in the FINAL index for paths the EBOOT and scripts name
        self.assertEqual(brp.name_hash(b"LUA/CORESTART.LUA"), 0x884C7C39)
        self.assertEqual(brp.name_hash(b"LOGO.BXI"), 0xB6FA87D9)

    @unittest.skipUnless(ISO.is_file(), "no ROM")
    def test_disc_archives(self):
        with open(ISO, "rb") as f:
            files = {p: (s, n) for p, s, n, _ in iso9660.listing(f)}
            for name, count in (("FINAL", 11396), ("VOICE", 3060)):
                sector, size = files[f"/PSP_GAME/USRDIR/FILES/_{name}.BRH"]
                f.seek(sector * 2048)
                ents = brp.index(f.read(size))
                blob = files[f"/PSP_GAME/USRDIR/FILES/__{name}.BRP"][1]
                self.assertEqual(len(ents), count)
                hashes = [e[0] for e in ents]
                self.assertEqual(hashes, sorted(set(hashes)))
                self.assertTrue(all(o % 2048 == 0 and o + n <= blob for _, o, n, _ in ents))


if __name__ == "__main__":
    unittest.main()
