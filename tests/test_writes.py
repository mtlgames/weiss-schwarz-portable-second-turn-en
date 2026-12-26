"""The build verifier (tools/writes.py, tools/leftover.py) refuses what it must. The image checks run on a tiny image
made here; the EBOOT and slot checks on the original with marker texts."""
import struct
import sys
import tempfile
import types
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import cardart  # noqa: E402
import disc  # noqa: E402
import ebootw  # noqa: E402
import gfx  # noqa: E402
import insert  # noqa: E402
import iso9660  # noqa: E402
import leftover  # noqa: E402
import textboxes  # noqa: E402
import writes  # noqa: E402

S = 2048


def record(name, lba, size, flags=0):
    head = bytes([33 + len(name) + (len(name) + 1) % 2, 0])
    out = head + iso9660.both(lba) + iso9660.both(size) + bytes(7) + bytes([flags]) + bytes(6) + bytes([len(name)]) + name
    return out.ljust(head[0], b"\0")


def tiny_image(path):
    """A.BIN (two sectors, at 18) and B.BIN (at 20), then one sector nothing owns."""
    data = bytearray(22 * S)
    data[16 * S:16 * S + 6] = b"\x01CD001"
    data[16 * S + 80:16 * S + 88] = iso9660.both(22)
    data[16 * S + 156:16 * S + 190] = record(b"\0", 17, S, 2)
    entries = record(b"\0", 17, S, 2) + record(b"\1", 17, S, 2) + record(b"A.BIN", 18, 3000) + record(b"B.BIN", 20, 100)
    data[17 * S:17 * S + len(entries)] = entries
    data[18 * S:18 * S + 3000] = b"a" * 3000
    data[20 * S:20 * S + 100] = b"b" * 100
    path.write_bytes(data)


