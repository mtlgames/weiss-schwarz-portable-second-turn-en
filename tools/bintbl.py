"""bintbl.py: read and write the game's "BIN\\0" tables (BXI files and database entries).

    python -X utf8 tools/bintbl.py strings FILE...
    python -X utf8 tools/bintbl.py show FILE...         # records as an indented tree (layouts, listings, messages)

Layout: "BIN\\0", u32 n, n pairs of u32 offsets (string pool, record block), both ascending. A string pool is
u32 count, u32 offsets[count] (from the pool's start), then NUL-terminated Shift-JIS strings, padded with NULs to 4
bytes. Records refer to strings by index, so a string can change length: dump() rebuilds pool offsets and the header.
"""
import struct
import sys


def load(data):
    """[(strings, records)] for each table."""
    if data[:4] != b"BIN\0":
        raise ValueError("not a BIN table")
    n = struct.unpack_from("<I", data, 4)[0]
    offs = list(struct.unpack_from(f"<{2 * n}I", data, 8))
    ends = offs[1:] + [len(data)]
    tables = []
    for i in range(n):
        pool, rec = offs[2 * i], offs[2 * i + 1]
        count = struct.unpack_from("<I", data, pool)[0]
        starts = struct.unpack_from(f"<{count}I", data, pool + 4)
        strings = [data[pool + s:data.index(b"\0", pool + s)] for s in starts]
        tables.append((strings, data[rec:ends[2 * i + 1]]))
    return tables


def pool_bytes(strings):
    head = 4 + 4 * len(strings)
    starts, body = [], b""
    for s in strings:
        starts.append(head + len(body))
        body += s + b"\0"
    out = struct.pack(f"<{1 + len(strings)}I", len(strings), *starts) + body
    return out + b"\0" * (-len(out) % 4)


def dump(tables):
    pos = 8 + 8 * len(tables)
    offs, parts = [], []
    for strings, records in tables:
        for part in (pool_bytes(strings), records):
            offs.append(pos)
            parts.append(part)
            pos += len(part)
    return b"BIN\0" + struct.pack(f"<{1 + len(offs)}I", len(tables), *offs) + b"".join(parts)


BUILTIN = [b"INFO", b"CLASSNAME", b"INFONAME"]     # string numbers 0-2; the pool starts at number 3
OPEN, CLOSE, FIELD = 0xAAAAAAAA, 0xBBBBBBBB, 0xCCCCCCCC


def fields(strings, records):
    """Walk a record block: (kind, depth, name, values, positions). Words: OPEN name | CLOSE name | FIELD name count mask
    values; mask bit k set = value k is a string number, else a number. positions = byte offset of each value."""
    words = struct.unpack(f"<{len(records) // 4}I", records[:len(records) // 4 * 4])
    names = BUILTIN + list(strings)
    at, depth = 0, 0
    while at < len(words):
        kind, name = words[at], names[words[at + 1]]
        if kind == OPEN:
            yield kind, depth, name, (), ()
            depth += 1
            at += 2
        elif kind == CLOSE:
            depth -= 1
            yield kind, depth, name, (), ()
            at += 2
        elif kind == FIELD:
            count, mask = words[at + 2], words[at + 3]
            raw = words[at + 4:at + 4 + count]
            yield (kind, depth, name, tuple(names[v] if mask >> k & 1 else v for k, v in enumerate(raw)),
                   tuple(4 * (at + 4 + k) for k in range(count)))
            at += 4 + count
        else:
            raise ValueError(f"record word {at}: {kind:#x}")


def show(data):
    """The tables as indented text, one field a line."""
    out = []
    for t, (strings, records) in enumerate(load(data)):
        out.append(f"== table {t}")
        for kind, depth, name, values, _ in fields(strings, records):
            if kind == CLOSE:
                continue
            cells = [v.decode("cp932", "backslashreplace") if isinstance(v, bytes) else
                     str(v - (v >> 31 << 32)) for v in values]
            out.append("  " * depth + name.decode("cp932") + (" = " + ", ".join(cells) if kind == FIELD else ":"))
    return "\n".join(out)


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == "show":
        for name in sys.argv[2:]:
            with open(name, "rb") as f:
                print(show(f.read()))
        return
    if len(sys.argv) < 3 or sys.argv[1] != "strings":
        sys.exit(__doc__)
    for name in sys.argv[2:]:
        with open(name, "rb") as f:
            for t, (strings, _) in enumerate(load(f.read())):
                for i, s in enumerate(strings):
                    print(f"{name}\t{t}\t{i}\t{s.decode('cp932', 'backslashreplace')!r}")


if __name__ == "__main__":
    main()
