"""The art of every card as built, enlarged, six cards to a sheet, to search it for Japanese writing (decision D18).

python -X utf8 tools/artsheets.py       -> work/qa/art/art_*.png and chunk_*.txt, about a minute
python -X utf8 tools/skill.py vqa.py codex work/qa/art/chunk_0*.txt --verdicts work/qa/art/v --brief docs/art-qa-brief.md --batch 4 --passes 2 --jobs 6
"""
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

import cardart
import disc
import gimw

OUT = cardart.ROOT / "work/qa/art"


def art(job):
    """(card, is it a climax, its picture down to the rules box)"""
    name, card = job[:2]
    pixels = np.ascontiguousarray(cardart.upright(gimw.read(cardart.make_card(job)[0][1])[1], card)[..., :3])
    climax = card["type"] == "CX"
    return name, climax, pixels[73:] if climax else pixels[:225, :183]      # a climax lies in the lower rows of its square


def demo_art(job):
    """The same picture in a climax demo, at twice the size: a gift tag could only be read there."""
    data = cardart.make_demo(job)[0][1]
    offset = next(at for at, size in job[3] if size == "512x512")
    return job[0], True, np.ascontiguousarray(gimw.read(data, offset)[1][:366, :, :3])


def sheet(numbered):
    n, group = numbered
    high, wide = group[0][2].shape[:2]
    zoom, across = (2 if wide == 512 else 4, 2) if group[0][1] else (3, 3)
    wide, high = wide * zoom, high * zoom
    out = Image.new("RGB", (across * (wide + 8), (6 // across if across == 3 else 1) * (high + 30)), (90, 30, 90))
    for k, (name, _, pixels) in enumerate(group):
        x, y = k % across * (wide + 8), k // across * (high + 30)
        ImageDraw.Draw(out).text((x + 4, y + 2), f"{k + 1}: {name}", fill=(255, 255, 255), font_size=22)
        out.paste(Image.fromarray(pixels).resize((wide, high), Image.LANCZOS), (x, y + 28))
    path = OUT / f"art_{n:03}.png"
    out.save(path)
    return f"{path.stem}\t{path.relative_to(cardart.ROOT).as_posix()}\n"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    jobs, demos = [], []
    for kind, job in cardart.jobs(disc.Disc()):
        if kind == "card":
            jobs.append(job)
        elif any(size == "512x512" for _, size in job[3]):
            demos.append(job)
    with Pool(6) as pool:
        done = pool.map(art, jobs, 8)
        kinds = (([d for d in done if not d[1]], 6), ([d for d in done if d[1]], 2),
                 (pool.map(demo_art, demos, 8), 2))
        rows = pool.map(sheet, enumerate(part[k:k + many] for part, many in kinds for k in range(0, len(part), many)))
    for n in range(0, len(rows), 36):
        (OUT / f"chunk_{n // 36:02}.txt").write_text("".join(rows[n:n + 36]), encoding="utf-8", newline="\n")
    print(len(jobs), "cards,", len(demos), "climax demos,", len(rows), "sheets")


if __name__ == "__main__":
    sys.exit(main())
