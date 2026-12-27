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
    how             clear (transparent) | fill (colours of the rect's edges run across it) | fillv (the same, from the upper
                    to the lower edge) | like:x,y (the colour of that pixel) | dark | light (remove only dark
                    or light lettering, the art under it is guessed) | ink:#rgb,#rgb.. (only strokes of about these
                    colours, the art under them is guessed) | coin (ink with the fill and outline colours of the style) |
                    mirror:y (the picture above the line y, upside down) | border:n (lettering on the white border of a
                    logo: a border n wide around the rest of it; border:n,v counts only what is darker than v as lettering) | copy:x,y (a clean patch of the same size) | over (the whole rect is guessed from
                    the art around it: for a logo with the English on the same place) | halo:x,y (a plate in front of the
                    lilac rim of the Weiss Schwarz logo: its halo, as above the rim at x,y) | flat:#rrggbbaa (lettering over
                    a shape of this one colour, on nothing: the shape is completed)
    box             x,y,w,h the English must stay in
    text            \\n = new line. With logo=NAME in the style: what the logo reads
    style           words: @name, font=FILE, wght=N, size=N, x=N (width factor), slant=N (degrees), align=l|c|r,
                    valign=t|m|b, even (one baseline for every label of a list), track=N, lead=N (line gap), rot=N (turn the text inside the box),
                    fill=#rgb or #top>#bottom, stroke=N#rgb (outermost first), glow=N#rgb, alpha=N (0-255),
                    logo=NAME (a series logo of gfx/logos.tsv, as large as the box lets it; takes align, valign, rot, alpha)
