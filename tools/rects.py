"""rects.py: a stricter look at the rects of gfx/*.tsv than `gfx.py check` (which allows 2 px).

    python -X utf8 tools/rects.py       work/rects/audit.tsv and audit_N.png: each place where a redraw changes a pixel
                                        outside its exact clear and box rects ("hurt"), or a stroke of the original
                                        runs past a clear rect ("spill"); original left, English right

A review aid, not a gate: lettering outlines may reach a pixel or two past their box (docs/re/graphics.md)."""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from skill import SKILL  # noqa: E402
sys.path.append(str(Path(SKILL) / "scripts"))
import disc  # noqa: E402
import gfx  # noqa: E402
import gimw  # noqa: E402
import rectcover  # noqa: E402

HERE = ROOT / "work" / "rects"


def one(job):
    source, offset, rows, old = job
    new = gfx.redraw(old, rows, [])
    found = []
    for turn in sorted({r["turn"] for r in rows}):
        a, b = np.ascontiguousarray(gfx.upright(old, turn)), np.ascontiguousarray(gfx.upright(new, turn))
        exact = np.zeros(a.shape[:2], bool)
        for r in rows:
            clear = r["clear"].split(";") if r["clear"] != "-" else []
            for part in clear + ([r["box"]] if r["box"] != "-" else []):
                x, y, w, h = gfx.rect(part)
                if r["turn"] == turn:
                    exact[y:y + h, x:x + w] = True
                else:       # a rect of another turn: map it through the stored picture
                    m = np.zeros(old.shape[:2], bool)
                    gfx.upright(m, r["turn"])[y:y + h, x:x + w] = True
                    exact |= gfx.upright(m, turn)
        diff = np.abs(a.astype(np.int16) - b).max(2) > 24
        seen = (a[..., 3] > 16) | (b[..., 3] > 16)
        hurt = diff & ~exact & seen
        if hurt.any():
            ys, xs = np.nonzero(hurt)
            found.append(("hurt", turn, int(hurt.sum()), (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1), ""))
        # strokes of the original past a clear rect
        visible = a[..., :3].astype(int) * a[..., 3:] // 255
        px = [[tuple(p) + (al,) for p, al in zip(row, alpha)] for row, alpha in
              zip(visible.tolist(), (a[..., 3] // 1).tolist())]
        for r in rows:
            if r["turn"] != turn or r["clear"] == "-":
                continue
            for part in r["clear"].split(";"):
                x, y, w, h = gfx.rect(part)
                l, rt, t, bt, art = rectcover.spill(px, (x, y, w, h), 4, 40)
                if art or not (l or rt or t or bt):
                    continue
                # only strokes the redraw left standing
                around = np.zeros(a.shape[:2], bool)
                around[max(y - t, 0):y + h + bt, max(x - l, 0):x + w + rt] = True
                left = around & ~exact & (a[..., 3] > 40) & ~diff
                found.append(("spill", turn, (l, rt, t, bt), (x, y, x + w, y + h), f"{r['how']} {part} left={int(left.sum())}"))
    return source, offset, found, old, new, rows


def main():
    d = disc.Disc()
    HERE.mkdir(parents=True, exist_ok=True)
    jobs = []
    for name in gfx.groups():
        for s, o, rows in gfx.group(name):
            jobs.append((name, (s, o, rows, gimw.read(d.read(gfx.path_of(s)), int(o, 16))[1])))
    tiles, lines = [], []
    with ProcessPoolExecutor(8) as pool:
        for (name, _), (source, offset, found, old, new, rows) in zip(jobs, pool.map(one, [j for _, j in jobs])):
            for n, (kind, turn, amount, box, note) in enumerate(found):
                k = len(lines)
                lines.append(f"{k}\t{kind}\t{name}\t{source}\t{offset}\t{amount}\t{box}\t{note}")
                a, b = gfx.upright(old, turn), gfx.upright(new, turn)
                x0, y0, x1, y1 = box
                x0, y0 = max(x0 - 12, 0), max(y0 - 12, 0)
                x1, y1 = min(x1 + 12, a.shape[1]), min(y1 + 12, a.shape[0])
                if x1 - x0 > 130:
                    x1 = x0 + 130
                if y1 - y0 > 90:
                    y1 = y0 + 90
                w, h = x1 - x0, y1 - y0
                z = 4
                pair = [gfx.on_grey(v[y0:y1, x0:x1]).resize((w * z, h * z), Image.NEAREST) for v in (a, b)]
                t = Image.new("RGB", (w * z * 2 + 8, h * z + 14))
                t.paste(pair[0], (0, 14))
                t.paste(pair[1], (w * z + 8, 14))
                dr = ImageDraw.Draw(t)
                dr.text((0, 0), f"{k} {kind} {name} {amount}", fill="yellow")
                for r in rows:
                    if r["turn"] != turn:
                        continue
                    for part, colour in [(p, "red") for p in (r["clear"].split(";") if r["clear"] != "-" else [])] + (
                            [(r["box"], "lime")] if r["box"] != "-" else []):
                        rx, ry, rw, rh = gfx.rect(part)
                        dr.rectangle((w * z + 8 + (rx - x0) * z, 14 + (ry - y0) * z, w * z + 7 + (rx + rw - x0) * z,
                                      13 + (ry + rh - y0) * z), outline=colour)
                tiles.append(t)
    (HERE / "audit.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    sheets, x, y, low = 0, 0, 0, 0
    s = Image.new("RGB", (1600, 1600), (40, 40, 40))
    for t in tiles:
        if x and x + t.width > 1600:
            x, y = 0, low + 6
        if y + t.height > 1600:
            s.save(HERE / f"audit_{sheets}.png")
            sheets, x, y, low = sheets + 1, 0, 0, 0
            s = Image.new("RGB", (1600, 1600), (40, 40, 40))
        s.paste(t, (x, y))
        x, low = x + t.width + 10, max(low, y + t.height)
    s.save(HERE / f"audit_{sheets}.png")
    kinds = [x.split("\t")[1] for x in lines]
    print({k: kinds.count(k) for k in set(kinds)}, "sheets:", sheets + 1)


if __name__ == "__main__":
    main()
