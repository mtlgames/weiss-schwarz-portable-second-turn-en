"""Phase 6: a redraw touches only the pixels it means to, in the menu pictures and on the cards."""
import io
import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import cardart  # noqa: E402
import disc  # noqa: E402
import gfx  # noqa: E402
import gimw  # noqa: E402

CARDS = {"CH": "NA_W12_101", "EV": "MK_S11_022", "CX": "AB_W11_024"}


@unittest.skipUnless(disc.ISO.is_file(), "no ROM")
class Pictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disc = disc.Disc()
        cls.addClassCleanup(cls.disc.close)

    def samples(self):
        """One picture of each pixel and palette format the build writes."""
        for path, at in [("SYSTEM/FONTDATA/FONTPICT.GIM", 0), ("TITLES/INTEGRATE.FRP", 0x60930),
                         (cardart.path_of(CARDS["CH"], "L"), 0), (cardart.path_of(CARDS["CH"], "M"), 0),
                         ("MENU/LIMITEDMENU/INTEGRATE.FRP", 0x86564)]:
            yield path, at, self.disc.read(path)

    def test_write_of_the_same_pixels_is_the_same_file(self):
        for path, at, data in self.samples():
            with self.subTest(path):
                self.assertEqual(gimw.write(data, gimw.read(data, at)[1], at), data)

    def test_write_changes_only_the_changed_pixels(self):
        for path, at, data in self.samples():
            with self.subTest(path):
                img, old = gimw.read(data, at)
                new = old.copy()
                new[4:12, 6:20] = old[4, 6]
                out = gimw.write(data, new, at)
                got = gimw.read(out, at)[1]
                same = (new == old).all(2)
                self.assertEqual(len(out), len(data))
                np.testing.assert_array_equal(got[same], old[same])
                self.assertLess(np.abs(got[~same].astype(int) - new[~same]).max(initial=0), 9)
                end = at + len(gimw.cut(data, at))
                self.assertEqual((out[:at], out[end:]), (data[:at], data[end:]))

    def test_button_icons_leave_the_text_colours_alone(self):
        path = "SYSTEM/FONTDATA/FONTPICT.GIM"
        old = self.disc.read(path)
        new, problems = gfx.encoded((old, next(rows for source, _, rows in gfx.group("icons") if source == path)))
        self.assertEqual(problems, [])
        self.assertNotEqual(new, old)
        img = gimw.read(old)[0]
        np.testing.assert_array_equal(gimw._palette(new, img), gimw._palette(old, img))

    def test_word_across_character_sprites_is_torn(self):
        # MAIN PHASE of this skin is seven sprites; PHASE belongs to the first row's
        source, offset = "BATTLESKIN/BATTLESKINRG1/INTEGRATE.FRP", "47B88"
        data = self.disc.read(source)
        rows = next(rows for s, o, rows in gfx.group("skinRG") if (s, o) == (source, offset))
        self.assertEqual(gfx.torn(data, int(offset, 16), rows), [])
        one = dict(rows[0], box="143,96,225,32", text="Main Phase", words=rows[0]["words"])
        self.assertEqual(gfx.torn(data, int(offset, 16), [one]), ["Main Phase"])

    def test_banner_letters_make_whole_words(self):
        # Haruhi's GAME START! is spread over eight sprites; one of them once read T instead of TA
        rows = next(rows for _, offset, rows in gfx.group("skinSY") if offset == "3EE7C")
        self.assertIsNone(gfx.misspelled(rows))
        self.assertEqual(gfx.misspelled([dict(r, text="T") if r["text"] == "TA" else r for r in rows]), "GAMESTRT")

    def test_audit_sees_crumbs_and_damage(self):
        old = np.zeros((40, 80, 4), np.uint8)
        old[10:20, 10:40] = 255
        row = dict(turn="0", clear="8,8,40,20", how="clear", box="-", text="-", style="-")
        self.assertEqual(gfx.audit(("X", "0", [row], old)), [])
        short = gfx.audit(("X", "0", [dict(row, clear="8,8,30,20")], old))      # two columns of the ink stay
        self.assertEqual(len(short), 1)
        self.assertIn("left of the Japanese", short[0])

    def test_hand_label_ends_with_its_mesh(self):
        # the battle display is two meshes that both stop at x = 64 beside "Hand"; ink past it is cut off in one half
        # and turns up as a stray letter in the other
        labels = [(name, gfx.rect(r["box"])) for name in gfx.groups() if name.startswith("skin")
                  for _, _, rows in gfx.group(name) for r in rows if r["text"] == "Hand"]
        self.assertEqual(len(labels), 24)
        for name, (x, _, w, _) in labels:
            self.assertLessEqual(x + w, 64, name)

    def test_menu_pictures_change_only_in_their_boxes(self):
        for name in ("limited", "status"):
            for source, offset, rows in gfx.group(name):
                old = gimw.read(self.disc.read(gfx.path_of(source)), int(offset, 16))[1]
                free = np.ones(old.shape[:2], bool)
                for r in rows:
                    view = gfx.upright(free[..., None], r["turn"])
                    for part in (r["clear"].split(";") if r["clear"] != "-" else []) + ([r["box"]] if r["box"] != "-" else []):
                        x, y, w, h = gfx.rect(part)
                        view[max(y - 6, 0):y + h + 6, max(x - 6, 0):x + w + 6] = False      # outline and glow
                with self.subTest(source, offset=offset):
                    np.testing.assert_array_equal(gfx.redraw(old, rows)[free], old[free])

    def test_cards_keep_their_art(self):
        jobs = {job[0]: job for kind, job in cardart.jobs(self.disc, set(CARDS.values())) if kind == "card"}
        for kind, name in CARDS.items():
            with self.subTest(kind):
                self.assertEqual(jobs[name][1]["type"], kind)
                (_, large), (_, small) = cardart.make_card(jobs[name])
                for size, before, after in ((1, jobs[name][2], large), (2, jobs[name][3], small)):
                    self.assertEqual(len(after), len(before))
                    a, b = (cardart.upright(gimw.read(x)[1], jobs[name][1]) for x in (before, after))
                    self.assertTrue((a != b).any())
                    top = cardart.LAYOUT[kind]["top"] - 30
                    np.testing.assert_array_equal(a[:int(top // size)], b[:int(top // size)])

    def test_save_pictures_are_redrawn_in_their_places(self):
        old, new = self.disc.file(gfx.SAVES), gfx.pngs(self.disc)[gfx.SAVES]
        places = gfx.frp(old)
        self.assertEqual((len(new), gfx.frp(new), set(places)), (len(old), places, set(gfx.SAVE_PLACES)))
        between = bytearray(old)
        for name, (at, size) in places.items():
            with self.subTest(name):
                a, b = (np.asarray(Image.open(io.BytesIO(v[at:at + size])).convert("RGB")) for v in (old, new))
                self.assertEqual(a.shape, b.shape)
                self.assertTrue((a != b).any())
                np.testing.assert_array_equal(a[len(a) * 4 // 5:], b[len(a) * 4 // 5:])       # the logo stands above
            between[at:at + size] = new[at:at + size]
        self.assertEqual(bytes(between), new)

    def test_hand_labels_stay_off_the_seam(self):
        """Each skin's counters are cut in two at x = 64, and the screen blends in the next column: a letter's outline there
        was a black line beside the other half's label."""
        found = 0
        for path in sorted(gfx.GFX.glob("skin*.tsv")):
            for source, offset, rows in gfx.group(path.stem):
                if not any(r["text"] == "Hand" for r in rows):
                    continue
                old = gimw.read(self.disc.read(gfx.path_of(source)), int(offset, 16))[1]
                more = abs(gfx.redraw(old, rows).astype(int) - old).max(2) > 24
                found += 1
                with self.subTest(path.stem):
                    self.assertFalse(more[108:148, 63:65].any())
        self.assertEqual(found, 12)

    def test_small_png_keeps_the_pixels(self):
        at, size = gfx.frp(self.disc.file(gfx.SAVES))["ICON3.PNG"]
        png = self.disc.file(gfx.SAVES)[at:at + size]
        a, b = (np.asarray(Image.open(io.BytesIO(v)).convert("RGB")) for v in (png, gfx.small_png(png, png, 1)))
        np.testing.assert_array_equal(a, b)


@unittest.skipUnless(disc.ISO.is_file(), "no ROM")
class Erase(unittest.TestCase):
    def test_letters_whose_halo_fills_the_band_are_gone(self):
        """The mask took in the whole band, and the guess gave the letters back, blurred."""
        d = disc.Disc()
        self.addCleanup(d.close)
        for name in ("FS_S03_049", "NS_W04_100"):
            path, at = next((p, at) for n, p, at, size in cardart.demos(d) if n == name and size == "512x512")
            old = gimw.read(d.read(path), at)[1]
            c = cardart.Canvas(old.copy(), *cardart.FULL)
            band = 88, 221.1, 256, 229.5
            cardart.erase(c, *band, False)
            before, after = (v[c.box(*band)][..., :3].astype(float).mean(2) for v in (old, c.a))
            ink = before < 70
            with self.subTest(name):
                self.assertGreater(ink.sum(), 500)
                self.assertGreater(after[ink].mean(), after[~ink].mean() - 12)


if __name__ == "__main__":
    unittest.main()
