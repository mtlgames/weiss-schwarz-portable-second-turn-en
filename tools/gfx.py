"""gfx.py: Japanese text drawn as graphics -> English, from the tables gfx/<group>.tsv. The build draws them itself, so no
picture of the game is in the repo.

    python -X utf8 tools/gfx.py view SOURCE OFFSET [TURN]    work/gfx/view_*.png: the image upright, 2x, with a
                                                             ruler and the sprites the models cut from it (magenta);
                                                             prints them and every patch of ink with its colours
    python -X utf8 tools/gfx.py draw GROUP [...]             work/gfx/<group>.png: original above, English below
    python -X utf8 tools/gfx.py check                        every survey row is drawn or in gfx/scope.tsv; no box
                                                             overflows
    python -X utf8 tools/gfx.py copies                       gfx/copies.tsv again, after tools/unpack.py + gim.py scan

Table columns (tab separated, `-` = none):
    source offset   as in docs/re/graphics.tsv. A row `@name` in source defines a style: the style words stand in `style`
    turn            degrees counter-clockwise that make the image upright (0, 90, 180, 270); prefix f = then mirrored
                    left-right. All rects are in the upright picture
    clear           x,y,w,h of the Japanese to remove; several with ;
    how             clear (transparent) | fill (colours of the rect's edges run across it) | dark | light (remove only dark
                    or light lettering, the art under it is guessed) | coin (a blurred plate, for lettering too large to
                    guess what is under it) | copy:x,y (a clean patch of the same size)
    box             x,y,w,h the English must stay in
    text            \\n = new line
    style           words: @name, font=FILE, wght=N, size=N, x=N (width factor), slant=N (degrees), align=l|c|r,
                    valign=t|m|b, even (one baseline for every label of a list), track=N, lead=N (line gap), rot=N (turn the text inside the box),
                    fill=#rgb or #top>#bottom, stroke=N#rgb (outermost first), glow=N#rgb, alpha=N (0-255)
Text too wide for its box is squeezed to 0.7 of its width at most, then the check fails."""
import csv
import hashlib
import io
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import disc
import gimw
import gmo

ROOT = Path(__file__).resolve().parents[1]
GFX, WORK, SURVEY = ROOT / "gfx", ROOT / "work/gfx", ROOT / "docs/re/graphics.tsv"
FONTS, CACHE, JOBS = ROOT / "fonts", ROOT / "work/gfxcache", 8
COLUMNS = ["source", "offset", "turn", "clear", "how", "box", "text", "style"]
SCALE = 4           # letters are drawn this much larger and averaged down
SQUEEZE = 0.7


def table(path):
    lines = [x for x in path.read_text(encoding="utf-8").splitlines() if x and not x.startswith("#")]
    head, out = lines[0].split("\t"), []
    for line in lines[1:]:
        cells = line.split("\t")
        if len(cells) != len(head):
            raise ValueError(f"{path.name}: {len(cells)} columns, not {len(head)}: {line[:80]}")
        out.append(dict(zip(head, cells)))
    return out


def rect(text):
    return tuple(int(x) for x in text.split(","))


def group(name):
    """[(source, offset, rows)] of a table, its styles unfolded. The rows of one image may have different turns."""
    rows = table(GFX / f"{name}.tsv")
    styles, images = {}, {}
    for r in rows:
        words = []
        for w in r["style"].split():
            words += styles[w] if w.startswith("@") else [w] if w != "-" else []
        if r["source"].startswith("@"):
            styles[r["source"]] = words
            continue
        r["words"] = words
        images.setdefault((r["source"], r["offset"]), []).append(r)
    return [(*k, v) for k, v in images.items()]


def groups():
    return sorted(p.stem for p in GFX.glob("*.tsv") if p.stem not in ("scope", "copies"))