gfx/logos.tsv holds the English series logos, for the tables here and for the cards (tools/cardart.py): name, size of the
design, and per row a box in it, text and style.
Text too wide for its box is squeezed to 0.7 of its width at most, then the check fails."""
import csv
import hashlib
import io
import os
import re
import struct
import sys
import zlib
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
# every word of the battle banners, whose letters stand on several sprites
BANNER = ("STAND|DRAW|CLOCK|MAIN|CLIMAX|ATTACK|END|PHASE|DECLARATION|STEP|TRIGGER|COUNTER|DAMAGE|BATTLE|ENCORE|TURN|CANCELED"
          "|GAME|START|REFRESH|LEVEL|UP|YOU|WIN|LOSE")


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
    return sorted(p.stem for p in GFX.glob("*.tsv") if p.stem not in ("scope", "copies", "logos", "findings"))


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
    if "logo" in o:
        layer = logo(o["logo"], *room, int(o.get("rot", 0)))
        if "alpha" in o:
            layer = layer.copy()
            layer[..., 3] = np.rint(layer[..., 3] * (float(o["alpha"]) / 255)).astype(np.uint8)
        return layer, False, o
    font = face(o["font"], round(float(o["size"]) * SCALE), int(o.get("wght", 0)))
    track, lines = float(o.get("track", 0)) * SCALE, text.split("\\n")
    edge = max([n for n, _ in strokes] + [2 * n for n, _ in glows] + [0])
    pad = int((edge + 2 + float(o["size"]) * 0.4) * SCALE)      # the swashes of italics reach past the advance width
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


@lru_cache(None)
def logos():
    """{name: (width, height, [(box, text, style words)])} of gfx/logos.tsv."""
    out = {}
    for r in table(GFX / "logos.tsv"):
        out.setdefault(r["logo"], (*rect(r["size"]), []))[2].append((rect(r["box"]), r["text"], tuple(r["style"].split())))
    return out


def grown(word, k):
    """A style word with its lengths times k."""
    name, eq, v = word.partition("=")
    if name in ("size", "track", "lead"):
        return f"{name}={float(v) * k:.3f}"
    if name in ("stroke", "glow"):
        n, c = re.fullmatch(r"([\d.]+)(#\w+)", v).groups()
        return f"{name}={float(n) * k:.3f}{c}"
    return word


def design(name, k, problems=None):
    """A logo drawn k times the size of its design."""
    wide, high, rows = logos()[name]
    out = np.zeros((max(1, round(high * k)), max(1, round(wide * k)), 4), np.uint8)
    for box, text, words in rows:
        box = tuple(round(v * k) for v in box)
        layer, tight, o = lettering(text, [grown(w, k) for w in words], box[2:])
        if tight and problems is not None:
            problems.append(f"logo {name}: {text!r} does not fit")
        paint(out, layer, *corner(box, layer, o))
    return out


@lru_cache(None)
def logo(name, w, h, rot=0):
    """A logo as large as fits w x h, turned by rot degrees; drawn larger and averaged down."""
    wide, high, _ = logos()[name]
    k = min(w / wide, h / high) if rot % 180 == 0 else min(h / wide, w / high)
    big = design(name, k * SCALE).astype(np.float32)
    size = max(1, round(wide * k)), max(1, round(high * k))
    big[..., :3] *= big[..., 3:] / 255
    small = cv2.resize(big, size, interpolation=cv2.INTER_AREA)
    alpha = small[..., 3:] / 255
    small[..., :3] = np.where(alpha > 0, small[..., :3] / np.where(alpha > 0, alpha, 1), 0)
    small = np.clip(np.rint(small), 0, 255).astype(np.uint8)
    small[small[..., 3] < 6] = 0
    return np.ascontiguousarray(np.rot90(small, rot // 90))


def remove(a, r, how):
    """Take the Japanese out of rect r of the upright picture, in place."""
    x, y, w, h = r
    part = a[y:y + h, x:x + w]
    if how == "clear":
        part[:] = 0
    elif how == "over":
        m = 8                           # as much of the art around it as the guess may use
        y0, x0 = max(0, y - m), max(0, x - m)
        near = a[y0:y + h + m, x0:x + w + m]
        mask = np.zeros(near.shape[:2], np.uint8)
        mask[y - y0:y - y0 + h, x - x0:x - x0 + w] = 1
        new = cv2.inpaint(near[..., :3].copy(), mask, 3, cv2.INPAINT_TELEA)
        near[..., :3] = np.where(mask[..., None], cv2.GaussianBlur(new, (0, 0), 1.2), near[..., :3])
    elif how.startswith("copy:"):
        cx, cy = rect(how[5:])
        part[:] = a[cy:cy + h, cx:cx + w].copy()
    elif how.startswith("like:"):
        cx, cy = rect(how[5:])
        part[:] = a[cy, cx].copy()
    elif how == "fillv":
        t = (np.arange(h) / max(1, h - 1))[:, None, None]
        part[:] = np.rint(part[:1] * (1 - t) + part[-1:] * t).astype(np.uint8)
    elif how == "fill":
        t = (np.arange(w) / max(1, w - 1))[None, :, None]
        part[:] = np.rint(part[:, :1] * (1 - t) + part[:, -1:] * t).astype(np.uint8)
    elif how.startswith("halo:"):       # halo:x,y: like the halo that goes up from the rim at x,y
        cx, cy = rect(how[5:])
        steps = np.concatenate((a[cy - 1:cy - 9:-1, cx], np.zeros((1, 4), np.uint8)))
        blue = part[..., 2].astype(int) - part[..., 0]
        rim = (part[..., 3] > 240) & (blue >= 14) & (part[..., 0] < 178)
        _, parts = cv2.connectedComponents(((a[..., 3] > 240) & (a[..., :3].max(2) < 125)).astype(np.uint8))
        within = parts[y:y + h, x:x + w]
        beyond = parts.copy()
        beyond[y:y + h, x:x + w] = 0
        letter = (within > 0) & np.isin(within, np.unique(beyond))      # goes on outside r: the logo's, not the plate's
        away = cv2.distanceTransform((~letter).astype(np.uint8), cv2.DIST_L2, 5)
        _, area = cv2.connectedComponents((~(rim | letter)).astype(np.uint8), connectivity=4)
        outside = area == area[0, -1]
        bare = outside & (away < cv2.distanceTransform((~rim).astype(np.uint8), cv2.DIST_L2, 5))
        part[bare & (away < 2.6)] = 255
        new = bare & (away >= 2.6) & (away < 3.6)       # the rim was never drawn where the plate touches a letter
        part[new] = a[cy, cx]
        outside &= ~(bare & (away < 3.6))
        far = cv2.distanceTransform((~(rim | new)).astype(np.uint8), cv2.DIST_L2, 5)
        part[outside] = steps[np.clip(np.rint(far[outside]).astype(int) - 1, 0, len(steps) - 1)]
    elif how.startswith("flat:"):
        ink = np.array(colour(how[5:]))
        shape = (np.abs(a[..., :3].astype(int) - ink[:3]).max(2) < 12) & (a[..., 3] > ink[3] - 40)
        inside = np.zeros(shape.shape, bool)
        inside[y:y + h, x:x + w] = True
        guess = inside & (a[..., 3] > 0) & ~shape       # the lettering and its shadow
        level = shape.astype(np.float32)
        level[guess] = 0.5
        for _ in range(400):                            # the shape's outline runs on smoothly under the lettering
            level = np.where(guess, cv2.blur(level, (3, 3)), level)
        a[guess] = np.where(level[guess][:, None] > 0.5, ink, 0)
    elif how.startswith("under:"):      # under:#colour:x,y,x,y...: a shape whose upper edge goes through the points
        _, ink, points = how.split(":")
        p = np.float32([int(v) for v in points.split(",")]).reshape(-1, 2)
        yy, xx = np.mgrid[y:y + h, x:x + w].astype(np.float32)
        depth = yy - np.interp(xx, p[:, 0], p[:, 1])
        fill = np.where(depth[..., None] < 2.5, 255, colour(ink)[:3])
        part[:] = np.dstack((fill, np.clip(depth + 1, 0, 1) * 255)).astype(np.uint8)
    elif how.startswith("ink:"):        # only the strokes: these colours, what they enclose and the shadow around them
        rgb = part[..., :3].astype(int)
        ink = np.zeros(rgb.shape[:2], np.uint8)
        for c in how[4:].split(","):
            ink |= ((np.abs(rgb - np.array(colour(c)[:3])).max(2) < 48) & (part[..., 3] > 0)).astype(np.uint8)
        _, parts, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
        ink = np.isin(parts, [k for k in range(1, len(stats)) if stats[k, cv2.CC_STAT_AREA] * 100 >= w * h]).astype(np.uint8)
        ink = cv2.dilate(ink, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
        near = np.zeros(a.shape[:2], np.uint8)
        near[y:y + h, x:x + w] = ink
        see = a[..., 3:].astype(np.float32) / 255       # transparent pixels have no colour to spread
        new = cv2.inpaint(np.rint(a[..., :3] * see).astype(np.uint8), near, 5, cv2.INPAINT_TELEA).astype(np.float32)
        alpha = cv2.inpaint(a[..., 3].copy(), near, 5, cv2.INPAINT_TELEA)[..., None]
        new = np.where(alpha > 0, np.minimum(new * 255 / np.maximum(alpha, 1), 255), 0)
        new = np.rint(np.concatenate((new, alpha), 2)).astype(np.uint8)
        part[:] = np.where(ink[..., None] > 0, new[y:y + h, x:x + w], part)
    elif how.startswith("border:"):     # border:n: lettering on the white border of a logo: a border of n around the rest
        n, dark = map(float, (how[7:] + ",215").split(",")[:2])
        ink = ((a[..., 3] > 128) & (a[..., :3].min(2) < dark)).astype(np.uint8)
        _, parts = cv2.connectedComponents(ink)
        within = parts[y:y + h, x:x + w].copy()
        beyond = parts.copy()
        beyond[y:y + h, x:x + w] = 0
        logo_ = np.isin(parts, np.unique(beyond)[1:])           # what goes on outside the rect
        far = cv2.distanceTransform((~logo_).astype(np.uint8), cv2.DIST_L2, 5)[y:y + h, x:x + w]
        gone = (within > 0) & ~logo_[y:y + h, x:x + w]
        part[gone | (far > 1.6)] = part[gone | (far > 1.6)] | np.uint8([255, 255, 255, 0])
        part[gone] = 255
        part[..., 3] = np.where(far > n, np.minimum(part[..., 3], np.clip((n + 2 - far) / 2, 0, 1) * 255), part[..., 3])
        part[part[..., 3] < 6] = 0
    elif how.startswith("mirror:"):     # mirror:y: the picture above the line y, upside down
        top = 2 * int(how[7:]) - (y + h)
        part[:] = a[top:top + h, x:x + w][::-1].copy()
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
                how = r["how"]
                if how == "coin":       # the English has the colours of the Japanese strokes: its fill and its opaque outline
                    looks = [w.partition("=")[2] for w in r["words"] if w.startswith(("fill=", "stroke="))]
                    inks = [c for v in looks for c in re.findall(r"#[0-9a-f]+", v) if len(c) in (4, 7)]
                    how = "ink:" + ",".join(inks)
                remove(upright(picture, r["turn"]), rect(part), how)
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
            if len(new) != len(old):
                raise ValueError(f"{source} {offset}: the redrawn GIM has {len(new)} bytes, the original {len(old)}")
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


def keep(path, data):
    """Write a cache file in one step: checks that run side by side share the caches."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(f"{path.name}.{os.getpid()}")
    part.write_bytes(data)
    try:
        part.replace(path)
    except PermissionError:         # Windows, while another process reads the same finished file
        part.unlink()


