"""textboxes.py: which box every string of script/ is drawn in, and whether the English fits (docs/re/text.md §Boxes).

    python -X utf8 tools/textboxes.py export OUT.tsv    # id, group, jp, en for the skill's boxes.py
    python -X utf8 tools/textboxes.py check             # the width gate: boxes.py, then every English text in pixels
    python -X utf8 tools/textboxes.py list              # one line per box: size, strings, longest Japanese

A group is one box of the screen. BOXES gives the game's own layout records it is drawn with (file, INFONAME); the
smallest of them counts. Texts reach a group by message id, as the scripts use them (tools/luacalls.py shows the calls).
NO_BOX are strings that are translated but never drawn through a layout; UNUSED are never shown, so not translated.
"""
import argparse
import collections
import functools
import re
import struct
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bfont  # noqa: E402
import bintbl  # noqa: E402
import boxinfo  # noqa: E402
import cardlint  # noqa: E402
import codec  # noqa: E402
import disc  # noqa: E402
import eboot  # noqa: E402
import extract  # noqa: E402
import insert  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BOX_ROWS = ROOT / "docs" / "boxes.tsv"
DEFAULT, STORY = "SYSTEM/FONTDEFAULT/FONTDEFAULT.PGF", "FONT/FONTSTORY2/FONTSTORY2.PGF"
FONT = {"FONTDEFAULT": DEFAULT, "FONTSTORY2": STORY}
LINE = 16
ICON = 16                      # an icon token's cell

BATTLE, SKIN = "BATTLEFIELD/BATTLEFIELDBASE/INTEGRATE.BXI", "BATTLESKIN/BATTLESKIN1/INTEGRATE.BXI"
MENU, CHALLENGE, SEPARATE, EDIT, SELECT, RESULT, STATUS, CONFIRM = (
    f"MENU/{n}/INTEGRATE.BXI" for n in ("LIMITEDMENU", "LIMITEDCHALLENGE", "LIMITEDSEPARATE", "DECKEDIT", "DECKSELECT",
                                        "ONEGAIRESULT", "FREEBATTLEEDITSTATUS", "FREEBATTLECONFIRM"))


class Box(NamedTuple):
    layouts: tuple             # (file, INFONAME) of each place the text is drawn
    width: int = 0             # less than the layout's width: another text shares the line, or the art is narrower
    cut: int = 0               # up to this many pixels are drawn, but one of the places cuts them at `width`: a warning


