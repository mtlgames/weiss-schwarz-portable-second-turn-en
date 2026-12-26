"""pmf.py: the 15 climax movies (VOICE archive), whose last two seconds show the climax card, with the card in English.

    python -X utf8 tools/pmf.py sheet OUT.png [CARD ...]    the text while the card fades in, original above, English below
    python -X utf8 tools/pmf.py check                every movie builds, keeps its layout and decodes

A movie is a 0x800 byte PSMF header and MPEG-PS packs of 2048 bytes: H.264 Main@2.1, 480x272, 29.97 fps, in groups of
pictures (GOP) that open with an I frame and a 0xBF index packet, and ATRAC3plus audio. The card fades in where it stays:
351x251 pixels at (64, 9). cardart.py paints the English onto the last frame, and every frame of the fade gets the
difference between the two, times how much of the card shows in it. Only GOPs with a changed frame are encoded again;
their data goes into the same packs, so a movie keeps its size and place, all other packs keep their bytes, and the
archive needs no rebuild. (Container code after opmovie.py / edmovie.py of the seitokai-no-ichizon-lv-2-portable project.)

Song lyrics that are part of the anime footage stay."""
import hashlib
import pickle
import re
import struct
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

import brp
import cardart
import cardlogo
import disc
import gfx
import gimw

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "work/pmfcache"
VOICE = "PSP_GAME/USRDIR/FILES/__VOICE.BRP", "PSP_GAME/USRDIR/FILES/_VOICE.BRH"
# name hash in the VOICE archive -> card (found by matching the last frame with the card pictures)
MOVIES = {0x1276F000: "SY_W08_T09", 0x1768D7E0: "IM_S07_074SP", 0x1E8E8755: "SY_W08_074", 0x5783E0D8: "SY_W08_075",
          0x5D235D6C: "AB_W11_023", 0x600E25E2: "IM_S07_074", 0x6749B2C7: "MF_S13_T14", 0x90D7DA81: "NA_W12_073S",
          0xA00845AA: "FS_S03_024", 0xAAD5E005: "MK_S11_104", 0xC05E05C1: "RG_W10_074", 0xC48FC148: "ID_W10_099",
          0xD543E59B: "KW_W11_048", 0xE07C59C7: "NA_W12_073", 0xE83F3971: "MK_S11_048"}
PLACE = (1.376, 64, -91.6)      # the card against its L picture: scale, x and y shift
HDR, PACK, W, H, FPS = 0x800, 2048, 480, 272, "30000/1001"
PTS_FRAMES = (16, 32, 48)
X264 = ("profile=main:level=2.1:ref=1:bframes=0:keyint=600:min-keyint=600:scenecut=0:aud=1:nal-hrd=vbr:pic-struct=1"
        ":no-8x8dct=1:weightp=0:colorprim=smpte170m:transfer=smpte170m:colormatrix=smpte170m:threads=1")


# ---- container

def pts_of(b):
    return ((b[0] >> 1) & 7) << 30 | b[1] << 22 | (b[2] >> 1) << 15 | b[3] << 7 | b[4] >> 1


def ts(prefix, v):
    """5-byte PES timestamp with the 4-bit prefix (3 = PTS of a PTS+DTS pair, 1 = its DTS)."""
    return bytes([prefix << 4 | ((v >> 30) & 7) << 1 | 1, (v >> 22) & 0xFF, ((v >> 15) & 0x7F) << 1 | 1,
                  (v >> 7) & 0xFF, (v & 0x7F) << 1 | 1])


def packs(pmf):
    """[(pack, [(stream id, offset, length with its 6-byte start, offset of the payload)])]."""
    out = []
    for at in range(HDR, len(pmf), PACK):
        pk = pmf[at:at + PACK]
        if pk[:4] != b"\0\0\1\xba":
            raise ValueError(f"no pack at {at:X}")
        o, items = 14 + (pk[13] & 7), []
        while o < PACK:
            n = struct.unpack_from(">H", pk, o + 4)[0]
            items.append((pk[o + 3], o, 6 + n, o + 9 + pk[o + 8] if pk[o + 3] in (0xE0, 0xBD) else o + 6))
            o += 6 + n
        out.append((pk, items))
    return out


