"""drawlog.py: which texts of script/ the game has on screen, read from its RAM (PPSSPP has no draw hooks).

Every text object keeps its text as NUL-ended UTF-16 (cp932 decoded, § as a line feed; docs/re/text.md §Text objects). The
scripts' strings are cp932, so a UTF-16 copy only exists once the game has given the text to a box.

    log = Drawlog()                      # the English of script/ as the build stores it
    ids, japanese = log.read(ram)        # ram: bytes of user RAM from an even address

A short text ("OK") must fill a line of its box; a long one may stand between others. `japanese` holds the drawn texts with
kana or kanji left in them. write_strings() and log lines "TEXT <hex>" are the input of the skill's textcover.py.
"""
import re
import sys
import zlib
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import codec  # noqa: E402
import insert  # noqa: E402

BASE, SIZE = 0x08B00000, 4 << 20        # the heap that holds every text object (measured: 0x08B48000-0x08DE4000)
ICONS = "".join(bytes((0xEA, b)).decode("cp932") for b in range(0x40, 0x9F) if b != 0x7F)
COLORS = "鹽鸛"
EDGE = f"[\n{COLORS}{ICONS}]"
SHORT = 12
LOST = "\ue000"
KANA = re.compile("[\u3041-\u3096\u30a1-\u30fa]")
KANJI = re.compile("[\u4e00-\u9fff]")


def number(id_):
    return zlib.crc32(id_.encode())


def shown(text):
    """A stored text as it stands in a text object."""
    return codec.encode(text).decode("cp932").replace("§", "\n").replace("\\n", "\n")


def runs(ram):
    """Every NUL-ended run of two or more text characters in RAM."""
    u = np.frombuffer(ram, "<u2")
    ok = ((u >= 0x20) & (u < 0x7F)) | (u == 10) | ((u >= 0x2010) & (u < 0x2700)) | ((u >= 0x3000) & (u < 0x3100))
    ok |= ((u >= 0x4E00) & (u < 0xA000)) | ((u >= 0xFF00) & (u < 0xFFF0)) | (u == 0xD7) | (u == 0xE9)
    edge = np.flatnonzero(np.diff(np.concatenate(([0], ok.view(np.int8), [0]))))
    start, end = edge[::2], edge[1::2]
    keep = (end - start >= 2) & (end < len(u))
    start, end = start[keep], end[keep]
    keep = u[end] == 0
    out = set()
    for a, b in zip(start[keep], end[keep]):
        t = u[a:b].tobytes().decode("utf-16-le")
        latin = sum(c.isascii() for c in t)
        if latin * 2 >= len(t) or KANA.search(t) or any(c in ICONS + COLORS for c in t):
            # the text is drawn into a picture once and its object freed: a pointer then stands on its first two letters
            out.add(LOST + t if a and 0x880 <= u[a - 1] < 0xA00 else t)
    return out


class Drawlog:
    def __init__(self):
        docs = insert.load()
        self.texts = {i: shown(t).strip("\n") for i, t in insert.english(docs).items()}
        self.by_text = {}
        for i, t in self.texts.items():
            self.by_text.setdefault(t, []).append(i)
        self.patterns = {}
        self.tails = {}                 # first line of a text without its lost letters -> texts
        for t in self.by_text:
            for tail in tails(t):
                if len(tail) >= 4:
                    self.tails.setdefault(tail.split("\n")[0], []).append(t)

    def pattern(self, text):
        if text not in self.patterns:
            left, right = (EDGE, EDGE) if len(text) < SHORT else (f"(?:{EDGE}| )", f"(?:{EDGE}| )")
            # a value may follow a label ("Turn 3"), a prefix ("Temp: ") may stand before a name
            self.patterns[text] = re.compile(f"(?:^|: |(?<={left})){re.escape(text)}(?:$| ?[0-9]+$|(?={right}))", re.M)
        return self.patterns[text]

    def read(self, ram):
        found = runs(ram)
        blob = "\0".join(found)
        ids = set()
        for text, owners in self.by_text.items():
            if text and text in blob and any(self.pattern(text).search(t) for t in found if text in t):
                ids.update(owners)
        for run in found:
            if run.startswith(LOST):
                rest = run[len(LOST):]
                for text in self.tails.get(rest.split("\n")[0], ()):
                    # the first line is this text's: the whole text must be there, and nothing but more lines behind it
                    if any(rest == tail or rest.startswith(tail + "\n") for tail in tails(text)):
                        ids.update(self.by_text[text])
        return ids, sorted(t.removeprefix(LOST) for t in found if is_japanese(t))


def tails(text):
    """What is left of a freed text, with and without a color code in front."""
    return text[2:], text[1:]


def is_japanese(text):
    """Text with Japanese to read in it: at least three kana and mostly Japanese. RAM noise rarely has that."""
    plain = "".join(c for c in text if c not in ICONS + COLORS + LOST)
    return len(KANA.findall(plain)) >= 3 and len(KANA.findall(plain)) + len(KANJI.findall(plain)) > len(plain) // 2


def write_strings(path, texts):
    Path(path).write_text("".join(f"{i}\t{number(i):x}\n" for i in texts), encoding="utf-8", newline="\n")
