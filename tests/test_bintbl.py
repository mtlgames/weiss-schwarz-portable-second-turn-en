import gzip
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bintbl  # noqa: E402
import brp  # noqa: E402
import iso9660  # noqa: E402

ISO = ROOT / "rom" / "wsp2.iso"


class Bin(unittest.TestCase):
    def test_synthetic_string_can_grow(self):
        tables = [([b"A", "あ".encode("cp932")], b"\x01\0\0\0"), ([], b"")]
        self.assertEqual(bintbl.load(bintbl.dump(tables)), tables)
        tables[0][0][0] = b"A much longer string"
        self.assertEqual(bintbl.load(bintbl.dump(tables)), tables)

    @unittest.skipUnless(ISO.is_file(), "no ROM")
    def test_every_archive_table_roundtrips(self):
        with open(ISO, "rb") as f:
            files = {p: (s, n) for p, s, n, _ in iso9660.listing(f)}

            def read(path):
                sector, size = files[path]
                f.seek(sector * 2048)
                return f.read(size)

            ents = brp.index(read("/PSP_GAME/USRDIR/FILES/_FINAL.BRH"))
            blob = read("/PSP_GAME/USRDIR/FILES/__FINAL.BRP")
        count = 0
        for _, off, size, _ in ents:
            data = blob[off:off + size]
            if data[:2] == b"\x1f\x8b":
                data = gzip.decompress(data)
            if data[:4] == b"BIN\0":
                self.assertEqual(bintbl.dump(bintbl.load(data)), data)
                count += 1
        self.assertGreater(count, 6000)


if __name__ == "__main__":
    unittest.main()