def video(pk):
    return b"".join(p[pay:o + n] for p, items in pk for sid, o, n, pay in items if sid == 0xE0)


def access_units(es):
    """The stream split at its access unit delimiters."""
    at = [m.start() for m in re.finditer(b"\0\0\0\1\x09", es)]
    return [es[a:b] for a, b in zip(at, at[1:] + [len(es)])]


def gops(pk):
    """[(first pack, end, frames)] of the groups of pictures."""
    at = [p for p, (_, items) in enumerate(pk) if any(s == 0xBF for s, *_ in items)]
    out = []
    for a, b in zip(at, at[1:] + [len(pk)]):
        pay = next(pay for s, _, _, pay in pk[a][1] if s == 0xBF)
        out.append((a, b, struct.unpack_from(">H", pk[a][0], pay + 16)[0]))
    return out


def pad(n, raw):
    """A padding packet of n bytes that ends a pack; its body keeps the original's bytes, so a patch need not carry any."""
    return b"\0\0\1\xbe" + struct.pack(">H", n - 6) + raw[PACK - n + 6:]


def refill(old, units):
    """The packs of a GOP with other access units, or None when they do not fit. Audio packs keep their bytes."""
    es, ends = b"".join(units), np.cumsum([len(u) for u in units])
    pos, last, new, carried = 0, 0, [], []
    for p, (raw, items) in enumerate(old):
        sids = [s for s, *_ in items]
        if 0xBD in sids:
            new.append(raw)
            carried.append(0)
            continue
        head, pre = raw[:14 + (raw[13] & 7)], b""
        if p == 0:                              # system header, index, first frame with its time
            o, pay = next((o, pay) for s, o, _, pay in items if s == 0xE0)
            pre, pes, first = raw[len(head):o], bytearray(raw[o:pay]), pts_of(raw[o + 9:o + 14])
        else:
            pes = bytearray(b"\0\0\1\xe0\0\0\x81\0\0")
            full = PACK - len(head) - len(pes)
            starts = [j for j in range(1, len(ends)) if pos <= ends[j - 1] < pos + full]
            goal = next((t for t in PTS_FRAMES if t > last), None)
            k = starts[0] if starts and goal is not None and starts[0] >= goal else None
            if k is not None and ends[k - 1] < pos + full - 10:
                pes = bytearray(b"\0\0\1\xe0\0\0\x81\xc0\x0a") + ts(3, first + 3003 * k) + ts(1, first + 3003 * (k - 1))
                last = k
            elif k is not None:                 # it would start where the time goes: push it into the next pack
                n = int(pos + full - ends[k - 1])
                pes = bytearray(b"\0\0\1\xe0\0\0\x81\0") + bytes([n]) + b"\xff" * n
        room = PACK - len(head) - len(pre) - len(pes)
        take = min(room, len(es) - pos)
        if take <= 0 and p:
            new.append(head + pad(PACK - len(head), raw))
            carried.append(0)
            continue
        if 0 < room - take < 6:                 # too small for a padding packet
            pes[8] += room - take
            pes += b"\xff" * (room - take)
        struct.pack_into(">H", pes, 4, len(pes) - 6 + take)
        packet = head + pre + bytes(pes) + es[pos:pos + take]
        new.append(packet + (pad(PACK - len(packet), raw) if len(packet) < PACK else b""))
        pos += take
        carried.append(take)
    if pos < len(es):
        return None
    done = np.cumsum(carried)
    index = b"\1\xe0" + struct.pack(">4H", *(int(np.searchsorted(done, ends[k])) if k < len(ends) else 0 for k in range(4)))
    index += b"\0" * 4 + struct.pack(">HH", 2 + 4 * len(units), len(units))
    index += b"".join(struct.pack(">HH", 0x80, len(u)) for u in units)
    o = new[0].index(b"\0\0\1\xbf")
    if struct.unpack_from(">H", new[0], o + 4)[0] != len(index):
        raise ValueError("index of another length")
    new[0] = new[0][:o + 6] + index + new[0][o + 6 + len(index):]
    return b"".join(new)


