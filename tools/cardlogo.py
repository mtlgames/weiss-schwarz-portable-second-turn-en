"""cardlogo.py: the series logos on the cards in English, for cardart.py and pmf.py. The English logos: gfx/logos.tsv.

A logo stands at the right end of the name plate (characters and events) and on the art (climax cards, and every Haruhi
card), always at the same place of a set except on the cards in MOVED. The logo's shape comes from comparing the climax
cards of a set: where they all have the same pixels is the logo. The art under it is guessed from what is around it.
All places are pixels of the upright L picture.

What stays as printed (docs/decisions.md D17): logos in Latin letters, whose Japanese reading below them is under 3 pixels
high and unreadable (KEPT), the H emblem on the plate of the Haruhi cards, and the plate logo of the two promotional
cards of Shiyoko, who has no English logo."""
import cv2
import numpy as np

import gfx

SERIES = {"ID": "ID", "RG": "RG", "KW": "KW", "MF": "MF", "MK": "MK", "NA": "NA", "NS": "NS", "SY": "SY"}
# The Bandai Namco set: a logo per game
SINGLE = {**dict.fromkeys(("BN_WSP_029", "BN_WSP_031", "BN_WSP_032", "BN_WSP_035", "BN_WSP_038", "BN_WSP_040"), "WM"),
          "BN_WSP_014": "GH", "BN_WSP_028": "WG", "BN_WSP_042": "FM"}
KEPT = {"AB": "Angel Beats!", "BN": "Tales of the Abyss, God Eater Burst, Mr. Driller and other Latin logos",
        "FH": "Fate/hollow ataraxia", "FS": "Fate/stay night", "IM": "The Idolmaster, Dearly Stars",
        "N1": "Magical Girl Lyrical Nanoha The Movie 1st", "SI": "Shiyoko: no English logo exists"}
# where the logo stands on the art of a climax card, and the English
ART = {"ID": ((217, 82, 248, 101), (214, 81, 251, 100)), "RG": ((216, 81, 248, 101), (214, 80, 250, 100)),
       "KW": ((214, 79, 251, 99), (211, 82, 252, 97)), "MF": ((213, 81, 250, 100), (211, 80, 252, 102)),
       "MK": ((208, 77, 251, 99), (207, 78, 252, 98)), "NA": ((215, 80, 249, 99), (213, 79, 252, 100)),
       "NS": ((206, 82, 242, 97), (205, 81, 244, 99)), "SY": ((235, 80, 252, 130), (236, 81, 251, 130)),
       "WM": ((205, 76, 250, 93), (207, 76, 248, 97))}
UPRIGHT = {"SY": ((161, 30, 177, 79), (161, 31, 176, 78))}      # on the art of characters and events
# cards with the logo elsewhere: its left edge, its top, its scale (`cardlogo.astray` searches for them)
MOVED = {"SY_W08_076R": (161, 135, 1), "SY_W08_089": (161, 144, 1), "SY_WE09_19G": (161, 143, 1),
"KW_W11_T13": (222, 81, 0.75), "KW_W11_T14": (222, 81, 0.75), "MF_S13_023": (213, 211, 1), "MF_S13_048": (3, 195, 1),
         "MF_S13_050": (213, 211, 1), "MF_S13_073": (213, 195, 1), "MF_S13_098": (3, 195, 1), "MF_S13_099": (3, 212, 1),
         "MF_S13_T14": (3, 199, 1), "NA_W12_T08": (215, 203, 1)}
# cards where all of a rectangle goes: another version of the logo, or a halo that shows on their art
WHOLE = {"MF_S13_T14": (6, 201, 40, 213), "SY_W08_076R": (161, 136, 173, 181), "SY_WE09_19G": (161, 144, 173, 189)}
TURN = {"SY": 270}              # read from top to bottom
SAME = 12                       # pixels of a logo differ by less from card to card
PLATE = {"CH": (151, 225, 174, 237), "EV": (151, 231, 174, 243)}        # the plate's right end
CURVE = 169                     # from here on the plate is no longer the same along a row


def name_of(card):
    return SINGLE.get(card) or SERIES.get(card.split("_")[0])


def shape(pictures):
    """The logo's pixels in the same window of several cards: 0 or 1."""
    stack = np.stack(pictures).astype(np.float32)
    if len(stack) == 1:         # Wonder Momo: pink, white and yellow on blue and brown
        mask = stack[0][..., 0] > 190
    else:
        mask = np.median(np.abs(stack - np.median(stack, 0)), 0).max(2) < SAME
    mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    return cv2.dilate(cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)), np.ones((3, 3), np.uint8))