def upright(a, turn):
    """A view of the stored picture: writing to it changes the picture."""
    a = np.rot90(a, int(turn.lstrip("f")) // 90)
    return a[:, ::-1] if turn[0] == "f" else a


def colour(text):
    text = text.lstrip("#")
    if len(text) in (3, 4):
        text = "".join(c * 2 for c in text)
    v = [int(text[i:i + 2], 16) for i in range(0, len(text), 2)]
    return tuple(v + [255] * (4 - len(v)))


@lru_cache(None)
def face(name, size, weight):
    f = ImageFont.truetype(str(ROOT / "fonts" / name), size)
    if weight:
        f.set_variation_by_axes([weight if a["name"] in (b"Weight", "Weight") else a["default"]
                                 for a in f.get_variation_axes()])
    return f


def lettering(text, words, room):
    """(RGBA array of the text, too wide?) for a room of w x h pixels; the array may be smaller than the room."""
    o, strokes, glows = {}, [], []
    for w in words:
        k, _, v = w.partition("=")
        if k in ("stroke", "glow"):
            n, c = re.fullmatch(r"([\d.]+)(#\w+)", v).groups()
            (strokes if k == "stroke" else glows).append((float(n), colour(c)))
        else:
            o[k] = v
    font = face(o["font"], round(float(o["size"]) * SCALE), int(o.get("wght", 0)))
    track, lines = float(o.get("track", 0)) * SCALE, text.split("\\n")
    edge = max([n for n, _ in strokes] + [2 * n for n, _ in glows] + [0])
    pad = int((edge + 2) * SCALE)
    asc, desc = font.getmetrics()
    step = round(asc + desc + float(o.get("lead", 0)) * SCALE)
    long = [font.getlength(s) + track * (len(s) - 1) for s in lines]
    size = int(max(long)) + 2 * pad, step * len(lines) + 2 * pad
    mask = Image.new("L", size)
    d = ImageDraw.Draw(mask)
    for i, s in enumerate(lines):
        x = pad + {"l": 0, "c": (max(long) - long[i]) / 2, "r": max(long) - long[i]}[o.get("align", "c")]
        if track:
            for c in s:
                d.text((x, pad + i * step), c, font=font, fill=255)
                x += font.getlength(c) + track
        else:
            d.text((x, pad + i * step), s, font=font, fill=255)
    m = np.asarray(mask)
    if float(o.get("slant", 0)):
        k = np.tan(np.radians(float(o["slant"])))
        extra = int(abs(k) * m.shape[0])
        m = cv2.warpAffine(m, np.float32([[1, -k, extra if k > 0 else 0], [0, 1, 0]]), (m.shape[1] + extra, m.shape[0]))
    ys, xs = np.nonzero(m)
    if "even" in o:
        ys = pad + np.array(font.getbbox("Hp"))[[1, 3]]
    grow = int(edge * SCALE) + SCALE
    top, left = max(ys.min() - grow, 0), max(xs.min() - grow, 0)
    m = m[top:ys.max() + grow, left:xs.max() + grow]
    # width: the asked factor, then what the room needs
    across, down = room
    if int(o.get("rot", 0)) % 180:
        across, down = down, across
    factor = float(o.get("x", 1))
    ink = (xs.max() - xs.min() + 1 + 2 * edge * SCALE) / SCALE
    if ink * factor > across:
        factor, tight = across / ink, across / ink < SQUEEZE * float(o.get("x", 1))
    else:
        tight = False
    high = (ys.max() - ys.min() + 1 + 2 * edge * SCALE) / SCALE
    tight = tight or high > down + 1
    m = cv2.resize(m, (max(1, round(m.shape[1] * factor)), m.shape[0]), interpolation=cv2.INTER_AREA)
    out = np.zeros((*m.shape, 4), np.float32)

    def over(alpha, rgba):
        nonlocal out
        a = alpha.astype(np.float32) / 255 * (np.asarray(rgba, np.float32)[..., 3] / 255)
        c = np.broadcast_to(np.asarray(rgba, np.float32)[..., :3], (*m.shape, 3))
        both = a + out[..., 3] * (1 - a)
        safe = np.where(both > 0, both, 1)[..., None]
        out = np.concatenate(((c * a[..., None] + out[..., :3] * (out[..., 3] * (1 - a))[..., None]) / safe,
                              both[..., None]), 2)

    def wider(n):
        k = 2 * int(round(n * SCALE)) + 1
        return cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    for n, c in glows:
        over(cv2.GaussianBlur(wider(n / 2), (0, 0), n * SCALE / 2), c)
    for n, c in strokes:
        over(wider(n), c)
    ends = [np.array(colour(c), np.float32) for c in o.get("fill", "#fff").split(">")]
    rows = np.nonzero(m.max(1))[0]
    t = np.clip((np.arange(m.shape[0]) - rows[0]) / max(1, rows[-1] - rows[0]), 0, 1) * (len(ends) - 1)
    low = np.minimum(t.astype(int), max(0, len(ends) - 2))
    ramp = np.stack([ends[i] * (1 - (x - i)) + ends[min(i + 1, len(ends) - 1)] * (x - i) for i, x in zip(low, t)])
    over(m, ramp[:, None])
    # average down with the colour weighted by alpha
    w, h = -(-m.shape[1] // SCALE), -(-m.shape[0] // SCALE)
    full = np.zeros((h * SCALE, w * SCALE, 4), np.float32)
    full[:m.shape[0], :m.shape[1]] = out
    full[..., :3] *= full[..., 3:]
    small = full.reshape(h, SCALE, w, SCALE, 4).mean((1, 3))
    alpha = small[..., 3:]
    small[..., :3] = np.where(alpha > 0, small[..., :3] / np.where(alpha > 0, alpha, 1), 0)
    small[..., 3] *= 255 * float(o.get("alpha", 255)) / 255
    small = np.clip(np.rint(small), 0, 255).astype(np.uint8)
    small[small[..., 3] < 6] = 0
    return np.rot90(small, int(o.get("rot", 0)) // 90), tight, o


def remove(a, r, how):
    """Take the Japanese out of rect r of the upright picture, in place."""
    x, y, w, h = r
    part = a[y:y + h, x:x + w]
    if how == "clear":
        part[:] = 0
    elif how.startswith("copy:"):
        cx, cy = rect(how[5:])
        part[:] = a[cy:cy + h, cx:cx + w].copy()
    elif how == "fill":
        t = (np.arange(w) / max(1, w - 1))[None, :, None]
        part[:] = np.rint(part[:, :1] * (1 - t) + part[:, -1:] * t).astype(np.uint8)
    elif how.startswith("under:"):      # under:#colour:x,y,x,y...: a shape whose upper edge goes through the points
        _, ink, points = how.split(":")
        p = np.float32([int(v) for v in points.split(",")]).reshape(-1, 2)
        yy, xx = np.mgrid[y:y + h, x:x + w].astype(np.float32)
        depth = yy - np.interp(xx, p[:, 0], p[:, 1])
        fill = np.where(depth[..., None] < 2.5, 255, colour(ink)[:3])
        part[:] = np.dstack((fill, np.clip(depth + 1, 0, 1) * 255)).astype(np.uint8)
    elif how == "coin":                # lettering too large to guess what is under it: a soft plate in the art's colours
        soft = cv2.GaussianBlur(cv2.medianBlur(a[..., :3].copy(), 31), (0, 0), 6)[y:y + h, x:x + w]
        yy, xx = np.mgrid[0:h, 0:w]
        edge = np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy))
        t = np.clip((edge + 1) / 4, 0, 1)[..., None]
        part[..., :3] = np.rint(part[..., :3] * (1 - t) + soft * t).astype(np.uint8)
    elif how in ("dark", "light"):
        grey = cv2.cvtColor(part[..., :3].copy(), cv2.COLOR_RGB2GRAY)
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11))
        hat = cv2.morphologyEx(grey, cv2.MORPH_BLACKHAT if how == "dark" else cv2.MORPH_TOPHAT, k)
        mask = cv2.dilate((hat > 24).astype(np.uint8), np.ones((3, 3), np.uint8))
        part[..., :3] = cv2.inpaint(part[..., :3].copy(), mask, 3, cv2.INPAINT_TELEA)
        part[..., 3] = cv2.inpaint(part[..., 3].copy(), mask, 3, cv2.INPAINT_TELEA)
    elif how != "-":
        raise ValueError(f"how: {how}")