class Image(unittest.TestCase):
    """A.BIN outgrows its sectors and moves to the end, B.BIN shrinks in place."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.orig, self.out = Path(tmp.name, "in.iso"), Path(tmp.name, "out.iso")
        tiny_image(self.orig)
        iso9660.patch(str(self.orig), str(self.out), {"A.BIN": b"A" * 5000, "B.BIN": b"B" * 60})
        self.records = writes.records(self.out)

    def problems(self):
        return writes.image(self.orig, self.out, {"A.BIN": 5000, "B.BIN": 60})

    def write(self, at, data):
        with open(self.out, "r+b") as f:
            f.seek(at)
            f.write(data)

    def test_the_patched_image_passes(self):
        self.assertEqual(self.problems(), [])

    def test_vacated_sectors(self):
        self.write(18 * S, b"XXXXX")
        self.assertTrue(self.problems())

    def test_volume_size(self):
        self.write(16 * S + 80, bytes(8))
        self.assertTrue(self.problems())

    def test_big_endian_size_and_address(self):
        for field in (6, 14):                    # the second halves of the sector and of the length
            with self.subTest(field=field):
                pos = self.records["B.BIN"][2]
                good = self.out.read_bytes()[pos + field:pos + field + 4]
                self.write(pos + field, struct.pack(">I", 7))
                self.assertTrue(self.problems())
                self.write(pos + field, good)

    def test_padding(self):
        self.write(self.records["A.BIN"][0] * S + 5000, b"x")
        self.assertTrue(self.problems())

    def test_a_longer_record_with_bytes_in_the_padding(self):
        lba, size, pos = self.records["B.BIN"]
        self.write(pos + 10, iso9660.both(size + 8))
        self.write(lba * S + size, b"x" * 8)
        self.assertTrue(self.problems())

    def test_padding_of_a_file_in_place(self):
        self.write(20 * S + 60, b"x")
        self.assertTrue(self.problems())

    def test_appended_sectors(self):
        with open(self.out, "ab") as f:
            f.write(bytes(S))
        self.write(16 * S + 80, iso9660.both(self.out.stat().st_size // S))
        self.assertTrue(self.problems())

    def test_a_sector_no_file_has(self):
        self.write(21 * S, b"x")
        self.assertTrue(self.problems())


@unittest.skipUnless(disc.ISO.is_file(), "no ROM")
class Eboot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = disc.Disc()
        cls.addClassCleanup(d.close)
        cls.disc, cls.docs = d, insert.load()
        cls.texts = textboxes.markers(cls.docs)
        cls.plain = d.eboot()
        cls.writer = insert.elf(cls.plain, cls.docs, cls.texts)
        cls.built = cls.writer.finish()

    def audit(self, built=None, log=None, blob=None):
        w = self.writer
        return writes.audit(self.plain, built or self.built, log or w.log, w.blob_at, bytes(blob or w.blob),
                            self.docs, self.texts)

    def test_the_writer_passes(self):
        self.assertEqual(self.audit(), [])

    def test_the_eboot_length_is_not_taken_from_the_image(self):
        longer = len(ebootw.sign(self.built)) + 8
        built = types.SimpleNamespace(files={disc.EBOOT: (0, longer)})
        want = types.SimpleNamespace(loose={}, elf=self.built, final={})
        self.assertEqual(writes.planned(self.disc, built, want)[disc.EBOOT], longer - 8)

    def test_overlapping_writes_are_refused(self):
        off, old, new, _ = next(x for x in self.writer.log if x[3] == "pool")
        problems = self.audit(log=[*self.writer.log, (off, old[:4], new[:4], "again")])
        self.assertTrue(any("overlaps" in p for p in problems), problems)
        at = off - self.writer.elf.offset(0)
        with self.assertRaises(ValueError):
            self.writer.put(at, b"\xff\xff", "again")

    def test_a_write_outside_the_permitted_places(self):
        at = self.writer.elf.offset(0x1000)
        built = bytearray(self.built)
        built[at] ^= 1
        log = [*self.writer.log, (at, self.plain[at:at + 1], bytes(built[at:at + 1]), "stray")]
        self.assertTrue(any("outside" in p for p in self.audit(bytes(built), log)))

    def test_a_change_no_write_is_logged_for(self):
        for at in (self.writer.elf.offset(0x1000), 24, len(self.built) - 1):     # code, ELF header, behind the growth
            with self.subTest(at=at):
                built = bytearray(self.built)
                built[at] ^= 1
                self.assertTrue(self.audit(bytes(built)))

    def test_bytes_that_are_no_translation(self):
        self.assertTrue(self.audit(blob=self.writer.blob + b"stray"))

    def test_untranslated_slots_fail(self):
        """The original disc in place of the built one: not one translated slot is counted as written."""
        want = types.SimpleNamespace(docs=self.docs, texts=self.texts, plain=self.plain,
                                     constants=lambda: writes.Expected.constants(want))
        count = writes.Count()
        writes.slots(self.disc, self.disc, want, count)
        self.assertGreater(count.total["bin_battlefield"], 300)
        self.assertEqual(count.done["bin_battlefield"], 0)
        self.assertEqual(count.done["lua"], 0)
        self.assertEqual(count.done["eboot_cards"], 0)


class Pictures(unittest.TestCase):
    def test_a_file_keeps_its_length_and_everything_around_its_pictures(self):
        old = bytes(range(64))
        drawn = old[:16] + bytes(16) + old[32:]
        self.assertEqual(writes.outside("a", old, drawn, [(16, 32)]), [])
        for bad in (drawn + bytes(8), drawn[:32] + bytes(8) + drawn[32:], drawn[:40] + b"x" + drawn[41:], None):
            with self.subTest(bad=bad):
                self.assertTrue(writes.outside("a", old, bad, [(16, 32)]))

    @unittest.skipUnless(disc.ISO.is_file(), "no ROM")
    def test_an_oversized_redraw_is_not_inserted(self):
        d = disc.Disc()
        self.addCleanup(d.close)
        threads = [mock.patch.object(m, "ProcessPoolExecutor", ThreadPoolExecutor) for m in (gfx, cardart)]
        for patch in threads:                       # a mock does not reach into another process
            patch.start()
            self.addCleanup(patch.stop)
        with mock.patch.object(gfx, "encoded", lambda job: (job[0] + bytes(8), [])):
            with self.assertRaisesRegex(ValueError, "bytes"):
                gfx.edits(d, [gfx.groups()[0]])
        path = cardart.path_of(next(iter(cardart.load(d))), "L")
        longer = [(path, d.read(path) + bytes(8))]
        with mock.patch.object(cardart, "jobs", lambda d: [("card", None)]):
            with mock.patch.object(cardart, "cached", lambda kind, job: longer):
                with self.assertRaisesRegex(ValueError, "bytes"):
                    cardart.edits(d)


@unittest.skipUnless(disc.ISO.is_file(), "no ROM")
class Leftover(unittest.TestCase):
    def test_japanese_needs_a_reason(self):
        self.assertIsNone(leftover.japanese("《Music》 character".encode("cp932")))
        self.assertEqual(leftover.japanese("風紀委員".encode("cp932")), "風紀委員")
        docs = insert.load()
        known = leftover.reasons(docs)
        e = next(e for e in docs["bin_battlefield"]["entries"] if e["jp"] == "風紀委員")
        e["en"] = ""                                            # a reachable string that lost its English
        self.assertNotIn(e["id"], leftover.reasons(docs))
        self.assertTrue(known)


if __name__ == "__main__":
    unittest.main()
