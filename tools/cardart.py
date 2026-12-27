"""cardart.py: the pictures of the cards with their text in English, typeset from script/ at build time.

    python -X utf8 tools/cardart.py sheet OUT.png [ZOOM] CARD [...]      original above, English below (L pictures)
    python -X utf8 tools/cardart.py demo OUT.png CARD [...]              the same for climax demos
    python -X utf8 tools/cardart.py check                                every text fits its place

A card has CARD/<series>/<id>_L (256x256, the card 183x256 at the top left) and _M (half of it); climax cards also stand in
CLIMAX/<series>/<id>/DEMOCLIMAX.GMO, whole at twice the size or as a strip with only the text at 1.88. The frame is the
same on every card of a type, so all places are fixed, in pixels of the upright L picture (climax cards lie on their side).
What is painted: the name plate (clean plates come from comparing all cards of a colour), the trait plates, the flavour
line and the rules box, which grows upwards when the English needs it. Everything else keeps its exact pixels.

Series logos: tools/cardlogo.py. Card numbers and the copyright line stay.Pictures are cached in work/cards/ by the hash of their inputs."""
import csv
import hashlib
import json
import pickle
import re
import struct
import sys
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFont

import brp
import cardlogo
import disc
import eboot
import gfx
import gimw

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "work/cards"
JOBS = 8
FINE = 4            # letters are drawn this much larger and averaged down

# x0, x1 and the bottom of the rules box; the highest it may reach; characters of a Japanese line in it
# plate, traits: x0, y0, x1, y1; flavour: middle, width, and its bottom (None = above the rules box)
CH = {"rules": (9, 173, 223), "top": 150, "chars": 35.5, "plate": (60, 227, 150, 238), "name": (63, 227.6, 147, 237),
      "traits": [(86, 239, 125, 246), (127, 239, 166, 246)], "flavour": (91, 158, None)}
EV = {**CH, "rules": (9, 173, 229), "plate": (60, 233, 150, 244), "name": (63, 233.6, 147, 243), "traits": []}
CX = {"rules": (7, 93, 248), "top": 196.5, "chars": 19, "plate": (152, 232, 241, 244), "name": (156, 233, 237, 243.2),
      "traits": [], "flavour": (172, 148, 230.5)}
LAYOUT = {"CH": CH, "EV": EV, "CX": CX}
LINE = 5.8          # height of a Japanese rules line
FLAVOUR = 8.4       # and of a flavour line
FULL, STRIP = (2.0, 1, -144), (1.88, 15.6, -367.6)       # climax demos: scale, x and y shift against the L picture
# cards whose Japanese flavour line stands elsewhere: its middle, its room, and how far its letters rise above the usual
# (less than 0: all its lines stand that much lower)
LINES = {"SY_WE09_21": (212, 84, 0), "NS_W04_094": (91, 158, 3), "IM_SE04_17SP": (91, 158, -9),
         "AB_W11_073": (172, 112, 0), "FH_SE03_025V1": (172, 148, 1.7)}      # the last has readings above its line
LOW = {"NS_W04_048": 253}       # the card whose rules box ends lower than all others
READING = {"FS_S03_024", "FS_S03_025", "FS_S03_049", "NS_W04_100"}      # the reading over the name rises above its plate
ODD = {"SY_W08_075:B31A0": (1.92, -5, -357)}

BODY, SPARE = "RobotoCondensed-wght.ttf", "MPLUS1p-Medium.ttf"
ICONS = {"ea40": "AUTO", "ea41": "CONT", "ea42": "ACT"}  # as on the English cards; the others are the game's icons
TOKEN = re.compile(r"\[(ea[0-9a-f]{2})\]")
HEART = re.compile(r"\[ea(4f|5e|68)\]")         # hearts on the printed cards; the game's icon sheet has nothing there


@lru_cache(None)
def face(name, size, weight):
    f = ImageFont.truetype(str(ROOT / "fonts" / name), size)
    if name == BODY:
        f.set_variation_by_axes([weight])
    return f


@lru_cache(None)
def has(char):
    return face(BODY, 64, 400).getmask(char).getbbox() is not None and \
        bytes(face(BODY, 64, 400).getmask(char)) != bytes(face(BODY, 64, 400).getmask("\uffff"))


def runs(text):
    """[(font file, text)]: letters the body font lacks come from the Japanese one."""
    out = []
    for c in text:
        name = BODY if c == " " or has(c) else SPARE
        if out and out[-1][0] == name:
            out[-1][1] += c
        else:
            out.append([name, c])
    return out


@lru_cache(20000)
def width(text, size, weight):
    """In the unit of size (both are taken at 100 px)."""
    return sum(face(name, 100, weight).getlength(t) for name, t in runs(text)) * size / 100


class Canvas:
    """An RGBA picture addressed in card pixels: X = scale * x + dx."""

    def __init__(self, pixels, scale=1.0, dx=0, dy=0):
        self.a, self.s, self.dx, self.dy = pixels, scale, dx, dy

    def box(self, x0, y0, x1, y1):
        """Slices of a card rectangle, cut to the picture."""
        h, w = self.a.shape[:2]
        x0, x1 = (min(max(round(self.s * x + self.dx), 0), w) for x in (x0, x1))
        y0, y1 = (min(max(round(self.s * y + self.dy), 0), h) for y in (y0, y1))
        return slice(y0, y1), slice(x0, x1)

    def over(self, where, alpha, colour):
        """Lay a colour over slices with an alpha map (0..1)."""
        part = self.a[where].astype(np.float32)
        a = np.broadcast_to(alpha, part.shape[:2])[..., None]
        d = part[..., 3:] / 255
        both = a + d * (1 - a)
        c = (np.float32(colour) * a + part[..., :3] * d * (1 - a)) / np.where(both > 0, both, 1)
        new = np.concatenate((c, both * 255), 2)
        self.a[where] = np.where(a > 0.004, np.clip(np.rint(new), 0, 255), part).astype(np.uint8)

    def mask(self):
        h, w = self.a.shape[:2]
        return Image.new("L", (w * FINE, h * FINE))

    def text(self, image, x, y, text, size, weight, squeeze=1.0):
        """Draw text into a fine mask, baseline at y; its width in card pixels."""
        k = self.s * FINE
        at = 0.0
        for name, t in runs(text):
            f = face(name, max(4, round(size * k)), weight)
            real = f.getlength(t) or 1
            if squeeze > 0.995:
                ImageDraw.Draw(image).text(((x + at) * k + self.dx * FINE, y * k + self.dy * FINE), t, font=f, fill=255,
                                           anchor="ls")
            else:
                asc, desc = f.getmetrics()
                line = Image.new("L", (int(real) + 8, asc + desc))
                ImageDraw.Draw(line).text((2, asc), t, font=f, fill=255, anchor="ls")
                line = line.resize((max(1, round(line.width * squeeze)), line.height), Image.BOX)
                place = round((x + at) * k + self.dx * FINE), round(y * k + self.dy * FINE) - asc
                image.paste(255, (*place,), line)
            at += real / k * squeeze
        return at

    def lay(self, image, colour, gain=1.0):
        """Average the mask down and lay it over the picture."""
        m = np.asarray(image, np.float32) / 255
        h, w = self.a.shape[:2]
        m = m.reshape(h, FINE, w, FINE).mean((1, 3))
        self.over((slice(None), slice(None)), np.clip(m * gain, 0, 1), colour)
        return m


