"""cardlint.py: what the card effects need from the English (docs/re/text.md §EBOOT). Used by tools/batches.py.

The game compares names and traits as strings, so the English must match in the same places as the Japanese:
  - entries that share a `dup` have one English;
  - a card name holds the English of a searched name exactly when the Japanese name holds the Japanese one. An English
    name that holds one by accident ("Maid" and Mai) needs no rewording: guard() swaps a vowel of it for a halfwidth
    kana that the build's fonts draw as the same vowel, so the search misses it;
  - two different names, or two different traits, never become the same English;
  - rules text holds the keywords ASSIST, RECOLLECTION, EXPERIENCE exactly when the Japanese has them;
  - traits 《X》 and card names 「X」 in rules text are spelled as on the cards."""
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bfont  # noqa: E402

WAIVERS = Path(__file__).resolve().parents[1] / "script" / "match_ok.tsv"
KEYWORDS = {"応援": "ASSIST", "記憶": "RECOLLECTION", "経験": "EXPERIENCE", "アンコール": "ENCORE", "集中": "BRAINSTORM",
            "絆／": "BOND/", "チェンジ": "CHANGE", "アラーム": "ALARM", "助太刀": "BACKUP"}
# 愛 is a trait (Love) and, in these scripts, a character (Ai) searched in card names
AS_NAME = {"愛": ("Ai", {f"LUA/CARDEFFECT/TEXTEFFECT/TEXTEFFECT{n}.LUA" for n in ("0440", "0442", "0445", "0449", "0457")})}
# English wider than its box, stored in the condensed letters of bfont: {text: a name in it that card effects search, which
# keeps the normal letters so that the search still finds it}
CONDENSED = {**dict.fromkeys(("Student Council", "Shrine Maiden", "Phantom Thief", "Women's Attire", "Brigade Chief"), ""),   # traits
             **dict.fromkeys(("Guardian Knight & Beast, Shamal & Zafira", "Beach Volleyball, Mikuru & Tsuruya-san",
                              "“Control Mind” Will of the Book of Darkness", "Home Economics Club Head A-chan-sempai",
                              "Time Variants, Mikuru & Mikuru (Adult)"), ""),
             "Ranka's Older Brother by Blood, Brera": "Ranka",
             "One of the Class's Three Idiots, Toma": "Toma",
             "Heroic Spirit of Wrought Iron, Archer": "Archer",
             **dict.fromkeys(("Mystic Eyes Rider & Sakura", "Hyperspace Prez Nagato", "Gemcraft, Iron Heroic Spirit",
                              "Go First, Win! Super Deck"), "")}                                             # decks
NOT_NAMES = {"なし", "☆射", "☆戻", "溜", "拾", "引", "宝", "元気", *KEYWORDS}
TRAIT = re.compile("《([^》]*)》")
NAME = re.compile("「([^」]*)」")


def fitted(en):
    """The text in the letters the build stores it in."""
    if en not in CONDENSED:
        return en
    keep = CONDENSED[en]
    return keep.join(bfont.condense(part) for part in en.split(keep)) if keep else bfont.condense(en)


class Cards:
    """The names, traits and searched terms of script/, with the English they have so far."""

    def __init__(self, entries):
        self.names, self.traits, self.terms, self.dups = {}, {}, {}, defaultdict(set)
        entries = list(entries)
        for e in entries:
            if e["box"] == "card.name":
                self.names[e["jp"]] = e.get("en", "")
            elif e["box"] == "card.trait":
                self.traits[e["jp"]] = e.get("en", "")
            if e.get("dup") and e.get("en"):
                self.dups[e["dup"]].add(e["en"])
        for e in entries:
            jp = e["jp"]
            if "note" in e and jp not in NOT_NAMES and jp not in self.traits:
                self.terms[jp] = e.get("en", "") or self.names.get(jp, "")
        self.terms.update({jp: en for jp, (en, _) in AS_NAME.items()})
        self.any = {**self.terms, **self.names}
        self.waived = set()
        if WAIVERS.exists():
            for line in WAIVERS.read_text(encoding="utf-8").splitlines():
                if line and not line.startswith("#"):
                    term, name, reason = line.split("\t")
                    assert reason
                    self.waived.add((term, name))

    def used(self, jp):
        """[(Japanese, English)] of the traits and names a text mentions, for the translator's terms file."""
        out = {f"《{t}》": f"《{self.traits[t]}》" for t in TRAIT.findall(jp) if self.traits.get(t)}
        out.update({f"「{n}」": f'"{self.any[n]}"' for n in NAME.findall(jp) if self.any.get(n)})
        return out

    def name_problems(self, jp, en, strict):
        """`strict` also fails a missing one-kanji term, which is often just part of another word (愛する, 舞い降りる)."""
        out = []
        for t, t_en in self.terms.items():
            if not t_en or t == jp:
                continue
            if t in jp and t_en not in en and (strict or len(t) > 1) and (t, jp) not in self.waived:
                out.append(f"card effects look for {t} in names: the English needs {t_en!r}")
        return out

    def guard(self, jp, en):
        """The name as the build stores it: searched names it holds only by accident no longer match."""
        en = fitted(en)
        for t, t_en in self.terms.items():
            if t_en and t not in jp and t_en in en:
                at = next(k for k, c in enumerate(t_en) if c in bfont.TWINS)
                en = en.replace(t_en, t_en[:at] + bfont.TWINS[t_en[at]] + t_en[at + 1:])
        return en

    def problems(self, entry, en, strict=False):
        jp, box, out = entry["jp"], entry["box"], []
        if box == "card.name":
            out += self.name_problems(jp, en, strict)
        if box == "card.ability":
            bare = re.sub("(?<!／)「[^」]*」|アンコールステップ", "", jp)        # not a card's name, not the encore step
            for j, k in KEYWORDS.items():
                if (j in bare) != (k in en):
                    out.append(f"keyword {j} -> {k}: " + ("missing" if j in jp else "not in the Japanese"))
            if re.search("[０-９Ｘ＋－：／（）]", en):
                out.append("full-width characters")
        for j, e in self.used(jp).items():
            if box not in ("card.name", "card.trait") and e not in en and (box == "card.ability" or j[0] == "《"):
                out.append(f"{j} -> {e}")
        return out

    def whole(self):
        """Problems between entries."""
        out = [f"{d}: different English for the same Japanese: {sorted(v)}" for d, v in self.dups.items() if len(v) > 1]
        for what, table in (("names", self.names), ("traits", self.traits)):
            back = defaultdict(list)
            for jp, en in table.items():
                if en:
                    back[en].append(jp)
            out += [f"{what} {' / '.join(j)} are both {en!r}" for en, j in back.items() if len(j) > 1]
        stored = {t: self.guard(t, en) for t, en in self.terms.items() if en}
        for jp, en in self.names.items():
            name = self.guard(jp, en)
            out += [f"stored name {jp} {en!r}: {'misses' if t in jp else 'matches'} the search for {t} {t_en!r}"
                    for t, t_en in stored.items() if en and (t in jp) != (t_en in name) and not
                    (t in jp and (len(t) == 1 or (t, jp) in self.waived))]        # name_problems has the missing ones
        return out