BOXES = {
    "menu.help": Box(((MENU, "LIMITEDMENU_SUBTEXT"),)),
    "menu.keys": Box(((MENU, "LIMITEDMENU_HELPTEXT"), (CHALLENGE, "LIMITEDC_HELPTEXT"),
                      (SEPARATE, "LIMITEDS_HELPTEXT")), 456),       # its left end is off the screen
    "menu.dialog": Box(((MENU, "LIMITEDS_DECISIONTEXT01"), (CHALLENGE, "LIMITEDC_DECISIONTEXT01"),
                        (SEPARATE, "LIMITEDS_DECISIONTEXT01"))),
    "menu.rival": Box(((CHALLENGE, "LIMITEDC_SUBTEXT"), (SEPARATE, "LIMITEDS_SUBTEXT"))),
    "setup.help": Box(((STATUS, "FBATTLE_SUBTEXT"),), 448),          # the bar ends before the box
    "setup.keys": Box(((SELECT, "HELPTEXT"), (EDIT, "HELPTEXT"))),
    "deck.popup": Box(((SELECT, "INFOMATIONTEXT"), (EDIT, "INFOMATIONTEXT")), 304),   # the script indents some lines
    "deck.box": Box(((SELECT, "BOXNAME"), (EDIT, "BOXNAME"))),
    "deck.name": Box(((SELECT, "SELECTDECKNAME"), (EDIT, "EDITDECKNAME"), (STATUS, "FBATTLE_DECKTEXT"),
                      (CONFIRM, "FBATTLE_CPUDECK_TEXT"), (BATTLE, "PAUSERIVALDECK"))),
    "deck.trial": Box(((SELECT, "SELECTDECKNAME"),), 120),           # drawn behind deck.prefix
    "deck.prefix": Box(((SELECT, "SELECTDECKNAME"),), 39),
    "deck.owner": Box(((SELECT, "SELECTDECKUSERNAME"),), 95),        # two strings in one box
    "deck.rule": Box(((SELECT, "SELECTDECKRULE1"), (EDIT, "EDITDECKRULE1")), 108),    # four plates in a row
    "deck.search": Box(((EDIT, "SEARCHTEXT1"),)),
    "deck.holder": Box(((EDIT, "LISTNAME1"),)),
    "deck.holder_help": Box(((EDIT, "INFOTEXT"),), 192),             # the frame ends before the box
    "card.name": Box(((SELECT, "CARDLISTCARDNAME1"), (SELECT, "EDITSELECTCARDNAME"), (SKIN, "SUBCARDNAME"),
                      (SKIN, "CARDABILITYCARDNAME1"), (BATTLE, "CARDINFONAME")),
                     213, 255),    # the battle side panel runs off the screen (20 Japanese names do); the others do not
    "card.trait": Box(((SELECT, "EDITSELECTCARDFEATURE1"), (SKIN, "SUBFEATURE1"), (BATTLE, "CARDINFOFEATURE1")),
                      88),         # the plate in the battle side panel
    "card.flavor": Box(((BATTLE, "CARDINFOFLAVOR"),), 484),          # the panel's edges fade out
    "card.flavor_cx": Box(((BATTLE, "CARDINFOFLAVORCX"),), 404),
    "card.rules": Box(((BATTLE, "CARDINFOTEXT"),)),
    "card.rules_cx": Box(((BATTLE, "CARDINFOTEXTCX"),)),
    "card.ability": Box(((SKIN, "CARDABILITYCARDTEXT1"),)),
    "battle.prompt": Box(((SKIN, "HELPTEXT"),), 480),
    "battle.key": Box(((SKIN, "HELPTEXT2"),), 96),
    "battle.question": Box(((BATTLE, "MESSAGEQUESTION"),)),
    "battle.choice": Box(((BATTLE, "MESSAGECHOICE1"),)),
    "battle.talk": Box(((BATTLE, "MESSAGETALKTEXT"),)),
    "battle.place": Box(((SKIN, "CARDABILITYCARDPLACE1"),)),
    "battle.pause": Box(((BATTLE, "PAUSETURNSIDE"), (BATTLE, "PAUSEPHASE"))),
    "result.keys": Box(((RESULT, "HELPTEXT"),), 456),
    "result.prize": Box(((RESULT, "PRIZE_TEXT01"),)),
    "result.gain": Box(((RESULT, "PRIZE_TEXT02"),), 160),        # one of three pieces of a line with two amounts
}

NO_BOX = {
    "system dialog": "drawn by the console's own dialogs (save, load, message, keyboard) in its own font",
    "compared": "compared with card names and traits, not drawn",
}
UNUSED = {
    "never asked for": "no reachable script and no code shows this message",
    # Limited mode is battle rules 6-8: no partner, no requests (rule 2), no confirm screen (rules 4 and 5).
    "main game": "only main-game screens show it",
    "network": "only the network screens show it, which only the main game opens",
}