def paint(a, layer, x, y):
    """Lay the RGBA layer over the picture."""
    h, w = layer.shape[:2]
    y0, x0 = max(0, -y), max(0, -x)
    y1, x1 = min(h, a.shape[0] - y), min(w, a.shape[1] - x)
    top, part = layer[y0:y1, x0:x1].astype(np.float32), a[y + y0:y + y1, x + x0:x + x1]
    under = part.astype(np.float32)
    s, d = top[..., 3:] / 255, under[..., 3:] / 255
    both = s + d * (1 - s)
    c = (top[..., :3] * s + under[..., :3] * d * (1 - s)) / np.where(both > 0, both, 1)
    out = np.concatenate((c, both * 255), 2)
    part[:] = np.where(s > 0, np.clip(np.rint(out), 0, 255), part).astype(np.uint8)


def redraw(picture, rows, problems=None):
    """The stored picture with the rows of its table applied."""
    picture = picture.copy()
    for r in rows:
        if r["clear"] != "-":
            for part in r["clear"].split(";"):
                remove(upright(picture, r["turn"]), rect(part), r["how"])
    for r in rows:
        if r["text"] == "-":
            continue
        a = upright(picture, r["turn"])
        x, y, w, h = rect(r["box"])
        layer, tight, o = lettering(r["text"], r["words"], (w, h))
        if tight or x < 0 or y < 0 or x + w > a.shape[1] or y + h > a.shape[0]:
            message = f"{r['source']} {r['offset']}: {r['text']!r} does not fit {w}x{h}"
            if problems is None:
                raise ValueError(message)
            problems.append(message)
        paint(a, layer, *corner((x, y, w, h), layer, o))
    return picture


