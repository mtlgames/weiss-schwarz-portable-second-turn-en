"""regzip.py: compress an edited gzip entry so the original's compressed bytes survive wherever the data did not change.

gzip.compress would turn a whole picture into new bytes for one changed line of text, and the release patch would then
carry the original art again (patchaudit.py fails it). Here the original deflate stream is walked token by token:

- a literal or match that still produces the right bytes is copied bit for bit;
- a changed stretch ends the current block, is compressed by zlib on its own, and the block is opened again with the
  same Huffman tables;
- empty blocks before that reopening put the copied bits back at their old position within a byte, so they are the same
  bytes as in the original and a patch can copy them.

The game's inflater copies a stored block in a do-while loop (EBOOT 088AA2C8), so a stored block of length 0, which
zlib writes at every flush, makes it run off the end of RAM: the game crashed at boot. None is ever written here; the
empty blocks are Huffman blocks.

The result is an ordinary gzip member. It depends only on (original member, new data), so build.py and writes.py get the
same bytes. Entries whose length changed are compressed by gzip as before.

    pack(stored, data) -> bytes          stored = the original gzip member, data = the new plain bytes
    pack_all([(stored, data)]) -> [bytes]   the same in parallel, cached in work/regzip/
"""
import gzip
import hashlib
import struct
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

