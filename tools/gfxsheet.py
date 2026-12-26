"""gfxsheet.py: pack every unique GIM of a gim.py scan onto labelled contact sheets for the graphics survey.

    python -X utf8 tools/gfxsheet.py work/gim work/sheets [--page 1200x1200]

Writes work/sheets/s000.png.. (native size, shrunk only when larger than a page) and sheets.tsv: key, sheet, w, h,
first source path. Fully transparent images are listed with sheet "-".
"""
import argparse
import csv
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from skill import SKILL  # noqa: E402

sys.path.append(str(Path(SKILL) / "scripts"))
import gim  # noqa: E402


def pictures(folder):
    with open(folder / "index.tsv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if row["copy_of"] != row["key"]:
                continue
            data = (folder / f"{row['key']}.gim").read_bytes()
            for i, img in enumerate(gim.parse(data)):
                w, h, rows = gim.to_rgba(data, img)
                yield f"{row['key']}" + (f".{i}" if i else ""), Image.frombytes("RGBA", (w, h), b"".join(rows)), row


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gimdir", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--page", default="1200x1200")
    a = ap.parse_args()
    pw, ph = map(int, a.page.split("x"))
    a.out.mkdir(parents=True, exist_ok=True)
    items, index = [], []
    for key, pic, row in pictures(a.gimdir):
        if not pic.getbbox():
            index.append((key, "-", pic.width, pic.height, row["source"]))
            continue
        size = pic.size
        pic.thumbnail((pw - 8, ph - 24))
        items.append((key, pic, size, row["source"]))
    # group by source folder so related pictures share a sheet; tallest first inside a folder
    items.sort(key=lambda t: (str(Path(t[3]).parent), -t[1].height, t[0]))
    n, x, y, shelf = 0, 0, 0, 0
    page = None

    def flush():
        if page:
            page.crop((0, 0, pw, min(ph, y + shelf))).save(a.out / f"s{n:03}.png")

    for key, pic, size, src in items:
        w, h = max(pic.width, 48) + 8, pic.height + 20
        if x + w > pw:
            x, y, shelf = 0, y + shelf, 0
        if page is None or y + h > ph:
            flush()
            n += page is not None
            page = Image.new("RGB", (pw, ph), (90, 40, 90))
            x, y, shelf = 0, 0, 0
        draw = ImageDraw.Draw(page)
        draw.text((x + 2, y + 1), key, fill=(255, 255, 0))
        back = Image.new("RGB", pic.size, (60, 60, 60))
        back.paste(pic, (0, 0), pic)
        page.paste(back, (x, y + 14))
        index.append((key, f"s{n:03}", *size, src))
        x, shelf = x + w, max(shelf, h)
    flush()
    with open(a.out / "sheets.tsv", "w", encoding="utf-8", newline="") as f:
        f.write("key\tsheet\tw\th\tsource\n")
        f.writelines("\t".join(map(str, r)) + "\n" for r in sorted(index))
    print(f"{len(items)} pictures on {n + 1} sheets, {len(index) - len(items)} blank -> {a.out}")


if __name__ == "__main__":
    main()
