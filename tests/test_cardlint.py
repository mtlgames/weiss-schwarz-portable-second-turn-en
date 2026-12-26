"""The rules that keep the card effects finding their cards (tools/cardlint.py), on small made-up cards."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import cardlint  # noqa: E402


def name(jp, en, **more):
    return {"jp": jp, "en": en, "box": "card.name", **more}


def cards(*names):
    terms = [{"jp": jp, "en": en, "box": "lua", "note": "compared", "dup": "term:" + jp}
             for jp, en in (("舞", "Mai"), ("凛", "Rin"), ("フェイト", "Fate"))]
    trait = {"jp": "魔法", "en": "Magic", "box": "card.trait"}
    return cardlint.Cards([*names, *terms, trait])


class CardLint(unittest.TestCase):
    def test_guard_hides_accidental_matches_only(self):
        c = cards()
        hidden = c.guard("メイド服の凛", "Rin in a Maid Outfit")
        self.assertIn("Rin", hidden)
        self.assertNotIn("Mai", hidden)
        self.assertEqual(len(hidden), len("Rin in a Maid Outfit"))
        self.assertNotIn("Rin", c.guard("ワンダーリング", "Wonder Ring"))
        self.assertEqual(c.guard("舞", "Mai"), "Mai")

    def test_missing_searched_name(self):
        c = cards()
        self.assertTrue(c.problems(name("雷光 フェイト", ""), "Lightning Flash"))
        self.assertFalse(c.problems(name("雷光 フェイト", ""), "Lightning Flash, Fate"))
        self.assertFalse(c.problems(name("雪に舞う", ""), "Dancing in the Snow"))              # one kanji: only the full check
        self.assertTrue(c.name_problems("雪に舞う", "Dancing in the Snow", strict=True))

    def test_rules_text(self):
        c = cards(name("“強敵”凛", "“Great Rival” Rin"))
        e = {"jp": "[ea41] 応援 《魔法》のキャラ「“強敵”凛」", "box": "card.ability"}
        self.assertFalse(c.problems(e, '[ea41] ASSIST 《Magic》 characters "“Great Rival” Rin"'))
        self.assertTrue(c.problems(e, '[ea41] 《Magic》 characters "“Great Rival” Rin"'))
        self.assertTrue(c.problems(e, '[ea41] ASSIST 《Wizard》 characters "“Great Rival” Rin"'))
        self.assertTrue(c.problems(e, '[ea41] ASSIST 《Magic》 characters "Rin"'))

    def test_whole(self):
        self.assertTrue(cards(name("凛A", "Rin"), name("凛B", "Rin")).whole())
        self.assertFalse(cards(name("凛A", "Rin A"), name("メイド", "Maid")).whole())


if __name__ == "__main__":
    unittest.main()
