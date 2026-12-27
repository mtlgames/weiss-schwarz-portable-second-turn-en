"""brp.py: read and rebuild the game's BRH/BRP archives (_FINAL.BRH + __FINAL.BRP, _VOICE.BRH + __VOICE.BRP).

BRH = u32 n, u32 n, then four u32[n] arrays: name hash (sorted), byte offset in the BRP, size, fourth word (see
docs/re/README.md).

    python -X utf8 tools/brp.py stat FILES_DIR [FINAL|VOICE]        # index facts, first-bytes census
    python -X utf8 tools/brp.py x FILES_DIR OUTDIR [FINAL|VOICE]    # every entry as <hash>.<guessed ext>
"""
import collections
import gzip
import struct
import sys
from pathlib import Path

import regzip


def index(brh):
    """[(hash, offset, size, word4)] in index order."""
    n, n2 = struct.unpack_from("<2I", brh)
    if n != n2 or len(brh) != 8 + 16 * n:
        raise ValueError(f"not a BRH: n={n}/{n2}, {len(brh)} bytes")
    w = struct.unpack_from(f"<{4 * n}I", brh, 8)
    return list(zip(w[:n], w[n:2 * n], w[2 * n:3 * n], w[3 * n:]))


def _table():
    for i in range(256):
        c = i << 24
        for _ in range(8):
            c = ((c << 1) ^ 0x04C11DB7 if c & 0x80000000 else c << 1) & 0xFFFFFFFF
        yield c


_CRC = tuple(_table())


def name_hash(name):
    """The index key of a path such as b'LUA/CORESTART.LUA': CRC-32, MSB first, poly 04C11DB7, init 0, inverted
    (EBOOT 0001a738). Case matters; the game uses upper case."""
    c = 0
    for b in name:
        c = ((c << 8) & 0xFFFFFFFF) ^ _CRC[(c >> 24) ^ b]
    return c ^ 0xFFFFFFFF


def plain(data):
    """An entry as the game sees it: gzip members (one per entry) decompressed."""
    return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data


class Window:
    """Bytes start..start+size of a binary file as a file of its own: an archive read straight from the disc image."""

    def __init__(self, f, start, size):
        self.f, self.start, self.size, self.pos = f, start, size, 0

    def seek(self, pos):
        self.pos = pos

    def read(self, n=-1):
        n = max(0, self.size - self.pos) if n < 0 else max(0, min(n, self.size - self.pos))
        self.f.seek(self.start + self.pos)
        data = self.f.read(n)
        self.pos += len(data)
        return data


def rebuild(brh, src, dst, repl):
    """Write the archive `src` (BRH bytes `brh`) to `dst` with the entries of repl {hash: plain bytes}; return the new
    BRH. An entry whose plain content did not change keeps its stored bytes and the filler up to the next entry (the
    disc's gzip is .NET's, which zlib cannot reproduce), so no edits give the original files back byte for byte. A
    changed gzip entry is recompressed around the original's own compressed bytes (tools/regzip.py), so a release
    patch carries only what changed. The index's fourth word is copied as it is."""
    ents = index(brh)
    unknown = set(repl) - {e[0] for e in ents}
    if unknown:
        raise KeyError(f"not in the archive: {', '.join(f'{h:08x}' for h in sorted(unknown))}")
    order = sorted(ents, key=lambda e: e[1])
    pos = 0

    def copy(start, end):
        nonlocal pos
        src.seek(start)
        while end is None or start < end:
            chunk = src.read(1 << 20 if end is None else min(1 << 20, end - start))
            if not chunk:
                if end is None:
                    return
                raise ValueError(f"archive ends at {start}, expected {end}")
            dst.write(chunk)
            start += len(chunk)
            pos += len(chunk)

    def align(n):
        return (n + 2047) // 2048 * 2048

    changed, packed = {}, []                # {hash: the bytes to store} of the entries whose content changed
    for h, off, size, _ in order:
        if h not in repl:
            continue
        src.seek(off)
        stored = src.read(size)
        if repl[h] == plain(stored):
            continue
        changed[h] = repl[h]
        if stored[:2] == b"\x1f\x8b":
            packed.append((h, stored))
    changed.update(zip((h for h, _ in packed), regzip.pack_all([(s, repl[h]) for h, s in packed])))

    copy(0, order[0][1])
    placed = {}
    for i, (h, off, size, _) in enumerate(order):
        slot_end = order[i + 1][1] if i + 1 < len(order) else align(off + size)
        new = changed.get(h)
        if new is None:
            placed[h] = (pos, size)
            copy(off, slot_end)
        else:
            placed[h] = (pos, len(new))
            new = new.ljust(align(len(new)), b"\0")
            dst.write(new)
            pos += len(new)
    copy(align(order[-1][1] + order[-1][2]), None)      # VOICE ends in 743 MiB of filler
    n = len(ents)
    words = [e[0] for e in ents] + [placed[e[0]][0] for e in ents] + [placed[e[0]][1] for e in ents] + [e[3] for e in ents]
    return struct.pack(f"<{4 * n + 2}I", n, n, *words)


def ext(data):
    if data[:4] == b"\x1bLua":
        return "lua"
    if data[:3] == b"MIG":
        return "gim"
    if data[:4] == b"PSMF":
        return "pmf"
    if data[:4] == b"RIFF":
        return "wav"
    if data[:2] in (b"\x78\x9c", b"\x78\xda", b"\x78\x01"):
        return "z"
    if data[:1] == b"<":
        return "xml"
    if data[:4].isalnum():
        return data[:4].decode("ascii").lower()
    return "bin"


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("stat", "x"):
        sys.exit(__doc__)
    folder = Path(sys.argv[2])
    rest = sys.argv[3:]
    out = Path(rest.pop(0)) if sys.argv[1] == "x" else None
    name = rest[0] if rest else "FINAL"
    ents = index((folder / f"_{name}.BRH").read_bytes())
    kinds = collections.Counter()
    sizes = collections.Counter()
    if out:
        out.mkdir(parents=True, exist_ok=True)
    with open(folder / f"__{name}.BRP", "rb") as f:
        for h, off, size, _ in ents:
            f.seek(off)
            data = f.read(size)
            e = ext(data)
            kinds[e] += 1
            sizes[e] += size
            if out:
                (out / f"{h:08x}.{e}").write_bytes(data)
    print(len(ents), "entries; offsets multiple of 2048:", all(o % 2048 == 0 for _, o, _, _ in ents))
    for k, c in kinds.most_common(40):
        print(f"{k:8} {c:6} {sizes[k]:12}")


if __name__ == "__main__":
    main()