@lru_cache(None)
def fonts():
    """A hash of every font file."""
    return hashlib.sha1(b"".join(f.name.encode() + f.read_bytes() for f in sorted(FONTS.glob("*.ttf")))).digest()


def encoded(job):
    """(the GIM with its rows drawn, problems), from work/gfxcache/ when neither the table, the tools nor the fonts
    changed."""
    gim, rows = job
    key = hashlib.sha1(b"".join(Path(p).read_bytes() for p in (__file__, gimw.__file__)))
    if any(w.startswith("logo=") for r in rows for w in r["words"]):
        key.update((GFX / "logos.tsv").read_bytes())
    key.update(gim + repr(rows).encode() + fonts())
    path = CACHE / f"{key.hexdigest()}.bin"
    if path.is_file():
        return path.read_bytes(), []
    problems = []
    data = gimw.write(gim, redraw(gimw.read(gim)[1], rows, problems), own_palette=rows[0]["source"] not in TEXT_PALETTE)
    if not problems:
        keep(path, data)
    return data, problems


# The pictures of the system menu show the logo of the limited edition's menu: where its pieces (x, y, w, h, turn in the
# menu's texture) stand in them (scale, x, y; found by template matching).
LOGO = "MENU/LIMITEDMENU/INTEGRATE.FRP", 0x86564
PIECES = [(2, 90, 176, 78, 0), (204, 0, 40, 190, 1), (0, 176, 202, 78, 0)]
PNGS = {"PSP_GAME/PIC0.PNG": [(0.812, 157, 56), (0.814, 135, 107), (0.8, 11, 112)],
        "PSP_GAME/PIC1.PNG": [(1.045, 240, 64), (1.035, 213, 130), (1.031, 52, 136)],
        "PSP_GAME/ICON0.PNG": [(0.348, 74, 16), (0.352, 64, 38), (0.344, 11, 40)]}