CACHE = Path(__file__).resolve().parents[1] / "work/regzip"
VERSION = b"3"
MERGE = 200         # compressed bytes of unchanged tokens not worth keeping: reopening a block costs about as much
LEN_EXTRA = (0,) * 8 + (1,) * 4 + (2,) * 4 + (3,) * 4 + (4,) * 4 + (5,) * 4 + (0,)
LEN_BASE = (3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258)
DIST_EXTRA = (0, 0) + tuple(i // 2 for i in range(28))
DIST_BASE = (1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073, 4097,
             6145, 8193, 12289, 16385, 24577)
ORDER = (16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15)


def table(lengths):
    """(lookup over the longest code's bits -> symbol << 4 | length, mask) of a canonical Huffman code."""
    top = max(lengths) or 1
    out, code = [0] * (1 << top), 0
    for size in range(1, top + 1):
        code <<= 1
        for sym, n in enumerate(lengths):
            if n == size:
                first = int(format(code, f"0{size}b")[::-1], 2)
                for i in range(first, 1 << top, 1 << size):
                    out[i] = sym << 4 | size
                code += 1
    return out, (1 << top) - 1


FIXED = table([8] * 144 + [9] * 112 + [7] * 24 + [8] * 8), table([5] * 30)


class Block:
    """One deflate block of the original: header bits [start, body), tokens (bit, out position, match distance or 0),
    the bit position of its end code and of its end. A stored block has `raw` = (byte offset, out position, length)."""

    def __init__(self, start):
        self.start, self.body, self.tokens, self.eob, self.end, self.raw = start, 0, [], 0, 0, None


def parse(deflate, history=b""):
    """(blocks, the plain data) of a raw deflate stream whose matches may reach back into `history`."""
    src = deflate + bytes(8)
    out, blocks, pos = bytearray(history), [], 0

    def peek(at):
        return int.from_bytes(src[at >> 3:(at >> 3) + 8], "little") >> (at & 7)

    def take(n):
        nonlocal pos
        v = peek(pos) & ((1 << n) - 1)
        pos += n
        return v

    final = False
    while not final:
        b = Block(pos)
        final = take(1)
        kind = take(2)
        if kind == 0:
            pos = (pos + 7) & ~7
            size = take(16)
            take(16)
            b.body, b.raw = pos, (pos >> 3, len(out), size)
            out += deflate[pos >> 3:(pos >> 3) + size]
            pos += size * 8
            b.eob = b.end = pos
            blocks.append(b)
            continue
        if kind == 2:
            nlit, ndist, ncode = take(5) + 257, take(5) + 1, take(4) + 4
            lengths = [0] * 19
            for i in range(ncode):
                lengths[ORDER[i]] = take(3)
            meta, mask = table(lengths)
            got = []
            while len(got) < nlit + ndist:
                e = meta[peek(pos) & mask]
                pos += e & 15
                s = e >> 4
                if s < 16:
                    got.append(s)
                elif s == 16:
                    got += [got[-1]] * (3 + take(2))
                else:
                    got += [0] * (3 + take(3) if s == 17 else 11 + take(7))
            lit, dist = table(got[:nlit]), table(got[nlit:])
        elif kind == 1:
            lit, dist = FIXED
        else:
            raise ValueError("bad deflate block")
        (lt, lm), (dt, dm) = lit, dist
        b.body = pos
        add = b.tokens.append
        while True:
            at = pos
            v = int.from_bytes(src[at >> 3:(at >> 3) + 8], "little") >> (at & 7)
            e = lt[v & lm]
            n = e & 15
            s = e >> 4
            if s < 256:
                add((at, len(out), 0))
                out.append(s)
                pos = at + n
                continue
            if s == 256:
                b.eob, pos = at, at + n
                break
            s -= 257
            v >>= n
            x = LEN_EXTRA[s]
            size = LEN_BASE[s] + (v & ((1 << x) - 1))
            v >>= x
            d = dt[v & dm]
            v >>= d & 15
            c = d >> 4
            y = DIST_EXTRA[c]
            back = DIST_BASE[c] + (v & ((1 << y) - 1))
            add((at, len(out), back))
            pos = at + n + x + (d & 15) + y
            if back >= size:
                i = len(out) - back
                out += out[i:i + size]
            else:
                out += (out[-back:] * (size // back + 1))[:size]
        b.end = pos
        blocks.append(b)
    return blocks, bytes(out[len(history):])


class Bits:
    def __init__(self):
        self.out, self.held, self.n = bytearray(), 0, 0

    def __len__(self):
        return len(self.out) * 8 + self.n

    def put(self, value, n):
        self.held |= value << self.n
        self.n += n
        if self.n >= 8:
            whole = self.n >> 3
            self.out += (self.held & ((1 << whole * 8) - 1)).to_bytes(whole, "little")
            self.held >>= whole * 8
            self.n &= 7

    def copy(self, src, a, b):
        """Bits [a, b) of src."""
        if b > a:
            v = int.from_bytes(src[a >> 3:(b + 7) >> 3], "little") >> (a & 7)
            self.put(v & ((1 << (b - a)) - 1), b - a)

    def data(self):
        return bytes(self.out) + (self.held.to_bytes(1, "little") if self.n else b"")

    def clear(self, at):
        """Unset one written bit: a block that turns out not to be the last."""
        if at >> 3 < len(self.out):
            self.out[at >> 3] &= ~(1 << (at & 7))
        else:
            self.held &= ~(1 << (at - len(self.out) * 8))


def stored_block(w, piece):
    """A stored block, not final. Never an empty one: see the top."""
    w.put(0, 3)
    w.put(0, -len(w) % 8)
    w.put(len(piece) | (len(piece) ^ 0xFFFF) << 16, 32)
    w.put(int.from_bytes(piece, "little"), len(piece) * 8)


def splice(w, piece, history):
    """Append `piece` compressed by zlib, its matches reaching back into `history`, at whatever bit w stands: zlib's
    blocks one by one, none of them final."""
    z = zlib.compressobj(9, zlib.DEFLATED, -15, 9, zlib.Z_DEFAULT_STRATEGY, history) if history \
        else zlib.compressobj(9, zlib.DEFLATED, -15, 9)
    comp = z.compress(piece) + z.flush()
    for b in parse(comp, history)[0]:
        if b.raw:
            at, _, size = b.raw
            if size:
                stored_block(w, comp[at:at + size])
        else:
            flag = len(w)
            w.copy(comp, b.start, b.end)
            w.clear(flag)


def empty_dynamic(w):
    """An empty block of 99 bits, the odd length the alignment needs (an empty fixed block has 10). Every code in it is
    complete: the game's own unpacker need not be as forgiving as zlib."""
    w.put(0b100, 3)                                 # not final, dynamic
    w.put(0, 5), w.put(1, 5), w.put(15, 4)          # 257 literal codes, 2 distance codes, 19 code lengths
    for sym in ORDER:
        w.put({18: 1, 0: 2, 1: 2}.get(sym, 0), 3)   # codes: 18 = "0", 0 = "10", 1 = "11"
    w.put(0b11, 2)                                  # literal 0: length 1
    for count in (138, 117):                        # literals 1-255: none
        w.put(0, 1), w.put(count - 11, 7)
    w.put(0b11, 2)                                  # end code: length 1
    w.put(0b11, 2), w.put(0b11, 2)                  # the two distance codes, unused
    w.put(1, 1)                                     # end of block (literal 0 is "0", the end code "1")


def align(w, phase):
    """Append empty blocks until len(w) % 8 == phase."""
    need = (phase - len(w)) % 8
    if need & 1:
        empty_dynamic(w)
        need = (phase - len(w)) % 8
    for _ in range(need // 2):
        w.put(0b010, 3), w.put(0, 7)


def changed(block, old, new):
    """[(first token, last token + 1)] that no longer produce the new data, short unchanged gaps merged."""
    tokens, spans = block.tokens, []
    ends = [t[1] for t in tokens[1:]] + [0]
    if tokens:
        last = tokens[-1]
        ends[-1] = block.out_end
    for i, ((bit, at, back), end) in enumerate(zip(tokens, ends)):
        if back:
            n = end - at
            src = new[at - back:at - back + n] if back >= n else (new[at - back:at] * (n // back + 1))[:n]
            same = new[at:end] == src
        else:
            same = new[at] == old[at]
        if same:
            continue
        if spans and bit - tokens[spans[-1][1]][0] < MERGE * 8:
            spans[-1][1] = i + 1
        else:
            spans.append([i, i + 1])
    return spans


def pack(stored, data):
    """stored: the original gzip member. -> a gzip member of data."""
    plain = gzip.compress(data, 9, mtime=0)
    if stored[:4] != b"\x1f\x8b\x08\x00":
        return plain
    deflate = stored[10:-8]
    blocks, old = parse(deflate)
    if len(old) != len(data):
        return plain
    w = Bits()
    for n, b in enumerate(blocks):
        b.out_end = next((c.tokens[0][1] if c.tokens else c.raw[1] if c.raw else None
                          for c in blocks[n + 1:] if c.tokens or c.raw), len(old))
        if b.raw:
            at, out, size = b.raw
            if not size:                    # an empty fixed block in its place, final or not as it was
                w.put(deflate[b.start >> 3] >> (b.start & 7) & 1 | 0b010, 3), w.put(0, 7)
                continue
            w.put(int.from_bytes(deflate[b.start >> 3:(b.start >> 3) + 1], "little") >> (b.start & 7) & 7, 3)
            w.put(0, -len(w) % 8)
            w.put(size | (size ^ 0xFFFF) << 16, 32)
            w.put(int.from_bytes(data[out:out + size], "little"), size * 8)
            continue
        flag = len(w)
        align_to = b.start & 7
        if len(w) % 8 != align_to:          # only after a stored block moved the phase
            align(w, align_to)
            flag = len(w)
        w.copy(deflate, b.start, b.body)
        done = b.body
        for first, last in changed(b, old, data):
            bit, at = b.tokens[first][0], b.tokens[first][1]
            resume, stop = (b.tokens[last][0], b.tokens[last][1]) if last < len(b.tokens) else (b.eob, b.out_end)
            w.copy(deflate, done, bit)
            w.copy(deflate, b.eob, b.end)
            w.clear(flag)
            splice(w, data[at:stop], data[max(0, at - 32768):at])
            align(w, (resume - (b.body - b.start)) % 8)
            flag = len(w)
            w.copy(deflate, b.start, b.body)
            done = resume
        w.copy(deflate, done, b.end)
    packed = stored[:10] + w.data() + struct.pack("<II", zlib.crc32(data), len(data) & 0xFFFFFFFF)
    if zlib.decompress(packed, 31) != data:
        raise ValueError("regzip: the packed member does not unpack to its data")
    return packed


def _cached(job):
    stored, data = job
    key = hashlib.sha1(VERSION + hashlib.sha1(stored).digest() + hashlib.sha1(data).digest()).hexdigest()
    path = CACHE / key
    if path.is_file():
        got = path.read_bytes()
        if zlib.decompress(got, 31) == data:
            return got
    got = pack(stored, data)
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{id(job)}.tmp")
    tmp.write_bytes(got)
    tmp.replace(path)
    return got


def pack_all(jobs, workers=8):
    if len(jobs) < 8:
        return [_cached(j) for j in jobs]
    with ProcessPoolExecutor(workers) as pool:
        return list(pool.map(_cached, jobs, chunksize=4))
