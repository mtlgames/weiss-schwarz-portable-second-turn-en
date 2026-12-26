"""gimw.py: read and write the pixels of one GIM image as numpy arrays (gim.py parses the container).

A write changes only the pixels that differ: every other pixel keeps its exact bytes and its palette entry. The changed
ones get the palette entries no unchanged pixel uses."""
import struct

import cv2
import numpy as np

import gim


def _raw(data, img):
    """(bytes per row, rows) of the stored pixels, and the pixels unswizzled as that many bytes."""
    rowb = (img.w * img.bpp // 8 + 15) // 16 * 16
    h = (img.h + 7) // 8 * 8 if img.swz else img.h
    raw = np.frombuffer(bytes(data[img.pix:img.pix + rowb * h]), np.uint8)
    if img.swz:
        raw = raw.reshape(h // 8, rowb // 16, 8, 16).transpose(0, 2, 1, 3)
    return raw.reshape(h, rowb).copy()


def _store(out, img, lin):
    h, rowb = lin.shape
    if img.swz:
        lin = lin.reshape(h // 8, 8, rowb // 16, 16).transpose(0, 2, 1, 3)
    out[img.pix:img.pix + h * rowb] = lin.tobytes()


def _palette(data, img):
    return np.array(gim.palette(data, img), np.uint8).reshape(-1, 4)


def _index(data, img):
    """Palette index of every pixel."""
    lin = _raw(data, img)[:img.h]
    if img.fmt == 5:
        return lin[:, :img.w].copy()
    return np.stack((lin & 15, lin >> 4), 2).reshape(img.h, -1)[:, :img.w].copy()


def cut(data, at):
    """The GIM at `at` alone: 16 bytes of magic and the root block, whose length stands at +4."""
    return data[at:at + 16 + struct.unpack_from("<I", data, at + 20)[0]]


def read(data, at=0):
    """(Img, height x width x RGBA) of the first image of the GIM at `at`; img offsets count from `at`."""
    data = cut(data, at)
    img = gim.parse(data)[0]
    if img.fmt in (4, 5):
        return img, _palette(data, img)[_index(data, img)]
    if img.fmt == 0:
        v = _raw(data, img)[:img.h].view("<u2")[:, :img.w].astype(np.uint32)
        r, g, b = v & 31, v >> 5 & 63, v >> 11
        full = [r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2, np.full_like(r, 255)]
        return img, np.stack(full, 2).astype(np.uint8)
    if img.fmt == 3:
        return img, _raw(data, img)[:img.h, :4 * img.w].reshape(img.h, img.w, 4).copy()
    raise NotImplementedError(gim.FMT.get(img.fmt, img.fmt))


def _nearest(colours, palette):
    """Index of the closest palette entry (premultiplied, so invisible pixels only need the alpha)."""
    def flat(c):
        c = c.astype(np.float32)
        return np.concatenate((c[:, :3] * c[:, 3:] / 255, c[:, 3:]), 1)
    a, b = flat(colours), flat(palette)
    out = np.empty(len(a), np.uint8)
    for i in range(0, len(a), 4096):
        out[i:i + 4096] = ((a[i:i + 4096, None] - b[None]) ** 2).sum(2).argmin(1)
    return out


def _choose(colours, n):
    """At most n RGBA colours that stand for `colours`."""
    unique, count = np.unique(colours, axis=0, return_counts=True)
    if len(unique) <= n:
        return unique
    sample = np.repeat(unique, np.minimum(count, 40), axis=0).astype(np.float32)
    cv2.setRNGSeed(1)
    stop = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 12, 0.5)
    _, _, centres = cv2.kmeans(sample, n, None, stop, 1, cv2.KMEANS_PP_CENTERS)
    return np.clip(np.rint(centres), 0, 255).astype(np.uint8)


def write(data, new, at=0, own_palette=True):
    """The file with the image at `at` showing `new` (same size); its length never changes. Palette entries the picture
    does not use take new colours, unless something else draws with the palette too (`own_palette` false)."""
    out, part = bytearray(data), cut(data, at)
    img, old = read(data, at)
    if new.shape != old.shape:
        raise ValueError(f"image {old.shape} against {new.shape}")
    changed = (new != old).any(2)
    if not changed.any():
        return bytes(out)
    body = bytearray(part)
    lin = _raw(part, img)
    if img.fmt in (4, 5):
        index, palette = _index(part, img), _palette(part, img)
        free = np.setdiff1d(np.arange(len(palette)), np.unique(index[~changed]))
        want = new[changed]
        if own_palette and len(free):
            chosen = _choose(want, len(free))
            palette[free[:len(chosen)]] = chosen
            fmt, _, _, off = img.pal
            if fmt == 0:
                c = palette.astype(np.uint16)
                entries = (c[:, 0] >> 3 | (c[:, 1] >> 2) << 5 | (c[:, 2] >> 3) << 11).astype("<u2")
            elif fmt == 2:
                c = np.rint(palette / 17).astype(np.uint16)
                entries = (c[:, 0] | c[:, 1] << 4 | c[:, 2] << 8 | c[:, 3] << 12).astype("<u2")
            elif fmt == 3:
                entries = palette
            else:
                raise NotImplementedError(f"palette format {fmt}")
            body[off:off + entries.nbytes] = entries.tobytes()
        index[changed] = _nearest(want, palette)
        if img.fmt == 5:
            lin[:img.h, :img.w] = index
        else:
            wide = np.zeros((img.h, lin.shape[1] * 2), np.uint8)
            wide[:, :img.w] = index
            lin[:img.h] = wide[:, ::2] | wide[:, 1::2] << 4
    elif img.fmt == 0:
        c = new.astype(np.uint32)
        v = (c[..., 0] >> 3) | (c[..., 1] >> 2) << 5 | (c[..., 2] >> 3) << 11
        view = lin.view("<u2")
        view[:img.h, :img.w] = np.where(changed, v, view[:img.h, :img.w])
    else:
        lin[:img.h, :4 * img.w] = new.reshape(img.h, -1)
    _store(body, img, lin)
    out[at:at + len(body)] = body
    return bytes(out)