# ---- pictures

def decode(pmf):
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "mpeg", "-i", "-", "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                       input=pmf[HDR:], capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, H, W, 3)


def frame_count(pmf):
    """How many frames decode, without holding them: six whole movies at a time took 2 GB."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "mpeg", "-i", "-", "-an", "-pix_fmt", "rgb24", "-f", "framecrc", "-"],
                       input=pmf[HDR:], capture_output=True, check=True)
    return sum(not line.startswith(b"#") for line in r.stdout.splitlines())


def drop_version(unit):
    """An access unit without x264's version string (SEI type 5)."""
    at = [m.start() - (m.start() > 0 and unit[m.start() - 1] == 0) for m in re.finditer(b"\0\0\1", unit)]
    parts = [unit[a:b] for a, b in zip(at, at[1:] + [len(unit)])]
    return b"".join(p for p in parts if not (p.lstrip(b"\0")[1] & 31 == 6 and p.lstrip(b"\0")[2] == 5))


def encode(frames, crf):
    """Access units of the frames as one GOP."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "v.264"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", FPS,
                        "-i", "-", "-vf", "scale=out_color_matrix=bt601:out_range=tv", "-pix_fmt", "yuv420p", "-c:v",
                        "libx264", "-preset", "veryslow", "-tune", "animation", "-crf", str(crf), "-maxrate", "3000k",
                        "-bufsize", "3000k", "-x264-params", X264, "-f", "h264", str(out)],
                       input=np.ascontiguousarray(frames).tobytes(), check=True)
        units = [drop_version(u) for u in access_units(out.read_bytes())]
    if len(units) != len(frames):
        raise ValueError(f"{len(units)} access units for {len(frames)} frames")
    return units


# name plate, rules box, flavour line: in one movie the last two come after the rest of the card
PARTS = [(slice(227, 262), slice(196, 414)), (slice(150, 262), slice(64, 196)), (slice(150, 227), slice(196, 414))]


def shown(frames, card):
    """frames x parts: how much of each part's Japanese lettering shows (0..1). The thin light strokes of the name plate
    tell how far the card has faded in; another part is there while its dark strokes keep up with that (0.94 or more of
    it in every movie; the art alone, before the text comes, reaches 0.82)."""
    kernel = np.ones((7, 7), np.uint8)

    def strokes(a, k):
        grey = cv2.cvtColor(a[PARTS[k]], cv2.COLOR_RGB2GRAY)
        return cv2.morphologyEx(grey, cv2.MORPH_BLACKHAT if k else cv2.MORPH_TOPHAT, kernel).astype(np.float32)

    refs = [strokes(card, k) for k in range(len(PARTS))]
    share, there = np.zeros((len(frames), len(PARTS)), np.float32), [True] * len(PARTS)
    for n in range(len(frames) - 1, -1, -1):
        now = [strokes(frames[n], k) for k in range(len(PARTS))]
        ink = [(a * r)[r > 40].sum() / max((r[r > 40] ** 2).sum(), 1) for a, r in zip(now, refs)]
        if ink[0] < 0.02 or np.corrcoef(now[0].ravel(), refs[0].ravel())[0, 1] < 0.35:
            break
        if ink[0] > 0.25:                       # fainter than that the ratio is noise
            there = [t and i >= 0.9 * ink[0] for t, i in zip(there, ink)]
        share[n] = np.where(there, 1 if ink[0] > 0.97 else ink[0], 0)
    return share


def english(frames, painter):
    """The frames with the card in English, and which of them changed."""
    last = frames[-1]
    rgba = np.dstack((last, np.full((H, W), 255, np.uint8)))
    base, logo = rgba.copy(), painter[0].get("logo")
    at = cardart.paint(cardart.Canvas(rgba, *PLACE), *painter)
    cardart.sign(cardart.Canvas(base, *PLACE), painter[0])
    if logo:                    # the series logo comes with the card, in one movie before the text
        cardlogo.clean(cardart.Canvas(base, *PLACE), logo)
        cardlogo.lay(cardart.Canvas(base, *PLACE), logo["logo"], at)
    early = base[..., :3].astype(np.float32) - last
    change = rgba[..., :3].astype(np.float32) - base[..., :3]
    share = shown(frames, last)
    new = frames.copy()
    for i in np.nonzero(share.any(1))[0]:
        frame = frames[i] + early * share[i, 0]
        for k, part in enumerate(PARTS):
            frame[part] += change[part] * share[i, k]
        new[i] = np.clip(np.rint(frame), 0, 255)
    return new, share.any(1)


def convert(pmf, painter):
    """The movie with an English card, the same size."""
    key = hashlib.sha1(pmf + pickle.dumps(painter[0]) + Path(__file__).read_bytes() + cardart.tools()).hexdigest()
    path = CACHE / f"{key}.pmf"
    if path.is_file():
        return path.read_bytes()
    pk = packs(pmf)
    new, changed = english(decode(pmf), painter)
    out, at = bytearray(pmf), 0
    for a, b, n in gops(pk):
        if changed[at:at + n].any():
            for crf in range(15, 40):
                data = refill(pk[a:b], encode(new[at:at + n], crf))
                if data:
                    break
            else:
                raise ValueError("a GOP does not fit its packs")
            out[HDR + a * PACK:HDR + b * PACK] = data
        at += n
    gfx.keep(path, bytes(out))
    return bytes(out)


def problems(old, new):
    """What differs from the original's layout."""
    a, b, bad = packs(old), packs(new), []
    if len(old) != len(new) or old[:HDR] != new[:HDR] or gops(a) != gops(b):
        bad.append("size, header or GOPs differ")
    if any(x[:14] != y[:14] or (any(s == 0xBD for s, *_ in i) and x != y) for (x, i), (y, _) in zip(a, b)):
        bad.append("a clock or an audio pack changed")
    if len(access_units(video(b))) != sum(n for *_, n in gops(b)) or frame_count(new) != frame_count(old):
        bad.append("frames are missing")
    return bad