# Message ids -> group. The first match counts.
MESSAGES = [
    ("battlefield", "1-29 31-36 58-61", "battle.prompt"),
    ("battlefield", "30 47-57 192", "battle.key"),
    ("battlefield", "355 384-385", "battle.talk"),
    ("battlefield", "358", "main game"),       # set in every battle, but the limited modes never open its window
    ("battlefield", "118-128", "battle.place"),
    ("battlefield", "129-132 359-367", "battle.pause"),
    ("battle_result", "966", "result.keys"),
    ("battle_result", "967", "result.prize"),
    ("battle_result", "968-970", "result.gain"),
    ("datainstall", "0-9999", "system dialog"),
    ("system_utility", "0-9999", "system dialog"),
    ("limited_menu", "782-785", "menu.help"),
    ("limited_menu", "802", "menu.keys"),
    ("limited_menu", "1073 1087-1089", "menu.dialog"),
    ("limited_challenge limited_separate", "803-818 824", "menu.rival"),
    ("limited_challenge limited_separate", "819 823 825 829", "menu.keys"),
    ("limited_challenge limited_separate", "820-822 826-828", "menu.dialog"),
    ("deckedit deckselect", "260-264 349 433-434 445 479 869", "setup.keys"),
    ("deckedit deckselect", "265-275 348 350 431-432 1090", "deck.popup"),
    ("deckedit deckselect", "276-282 389-429 440-443 832-848 940", "main game"),
    ("deckedit deckselect", "342", "deck.box"),
    ("deckedit deckselect", "343-344", "deck.name"),
    ("deckedit deckselect", "1091", "deck.prefix"),
    ("deckedit deckselect", "345-347 430", "deck.rule"),
    ("deckedit deckselect", "351-352", "system dialog"),
    ("deckedit deckselect", "480-482 831", "setup.help"),
    ("deckedit deckselect", "654-665", "deck.search"),
    ("deckedit deckselect", "849-868 870 909-911 926-927 933-941", "network"),
    ("deckedit deckselect", "1092-1093", "deck.owner"),
    ("deckselect", "0-9999", "never asked for"),
    ("network_menu network_trade", "0-9999", "network"),
]


def numbers(text):
    out = set()
    for part in text.split():
        a, _, b = part.partition("-")
        out.update(range(int(a), int(b or a) + 1))
    return out


