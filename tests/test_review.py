"""The review gate (tools/review.py): changed and new texts need a review, findings stay open until settled."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import review  # noqa: E402


def text(jp, en):
    return review.digest(jp, en), en, jp, en


class Review(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)
        for name, value in (("OUT", self.out), ("LEDGER", self.out / "reviewed.tsv"), ("RULED", self.out / "ruled.tsv")):
            patch = mock.patch.object(review, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.subjects = {"a": text("猫", "Cat"), "b": text("犬", "Dog"), "copy": text("犬", "Dog")}

    def write(self, name, *rows):
        (self.out / name).write_text("".join("\t".join(r) + "\n" for r in rows), encoding="utf-8")

    def reviewed(self, *ids):
        self.write("reviewed.tsv", *((self.subjects[i][0], i, "r001") for i in ids))

    def test_missing_and_changed_texts(self):
        self.assertEqual(review.unreviewed(self.subjects), ["a", "b"])              # one review for the same pair
        self.reviewed("a", "b")
        self.assertEqual(review.unreviewed(self.subjects), ["a", "b"])              # no record of the review itself
        self.write("r001.tsv")
        self.assertEqual(review.unreviewed(self.subjects), [])
        self.subjects["copy"] = text("犬", "Hound")
        self.assertEqual(review.unreviewed(self.subjects), ["copy"])

    def test_finding_is_open_until_changed_or_ruled(self):
        self.write("r001.tsv", ("Important", "a", "wrong", "Tomcat", "Cat"), ("Minor", "b", "dull", "Hound", "Hound"))
        self.assertEqual([f[2] for f in review.findings(self.subjects)], ["a"])     # b's English is another by now
        self.write("ruled.tsv", ("a", self.subjects["a"][0], "too long"))
        self.assertEqual(list(review.findings(self.subjects)), [])
        self.subjects["a"] = text("雄猫", "Cat")                                     # the ruling was for the old pair
        self.assertEqual([f[2] for f in review.findings(self.subjects)], ["a"])

    def test_every_picture_and_logo_is_a_subject(self):
        found = review.pictures()
        drawn = {f"{s} {o}" for g in review.gfx.groups() for s, o, _ in review.gfx.group(g)}
        import cardart
        signs = {n for n in found if n.startswith("SIGN ")}
        self.assertEqual(set(found) - signs, drawn | {f"LOGO {n}" for n in review.logo_rows()})
        self.assertEqual(signs, {f"SIGN {n}" for n in cardart.SIGNS})
        self.assertLessEqual({"SIGN MK_S11_104", "SIGN NA_W12_050", "SIGN SY_W08_050"}, signs)      # the survey's

    def test_new_text_on_an_example_card_needs_a_review(self):
        """The rules box of a card grows with its text and may cover the sign or the logo beside it."""
        import cardart
        load = cardart.load
        before = review.pictures()

        def other(d):
            cards = load(d)
            cards["NA_W12_050"]["name"] = "Get Well Soon!"
            return cards
        with mock.patch.object(cardart, "load", other):
            after = review.pictures()
            with mock.patch.object(cardart, "cached", lambda kind, job: getattr(cardart, f"make_{kind}")(job)):
                fresh = review.draw_hashes(["SIGN NA_W12_050"])
        self.assertEqual(after["SIGN NA_W12_050"][0], fresh["SIGN NA_W12_050"])
        self.assertEqual({k for k in after if after[k] != before[k]}, {"SIGN NA_W12_050"})

    def test_a_picture_drawn_differently_needs_a_review(self):
        id_, redraw = "{} {}".format(*review.gfx.group("titles")[0][:2]), review.gfx.redraw

        def other(old, rows, *rest):
            new = redraw(old, rows, *rest)
            new[0, 0] ^= 1
            return new
        before = review.draw_hashes([id_])
        self.assertEqual(review.draw_hashes([id_]), before)
        with mock.patch.object(review.gfx, "redraw", other):                        # the same table, other code
            self.assertNotEqual(review.draw_hashes([id_]), before)


if __name__ == "__main__":
    unittest.main()
