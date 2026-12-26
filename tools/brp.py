"""brp.py: read the game's BRH/BRP archives (_FINAL.BRH + __FINAL.BRP, _VOICE.BRH + __VOICE.BRP).

BRH = u32 n, u32 n, then four u32[n] arrays: name hash (sorted), byte offset in the BRP, size, fourth word (see
docs/re/README.md).

    python -X utf8 tools/brp.py stat FILES_DIR [FINAL|VOICE]        # index facts, first-bytes census
    python -X utf8 tools/brp.py x FILES_DIR OUTDIR [FINAL|VOICE]    # every entry as <hash>.<guessed ext>
"""
import collections
import struct
import sys
from pathlib import Path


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
