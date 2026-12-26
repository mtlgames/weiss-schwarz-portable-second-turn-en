import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import brp  # noqa: E402
import iso9660  # noqa: E402
import luac  # noqa: E402

ISO = ROOT / "rom" / "wsp2.iso"


class Lua(unittest.TestCase):
    def test_synthetic(self):
        p = luac.Proto(None, 0, 0, bytes(4), [30], [None, True, 2.0, "あ".encode("cp932")], [], [1], [(b"a", 0, 1)], [])
        self.assertEqual(luac.load(luac.dump(p)), p)
        with self.assertRaises(ValueError):
            luac.load(luac.dump(p) + b"\0")

    @unittest.skipUnless(ISO.is_file(), "no ROM")
    def test_every_disc_script_roundtrips(self):
        with open(ISO, "rb") as f:
            files = {p: (s, n) for p, s, n, _ in iso9660.listing(f)}

            def read(path):
                sector, size = files[path]
                f.seek(sector * 2048)
                return f.read(size)

            ents = brp.index(read("/PSP_GAME/USRDIR/FILES/_FINAL.BRH"))
            blob = read("/PSP_GAME/USRDIR/FILES/__FINAL.BRP")
        scripts = [blob[o:o + n] for _, o, n, _ in ents if blob[o:o + 4] == b"\x1bLua"]
        self.assertEqual(len(scripts), 2040)
        for data in scripts:
            self.assertEqual(luac.dump(luac.load(data)), data)


if __name__ == "__main__":
    unittest.main()