# The same logo in the pictures of a save of the limited modes: PNGs in one container, each in a place of a fixed size.
SAVES = disc.FILES + "SYSTEM/UTILITYL/INTEGRATE.FRP"
FACE = [(0.264, 54, 7), (0.26, 47, 24), (0.264, 7, 25)]      # beside a character
SAVE_PLACES = {"ICON0.PNG": [(0.336, 73, 17), (0.332, 65, 38), (0.332, 13, 40)],
               **{f"ICON{i}.PNG": FACE for i in range(1, 9)}, "ICON_EMPTY.PNG": FACE,
               "PIC1.PNG": [(1.03, 241, 65), (1.04, 212, 130), (1.03, 52, 136)]}


def pngs(d):
    """{path in the image: new file} of the pictures of the system menu and of the saves: what the redraw changed in the
    logo, laid over them."""
    data = d.read(LOGO[0])
    old = gimw.read(data, LOGO[1])[1]
    rows = next(r for s, o, r in group("limited") if path_of(s) == LOGO[0] and int(o, 16) == LOGO[1])
    new = redraw(old, rows)
    out = {path: with_logo(d.file(path), places, old, new) for path, places in PNGS.items()}
    box = bytearray(d.file(SAVES))
    for name, (at, size) in frp(box).items():
        was = bytes(box[at:at + size])
        whole = png = with_logo(was, SAVE_PLACES[name], old, new, name == "ICON_EMPTY.PNG")
        for step in (1, 2, 4, 6):
            if len(png) > size:
                png = small_png(whole, was, step)
        if len(png) > size:
            raise ValueError(f"{SAVES} {name}: {len(png)} bytes, room for {size}")
        box[at:at + size] = png.ljust(size, b"\0")
    out[SAVES] = bytes(box)
    return out


