"""bfont.py: read the game's glyph fonts (FONT/*.PGF; despite the name, not Sony PGF).

    python -X utf8 tools/bfont.py info FILE...
    python -X utf8 tools/bfont.py render FILE OUT.png "text"

Layout: u16 0x1001, u16 0, u16 height, u16 glyph count, 8 bytes, then count 16-byte entries sorted by UTF-16 code:
u16 code, u16 width, u32 width * height, u32 first pixel, u32 0; then one byte per pixel, width x height per glyph.
"""
import struct
import sys
from pathlib import Path

FONTS = Path(__file__).resolve().parents[1] / "fonts"


def load(data):
    """(height, {code: (width, pixels)})."""
    magic, _, height, count = struct.unpack_from("<4H", data)
    if magic != 0x1001:
        raise ValueError(f"not a glyph font: {magic:#06x}")
    base = 16 + 16 * count
    glyphs = {}
    for i in range(count):
        code, width, size, start, _ = struct.unpack_from("<2H3I", data, 16 + 16 * i)
        glyphs[code] = width, data[base + start:base + start + size]
    return height, glyphs


def dump(data, glyphs):
    """The font `data` with its glyphs replaced by {code: (width, pixels)}."""
    height = load(data)[0]
    count = len(glyphs)
    out = bytearray(data[:16])
    struct.pack_into("<H", out, 6, count)
    struct.pack_into("<I", out, 12, 16 + 16 * count)
    pixels = bytearray()
    for code in sorted(glyphs):
        width, pix = glyphs[code]
        if len(pix) != width * height or (pix and max(pix) > 15):
            raise ValueError(f"glyph {code:#06x}: {len(pix)} pixels for {width}x{height}, or a value over 15")
        out += struct.pack("<2H3I", code, width, len(pix), len(pixels), 0)
        pixels += pix
    return bytes(out + pixels)


LATIN = range(0x20, 0x7F)
# The game reads bytes 5C and 7E as the yen sign and overline, absent from its fonts. Halfwidth kana are absent too: five
# of them draw as vowels, so that a word can look like a name the card effects search for without matching it (cardlint).
TWINS = {"a": "ｱ", "i": "ｲ", "u": "ｳ", "e": "ｴ", "o": "ｵ"}
ALIASES = {0xA5: 0x5C, 0x203E: 0x7E, **{ord(kana): ord(vowel) for vowel, kana in TWINS.items()}}
# The other halfwidth kana hold a condensed alphabet, for traits and names wider than their box (cardlint.CONDENSED).
_FREE = [chr(c) for c in range(0xFF61, 0xFFA0) if chr(c) not in TWINS.values()]
CONDENSED = dict(zip(" ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz", _FREE))
CONDENSED_FACE = "RobotoCondensed-wght.ttf", 14, 480
BASELINE = 13                  # rows above it hold the capitals, as in the original glyphs
# Latin faces (docs/fonts.md): path under fonts/, size, weight axis or None. FONTSTORY2 is drawn 1:1. FONTDEFAULT also
# fills the card text canvas, which the screen shows at 0.59 of its width, so it stays wider.
FACES = {"FONT/FONTSTORY2/FONTSTORY2.PGF": ("RobotoCondensed-wght.ttf", 15, 430),
         "SYSTEM/FONTDEFAULT/FONTDEFAULT.PGF": ("MPLUS1p-Medium.ttf", 14, None)}


def condense(text):
    """The text in the condensed letters. Signs have no condensed form and stay."""
    return "".join(CONDENSED.get(c, c) for c in text)


def latin(data, face):
    """The font with ASCII drawn from another face and the condensed letters; everything else stays. Every font needs those: a
    letter without a glyph is drawn as a 15 px box, and a deck name of them overran its picture and crashed the battle."""
    height, glyphs = load(data)
    glyphs.update(drawn({code: chr(code) for code in LATIN}, face, height))
    glyphs.update(drawn({ord(kana): c for c, kana in CONDENSED.items()}, CONDENSED_FACE, height))
    for code, same in ALIASES.items():
        glyphs[code] = glyphs[same]
    return dump(data, glyphs)


def drawn(chars, face, height):
    """{code: (width, pixels)} of {code: character} drawn from a face."""
    from PIL import Image, ImageDraw, ImageFont
    name, size, weight = face
    font = ImageFont.truetype(str(FONTS / name), size)
    if weight:
        font.set_variation_by_axes([weight])
    glyphs = {}
    for code, c in chars.items():
        left, _, right, _ = font.getbbox(c, anchor="ls")
        advance = max(3, round(font.getlength(c)))
        shift = max(0, -left)                      # nothing may hang over the cell's edges: the engine cuts there
        width = max(advance, right + shift) if c != " " else max(4, advance)
        im = Image.new("L", (width, height))
        ImageDraw.Draw(im).text((shift, BASELINE), c, font=font, fill=255, anchor="ls")
        glyphs[code] = width, bytes(round(v / 17) for v in im.tobytes())
    return glyphs


def widths(data):
    """{character: advance in pixels}"""
    return {chr(code): w for code, (w, _) in load(data)[1].items()}


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("info", "render"):
        sys.exit(__doc__)
    if sys.argv[1] == "info":
        for name in sys.argv[2:]:
            with open(name, "rb") as f:
                h, g = load(f.read())
            latin = {chr(c): g[c][0] for c in range(0x21, 0x7F) if c in g}
            print(f"{name}: height {h}, {len(g)} glyphs, {len(latin)} of 94 ASCII; widths",
                  " ".join(f"{c}{latin.get(c, '-')}" for c in "ilMW.aeo0"), "space", g.get(32, ("-",))[0])
        return
    from PIL import Image
    with open(sys.argv[2], "rb") as f:
        h, g = load(f.read())
    text = sys.argv[4]
    img = Image.new("L", (sum(g[ord(c)][0] for c in text if ord(c) in g) or 1, h))
    x = 0
    for c in text:
        if ord(c) not in g:
            continue
        w, pix = g[ord(c)]
        img.paste(Image.frombytes("L", (w, h), pix.ljust(w * h, b"\0")), (x, 0))
        x += w
    img.resize((img.width * 3, h * 3), Image.NEAREST).save(sys.argv[3])


if __name__ == "__main__":
    main()