# ---- layout of the English

def words(text):
    """[[item]] per line of the text: an item is (kind, value), kinds word and icon, with True when a blank follows."""
    out = []
    for line in text.split("§"):
        items = []
        for w in line.split(" "):
            parts = [p for p in re.split(r"(\[ea[0-9a-f]{2}\])", w) if p]
            for i, p in enumerate(parts):
                m = TOKEN.fullmatch(p)
                items.append(("icon", m[1], i == len(parts) - 1) if m else ("word", p, i == len(parts) - 1))
        out.append(items)
    return out


def bold(word):
    letters = re.sub(r"[^A-Za-z]", "", word)
    return 720 if len(letters) > 2 and letters.isupper() and letters not in ("SOS", "ART") else 430


def item_width(item, size):
    kind, value, _ = item
    if kind == "icon":
        return width(ICONS[value], size * 0.86, 800) + size * 0.4 if value in ICONS else size * 1.02
    return width(value, size, bold(value))


def wrap(text, size, room):
    """Lines of items that fit the room."""
    lines, gap = [], width(" ", size, 430)
    for items in words(text):
        line, used = [], 0.0
        i = 0
        while i < len(items):
            j = i
            while not items[j][2] and j + 1 < len(items):
                j += 1
            group = items[i:j + 1]              # no blank inside: stays together
            w = sum(item_width(x, size) for x in group)
            if line and used + w > room:
                lines.append(line)
                line, used = [], 0.0
            line += group
            used += w + gap
            i = j + 1
        lines.append(line)
    return lines


def fit_rules(texts, place):
    """(size, line height, lines) of the rules, the largest letters whose box stays under the limit."""
    x0, x1, bottom = place["rules"]
    size = 7.0
    while True:
        lines = [line for t in texts for line in wrap(t, size, x1 - x0 - 5)]
        pitch = size * 0.94
        if len(lines) * pitch + 3 <= bottom - place["top"] or size <= 4.4:
            return size, pitch, lines
        size -= 0.2


# ---- taking the Japanese out

