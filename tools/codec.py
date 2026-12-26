"""codec.py: the game's text encoding, cp932 with button icons in place of rare kanji.

decode(bytes) -> str, encode(str) -> bytes, with encode(decode(b)) == b. A button icon (0xEA40-0xEA9E: the last,
unused kanji of JIS level 2, redrawn in the game's fonts as PSP buttons and ability icons) and any byte pair cp932
would not give back becomes a token "[ea54]"; translators keep tokens as they are."""
import re

ICONS = range(0xEA40, 0xEA9F)
TOKEN = re.compile(r"\[([0-9a-f]{4})\]")
# Kana, kanji, fullwidth forms and CJK punctuation. Not U+3000 (a space) and not "§" (the line break).
JAPANESE = re.compile("[、-ヿ㐀-鿿！-～…‥]")


def decode(data):
    out, i = [], 0
    while i < len(data):
        b = data[i]
        n = 2 if 0x81 <= b <= 0x9F or 0xE0 <= b <= 0xFC else 1
        unit = data[i:i + n]
        c = unit.decode("cp932")
        if n == 2 and (int.from_bytes(unit, "big") in ICONS or c.encode("cp932") != unit):
            out.append(f"[{unit.hex()}]")
        elif c in "[]":
            raise ValueError(f"a literal bracket would read as a token: {data!r}")
        elif c.encode("cp932") != unit:
            raise ValueError(f"byte {unit.hex()} does not round-trip: {data!r}")
        else:
            out.append(c)
        i += n
    return "".join(out)


def encode(text):
    parts = TOKEN.split(text)
    return b"".join(bytes.fromhex(p) if k % 2 else p.encode("cp932") for k, p in enumerate(parts))


def japanese(text):
    """True when the text holds something to translate: not only icons, blanks, ASCII and the page code "＃"."""
    return bool(JAPANESE.search(TOKEN.sub("", text).replace("＃", "")))
