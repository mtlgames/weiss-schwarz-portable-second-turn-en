"""bfont.py: read the game's glyph fonts (FONT/*.PGF; despite the name, not Sony PGF).

    python -X utf8 tools/bfont.py info FILE...
    python -X utf8 tools/bfont.py render FILE OUT.png "text"

Layout: u16 0x1001, u16 0, u16 height, u16 glyph count, 8 bytes, then count 16-byte entries sorted by UTF-16 code:
u16 code, u16 width, u32 width * height, u32 first pixel, u32 0; then one byte per pixel, width x height per glyph.
"""
import struct
import sys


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
