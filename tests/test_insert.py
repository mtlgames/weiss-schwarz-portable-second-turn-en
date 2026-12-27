"""Phase 5: insertion writes only where it may, every reference reads the new text, and every string has a box.

The marker texts (tools/textboxes.py) stand in for English: they replace all of script/ with texts as long as the boxes."""
import struct
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bfont  # noqa: E402
import bintbl  # noqa: E402
import cardlint  # noqa: E402
import codec  # noqa: E402
import disc  # noqa: E402
import eboot  # noqa: E402
import ebootw  # noqa: E402
import insert  # noqa: E402
import luac  # noqa: E402
import textboxes  # noqa: E402


@unittest.skipUnless(disc.ISO.is_file(), "no ROM")
class Insert(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disc = disc.Disc()
        cls.addClassCleanup(cls.disc.close)
        cls.docs = insert.load()
        cls.texts = textboxes.markers(cls.docs)
        cls.plain = cls.disc.eboot()
        cls.old = eboot.Elf(cls.plain)
        cls.writer = insert.elf(cls.plain, cls.docs, cls.texts)
        cls.built = cls.writer.finish()
        cls.new = eboot.Elf(cls.built)

    def test_every_string_has_a_marker(self):
        ids = [e["id"] for doc in self.docs.values() for e in doc["entries"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), set(self.texts))

    def test_code_pairs(self):
        pairs = ebootw.code_pairs(self.old)
        lows = [a for a, (kind, _) in self.old.fixups.items() if kind == ebootw.R_LO16]
        self.assertLessEqual(len(lows) - len(pairs), 3)
        end = self.old.segments[1][1] + self.old.memory[1]
        self.assertFalse([hex(a) for a, (_, target, _) in pairs.items() if not 0 <= target <= end])
        # 0x25C04 sits behind a branch: the lui above it in the code belongs to the other path
        self.assertEqual(pairs[0x25C04][1], ebootw.JOIN)
        self.assertEqual(pairs[0x25C18][1], 0x13D3A0)

    def test_eboot_references_read_the_new_text(self):
        pairs = ebootw.code_pairs(self.new)
        for name in ("eboot_cards", "eboot_ui"):
            for e in self.docs[name]["entries"]:
                at, want = int(e["id"][3:], 16), codec.encode(self.texts[e["id"]])
                words = self.writer.pointers.get(at, ())
                code = [lo for _, lo, _ in self.writer.code.get(at, ())]
                self.assertTrue(words or code, e["id"])
                for w in words:
                    self.assertEqual(self.new.raw(self.new.words[w]), want, e["id"])
                for lo in code:
                    self.assertEqual(self.new.raw(pairs[lo][1]), want, e["id"])

    def test_abilities(self):
        for e in self.docs["eboot_abilities"]["entries"]:
            for n in e["records"]:
                at = self.new.words[ebootw.TABLE + 4 * (n - 1)]
                self.assertEqual(self.new.raw(at), codec.encode(self.texts[e["id"]]))

    def test_join_buffer(self):
        """The buffer cards' abilities are joined in is out of the way of the hash table and long enough."""
        before = {lo for lo, (_, target, _) in ebootw.code_pairs(self.old).items() if target == ebootw.JOIN}
        after = ebootw.code_pairs(self.new)
        places = {after[lo][1] for lo in before}
        self.assertEqual(len(before), 26)
        self.assertEqual(len(places), 1)
        self.assertGreaterEqual(places.pop(), self.old.segments[1][1] + self.old.memory[1])
        texts = {n: codec.encode(self.texts[e["id"]]) for e in self.docs["eboot_abilities"]["entries"]
                 for n in e["records"]}
        longest = 0
        for k in range(eboot.CARD_COUNT):
            at = self.old.offset(eboot.CARDS + eboot.CARD_SIZE * k) + 0x2C
            longest = max(longest, sum(len(texts[n]) + 1 for n in struct.unpack_from("<4h", self.plain, at) if n > 0))
        self.assertGreater(longest, 600)            # what froze the game with the original buffer
        self.assertLess(longest, ebootw.JOIN_SIZE)

    def test_eboot_writes(self):
        """Code changes are the listed patches or one half of a relocated pair; relocated jumps stay."""
        code_end = self.old.offset(min(int(e["id"][3:], 16) for e in self.docs["eboot_ui"]["entries"]))
        self.assertGreater(code_end, self.old.offset(0x109000))
        for off, old, new, what in self.writer.log:
            if off >= code_end or old == new:
                continue
            at = off - self.old.offset(0)
            kind = self.old.fixups.get(at, (None,))[0]
            if what in ("word wrap", "ability code"):
                self.assertIn(kind, (None, ebootw.R_HI16, ebootw.R_LO16), f"{what} {at:#x}")
            else:
                self.assertEqual(what, "code reference", hex(at))
                self.assertIn(kind, (ebootw.R_HI16, ebootw.R_LO16), hex(at))
                self.assertEqual(old[2:], new[2:], hex(at))
        touched = bytearray(self.plain)
        for off, _, new, _ in self.writer.log:
            touched[off:off + len(new)] = new
        self.assertEqual(bytes(touched), bytes(self.writer.data))

    def test_signed_eboot_decrypts_to_the_built_one(self):
        packed = ebootw.sign(self.built)
        self.assertEqual(packed[:4], b"~PSP")
        self.assertEqual(disc.decrypt(packed), self.built)

    def test_bin_files_and_listings(self):
        files = insert.add_listings(self.disc, insert.bins(self.disc, self.docs, self.texts))
        listed = 0
        for doc in self.docs.values():
            for path in doc.get("bins", ()):
                tables, old = bintbl.load(files[path]), bintbl.load(self.disc.read(path))
                want = {tuple(map(int, e["id"].split(":")[2:])): codec.encode(self.texts[e["id"]])
                        for e in doc["entries"]}
                for t, ((strings, records), (strings0, records0)) in enumerate(zip(tables, old)):
                    self.assertEqual(records, records0)
                    for i, (s, s0) in enumerate(zip(strings, strings0)):
                        self.assertEqual(s, want.get((t, i), s0), f"{path} {t}:{i}")
                name = path.rsplit("/", 1)[0] + ".BXI"
                if name in files and files[name][:6] == b"<ROOT>":
                    self.assertIn(f"{path},{len(files[path])}<".encode("ascii"), files[name])
                    listed += 1
        self.assertTrue(listed)

    def test_scripts(self):
        built = insert.scripts(self.disc, self.docs, self.texts)
        for e in self.docs["lua"]["entries"]:
            for at in e["at"]:
                path, proto, index = at.rsplit(" ", 2)
                name, where = cardlint.AS_NAME.get(e["jp"], ("", ()))      # 愛 the character, not the trait
                self.assertEqual(dict(luac.walk(luac.load(built[path])))[proto].consts[int(index)],
                                 codec.encode(name if path in where else self.texts[e["id"]]))


@unittest.skipUnless(disc.ISO.is_file(), "no ROM")
class Fonts(unittest.TestCase):
    def test_only_ascii_changes(self):
        d = disc.Disc()
        self.addCleanup(d.close)
        for path, face in bfont.FACES.items():
            data = d.read(path)
            height, glyphs = bfont.load(data)
            self.assertEqual(bfont.load(bfont.dump(data, glyphs)), (height, glyphs))
            height2, latin = bfont.load(bfont.latin(data, face))
            self.assertEqual(height, height2)
            condensed = {ord(kana) for kana in bfont.CONDENSED.values()}
            ours = {*bfont.LATIN, *bfont.ALIASES, *condensed}
            self.assertFalse({*bfont.ALIASES, *condensed} & set(glyphs))
            self.assertFalse(condensed & set(bfont.ALIASES))
            self.assertEqual({k: v for k, v in latin.items() if k not in ours},
                             {k: v for k, v in glyphs.items() if k not in ours})
            self.assertLessEqual(ours, set(latin))


@unittest.skipUnless(disc.ISO.is_file(), "no ROM")
class Boxes(unittest.TestCase):
    def test_every_string_has_a_box_or_a_reason(self):
        docs = insert.load()
        known = {*textboxes.BOXES, *textboxes.NO_BOX, *textboxes.UNUSED}
        table = textboxes.rows(docs, unboxed=True)
        self.assertLessEqual({group for _, group, _, _ in table}, known)
        self.assertLessEqual({e["id"] for doc in docs.values() for e in doc["entries"]}, {row[0] for row in table})

    def test_fit(self):
        """A line may be as wide as the box, not a pixel more; words wrap; too many lines are refused."""
        shape = textboxes.shapes()["battle.talk"]
        text = textboxes.filled("x", shape)
        self.assertFalse(textboxes.misfits("id", "battle.talk", text))
        self.assertTrue(textboxes.misfits("id", "battle.talk", text + "ii"))
        shape = textboxes.shapes()["card.rules"]
        text = textboxes.filled_wrapping("x", shape, shape.lines)
        self.assertFalse(textboxes.misfits("id", "card.rules", text))
        self.assertTrue(textboxes.misfits("id", "card.rules", text + " more words" * 12))

    def test_a_letter_missing_from_any_font_of_its_boxes_is_refused(self):
        """Missing letters are drawn as 15 px boxes: a deck name of them overran its picture and crashed the battle."""
        name = bfont.condense("Gemcraft, Iron Heroic Spirit")
        self.assertEqual(len(textboxes.shapes()["deck.name"].fonts), 2)
        self.assertFalse(textboxes.misfits("id", "deck.name", name))
        real = textboxes.widths
        with mock.patch.object(textboxes, "widths", lambda font: {
                c: w for c, w in real(font).items()
                if font == textboxes.DEFAULT or c not in bfont.CONDENSED.values()}):
            self.assertIn("FONTSTORY2 has no", textboxes.misfits("id", "deck.name", name)[0])


if __name__ == "__main__":
    unittest.main()