def corner(box, layer, o):
    """Where the lettering's top left corner goes in its box."""
    (x, y, w, h), (lh, lw) = box, layer.shape[:2]
    return (x + {"l": 0, "c": (w - lw) // 2, "r": w - lw}[o.get("align", "c")],
            y + {"t": 0, "m": (h - lh) // 2, "b": h - lh}[o.get("valign", "m")])


def torn(data, at, rows):
    """The texts of an image's rows that its models tear apart. Some skins cut a banner into one sprite per Japanese
    character and move each on its own: there every text must stand whole inside one such cell."""
    h, w = gimw.read(data, at)[1].shape[:2]
    bad = []
    for r in rows:
        if r["text"] == "-":
            continue
        parts = cuts(data, at, r["turn"], w, h)
        cells = [c for c in parts if 20 < c[2] < 60 and 20 < c[3] < 40]
        if not cells:
            continue
        box = rect(r["box"])
        layer, _, o = lettering(r["text"], r["words"], box[2:])
        px, py = corner(box, layer, o)
        ys, xs = np.nonzero(layer[..., 3] > 150)
        x0, y0, x1, y1 = px + xs.min(), py + ys.min(), px + xs.max() + 1, py + ys.max() + 1

        def inside(c, slack=3):
            return (c[0] - slack <= x0 and c[1] - slack <= y0
                    and x1 <= c[0] + c[2] + slack and y1 <= c[1] + c[3] + slack)

        touched = [c for c in cells if x0 + 3 < c[0] + c[2] and c[0] < x1 - 3 and y0 + 3 < c[1] + c[3] and c[1] < y1 - 3]
        # side by side in one row; tiles above each other or far apart are pieces of one flat mesh and show the text whole
        row = any(abs(a[1] - b[1]) < 3 and abs(a[3] - b[3]) < 3 and abs(a[0] + a[2] - b[0]) < 6
                  for a in touched for b in touched)
        if row and len({c[1] // 3 for c in touched}) < 3 and not any(inside(c) for c in parts):
            bad.append(r["text"])
    return bad


def path_of(source):
    """Path under FILES/ of an unpacked file (docs/re/graphics.tsv writes loose files under _disc/)."""
    return source.removeprefix("_disc/")


def edits(d, names=None, problems=None):
    """{path under FILES/: new file} with every table drawn, in every copy of each image."""
    copies = {}
    for r in table(GFX / "copies.tsv"):
        copies.setdefault((r["source"], r["offset"]), []).append((r["copy"], r["copy_offset"]))
    images = [image for name in names or groups() for image in group(name)]
    jobs = [(gimw.cut(d.read(path_of(source)), int(offset, 16)), rows) for source, offset, rows in images]
    CACHE.mkdir(parents=True, exist_ok=True)
    out = {}
    with ProcessPoolExecutor(JOBS) as pool:
        for (source, offset, _), (old, _), (new, bad) in zip(images, jobs, pool.map(encoded, jobs)):
            if bad and problems is None:
                raise ValueError(bad[0])
            if bad:
                problems += bad
            for path, at in [(source, offset)] + copies.get((source, offset), []):
                path, at = path_of(path), int(at, 16)
                data = out.setdefault(path, bytearray(d.read(path)))
                if data[at:at + len(old)] != old:
                    raise ValueError(f"{path} {at:X}: not a copy of {source} {offset}")
                data[at:at + len(old)] = new
    return {path: bytes(data) for path, data in out.items()}


# The game draws all its text with the palette of the button icons: entries 0-127 are the text colours, which the icons
# themselves do not use.
TEXT_PALETTE = {"SYSTEM/FONTDATA/FONTPICT.GIM"}


def encoded(job):
    """(the GIM with its rows drawn, problems), from work/gfxcache/ when neither the table, the tools nor the fonts
    changed."""
    gim, rows = job
    key = hashlib.sha1(b"".join(Path(p).read_bytes() for p in (__file__, gimw.__file__)))
    key.update(gim + repr(rows).encode() + repr(sorted((f.name, f.stat().st_size) for f in FONTS.glob("*.ttf"))).encode())
    path = CACHE / f"{key.hexdigest()}.bin"
    if path.is_file():
        return path.read_bytes(), []
    problems = []
    data = gimw.write(gim, redraw(gimw.read(gim)[1], rows, problems), own_palette=rows[0]["source"] not in TEXT_PALETTE)
    if not problems:
        path.write_bytes(data)
    return data, problems


# The pictures of the system menu show the logo of the limited edition's menu: where its pieces (x, y, w, h, turn in the
# menu's texture) stand in them (scale, x, y; found by template matching).
LOGO = "MENU/LIMITEDMENU/INTEGRATE.FRP", 0x86564
PIECES = [(2, 90, 176, 78, 0), (204, 0, 40, 190, 1), (0, 176, 202, 78, 0)]
PNGS = {"PSP_GAME/PIC0.PNG": [(0.812, 157, 56), (0.814, 135, 107), (0.8, 11, 112)],
        "PSP_GAME/PIC1.PNG": [(1.045, 240, 64), (1.035, 213, 130), (1.031, 52, 136)],
        "PSP_GAME/ICON0.PNG": [(0.348, 74, 16), (0.352, 64, 38), (0.344, 11, 40)]}


def pngs(d):
    """{path in the image: new file} of the system menu's pictures: what the redraw changed in the logo, laid over them."""
    data = d.read(LOGO[0])
    old = gimw.read(data, LOGO[1])[1]
    rows = next(r for s, o, r in group("limited") if path_of(s) == LOGO[0] and int(o, 16) == LOGO[1])
    new = redraw(old, rows)
    changed = cv2.dilate((old != new).any(2).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32)
    out = {}
    for path, places in PNGS.items():
        im = Image.open(io.BytesIO(d.file(path)))
        a = np.asarray(im.convert("RGBA")).astype(np.float32)
        for (x, y, w, h, turn), (s, px, py) in zip(PIECES, places):
            def piece(v):
                v = np.ascontiguousarray(np.rot90(v[y:y + h, x:x + w], turn)).astype(np.float32)
                return cv2.resize(v, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
            m, alpha, was = piece(changed), piece(new[..., 3]) / 255, piece(old[..., 3]) / 255
            ink = piece(new[..., :3] * (new[..., 3:] / 255.0))
            part = a[py:py + m.shape[0], px:px + m.shape[1]]
            m, alpha, was, ink = (v[:part.shape[0], :part.shape[1]] for v in (m, alpha, was, ink))
            bare = ((m > 0.3) & (was > 0.2) & (alpha < 0.98)).astype(np.uint8)      # the old logo showed, the new one not
            if im.mode == "RGBA":
                part[..., 3] = np.where(bare, 0, part[..., 3])
            else:
                part[..., :3] = cv2.inpaint(part[..., :3].astype(np.uint8), bare, 3, cv2.INPAINT_TELEA)
            m = m[..., None]
            part[..., :3] = part[..., :3] * (1 - m * alpha[..., None]) + ink * m
            part[..., 3] = np.maximum(part[..., 3], 255 * alpha * m[..., 0])
        f = io.BytesIO()
        Image.fromarray(np.clip(np.rint(a), 0, 255).astype(np.uint8)).convert(im.mode).save(f, "PNG", optimize=True)
        out[path] = f.getvalue()
    return out


def on_grey(a):
    im = Image.fromarray(np.ascontiguousarray(a))
    bg = Image.new("RGBA", im.size, (90, 110, 130, 255))
    bg.alpha_composite(im)
    return bg.convert("RGB")


def cuts(data, at, turn, w, h):
    """The parts of the stored w x h picture the models show, as x,y,w,h in the upright one."""
    out = set()
    for u0, v0, u1, v1 in gmo.sprites(data).get(at, []):
        if not (-0.1 <= u0 < u1 <= 1.1 and -0.1 <= v0 < v1 <= 1.1):      # not a sprite (nan too)
            continue
        x0, y0, x1, y1, wide, high = u0 * w, v0 * h, u1 * w, v1 * h, w, h
        for _ in range(int(turn.lstrip("f")) // 90):
            x0, y0, x1, y1, wide, high = y0, wide - x1, y1, wide - x0, high, wide
        if turn[0] == "f":
            x0, x1 = wide - x1, wide - x0
        out.add(tuple(round(v) for v in (x0, y0, x1 - x0, y1 - y0)))
    return sorted(out, key=lambda r: (r[1], r[0]))


def view(source, offset, turn="0"):
    d = disc.Disc()
    data = d.read(path_of(source))
    _, a = gimw.read(data, int(offset, 16))
    parts = cuts(data, int(offset, 16), turn, a.shape[1], a.shape[0])
    a = upright(a, turn).copy()
    im = on_grey(a)
    im = im.resize((im.width * 2, im.height * 2), Image.NEAREST)
    s = Image.new("RGB", (im.width + 30, im.height + 14))
    s.paste(im, (30, 14))
    p = ImageDraw.Draw(s)
    for x in range(0, a.shape[1], 10):
        p.line((30 + 2 * x, 8 if x % 50 else 2, 30 + 2 * x, 13), fill="yellow")
        if x % 50 == 0:
            p.text((33 + 2 * x, 0), str(x), fill="yellow")
    for y in range(0, a.shape[0], 10):
        p.line((24 if y % 50 else 18, 14 + 2 * y, 29, 14 + 2 * y), fill="yellow")
        if y % 20 == 0:
            p.text((0, 8 + 2 * y), str(y), fill="yellow")
    for x, y, w, h in parts:
        p.rectangle((30 + 2 * x, 14 + 2 * y, 29 + 2 * (x + w), 13 + 2 * (y + h)), outline="magenta")
    print("sprites (magenta): " + " ".join("%d,%d,%d,%d" % r for r in parts))
    WORK.mkdir(parents=True, exist_ok=True)
    path = WORK / f"view_{'_'.join(source.split('/')[-2:-1])}_{offset}.png"
    s.save(path)
    print(f"{path}: upright {a.shape[1]}x{a.shape[0]}")
    joined = cv2.dilate((a[..., 3] > 40).astype(np.uint8), np.ones((3, 9), np.uint8))
    n, _, stats, _ = cv2.connectedComponentsWithStats(joined)
    for x, y, w, h, _ in sorted(stats[1:].tolist(), key=lambda b: (b[1] // 12, b[0]))[:60]:
        part = a[y:y + h, x:x + w]
        ys, xs = np.nonzero(part[..., 3] > 40)
        x, y, w, h = x + int(xs.min()), y + int(ys.min()), int(np.ptp(xs)) + 1, int(np.ptp(ys)) + 1
        solid = part[part[..., 3] > 200][:, :3] // 24 * 24 + 12
        c, k = np.unique(solid, axis=0, return_counts=True)
        print(f"  {x},{y},{w},{h}  " + " ".join("#%02x%02x%02x" % tuple(c[i]) for i in np.argsort(-k)[:4]))


def draw(name):
    d, problems, pairs = disc.Disc(), [], []
    for source, offset, rows in group(name):
        turn = rows[0]["turn"]
        _, old = gimw.read(d.read(path_of(source)), int(offset, 16))
        data = gimw.write(d.read(path_of(source)), redraw(old, rows, problems), int(offset, 16), source not in TEXT_PALETTE)
        new = gimw.read(data, int(offset, 16))[1]
        pairs.append((f"{source} {offset}", on_grey(upright(old, turn)), on_grey(upright(new, turn))))
    places, x, y, low = [], 0, 0, 0
    for title, old, new in pairs:
        w, h = max(old.width, 130), old.height * 2 + 18
        if x and x + w > 1100:
            x, y, low = 0, low, low
        places.append((x, y))
        x, low = x + w + 6, max(low, y + h)
    s = Image.new("RGB", (1100, low))
    for (x, y), (title, old, new) in zip(places, pairs):
        ImageDraw.Draw(s).text((x, y), title.replace("INTEGRATE.FRP ", "").split("/", 1)[-1], fill="yellow")
        s.paste(old, (x, y + 12))
        s.paste(new, (x, y + 14 + old.height))
    WORK.mkdir(parents=True, exist_ok=True)
    s.save(WORK / f"{name}.png")
    print(f"{WORK / name}.png: {len(pairs)} images, {s.width}x{s.height}")
    return problems


def survey():
    with open(SURVEY, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))


def check():
    d, problems = disc.Disc(), []
    edits(d, problems=problems)
    images = [image for name in groups() for image in group(name)]
    for source, offset, rows in images:
        problems += [f"torn: {source} {offset}: {text!r} is not inside one sprite"
                     for text in torn(d.read(path_of(source)), int(offset, 16), rows)]
    drawn = {(s, o) for s, o, _ in images}
    scope = [(re.compile(r["pattern"]), r["verdict"]) for r in table(GFX / "scope.tsv")]
    count, copies = {}, {}
    for r in table(GFX / "copies.tsv"):
        copies.setdefault((r["source"], r["offset"]), []).append((r["copy"], r["copy_offset"]))

    def ruling(place, japanese):
        return next((v for p, v in scope if p.search(" ".join((*place, japanese)))), None)

    for r in survey():
        key = r["source"], r["offset"]
        verdict = "drawn" if key in drawn else ruling(key, r["japanese"])
        if verdict == "main game":              # the row names the first file only: the picture may stand in others
            for copy in copies.get(key, []):
                if ruling(copy, r["japanese"]) != verdict:
                    problems.append(f"not drawn: {' '.join(copy)}, a copy of {' '.join(key)} {r['japanese'][:30]}")
                    break
        count[verdict] = count.get(verdict, 0) + 1
        if verdict is None:
            problems.append(f"not drawn: {key[0]} {key[1]} {r['japanese'][:40]}")
    print("graphics: " + ", ".join(f"{n} {v or 'missing'}" for v, n in sorted(count.items(), key=str)))
    return problems


def copies():
    """Where else each surveyed image stands, from work/gim/index.tsv."""
    with open(ROOT / "work/gim/index.tsv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE))
    same = {}
    for r in rows:
        same.setdefault(r["md5"], []).append((r["source"].replace("\\", "/").split("work/unpacked/")[1], r["offset"]))
    at = {(p, o): md5 for md5, places in same.items() for p, o in places}
    out = ["source\toffset\tcopy\tcopy_offset"]
    for r in survey():
        key = r["source"], r["offset"]
        out += ["\t".join(key + p) for p in same.get(at.get(key), []) if p != key]
    (GFX / "copies.tsv").write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(len(out) - 1, "copies;", sum((r["source"], r["offset"]) not in at for r in survey()), "rows not in the scan")


def main(args):
    if args[:1] == ["view"]:
        return view(*args[1:])
    if args[:1] == ["copies"]:
        return copies()
    if args[:1] == ["draw"]:
        problems = [p for name in args[1:] for p in draw(name)]
    elif args == ["check"]:
        problems = check()
    else:
        sys.exit(__doc__)
    print("\n".join(problems[:40] + [f"{len(problems)} problems"]))
    return bool(problems)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