def erase(c, x0, y0, x1, y1, soft):
    """Guess what is under dark lettering in a card rectangle; soft: inside a rules box, else a flavour line."""
    where = c.box(x0, y0, x1, y1)
    part = c.a[where]
    if min(part.shape[:2]) < 3:
        return
    seen = part[..., 3] > 0
    rgb = part[..., :3].copy()
    grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    k = int(7 * c.s) | 1
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))
    ink = mask = cv2.morphologyEx(grey, cv2.MORPH_BLACKHAT, kernel) > 14
    if not soft:                # flavour lines have a white halo, which stands out over dark art
        mask = ink | (cv2.morphologyEx(grey, cv2.MORPH_TOPHAT, kernel) > 22)
    edge = 3 if soft else 2 * round(c.s) + 1        # the soft edge of a letter is as wide as the picture's scale
    mask = cv2.dilate(mask.astype(np.uint8), np.ones((edge, edge), np.uint8))
    if mask.all():              # nothing left to guess from: inpaint would give the letters back. The halo is a fair guess
        mask = cv2.dilate(ink.astype(np.uint8), np.ones((3, 3), np.uint8))
    filled = cv2.inpaint(rgb, mask, 3, cv2.INPAINT_TELEA)
    filled = cv2.GaussianBlur(filled, (0, 0), (1.6 if soft else 1.0) * c.s, borderType=cv2.BORDER_REPLICATE)
    if not soft:                # only near the letters, with a soft edge
        near = cv2.GaussianBlur(cv2.dilate(mask, np.ones((3, 3), np.uint8)).astype(np.float32), (0, 0), 0.7 * c.s)
        near = np.maximum(near, mask)[..., None]
        filled = np.rint(filled * near + rgb * (1 - near)).astype(np.uint8)
    alpha = part[..., 3]
    if alpha.min() < 255:       # the strips: letters are opaque on a see-through box or band
        wide = k if soft else min(int(60 * c.s), alpha.shape[1] // 2) | 1
        alpha = cv2.morphologyEx(alpha.copy(), cv2.MORPH_OPEN, np.ones((k if soft else 1, wide), np.uint8))
        if not soft:
            filled = np.where(alpha[..., None] < part[..., 3:], 255, filled)
    c.a[where] = np.dstack((np.where(seen[..., None], filled, part[..., :3]), alpha)).astype(np.uint8)


def wipe_reading(c, plate):
    """Take the tips of a reading off the rows above the name plate: what differs from the middle value of its row nearby."""
    x0, y0, x1, _ = plate
    where = c.box(x0 + 8, y0 - 2, x1 - 8, y0)
    part = c.a[where][..., :3]
    near = int(20 * c.s) | 1
    side = np.pad(part, ((0, 0), (near // 2, near // 2), (0, 0)), "edge")
    usual = np.median(np.lib.stride_tricks.sliding_window_view(side, near, 1), axis=3)
    odd = (abs(part - usual).max(2) > 16).astype(np.uint8)
    odd = cv2.dilate(odd, np.ones((1, 3), np.uint8))[..., None]
    c.a[where][..., :3] = np.where(odd, np.rint(usual), part)


def old_top(c, place, abilities):
    """Upper edge of the Japanese rules box: where its light tint begins, near the height its text needs."""
    x0, x1, bottom = place["rules"]
    if not abilities:
        return bottom
    n = sum(int(np.ceil(sum(0.55 if x.isascii() else 1 for x in TOKEN.sub("自", part)) / place["chars"]))
            for t in abilities for part in t.split("§"))
    guess = bottom - LINE * n - 3
    grey = cv2.cvtColor(c.a[c.box(x0 + 1, bottom - 75, x1 - 1, bottom)][..., :3].copy(), cv2.COLOR_RGB2GRAY)
    rows = np.median(grey.astype(np.float32), axis=1)
    best = None
    for y in np.arange(guess - LINE - 1, min(guess + LINE + 1, bottom - LINE), 1 / c.s):
        i = round((y - (bottom - 75)) * c.s)
        if i < 3 or i + 3 > len(rows):
            continue
        step = rows[i:i + 3].mean() - rows[i - 3:i].mean() - abs(y - guess) * 0.8
        if best is None or step > best[0]:
            best = step, y
    return min(best[1] if best else guess, guess)


# ---- one picture

def icon(sheet, code):
    n = int(code, 16) - 0xEA40
    return sheet[n // 16 * 16:n // 16 * 16 + 16, n % 16 * 16:n % 16 * 16 + 16]


def draw_rules(c, place, texts, top, icons):
    x0, x1, bottom = place["rules"]
    size, pitch, lines = fit_rules(texts, place)
    top = min(top, bottom - len(lines) * pitch - 3)
    where = c.box(x0, top, x1, bottom)
    c.over(where, 0.66, (255, 255, 255))
    edge = c.box(x0, top, x1, top + 1)
    c.over(edge, 0.5, (255, 255, 255))
    black, tags = c.mask(), c.mask()
    gap = width(" ", size, 430)
    y = top + (bottom - top - len(lines) * pitch) / 2 + size * 0.8
    for line in lines:
        x = x0 + 2.5
        for item in line:
            kind, value, blank = item
            w = item_width(item, size)
            if kind == "word":
                c.text(black, x, y, value, size, bold(value))
            elif value in ICONS:
                k = c.s * FINE
                corner = (x * k + c.dx * FINE, (y - size * 0.76) * k + c.dy * FINE,
                          (x + w - 0.12 * size) * k + c.dx * FINE, (y + size * 0.12) * k + c.dy * FINE)
                ImageDraw.Draw(black).rounded_rectangle(corner, size * 0.12 * k, fill=255)
                c.text(tags, x + size * 0.14, y - size * 0.06, ICONS[value], size * 0.86, 800)
            else:
                spot = c.box(x, y - size * 0.82, x + size, y + size * 0.18)
                h, wide = (s.stop - s.start for s in spot)
                if h and wide:
                    small = cv2.resize(icon(icons, value), (wide, h), interpolation=cv2.INTER_AREA)
                    part = c.a[spot].astype(np.float32)
                    a = small[..., 3:].astype(np.float32) / 255
                    part[..., :3] = small[..., :3] * a + part[..., :3] * (1 - a)
                    c.a[spot] = np.rint(part).astype(np.uint8)
            x += w + (gap if blank else 0)
        y += pitch
    c.lay(black, (12, 12, 12), 1.35)
    c.lay(tags, (255, 255, 255), 1.3)
    return top


def flavour_lines(text, room):
    """(size, lines): the translator's line breaks where they fit, else lines of even length."""
    for size in np.arange(7.4, 6.5, -0.2):
        lines = wrap(text, size, room)
        if len(lines) == text.count("§") + 1:
            return size, lines
    whole, size = " ".join(text.replace("§", " ").split()), 7.4
    while len(wrap(whole, size, room)) > 3 and size > 5.4:
        size -= 0.2
    count, narrow = len(wrap(whole, size, room)), room
    while narrow > 30 and len(wrap(whole, size, narrow - 2)) == count:
        narrow -= 2
    return size, wrap(whole, size, narrow)


def draw_flavour(c, place, text, bottom, band):
    """band: upper edge of the light band the picture has already."""
    middle, room, _ = place["flavour"]
    size, lines = flavour_lines(text, room - 6)
    pitch = size * 1.02
    top = bottom - len(lines) * pitch - 0.6
    where = c.box(middle - room / 2, top, middle + room / 2, max(top, min(bottom, band)))
    h, w = (s.stop - s.start for s in where)
    t = np.linspace(0, 1, max(w, 1), dtype=np.float32)
    c.over(where, np.broadcast_to(np.clip(np.minimum(t, 1 - t) * 4, 0, 1) * 0.4, (h, w)), (255, 255, 255))
    ink = c.mask()
    gap = width(" ", size, 430)
    y = top + size * 0.86
    for line in lines:
        long = sum(item_width(i, size) + (gap if i[2] else 0) for i in line) - gap
        x = middle - long / 2
        for item in line:
            if item[0] == "word":
                c.text(ink, x, y, item[1], size, 480)
            x += item_width(item, size) + (gap if item[2] else 0)
        y += pitch
    glow = np.asarray(ink.resize((c.a.shape[1], c.a.shape[0]), Image.BOX), np.float32) / 255
    k = 2 * int(round(c.s)) + 1
    glow = cv2.GaussianBlur(cv2.dilate(glow, np.ones((k, k), np.uint8)), (0, 0), 0.6 * c.s)
    c.over((slice(None), slice(None)), np.clip(glow * 0.6, 0, 0.6), (255, 255, 255))
    c.lay(ink, (10, 10, 10), 1.35)
    return top


def one_line(c, rect, text, size, weight, ink, outline=None):
    """A centred line, squeezed to the rectangle."""
    x0, y0, x1, y1 = rect
    long = width(text, size, weight)
    while long > (x1 - x0) / 0.8 and size > 5.2:
        size -= 0.1
        long = width(text, size, weight)
    squeeze = min(1.0, (x1 - x0) / long)
    m = c.mask()
    c.text(m, (x0 + x1 - long * squeeze) / 2, (y0 + y1) / 2 + size * 0.355, text, size, weight, squeeze)
    if outline:
        flat = np.asarray(m.resize((c.a.shape[1], c.a.shape[0]), Image.BOX), np.float32) / 255
        k = 2 * int(round(c.s)) + 1
        halo = cv2.GaussianBlur(cv2.dilate(flat, np.ones((k, k), np.uint8)), (0, 0), 0.6 * c.s)
        c.over((slice(None), slice(None)), np.clip(halo, 0, 1) * 0.6, outline)
    c.lay(m, ink, 1.25)
    return squeeze


def paint(c, card, plates, icons, place=None, only=None):
    """The English of a card on its canvas; only: rules or plate, for a picture with that piece alone.
    Returns where the series logo went on the art."""
    logo = None if place else card.get("logo")          # a picture with a place of its own holds no logo
    if not place:
        sign(c, card)
    place = place or LAYOUT[card["type"]]
    if logo:
        cardlogo.clean(c, logo)
    taken = []
    if only == "plate":
        card = {**card, "jp_rules": [], "jp_flavour": ""}
    elif only == "rules":
        card = {**card, "name": "", "jp_flavour": ""}
    x0, x1, bottom = place["rules"]
    if "low" in card:
        bottom = card["low"]
        place = {**place, "rules": (x0, x1, bottom)}
    top = old_top(c, place, card["jp_rules"])
    if card.get("reading") and only != "rules":
        wipe_reading(c, place["plate"])
    middle, room, base = place["flavour"]
    middle, room, higher = card.get("line", (middle, room, 0))
    place = {**place, "flavour": (middle, room, base)}
    old = card["jp_flavour"].strip("\u3000 §")
    n = card["jp_flavour"].count("§") + 1 if old else 0
    if n:
        low = (base or top) - min(higher, 0)
        higher = max(higher, 0)
        whole = len(card["jp_flavour"]) <= 28           # a break the picture may not have
        long = max(sum(1.9 if x.isascii() else 3.4 for x in line) for line in ([old] if whole else old.split("§")))
        half = min(long + 7, room / 2 + 10)
        # the lines may stand a little higher or lower than reckoned: their feet stayed as crumbs under the English; on a
        # climax they stand on a band of their own, and a strip of art below it stays
        over, under = (1, -1) if base else (4, 4)
        erase(c, middle - half, low - FLAVOUR * n - over - higher, middle + half, low + under, False)
    if card["jp_rules"]:
        erase(c, x0, top, x1, bottom, True)
        top = draw_rules(c, place, card["rules"], top, icons)
        taken.append((x0, top, x1, bottom))
    if n and card["flavour"].strip():
        up = draw_flavour(c, place, card["flavour"], base or top - 0.8, low - FLAVOUR * n)
        taken.append((middle - room / 2, up, middle + room / 2, base or top))
    clean = plates[card["type"], card["colour"]]
    for rect, patch in zip([place["plate"], *place["traits"]], clean):
        i = 0 if rect == place["plate"] else 1 + place["traits"].index(rect)
        text = card["name"] if not i else card["slots"][i - 1]
        if not text:
            continue
        where = c.box(*rect)
        h, w = (s.stop - s.start for s in where)
        if not h or not w:
            continue
        c.a[where][..., :3] = cv2.resize(patch, (w, h), interpolation=cv2.INTER_CUBIC) if c.s != 1 else patch
        if not i:
            one_line(c, place["name"], text, 8.6, 640, (255, 255, 255), (20, 20, 20))
        else:
            one_line(c, (rect[0] + 2, rect[1], rect[2] - 2, rect[3]), text, 5.9, 560, (16, 12, 0))
    return cardlogo.draw(c, logo, card["type"], taken) if logo else None


# ---- writing inside the art

# Hand-written signs (docs/decisions.md D18), {card: [(what the Japanese is taken from, [(box, English)], ink, chalk)]}.
# That is a rectangle on white paper, or a polygon where characters stand close: ink is what is darker than the paper,
# chalk what is lighter than the board; or (dark, light or red, polygon) for strokes on a drawn background.
SIGNS = {
    "MK_S11_104": [([(22, 198, 98, 233), (98, 198, 235, 230.4)],
                    [((25, 203, 56, 226), "Yay!"), ((69, 202, 234, 226), "Milky Holmes Assembles!")], (40, 56, 56), False)],
    # the polygon takes what the last stroke leaves beside the heart; the small line is すずか書
    "NA_W12_050": [([(57, 191, 200.5, 229), [(194, 214), (200.8, 214), (200.8, 219), (200.2, 223), (194, 223)]],
                    [((97, 196, 213, 221), "Get Well Soon"), ((155, 219, 198, 227.5), "Written by Suzuka")],
                    (24, 24, 24), False)],
    "SY_W08_050": [
        # どんぐり, the name of the café, beside a drawn acorn
        ([[(101.5, 117), (117, 114.5), (174, 118), (174, 143), (168, 147), (162, 148), (148, 157), (115.5, 157),
           (112.5, 154), (111.5, 147), (107, 145), (106.2, 143), (103.8, 130.7)]],
         [((109, 119, 175, 146), "Acorn")], (150, 186, 186), True),
        # 焼きソバ on the menu, cut off by a sleeve
        ([[(28, 148.8), (42.3, 148.2), (41.5, 150.5), (37.5, 153.4), (32.8, 154.8), (28.4, 155.2)]],
         [((28.8, 148.8, 39.5, 154.4), "Yaki")], (150, 186, 186), True),
        # and on the wall; キ of the same word on a paper that leaves the picture
        ([(230.3, 122, 251, 147.5)], [((230.8, 130, 251, 138.5), "Yaki-"), ((230.8, 138, 251, 146.5), "soba")],
         (70, 70, 74), False),
        ([[(251, 179), (254.3, 177.5), (254.3, 191.5),(249.2, 188.5), (249.2, 182.5)]],
         [((249.5, 180, 255, 189.5), "K")], (70, 70, 74), False)],
    # 団長 on Haruhi's desk sign
    "SY_W08_010": [([("light", [(74.5, 126), (80.5, 126), (80.5, 141), (78.8, 150), (67.5, 148), (70, 138)])],
                    [((64.5, 134.5, 86.5, 142.5), "Chief", 101)], (225, 225, 222), False)],
    # 角川書店; the apron's fold runs through it
    "SY_W08_015": [([("dark", [(61.5, 160.5), (72, 160.5), (74, 168), (82, 168), (100, 164.5), (108, 166), (108, 185.5),
                               (77, 185.5), (72, 178), (61.5, 176)])],
                    [((63, 165.5, 107, 175.5), "Kadokawa"), ((72, 175, 101, 184.5), "Shoten")], (22, 28, 58), False)],
    # 超編集長 on the armband
    "SY_W08_058": [([[(31, 139), (45, 131), (58, 130), (65, 136), (68, 149.5), (62, 146.5), (52, 145.8), (43, 148.5),
                      (31, 154)]],
                    [((31.5, 135, 66, 143), "Ultra Editor", -10), ((36, 141.5, 61, 149), "in-Chief", -10)],
                    (30, 8, 8), False)],
    # 萌え…, 寝… on a board that leaves the picture
    "SY_W08_089": [([[(147.4, 36.5), (181.5, 43.3), (181.5, 118.5), (132.5, 100.5)]],
                    [((144, 57, 178, 81), "Moe", 12), ((146, 85, 181, 105), "Sleep", 12)], (14, 14, 14), False)],
    # みくるの冒険 on the magazine
    "SY_W08_090": [([("red", [(78, 141.5), (100, 140.5), (138.5, 139.8), (138, 150.6), (114, 150.6), (100, 151.5),
                              (90, 153), (78, 153.5)], 17, True)],
                    [((80, 141, 138, 151), "Mikuru's Adventure", -3)], (232, 74, 158), False)],
    # 午後七時 / 光陽園前公園にて
    "SY_W08_095": [([("dark", [(54, 26), (72, 26), (82, 98), (63, 98), (56, 70)]),
                     ("dark", [(29, 48), (45, 48), (52, 92), (56, 122), (62, 160), (66, 193), (48, 193), (44, 158),
                               (38, 122), (30, 75)])],
                    [((36, 55, 102, 71), "7:00 p.m.", 80), ((-16, 105, 112, 121), "Koyoen Station Park", 80)],
                    (62, 50, 54), False)],
    # 凛 and 士郎 on scrolls
    "FS_S03_087": [([("dark", [(9.2, 107), (22, 107), (22, 123), (9.2, 123)], 9, True),
                     ("dark", [(37, 103), (49.8, 103), (49.8, 129.5), (37, 129.5)], 9, True)],
                    [((9.5, 107, 22, 122), "Rin"), ((29, 112, 58, 121), "Shirou", 90)], (34, 42, 40), False)],
    # はははははは between two strings
    "MK_S11_096": [([("dark", [(2.3, 61), (10, 65.5), (20, 71), (20, 92), (12, 91), (2.3, 85)], 9, True),
                     ("dark", [(22.5, 74.5), (41.5, 74.5), (42, 98), (32.2, 98), (28.5, 88), (25.5, 84), (22.5, 84)], 9, True),
                     ("dark", [(44, 74), (54, 69), (61.5, 68.5), (61.5, 84), (57.5, 93), (50, 96), (44, 94)], 9, True),
                     ("dark", [(113, 69.5), (126.5, 69.5), (126.5, 75), (120, 76), (113, 73)], 9, True),
                     ("dark", [(128, 57.5), (148, 59.5), (148, 82), (128, 80)]),
                     ("dark", [(149, 61), (168, 61), (168.5, 84), (149, 84)]),
                     ("dark", [(170, 62.5), (180, 62.5), (180, 85), (170, 85)], 9, True)],
                    [((3, 69, 21, 87), "Ha", 20), ((24, 74.5, 43, 93), "Ha"), ((44, 73, 62, 90), "Ha", -14),
                     ((128.5, 61, 147, 79), "Ha", 8), ((150, 64, 168, 82), "Ha", 4), ((170.5, 66, 181, 81), "H")],
                    (22, 20, 34), False)],
    # the monster's cries ワッ and ギャ: the green plate they stand on stays
    "BN_WSP_028": [([("fill", [(132, 12), (154, 25.5), (149, 38), (156.5, 46.5), (148, 58.5), (133.5, 51.5), (136.5, 45),
                               (120, 35.5)], (52, 160, 44)),
                     ("fill", [(34.5, 152.5), (39, 160), (37, 169), (42, 174), (47, 175), (50, 182), (47, 189), (38, 190),
                               (22, 194), (13.5, 190), (6.5, 175), (12, 170), (13, 166), (19, 159)], (52, 160, 44))],
                    [((123.5, 18, 152, 37), "WAH", 29, 800), ((139, 38, 153, 57), "!", 29, 800),
                     ((9, 165, 42, 185), "GYA", -29, 800)],
                    (250, 252, 250), False)],
    # 開運 on a votive tablet, 神 on the box behind it
    "MF_S13_106": [([("red", [(131.5, 11), (151, 13.5), (151, 33.5), (131.5, 30.5)], 9, True),
                     ("red", [(156, 15), (176, 15), (176, 39.5), (156, 34)], 9, True)],
                    [((130, 25, 176, 36), "Good Luck", 9)], (186, 28, 44), False),
                   ([("dark", [(108.5, 5), (123, 7), (123, 18), (117, 22), (112, 20)])],
                    [((108.5, 7, 122, 18.5), "God", 8)], (36, 10, 10), False)],
    # 義理 (a gift out of duty) on the tag, legible in the demo; みくる on the chocolate
    "SY_W08_073": [([("fill", [(146.8, 181), (153, 184), (148.5, 195), (141.5, 192.5)], (252, 248, 252))],
                    [((138.5, 184.5, 156.5, 192), "Duty", 113, 600)], (96, 84, 100), False),
                   ([("light", [(83, 216), (88, 212), (94, 206), (97, 207), (99, 211), (92, 216.5), (87, 220.5), (84.5, 220)],
                      9, True)],
                    [((83.5, 208.5, 101.5, 217.5), "Mikuru", -34, 600)], (246, 232, 204), False)],
    # プリコグ
    "IM_SE04_27": [([("dark", [(5, 143), (15, 137), (17, 128), (27, 127), (32, 137), (38, 133), (44, 140), (52, 132),
                               (60, 136), (63, 122), (70, 122), (72, 126), (79, 126), (80, 140), (75, 146), (75, 160),
                               (71, 172), (61, 171), (60, 164), (50, 166), (44, 172), (38, 176), (32, 174), (32, 158),
                               (28, 168), (18, 168), (18, 157), (5, 154)], 27, True),
                     # what it hid: the cloud over the rainbow, the neck with its shadow, the collar, the cloud's edge
                     ("fill", [(15.5, 129.5), (32, 129.5), (32, 147), (15.5, 147)], (255, 255, 252)),
                     ("fill", [(14.5, 129), (15.8, 129.5), (15.8, 147), (14.5, 147)], (255, 255, 120)),
                     ("fill", [(39, 133.5), (57, 134), (66, 149), (71, 161), (64, 168), (40, 164)], (255, 255, 252)),
                     ("fill", [(59, 133), (64, 124), (74.8, 122), (82.3, 138), (75, 146.5), (74, 158), (72, 158), (66, 146)],
                      (255, 235, 204)),
                     ("fill", [(74.8, 121.5), (80, 124), (83, 137), (82.3, 138.5)], (255, 183, 130)),
                     ("fill", [(58.4, 132.6), (59.8, 132), (67.6, 147), (72, 158), (70.8, 158.4), (66.4, 147.6)], (186, 184, 222)),
                     ("fill", [(55.4, 132), (57, 131.5), (66, 148), (71.8, 163), (70.4, 163.4), (64.6, 148.6)], (255, 255, 120))],
                    [((6, 127, 77, 163), "Precog", -6, 800)], (255, 74, 138), False)],
    # 消火器 on the red plate over the extinguisher
    "KW_W11_088": [([("fill", [(5.6, 63), (12.4, 63), (12.2, 88), (5.4, 88)], (166, 26, 8))],
                    [((-2, 71.7, 19.8, 79.3), "FIRE", 90, 600)], (255, 250, 245), False)],
    # 白井 on the gym shirt
    "RG_W10_T07": [([("dark", [(106.5, 174), (113, 174), (122, 180), (123, 204), (108, 204)]),
                     ("dark", [(127, 179), (138, 179), (141, 199), (127, 201)])],
                    [((106, 180, 140, 196), "Shirai")], (36, 40, 40), False)],
    # 日 behind the series logo, and 10日
    "SY_W08_004R": [([("dark", [(152, 27), (164, 27), (164, 53), (152, 53)]),
                      ("dark", [(169, 27), (176, 27), (176, 51), (169, 51)]),
                      ("fill", [(178.3, 30), (180.6, 30), (180.6, 48), (178.3, 48)], (186, 183, 187)),
                      ("fill", [(169, 82), (180.6, 82), (180.6, 98), (169, 98)], (230, 227, 228))],
                     [((138, 33, 161, 50), "Day"), ((166, 83, 180, 98), "th")], (12, 12, 14), False)],
    # 友 and 愛 on the flags
    "SY_W08_036": [([("fill", [(18.5, 71), (31.5, 72.5), (29, 86), (16, 83)], (26, 52, 50))],
                    [((16, 73.5, 31, 83.5), "Friend", 10, 600)], (206, 84, 44), False),
                   ([("fill", [(143, 69), (156.5, 67), (160.5, 79), (146, 81.5)], (27, 38, 32))],
                    [((143.5, 69, 158.5, 80), "Love", -8, 600)], (150, 80, 74), False)],
    # 団長 on the armband
    "SY_W08_052": [([("fill", [(127.8, 121.5), (132.5, 115.5), (140, 113.5), (144, 113.8), (151, 119.5), (158.5, 124.5),
                               (158, 126.2), (146, 126.2), (140, 131), (135.5, 138), (133, 139), (129.3, 130)], (250, 80, 52))],
                    [((130, 118.5, 152, 129.5), "Chief", -42, 600)], (10, 4, 4), False)],
    "SY_W08_103": [([("fill", [(139.5, 111), (147, 101.5), (150, 102), (154.5, 104.5), (154, 111), (149, 118.5),
                               (143.5, 120)], (236, 60, 36))],
                    [((137, 106, 156, 116), "Chief", -50, 600)], (10, 4, 4), False)],
    "SY_W08_104": [([("fill", [(134, 149.5), (147, 141), (155, 138.5), (161, 138.5), (164, 146), (171.5, 151.5), (170, 154.5),
                               (160, 156), (146, 162.5), (143, 161.5), (141, 155.5)], (253, 106, 71))],
                    [((138, 143.5, 168, 157), "Chief", -18, 600)], (10, 4, 4), False)],
    # 待つ女 on the booklet
    "SY_W08_087": [([("dark", [(174, 114.5), (181, 117), (180.5, 125), (177, 134), (172, 141.5), (167.8, 139.5), (168.8, 131),
                               (171, 124)])],
                    [((164.3, 124.5, 187.3, 129.9), "Waiting", 115, 600), ((160.3, 119.9, 183.3, 125.3), "Woman", 115, 600)],
                    (66, 72, 160), False)],
    # ビデオダビング and a camera shop (カメラ店), whose name can't be read
    "FH_SE03_015": [([("dark", [(111.5, 49), (134.5, 41), (134.5, 48.5), (112, 55)]),
                      ("dark", [(134.5, 40), (171.5, 28.5), (171.5, 39), (134.5, 48.5)])],
                     [((114, 36.2, 171, 41.8), "Video Dubbing", -16, 600), ((114, 41.6, 173, 47.2), "Camera Shop", -16, 600)],
                     (52, 62, 104), False)],
    # ラジオ館 in lights
    "MF_S13_110": [([("light", [(37, 41), (47, 33), (58, 27), (73, 20), (72, 30), (68, 39), (62, 44), (54, 49), (43, 56),
                                (39, 50)], 13, True),
                     ("fill", [(79.5, 17.5), (94.5, 10), (95, 18.3), (86, 21.5), (79.5, 28)], (178, 142, 112))],
                    [((36, 30, 74, 45), "Radio", -31, 700), ((77.5, 12, 96.5, 25), "Hall", -31, 700)],
                    (255, 246, 206), False)],
}
MARKER = "Fredoka-wght.ttf"


def wipe_paper(c, x0, y0, x1, y1):
    rows, cols = c.box(x0 - 4, y0 - 4, x1 + 4, y1)          # the name plate below must not bleed in
    y, x = c.box(x0, y0, x1, y1)
    near = c.a[rows, cols]
    dark = np.zeros(near.shape[:2], np.uint8)
    inside = slice(y.start - rows.start, y.stop - rows.start), slice(x.start - cols.start, x.stop - cols.start)
    dark[inside] = near[inside][..., :3].max(2) < 175
    k = 2 * round(1.5 * c.s) + 1
    dark = cv2.dilate(dark, np.ones((k, k), np.uint8))
    near[..., :3] = np.where(dark[..., None] > 0, cv2.inpaint(near[..., :3].copy(), dark, 4, cv2.INPAINT_TELEA),
                             near[..., :3])


def wipe_polygon(c, points, chalk):
    """The writing gives way to the colour around it; nothing outside the polygon changes."""
    inside = np.zeros(c.a.shape[:2], np.uint8)
    cv2.fillPoly(inside, [np.int32([(round(c.s * x + c.dx), round(c.s * y + c.dy)) for x, y in points])], 1)
    red = c.a[..., 0].astype(np.float32)                    # the board is green: chalk of every colour shows in red
    written = red > np.median(red[inside > 0]) + 7 if chalk else red < np.percentile(red[inside > 0], 70) - 12
    k = 2 * round(c.s) + 1
    written = cv2.dilate((written & (inside > 0)).astype(np.uint8), np.ones((k, k), np.uint8)) & inside
    bare = (inside & (1 - written)).astype(np.float32)
    part = c.a[..., :3].astype(np.float32) * bare[..., None]
    size = (0, 0), 5 * c.s
    ground = cv2.GaussianBlur(part, *size) / np.maximum(cv2.GaussianBlur(bare, *size), 1e-4)[..., None]
    c.a[..., :3] = np.where(written[..., None] > 0, np.clip(np.rint(ground), 0, 255), c.a[..., :3]).astype(np.uint8)


def wipe_strokes(c, kind, points, wide=9, flat=False):
    """Thin strokes on a drawn background: what is darker, lighter or redder than all around it, up to wide pixels.
    flat: they give way to the mean colour of the polygon near them, else to what touches them."""
    rows, cols = c.box(min(x for x, _ in points) - 8, min(y for _, y in points) - 8,
                       max(x for x, _ in points) + 8, max(y for _, y in points) + 8)
    near = c.a[rows, cols]
    rgb = near[..., :3].copy()
    grey = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    if kind == "light":
        grey = 255 - grey
    elif kind == "red":
        grey = np.clip(255 + rgb[..., 1].astype(int) - rgb[..., 0], 0, 255).astype(np.uint8)
    k = round(wide * c.s) | 1
    written = cv2.morphologyEx(grey, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))) > 24
    inside = np.zeros(grey.shape, np.uint8)
    cv2.fillPoly(inside, [np.int32([(round(c.s * x + c.dx) - cols.start, round(c.s * y + c.dy) - rows.start)
                                    for x, y in points])], 1)
    k = 2 * round(c.s) + 1
    mask = cv2.dilate(written.astype(np.uint8) & inside, np.ones((k, k), np.uint8)) & inside
    new = cv2.inpaint(rgb, mask, 3, cv2.INPAINT_TELEA)
    if flat:
        bare, size = (inside & (1 - mask)).astype(np.float32), ((0, 0), 3 * c.s)
        mean, near_bare = cv2.GaussianBlur(rgb.astype(np.float32) * bare[..., None], *size), cv2.GaussianBlur(bare, *size)
        mean = np.clip(np.rint(mean / np.maximum(near_bare, 1e-4)[..., None]), 0, 255).astype(np.uint8)
        new = np.where(near_bare[..., None] > 1e-3, mean, new)      # too far from bare ground for a mean
    near[..., :3] = np.where(mask[..., None] > 0, new, rgb)


def sign(c, card):
    """The English of the signs in the art."""
    for gone, texts, ink, chalk in card.get("sign", ()):
        for place in gone:
            if isinstance(place, list):
                wipe_polygon(c, place, chalk)
            elif place[0] == "fill":
                k, m = c.s * FINE, c.mask()
                ImageDraw.Draw(m).polygon([(x * k + c.dx * FINE, y * k + c.dy * FINE) for x, y in place[1]], fill=255)
                c.lay(m, place[2])
            elif isinstance(place[0], str):
                wipe_strokes(c, *place)
            else:
                wipe_paper(c, *place)
        write_sign(c, texts, ink, chalk)


def write_sign(c, texts, ink, chalk):
    """Letters that dance a little like the original's; large ones in chalk are outlines, shaded inside. A third item of
    a text turns it round the middle of its box, clockwise in degrees; a fourth is its weight."""
    turned = [(*t, 420)[:4] for t in texts if len(t) > 2]
    texts = [t for t in texts if len(t) == 2]
    k, m = c.s * FINE, c.mask()
    high, wide = c.a.shape[:2]
    for (x0, y0, x1, y1), text, angle, weight in turned:    #written and turned in the middle, where nothing is cut off
        right, down = (wide / 2 - c.dx) / c.s - (x0 + x1) / 2, (high / 2 - c.dy) / c.s - (y0 + y1) / 2
        level = letters(c, c.mask(), [((x0 + right, y0 + down, x1 + right, y1 + down), text)], weight)[0]
        level = level.rotate(-angle, Image.BICUBIC)
        m = ImageChops.lighter(m, ImageChops.offset(level, round(-right * k), round(-down * k)))
    m, size = letters(c, m, texts, 600 if chalk else 420)
    if chalk and size > 12:
        solid, r = np.asarray(m), 2 * round(0.55 * k) + 1
        core = cv2.erode(solid, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (r, r)))
        m = Image.fromarray(np.where(core > 0, solid * 0.5, solid * 0.85).astype(np.uint8))
    c.lay(m, ink, 1.1)


def letters(c, m, texts, weight):
    """(the mask with the texts in it, the size of the last one)."""
    k, size = c.s * FINE, 0
    for (x0, y0, x1, y1), text in texts:
        font = ImageFont.truetype(str(ROOT / "fonts" / MARKER), 200)
        font.set_variation_by_axes([weight, 100])
        size = min((x1 - x0) / font.getlength(text) * 200, (y1 - y0) / 0.95)
        font = ImageFont.truetype(str(ROOT / "fonts" / MARKER), round(size * k))
        font.set_variation_by_axes([weight, 100])
        at = (x0 + x1) / 2 * k - font.getlength(text) / 2
        for i, letter in enumerate(text):
            tile = Image.new("L", (round(size * k * 1.6),) * 2)
            ImageDraw.Draw(tile).text((tile.width / 2, tile.height / 2), letter, font=font, fill=255, anchor="mm")
            tile = tile.rotate((-4, 3, -2, 5, -3)[i % 5], Image.BICUBIC)
            middle = at + font.getlength(letter) / 2
            line = (y0 + y1) / 2 + (0.3, -0.4, 0.5, -0.2)[i % 4]
            box = font.getbbox(letter, anchor="ls")      # "mm" centres on the ascender and descender: the same for all
            if box[2] > box[0]:
                m.paste(255, (round(middle + c.dx * FINE - tile.width / 2), round(line * k + c.dy * FINE - tile.height / 2)),
                        tile)
            at += font.getlength(letter)
    return m, size


# ---- the game's data

def path_of(card, size):
    return f"CARD/{card.split('_')[0]}/{card}_{size}/{card}_{size}.GIM"


def load(d):
    """{card id: what stands on it} of the 1232 cards the game knows."""
    elf = eboot.Elf(d.eboot())
    doc = {p: json.loads((ROOT / f"script/{p}.json").read_text(encoding="utf-8"))["entries"]
           for p in ("eboot_cards", "eboot_abilities")}
    text = {e["id"]: e for e in doc["eboot_cards"]}
    rules = {n: e for e in doc["eboot_abilities"] for n in e["records"]}
    out = {}
    for k in range(eboot.CARD_COUNT):
        at = eboot.CARDS + eboot.CARD_SIZE * k
        field = {i: elf.words[at + 4 * i] for i in range(9) if at + 4 * i in elf.words}

        def raw(i):
            return elf.raw(field[i]).decode("cp932") if i in field else ""

        def english(i):
            e = text.get(f"eb:{field[i]:x}") if i in field else None
            t = (e["en"] or e["jp"]) if e else raw(i)
            t = HEART.sub("♥", t).replace("--", "—").replace("β", "ß")
            return unicodedata.normalize("NFKC", t).strip()

        def rule(n):
            return HEART.sub("♥", rules[n]["en"])
        numbers = [n for n in struct.unpack_from("<4h", elf.data, elf.offset(at) + 0x2C) if n > 0]
        traits = [english(i) for i in (6, 7) if raw(i)]
        slots = traits if len(traits) == 2 else ["", *traits] if traits else ["", ""]      # a lone trait stands right
        out[raw(0)] = {
            "type": raw(4), "colour": raw(5), "name": english(2), "slots": slots, "flavour": english(8),
            "jp_flavour": raw(8), "rules": [rule(n) for n in numbers if n in rules],
            "jp_rules": [rules[n]["jp"] for n in numbers if n in rules]}
    return out


def upright(pixels, card):
    return np.rot90(pixels) if card["type"] == "CX" else pixels


def with_logos(d, cards):
    """The cards with what cardlogo needs to redraw their series logo, and with the sign in their art."""
    @lru_cache(None)
    def picture(name):
        return upright(gimw.read(d.read(path_of(name, "L")))[1], cards[name])
    logos = cardlogo.places(picture, cards)
    return {n: {**c, **({"logo": logos[n]} if n in logos else {}), **({"sign": SIGNS[n]} if n in SIGNS else {}),
                **({"line": LINES[n]} if n in LINES else {}), **({"low": LOW[n]} if n in LOW else {}),
                **({"reading": True} if n in READING else {})}
            for n, c in cards.items()}


def clean_plates(d, cards):
    """{(type, colour): [the name plate and trait plates without letters]}: names are light on dark plates and traits dark
    on light ones, so at each point a low (high) value of all cards of a colour shows the plate."""
    groups = {}
    for name, card in cards.items():
        groups.setdefault((card["type"], card["colour"]), []).append(name)
    out = {}
    for key, names in groups.items():
        pictures = [upright(gimw.read(d.read(path_of(n, "L")))[1], cards[n]) for n in names[::max(1, len(names) // 90)]]
        place, out[key] = LAYOUT[key[0]], []
        for i, (x0, y0, x1, y1) in enumerate([place["plate"], *place["traits"]]):
            stack = np.stack([p[y0:y1, x0:x1, :3] for p in pictures]).astype(np.float32)
            grey = stack.mean(3)
            order = np.argsort(grey, axis=0)
            pick = order[int(len(order) * (0.3 if i == 0 else 0.8))]
            patch = np.take_along_axis(stack, pick[None, ..., None], 0)[0].astype(np.uint8)
            if i == 0:          # the plate has no detail along its middle: smooth what the letters left
                inner = cv2.GaussianBlur(patch, (0, 0), sigmaX=6, sigmaY=0.3)
                t = np.clip((np.minimum(np.arange(x1 - x0), np.arange(x1 - x0)[::-1]) - 5) / 6, 0, 1)[None, :, None]
                patch = np.rint(patch * (1 - t) + inner * t).astype(np.uint8)
            out[key].append(patch)
    return out


def demos(d):
    """[(card id, path, offset, size)] of the climax demo textures with card text (docs/re/graphics.tsv)."""
    with open(ROOT / "docs/re/graphics.tsv", encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE) if r["source"].startswith("CLIMAX/")]
    return [(r["source"].split("/")[2], r["source"], int(r["offset"], 16), r["size"]) for r in rows]


def make_card(job):
    """[(path, new file)] of the L and M pictures of a card."""
    name, card, large, small, plates, icons = job
    _, old = gimw.read(large)
    new = old.copy()
    paint(Canvas(upright(new, card)), card, plates, icons)
    changed = (new != old).any(2)
    out = [(path_of(name, "L"), gimw.write(large, new))]
    _, half = gimw.read(small)
    h, w = half.shape[:2]
    down = new.reshape(h, 2, w, 2, 4).astype(np.float32).mean((1, 3))
    where = changed.reshape(h, 2, w, 2).any((1, 3))
    out.append((path_of(name, "M"), gimw.write(small, np.where(where[..., None], np.rint(down), half).astype(np.uint8))))
    return out


def paint_demo(pixels, name, offset, size, card, plates, icons):
    """Paint one texture of a demo; two of them hold the pieces of a strip among other sprites."""
    key = f"{name}:{offset:X}"
    if key == "ID_W10_099:A56C":            # the only whole card here without its logo
        card = {**card, "logo": None}
    if key == "KW_W11_048:CDC2C":
        c = np.rot90(pixels, 3)
        paint(Canvas(c, 1.88, 1.3, -274.2), card, plates, icons, {**CX, "top": 214}, "rules")
        paint(Canvas(c, 1.88, -249.8, -405.2), card, plates, icons, CX, "plate")
    elif key == "SY_W08_075:D230":
        paint(Canvas(pixels, 0.8, -0.2, 307.8), card, plates, icons, {**CX, "top": 215})
    elif size == "512x512" and key != "RG_W10_075:4E89C":
        paint(Canvas(pixels, *FULL), card, plates, icons)
    elif size == "128x512":
        paint(Canvas(np.rot90(pixels), *ODD.get(key, STRIP)), card, plates, icons)


def make_demo(job):
    name, card, path, parts, data, plates, icons = job
    for offset, size in parts:
        _, old = gimw.read(data, offset)
        new = old.copy()
        paint_demo(new, name, offset, size, card, plates, icons)
        data = gimw.write(data, new, offset)
    return [(path, data)]


@lru_cache(None)
def tools():
    """A hash of what a finished picture depends on besides its card."""
    return hashlib.sha1(b"".join(Path(p).read_bytes() for p in (
        __file__, cardlogo.__file__, gfx.__file__, gimw.__file__, gfx.GFX / "logos.tsv")) + gfx.fonts()).digest()


def cached(kind, job):
    """The finished pictures of a job, drawn again when anything it is drawn from is different."""
    key = hashlib.sha1(tools() + pickle.dumps((kind, job))).hexdigest()
    path = CACHE / f"{key}.bin"
    if path.is_file():          # only ever written below, on this machine
        return pickle.loads(path.read_bytes())
    out = {"card": make_card, "demo": make_demo}[kind](job)
    gfx.keep(path, pickle.dumps(out))
    return out


def jobs(d, only=None):
    cards = with_logos(d, load(d))
    plates = clean_plates(d, cards)
    icons = gimw.read(d.read("SYSTEM/FONTDATA/FONTPICT.GIM"))[1]
    for name, card in cards.items():
        if only is None or name in only:
            mine = {k: v for k, v in plates.items() if k == (card["type"], card["colour"])}
            yield "card", (name, card, d.read(path_of(name, "L")), d.read(path_of(name, "M")), mine, icons)
    files = {}
    for name, path, offset, size in demos(d):
        if name in cards and (only is None or name in only):
            files.setdefault((name, path), []).append((offset, size))
    for (name, path), parts in files.items():
        card = cards[name]
        mine = {k: v for k, v in plates.items() if k == (card["type"], card["colour"])}
        yield "demo", (name, card, path, parts, d.read(path), mine, icons)


def edits(d):
    """{path under FILES/: new file} for every card picture and climax demo."""
    work = list(jobs(d))
    with ProcessPoolExecutor(JOBS) as pool:
        out = {path: data for done in pool.map(cached, *zip(*work), chunksize=8) for path, data in done}
    for path, data in out.items():
        if len(data) != len(d.read(path)):
            raise ValueError(f"{path}: redrawn it has {len(data)} bytes, the original {len(d.read(path))}")
    return out


# Pictures of cards the card database does not have. Nothing but their own folder's file list names them, so no mode can
# show them (D10): N1_WE06_12 is the same picture as N1_WE06_12V1, SY_W08_071 a Haruhi event that was left out.
UNUSED = {"N1_WE06_12", "SY_W08_071"}


def pictures(d, known):
    """The card pictures on the disc, found by trying every number in the sets of the known cards."""
    ids = [re.fullmatch(r"(\w+?_\w+?_)([A-Z]?)(\d+)(\w*)", n).groups() for n in known]
    tails = {"", *(tail for *_, tail in ids)}
    tried = {f"{head}{n:0{digits}}{tail}" for head, digits in {(a + b, len(n)) for a, b, n, _ in ids}
             for n in range(min(10 ** digits, 1000)) for tail in tails}
    return {n for n in tried if brp.name_hash(path_of(n, "L").encode()) in d.entries}


def check():
    problems = []
    d = disc.Disc()
    cards = load(d)
    problems += [f"{n}: a card picture that is neither in the card database nor in UNUSED"
                 for n in sorted(pictures(d, cards) - set(cards) - UNUSED)]
    problems += [f"{n}: in UNUSED, but the game knows the card" for n in sorted(UNUSED & set(cards))]

    @lru_cache(None)
    def picture(name):
        return upright(gimw.read(d.read(path_of(name, "L")))[1], cards[name])
    problems += [f"{n}: its Japanese logo stands at {x}, {y}: cardlogo.MOVED" for n, x, y in cardlogo.astray(picture, cards)]
    for name, card in cards.items():
        place = LAYOUT[card["type"]]
        size, _, lines = fit_rules(card["rules"], place)
        if size <= 4.4:
            problems.append(f"{name}: rules need {len(lines)} lines at the smallest size")
        for text, rect in [(card["name"], place["name"]), *zip(card["slots"], place["traits"])]:
            long = width(text, 5.2 if text == card["name"] else 5.2, 600)
            if long * 0.62 > rect[2] - rect[0]:
                problems.append(f"{name}: {text!r} is too long")
    return problems


def compare(out, zoom, pairs):
    """Pairs of pictures side by side: original above, English below."""
    def flat(x):                # see-through parts over a mid tone
        a = x[..., 3:] / 255
        return Image.fromarray(np.ascontiguousarray(x[..., :3] * a + np.float32((110, 130, 150)) * (1 - a)).astype(np.uint8))
    pairs = [[flat(x) for x in p] for p in pairs]
    sheet = Image.new("RGB", (sum(p[0].width for p in pairs) * zoom, 2 * max(p[0].height for p in pairs) * zoom), "#567")
    x = 0
    for p in pairs:
        for i, im in enumerate(p):
            im = im.resize((im.width * zoom, im.height * zoom), Image.LANCZOS if zoom > 1 else Image.NEAREST)
            sheet.paste(im, (x, i * sheet.height // 2))
        x += p[0].width * zoom
    sheet.save(out)
    print(out, sheet.size)


def main(args):
    if args == ["check"]:
        problems = check()
        print("\n".join(problems[:30] + [f"card pictures: {len(problems)} problems"]))
        return bool(problems)
    kind, out, *names = args
    zoom = int(names.pop(0)) if names[0].isdigit() else 1
    d, pairs = disc.Disc(), []
    for k, job in jobs(d, set(names)):
        if kind == "sheet" and k == "card":
            new = make_card(job)[0][1]
            crop = (slice(None), slice(0, 183))
            pairs.append([upright(gimw.read(x)[1][crop], job[1]) for x in (job[2], new)])
        elif kind == "demo" and k == "demo":
            new = make_demo(job)[0][1]
            for offset, size in job[3]:
                pairs.append([np.rot90(p) if size == "128x512" else p for p in
                              (gimw.read(x, offset)[1] for x in (job[4], new))])
    compare(out, zoom, pairs)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