def frp(data):
    """{name: (offset, size)} of the files in a container: header size, count, header size, offsets, sizes, 32-byte names."""
    count = struct.unpack_from("<I", data, 4)[0]
    offsets, sizes = (struct.unpack_from(f"<{count}I", data, 8 + 4 * count * k) for k in (0, 1))
    names = [bytes(data[96 + 32 * i:128 + 32 * i]).split(b"\0")[0].decode("ascii") for i in range(count)]
    return dict(zip(names, zip(offsets, sizes)))


def small_png(png, was, step):
    """The RGB picture in fewer bytes: the best of every row filter, alone or by the usual guess, and zlib strategy. What
    differs from the picture `was` is rounded to multiples of step."""
    a, before = (np.asarray(Image.open(io.BytesIO(p)).convert("RGB")).astype(np.int16) for p in (png, was))
    drawn = (a != before).any(2, keepdims=True)
    a = np.where(drawn, np.minimum((a + step // 2) // step * step, 255), a)
    high, wide = a.shape[:2]
    left, up, both = (np.zeros_like(a) for _ in range(3))
    left[:, 1:], up[1:], both[1:, 1:] = a[:, :-1], a[:-1], a[:-1, :-1]
    guess = left + up - both
    far = [abs(guess - v) for v in (left, up, both)]
    paeth = np.where((far[0] <= far[1]) & (far[0] <= far[2]), left, np.where(far[1] <= far[2], up, both))
    ways = [((a - v) & 255).astype(np.uint8).reshape(high, -1) for v in (0, left, up, (left + up) // 2, paeth)]
    cost = np.array([np.minimum(w, 256 - w.astype(np.int16)).sum(1) for w in ways])
    best = None
    for pick in [np.full(high, k) for k in range(5)] + [cost.argmin(0)]:
        raw = b"".join(bytes([k]) + ways[k][y].tobytes() for y, k in enumerate(pick))
        for strategy in (zlib.Z_DEFAULT_STRATEGY, zlib.Z_FILTERED):
            z = zlib.compressobj(9, zlib.DEFLATED, 15, 9, strategy)
            packed = z.compress(raw) + z.flush()
            if best is None or len(packed) < len(best):
                best = packed

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 2, 0, 0, 0)) + chunk(b"IDAT", best)
            + chunk(b"IEND", b""))


def with_logo(png, places, old, new, dim=False):
    """The PNG with the changes from the old to the new logo; dim: the picture shows the logo darkened."""
    changed = cv2.dilate((old != new).any(2).astype(np.uint8), np.ones((3, 3), np.uint8)).astype(np.float32)
    im = Image.open(io.BytesIO(png))
    a = np.asarray(im.convert("RGBA")).astype(np.float32)
    for (x, y, w, h, turn), (s, px, py) in zip(PIECES, places):
        def piece(v):
            v = np.ascontiguousarray(np.rot90(v[y:y + h, x:x + w], turn)).astype(np.float32)
            return cv2.resize(v, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        m, alpha, was = piece(changed), piece(new[..., 3]) / 255, piece(old[..., 3]) / 255
        ink = piece(new[..., :3] * (new[..., 3:] / 255.0))
        part = a[py:py + m.shape[0], px:px + m.shape[1]]
        if dim:                 # how dark: from the lettering as it was
            before = piece(old[..., :3] * (old[..., 3:] / 255.0))[:part.shape[0], :part.shape[1]]
            solid = was[:part.shape[0], :part.shape[1]] > 0.97
            gain, base = np.polyfit(before[solid].ravel(), part[..., :3][solid].ravel(), 1)
            ink = ink * gain + base * alpha[..., None]
        m, alpha, was, ink = (v[:part.shape[0], :part.shape[1]] for v in (m, alpha, was, ink))
        bare = ((m > 0.3) & (was > 0.2) & (alpha < 0.98)).astype(np.uint8)      # the old logo showed, the new one not
        if im.mode == "RGBA":
            part[..., 3] = np.where(bare, 0, part[..., 3])
        else:                   # guessed without the old lettering, its pink rim and what the new logo covers
            gone = ((m > 0.3) & (was > 0.2)).astype(np.uint8)
            gone |= cv2.dilate(gone, np.ones((3, 3), np.uint8)) & (part[..., 0] - part[..., 1] > 20)
            guess = cv2.inpaint(part[..., :3].astype(np.uint8), gone, 3, cv2.INPAINT_TELEA)
            rim = (gone > 0) & (alpha < 0.98)
            part[..., :3] = np.where(rim[..., None], guess, part[..., :3])
        m = m[..., None]
        part[..., :3] = part[..., :3] * (1 - m * alpha[..., None]) + ink * m
        part[..., 3] = np.maximum(part[..., 3], 255 * alpha * m[..., 0])
    f = io.BytesIO()
    Image.fromarray(np.clip(np.rint(a), 0, 255).astype(np.uint8)).convert(im.mode).save(f, "PNG", optimize=True)
    return f.getvalue()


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


def misspelled(rows):
    """The letters of a battle banner spread over the sprites of its image, when they do not add up to whole words."""
    letters = re.sub("[^A-Z]", "", "".join(r["text"].upper() for r in rows if r["text"] != "-"))
    if any(0 < len(r["text"].strip("-!.")) <= 3 for r in rows) and not re.fullmatch(f"(?:{BANNER})+", letters):
        return letters


def audit(job):
    """What the rects of one image miss: art changed more than 2 px outside all of them, and crumbs of the Japanese that
    a transparent clear left standing at its edge."""
    source, offset, rows, old = job
    new = redraw(old, rows, [])
    free, cleared = np.ones(old.shape[:2], bool), np.zeros(old.shape[:2], bool)
    for r in rows:
        clear = r["clear"].split(";") if r["clear"] != "-" else []
        for part in clear + ([r["box"]] if r["box"] != "-" else []):
            x, y, w, h = rect(part)
            upright(free[..., None], r["turn"])[max(y - 2, 0):y + h + 2, max(x - 2, 0):x + w + 2] = False
        for x, y, w, h in map(rect, clear if r["how"] == "clear" else []):
            upright(cleared[..., None], r["turn"])[y:y + h, x:x + w] = True
    out = []
    hurt = free & (old[..., 3] > 16) & (np.abs(old.astype(np.int16) - new).max(2) > 24)
    if hurt.any():
        out.append(f"changed outside its rects: {source} {offset}: {hurt.sum()} pixels")
    if cleared.any():
        inked, left = (old[..., 3] > 40).astype(np.uint8), (new[..., 3] > 40).astype(np.uint8)
        _, whole = cv2.connectedComponents(inked, connectivity=8)
        cut = np.unique(whole[cleared & (inked > 0)])
        count, parts, stats, _ = cv2.connectedComponentsWithStats(left, connectivity=8)
        for k in range(1, count):
            at = parts == k
            if stats[k, cv2.CC_STAT_AREA] <= 40 and np.isin(whole[at], cut).all() and (old[at] == new[at]).all():
                y, x = np.argwhere(at)[0]
                out.append(f"left of the Japanese: {source} {offset}: {stats[k, cv2.CC_STAT_AREA]} pixels at stored {x},{y}")
    return out


def check():
    d, problems = disc.Disc(), []
    for name in logos():
        design(name, 1, problems)
    edits(d, problems=problems)
    images =[image for name in groups() for image in group(name)]
    for source, offset, rows in images:
        problems += [f"torn: {source} {offset}: {text!r} is not inside one sprite"
                     for text in torn(d.read(path_of(source)), int(offset, 16), rows)]
        if source.startswith("BATTLESKIN/") and misspelled(rows):
            problems.append(f"misspelled: {source} {offset}: {misspelled(rows)}")
    with ProcessPoolExecutor(JOBS) as pool:
        jobs = [(s, o, rows, gimw.read(d.read(path_of(s)), int(o, 16))[1]) for s, o, rows in images]
        problems += [p for found in pool.map(audit, jobs, chunksize=4) for p in found]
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
        if verdict == "drawn by cardart.py" and re.search(r"(lettering|sign|writing) in art", r["note"]):
            problems.append(f"writing in the art without a row of its own in scope.tsv: {key[0]} {r['note']}")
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