def shapes(picture, cards):
    """{(logo, on a climax card?): its shape}. picture(card) gives the upright L picture."""
    out = {}
    for climax, table in ((True, ART), (False, UPRIGHT)):
        for logo, ((x0, y0, x1, y1), _) in table.items():
            names = [n for n, c in cards.items() if name_of(n) == logo and (c["type"] == "CX") == climax
                     and not (climax and n in MOVED)]        # one or two among 24 characters do not touch the median
            out[logo, climax] = shape([picture(n)[y0:y1, x0:x1, :3] for n in names[::max(1, len(names) // 24)]])
    return out


def astray(picture, cards):
    """[(card, x, y)]: Haruhi characters and events whose Japanese logo stands elsewhere than places() takes it from; ours
    would go to the usual place and theirs would stay. (The logos of climax cards are too small to search for.)"""
    (x0, y0, x1, y1), form = UPRIGHT["SY"][0], shapes(picture, cards)["SY", False]
    names = [n for n, c in cards.items() if name_of(n) == "SY" and c["type"] != "CX"]
    logo = np.median(np.stack([picture(n)[y0:y1, x0:x1, :3] for n in names]), 0).astype(np.uint8)
    mask = np.repeat(cv2.erode(form, np.ones((3, 3), np.uint8))[..., None], 3, 2)
    out = []
    for n in names:
        far = cv2.matchTemplate(picture(n)[:, x0 - 40:183, :3].copy(), logo, cv2.TM_SQDIFF, mask=mask)
        y, x = np.unravel_index(np.argmin(far), far.shape)
        want = MOVED.get(n, (x0, y0))
        if max(abs(x + x0 - 40 - want[0]), abs(y - want[1])) > 2:
            out.append((n, int(x) + x0 - 40, int(y)))
    return out


def ends(picture, cards):
    """{(type, colour): how the plate's round end differs from its middle}, from the Fate cards, whose logo ends before.
    Nan where the cards differ: the art beside the plate."""
    groups = {}
    for n, c in cards.items():
        if n.startswith("FS_") and c["type"] in PLATE:
            x0, y0, x1, y1 = PLATE[c["type"]]
            a = picture(n)[y0:y1, x0 - 1:x1, :3].astype(np.float32)
            groups.setdefault((c["type"], c["colour"]), []).append(a[:, 1 + CURVE - x0:] - a[:, :1])
    out = {}
    for k, v in groups.items():
        middle = np.median(np.stack(v), 0)
        spread = np.stack(v).max(0) - np.stack(v).min(0)
        out[k] = np.where(spread.max(2, keepdims=True) > 24, np.nan, middle)
    return out


def places(picture, cards):
    """{card: what paint() needs}, for the cards with a logo to redraw."""
    forms, round_ends, out = shapes(picture, cards), ends(picture, cards), {}
    for n, c in cards.items():
        logo = name_of(n)
        if not logo:
            continue
        climax, art = c["type"] == "CX", None
        table = ART if climax else UPRIGHT
        if logo in table:
            old, new = table[logo]
            x, y, k = MOVED.get(n, (*old[:2], 1))
            old, new = (tuple(o + (v - a) * k for v, o, a in zip(r, (x, y, x, y), old[:2] * 2)) for r in (old, new))
            form = forms[logo, climax]
            if n in WHOLE:
                old = WHOLE[n]
                form = np.ones((old[3] - old[1], old[2] - old[0]), np.uint8)
            art = old, form, new
        out[n] = {"logo": logo, "art": art, "plate": None if climax or logo == "SY" else round_ends.get((c["type"], c["colour"]))}
    return out


def clean(c, place):
    """Take the logo off the art of a card on its canvas."""
    if not place["art"]:
        return
    box, mask, _ = place["art"]
    m = 7
    rows, cols = c.box(box[0] - m, box[1] - m, box[2] + m, box[3] + m)
    y, x = c.box(*box)
    h, w = y.stop - y.start, x.stop - x.start
    if h < 4 or w < 4:
        return
    near = c.a[rows, cols]
    full = np.zeros(near.shape[:2], np.uint8)
    full[y.start - rows.start:y.stop - rows.start, x.start - cols.start:x.stop - cols.start] = \
        cv2.resize(mask.astype(np.float32), (w, h), interpolation=cv2.INTER_LINEAR) > 0.3
    new = cv2.inpaint(near[..., :3].copy(), full, 3, cv2.INPAINT_TELEA)
    soft = cv2.GaussianBlur(new, (0, 0), 0.8 * c.s)
    near[..., :3] = np.where(full[..., None] > 0, soft, near[..., :3])


def draw(c, place, kind, taken):
    """The English logo on the art and the plate; it moves up from the texts in taken [(x0, y0, x1, y1)].
    Returns where it went on the art."""
    at = None
    if place["art"]:
        x0, y0, x1, y1 = place["art"][2]
        for a0, b0, a1, b1 in sorted(taken, key=lambda r: -r[1]):
            if x0 < a1 and a0 < x1 and y0 < b1 and b0 < y1:
                y0, y1 = b0 - 1 - (y1 - y0), b0 - 1
        at = x0, y0, x1, y1
        lay(c, place["logo"], at)
    if place["plate"] is not None:
        x0, y0, x1, y1 = PLATE[kind]
        part = c.a[y0:y1, x0:x1]
        middle = c.a[y0:y1, x0 - 1:x0, :3].astype(np.float32)
        part[:, :CURVE - x0, :3] = middle.astype(np.uint8)
        bend = np.where(np.isnan(place["plate"]), part[:, CURVE - x0:, :3], middle + np.nan_to_num(place["plate"]))
        part[:, CURVE - x0:, :3] = np.clip(np.rint(bend), 0, 255).astype(np.uint8)
        lay(c, place["logo"], (x0, y0 + 1, x1, y1 + 1))
    return at


def lay(c, logo, box):
    rows, cols = c.box(*box)
    h, w = rows.stop - rows.start, cols.stop - cols.start
    if h < 4 or w < 4:
        return
    layer = gfx.logo(logo, w, h, TURN.get(logo, 0))
    gfx.paint(c.a, layer, cols.start + (w - layer.shape[1]) // 2, rows.start + (h - layer.shape[0]) // 2)