def movies(d):
    """[(offset in the image, movie, what paint() needs)]."""
    index = {h: (off, size) for h, off, size, _ in brp.index(d.file(VOICE[1]))}
    cards, base = cardart.with_logos(d, cardart.load(d)), d.files[VOICE[0]][0]
    plates = cardart.clean_plates(d, {n: c for n, c in cards.items() if c["type"] == "CX"})
    icons = gimw.read(d.read("SYSTEM/FONTDATA/FONTPICT.GIM"))[1]
    for h, name in MOVIES.items():
        off, size = index[h]
        yield base + off, d._at(base + off, size), (cards[name], plates, icons)


def patches(d):
    """[(offset in the image, new bytes)]: the movies change in place."""
    todo = list(movies(d))
    with ThreadPoolExecutor(4) as pool:
        done = list(pool.map(lambda m: convert(*m[1:]), todo))
    for (at, old, _), data in zip(todo, done):
        if len(data) != len(old):
            raise ValueError(f"movie at {at:#x}: {len(data)} bytes, the original has {len(old)}")
    return [(at, data) for (at, *_), data in zip(todo, done)]


def main(args):
    d = disc.Disc()
    old = {at: pmf for at, pmf, _ in movies(d)}
    new = dict(patches(d))
    if args == ["check"]:
        with ThreadPoolExecutor(6) as pool:
            bad = [f"{name}: {p}" for name, ps in zip(MOVIES.values(), pool.map(lambda at: problems(old[at], new[at]), old))
                   for p in ps]
        print("\n".join(bad + [f"climax movies: {len(new)}, {len(bad)} problems"]))
        return bool(bad)
    names = args[2:]

    def row(at):
        a, b = decode(old[at]), decode(new[at])
        n = int(shown(a, a[-1]).any(1).sum())
        return np.vstack([np.hstack([x[len(a) - int(n * t)][150:262, 60:420] for t in (0.9, 0.75, 0.6, 0.45)] + [x[-1][150:262, 60:420]])
                          for x in (a, b)])
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(row, [at for at, name in zip(old, MOVIES.values()) if not names or name in names]))
    cv2.imwrite(args[1], np.vstack(rows)[..., ::-1])
    print(args[1], np.vstack(rows).shape)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
