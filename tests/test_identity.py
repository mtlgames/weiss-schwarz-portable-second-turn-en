"""The identity build: unpack and repack with no edits gives the original bytes."""
import collections.abc
import gzip
import hashlib
import io
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import brp  # noqa: E402
import iso9660  # noqa: E402

sys.path.insert(0, str(ROOT))
import build  # noqa: E402

ISO = ROOT / "rom" / "wsp2.iso"


class Unpacked(collections.abc.Mapping):
    """Every entry of an archive, unpacked when asked for (VOICE is too big to hold at once)."""

    def __init__(self, brh, src):
        self.src = src
        self.where = {h: (off, size) for h, off, size, _ in brp.index(brh)}

    def __getitem__(self, h):
        off, size = self.where[h]
        self.src.seek(off)
        return brp.plain(self.src.read(size))

    def __iter__(self):
        return iter(self.where)

    def __len__(self):
        return len(self.where)


class Digest:
    """A write sink that only hashes."""

    def __init__(self):
        self.sha1 = hashlib.sha1()

    def write(self, data):
        self.sha1.update(data)


def sha1_of(f):
    f.seek(0)
    h = hashlib.sha1()
    while chunk := f.read(1 << 20):
        h.update(chunk)
    return h.hexdigest()


class Rebuild(unittest.TestCase):
    """A two-entry archive with filler between the entries and after the last one."""

    def setUp(self):
        self.stored = gzip.compress(b"card " * 50, 1, mtime=0)
        self.blob = (self.stored.ljust(2048, b"\xa5") + b"text".ljust(2048, b"\xa6") + b"filler" * 500)
        self.brh = struct.pack("<2I8I", 2, 2, 1, 5, 0, 2048, len(self.stored), 4, 7, 8)

    def rebuild(self, repl):
        out = io.BytesIO()
        return brp.rebuild(self.brh, io.BytesIO(self.blob), out, repl), out.getvalue()

    def test_no_edits(self):
        self.assertEqual(self.rebuild({}), (self.brh, self.blob))
        self.assertEqual(self.rebuild({1: b"card " * 50, 5: b"text"}), (self.brh, self.blob))

    def test_grown_entries(self):
        new = bytes(range(256)) * 20            # does not fit one sector even compressed
        brh, blob = self.rebuild({1: new, 5: b"longer text"})
        ents = brp.index(brh)
        self.assertEqual([e[3] for e in ents], [7, 8])
        for (_, off, size, _), want in zip(ents, (new, b"longer text")):
            self.assertEqual(off % 2048, 0)
            self.assertEqual(brp.plain(blob[off:off + size]), want)
        self.assertEqual(blob[ents[0][1]:ents[0][1] + 2], b"\x1f\x8b")
        self.assertTrue(blob.endswith(b"filler" * 500))

    def test_unknown_entry(self):
        with self.assertRaises(KeyError):
            self.rebuild({2: b""})


@unittest.skipUnless(ISO.is_file(), "no ROM")
class Disc(unittest.TestCase):
    def test_archives(self):
        with open(ISO, "rb") as f:
            for name in ("FINAL", "VOICE"):
                with self.subTest(name):
                    brh, blob = build.archive(f, name)
                    out = Digest()
                    self.assertEqual(brp.rebuild(brh, blob, out, Unpacked(brh, blob)), brh)
                    self.assertEqual(out.sha1.hexdigest(), sha1_of(blob))

    def test_image(self):
        """Putting every file back as it was changes nothing (VOICE's 800 MiB archive is left in place)."""
        with open(ISO, "rb") as f:
            repl = {}
            for path, sector, size, _ in iso9660.listing(f):
                if not path.endswith("/__VOICE.BRP"):
                    f.seek(sector * 2048)
                    repl[path] = f.read(size)
            want = sha1_of(f)
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as tmp:
            out = Path(tmp) / "identity.iso"
            iso9660.patch(str(ISO), str(out), repl)
            with open(out, "rb") as f:
                self.assertEqual(sha1_of(f), want)

    def test_build_without_edits(self):
        self.assertEqual(build.disc_edits({}, {}), {})


if __name__ == "__main__":
    unittest.main()