@functools.lru_cache(None)
def message_ids():
    """{"bin:table:index" id of a string: its message ids}. Messages with the same Japanese share one string."""
    d, out = disc.Disc(), {}
    for name, paths in extract.BINS.items():
        for t, (strings, records) in enumerate(bintbl.load(d.read(paths[0]))):
            words = [int.from_bytes(records[k:k + 4], "little") for k in range(0, len(records) // 4 * 4, 4)]
            for _, _, field, values, at in bintbl.fields(strings, records):
                if field == b"MESSAGE" and len(values) == 2:
                    string = f"bin:{name}:{t}:{words[at[1] // 4] - len(bintbl.BUILTIN)}"
                    out.setdefault(string, []).append(values[0])
    d.close()
    return out


def message_groups(name, entry, ids):
    """The boxes of every message this string is; an UNUSED or NO_BOX reason only when no message has a box."""
    groups = list(dict.fromkeys(message_group(name, entry, n) for n in ids[entry["id"]]))
    return [g for g in groups if g in BOXES] or groups[:1]


def message_group(name, entry, number):
    for files, wanted, group in MESSAGES:
        if name in files.split() and number in numbers(wanted):
            return group
    if name == "battlefield":                  # tables 274 and 277: a question and its two answers
        return "battle.choice" if re.match("はい|いいえ|山札の[上下]に|控え室に置く$|[２３]枚の|.手?の舞台|自分の舞台",
                                           entry["jp"]) else "battle.question"
    raise ValueError(f"{entry['id']}: message {number} of {name} has no box in MESSAGES")


def eboot_group(entry):
    at = int(entry["id"][3:], 16)
    if at < 0x109E00:
        return "system dialog"                 # data install errors
    if at < 0x10A688:
        return "main game"                     # the partner's requests
    if at >= 0x13E7C0 or 0x13E130 <= at < 0x13E1D0:
        return "compared"
    if 0x13D000 <= at < 0x13E000:
        return "main game"
    raise ValueError(f"{entry['id']}: no box known")


def groups_of(name, entry, ids, climax):
    """The boxes (or one NO_BOX / UNUSED reason) of an entry of script/<name>.json."""
    box = entry["box"]
    if box == "card.flavor":
        kinds = {c in climax for c in entry.get("cards", "").split()}
        return [g for g, k in (("card.flavor", False), ("card.flavor_cx", True)) if k in kinds] or ["card.flavor"]
    if box in BOXES:
        return [box]
    if box == extract.CHECK_BOX:
        return ["compared"]
    if box == "sfo":
        return ["system dialog"]
    if box == "lua":
        if entry["jp"].startswith("追加"):
            return ["card.rules"]
        return ["card.name" if entry["jp"].startswith("－") else "compared"]     # the result screen's "no card"
    if box == "eboot.ui":
        return [eboot_group(entry)]
    table = box.split(".")[0]
    if table == "deck":
        return ["deck.trial" if entry["jp"].endswith("トライアル") else "deck.name"]
    if table == "supply":
        if box != "supply.0":
            return ["main game"]               # play mats, skins, sleeves, voices: listed in the main game's rooms only
        return ["deck.holder_help" if "§" in entry["jp"] or entry["jp"].startswith("作成した") else "deck.holder"]
    return message_groups(table, entry, ids)


def card_texts(elf, docs, key):
    """[(card id, is climax, its abilities joined as the detail screen shows them)]"""
    texts = {n: e[key] for e in docs["eboot_abilities"]["entries"] for n in e["records"]}
    for k in range(eboot.CARD_COUNT):
        at = eboot.CARDS + eboot.CARD_SIZE * k
        numbers_ = struct.unpack_from("<4h", elf.data, elf.offset(at) + 0x2C)
        parts = [texts.get(n, "") for n in numbers_ if n > 0]
        name = elf.raw(elf.words[at]).decode("ascii")
        yield name, elf.raw(elf.words[at + 16]) == b"CX", "\n".join(parts) if all(parts) else ""


@functools.lru_cache(None)
def memory():
    d = disc.Disc()
    try:
        return eboot.Elf(d.eboot())
    finally:
        d.close()


def rows(docs, unboxed=False):
    """[(id, group, jp, en)] of every string that has a box, one per box; with unboxed, the NO_BOX and UNUSED too."""
    elf, ids, out = memory(), message_ids(), []
    climax = {name for name, cx, _ in card_texts(elf, docs, "jp") if cx}
    for file, doc in docs.items():
        for e in doc["entries"]:
            for n, group in enumerate(groups_of(file.removeprefix("bin_"), e, ids, climax)):
                if group in BOXES or unboxed:
                    out.append((e["id"] + (f"#{n + 1}" if n else ""), group, e["jp"], e["en"]))
    for (card, cx, jp), (_, _, en) in zip(card_texts(elf, docs, "jp"), card_texts(elf, docs, "en")):
        if jp:
            out.append((f"card:{card}", "card.rules_cx" if cx else "card.rules", jp, en))
    return out


# ---- geometry and widths ----
class Shape(NamedTuple):
    width: int
    lines: int
    wrap: bool
    font: str           # the widest of `fonts`, which the text is measured with
    fonts: tuple        # every font one of the group's boxes draws it with


@functools.lru_cache(None)
def shapes():
    """{group: Shape} from the game's layout records."""
    d, out, files = disc.Disc(), {}, {}
    for group, box in BOXES.items():
        found = []
        for path, name in box.layouts:
            if path not in files:
                files[path] = {boxinfo.value(r["INFONAME"][0]): r for _, r in boxinfo.infos(d.read(path))}
            r = files[path][name]
            font = FONT[boxinfo.value(r["GLYPHNAME"][0])] if "GLYPHNAME" in r else DEFAULT
            found.append(Shape(r["WIDTH"][0], r["HEIGHT"][0] // LINE, "TURNDOWN" in r, font, (font,)))
        if len({s.wrap for s in found}) > 1:
            raise ValueError(f"{group}: some of its layouts wrap and some do not")
        width = min(s.width for s in found)
        # the default font is the wider of the two
        font = DEFAULT if any(s.font == DEFAULT for s in found) else STORY
        # a glyph that ends on the box's last pixel is already refused
        out[group] = Shape(min(width - 1, box.width or width), min(s.lines for s in found), found[0].wrap, font,
                           tuple(sorted({s.font for s in found})))
    d.close()
    return out


@functools.lru_cache(None)
def widths(font):
    d = disc.Disc()
    try:
        return bfont.widths(bfont.latin(d.read(font), bfont.FACES[font]))
    finally:
        d.close()


def units(text):
    """[(what, is an icon)] of one line."""
    for k, part in enumerate(codec.TOKEN.split(text)):
        if k % 2:
            yield f"[{part}]", True
        else:
            for c in part:
                yield c, False


def pixels(line, font):
    w = widths(font)
    return sum(ICON if icon else w.get(c, ICON) for c, icon in units(line))


def layout(text, shape):
    """The lines as the game draws them: broken at newlines and "§", and between words where the box wraps."""
    out = []
    for para in re.split("[\n§＃]", text):
        if not shape.wrap:
            out.append(para)
            continue
        line = ""
        for word in re.findall(r"[^ ]+ *| +", para):
            if line and pixels(line + word.rstrip(" "), shape.font) > shape.width:
                out.append(line.rstrip(" "))
                line = ""
            line += word
        out.append(line)
    return out


def misfits(id_, group, text):
    """What is wrong with an English text in its box."""
    s = shapes()[group]
    text = cardlint.fitted(text)
    lines = layout(text, s)
    most = max(s.width, BOXES[group].cut)
    out = [f"{id_} {group}: {pixels(x, s.font)} px, box {most}: {x}" for x in lines if pixels(x, s.font) > most]
    for font in s.fonts:         # drawn as a 15 px box each: a name of them overran its picture and crashed the battle
        gone = sorted({c for x in lines for c, icon in units(x) if not icon and c not in widths(font)})
        if gone:
            out.append(f"{id_} {group}: {Path(font).stem} has no {''.join(gone)!r}")
    room = 3 if group == "menu.dialog" else s.lines          # three boxes of one line each
    if len(lines) > room:
        out.append(f"{id_} {group}: {len(lines)} lines, box holds {room}: {text[:60]!r}")
    return out


# ---- marker build ----
FILLER = "The quick brown fox jumps over the lazy dog while seven wizards mix big potions. "
END = "|"


def tags(docs):
    """{entry id: tag}: a letter per file, then the entry's number in it. Entries with the same Japanese under one `dup`
    share the first one's tag, as they must share their English."""
    out, shared = {}, {}
    for letter, (_, doc) in zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", sorted(docs.items())):
        for n, e in enumerate(doc["entries"]):
            tag = f"{letter}{n}"
            out[e["id"]] = shared.setdefault(e["dup"], tag) if "dup" in e else tag
    return out


def filled(head, shape):
    """`head` and filler up to the last pixel that fits, ending in "|"."""
    line, k = head + " ", 0
    while pixels(line + FILLER[k % len(FILLER)] + END, shape.font) <= shape.width:
        line += FILLER[k % len(FILLER)]
        k += 1
    return line + END


def filled_wrapping(head, shape, lines):
    """Words that fill `lines` lines of a box that wraps, ending in "|" on the last."""
    text, words, k = head, FILLER.split(), 0
    while len(layout(f"{text} {words[k % len(words)]} {END}", shape)) <= lines:
        text += " " + words[k % len(words)]
        k += 1
    return f"{text} {END}"


def marker(entry, tag, group):
    """The text that shows which string this is and, by its "|", that the box holds as much as BOXES says."""
    jp = entry["jp"]
    icons = "".join(f"[{t}]" for t in codec.TOKEN.findall(jp))
    if group not in BOXES:
        return "".join(p if p in ("\n", "§", "＃") else (f"[{p}]" if k % 2 else f"{tag} text" if p.strip("　 ") else p)
                       for k, p in enumerate(re.split(r"\[([0-9a-f]{4})\]", jp)))
    shape = shapes()[group]
    if group == "card.ability":                # five lines, as the choice list holds; the detail screen joins up to four
        head = codec.TOKEN.match(jp)
        return filled_wrapping((head.group() + " " if head else "") + tag, shape._replace(width=480), shape.lines)
    if shape.wrap:
        return filled_wrapping(tag, shape, shape.lines)
    if icons:                                  # key help: the icons, each with a piece of the room
        parts = [p for p in codec.TOKEN.findall(jp)]
        room = shape._replace(width=shape.width // len(parts) - ICON)
        return "".join(f"[{p}]" + filled(tag, room) for p in parts)
    if group in ("deck.box", "battle.pause"):  # the game puts a number or another string behind these
        shape = shape._replace(width=shape.width // 2)
    count = len(re.split("[\n§＃]", jp))
    codes = [*re.findall("[\n§＃]", jp), ""]
    indent = [re.match("　*", p).group() for p in re.split("[\n§＃]", jp)]
    return "".join(filled(indent[k] + (tag if k == 0 else f"{k + 1}:"), shape) + codes[k] for k in range(count))


def markers(docs, only=True):
    """{id: marker text} of every entry, or of the files named in `only` (to bisect a build that hangs)."""
    group = {}                                 # the narrowest box of a string that has several
    for id_, g, _, _ in rows(docs, unboxed=True):
        id_ = id_.split("#")[0]
        if id_ not in group or g in BOXES and shapes()[g].width < shapes()[group[id_]].width:
            group[id_] = g
    names = tags(docs)
    return {e["id"]: marker(e, names[e["id"]], group[e["id"]]) for name, doc in docs.items() for e in doc["entries"]
            if only is True or name in only}


def export(path, docs):
    flat = [[c.replace("§", "\\n").replace("＃", "\\n").replace("\n", "\\n") for c in r] for r in rows(docs)]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join("\t".join(r) + "\n" for r in flat), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("export", "check", "list"))
    ap.add_argument("out", nargs="?", type=Path)
    a = ap.parse_args()
    docs = insert.load()
    if a.cmd == "export":
        return export(a.out, docs)
    table = rows(docs, unboxed=True)
    if a.cmd == "list":
        count, longest = collections.Counter(), {}
        for _, group, jp, _ in table:
            count[group] += 1
            longest[group] = max(longest.get(group, ""), jp, key=len)
        for group in [*BOXES, *NO_BOX, *UNUSED]:
            s = shapes().get(group)
            size = f"{s.width}x{s.lines}{' wraps' if s.wrap else ''} {s.font[-8:-4]}" if s else "-"
            print(f"{group}\t{size}\t{count[group]}\t{longest.get(group, '')[:50]!r}")
        return 0
    text = ROOT / "work" / "boxes" / "text.tsv"
    export(text, docs)
    code = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "tools/skill.py"), "boxes.py", str(text),
                           str(BOX_ROWS), "--root", str(ROOT)], cwd=ROOT).returncode
    want = {g: str(s.width) for g, s in shapes().items()}
    have = {r[0]: r[2] for r in (x.split("\t") for x in BOX_ROWS.read_text(encoding="utf-8").splitlines())
            if r[0] and not r[0].startswith("#")}
    bad = [f"{g}: docs/boxes.tsv says {have.get(g)} px, the layout {w}" for g, w in want.items() if have.get(g) != w]
    bad += [p for id_, group, _, en in table if en and group in BOXES for p in misfits(id_, group, en)]
    def drawn(group, en):           # as the game draws it: names of cardlint.CONDENSED are in the narrow letters
        return pixels(cardlint.fitted(en), shapes()[group].font)
    cut = [f"warning: {id_} {group}: {drawn(group, en)} px, one place shows {shapes()[group].width}: {en}"
           for id_, group, _, en in table if en and group in BOXES and BOXES[group].cut
           and drawn(group, en) > shapes()[group].width]
    print("\n".join(cut + bad + [f"pixels: {len(bad)} problems, {len(cut)} warnings"]))
    return 1 if bad or code else 0


if __name__ == "__main__":
    sys.exit(main())
