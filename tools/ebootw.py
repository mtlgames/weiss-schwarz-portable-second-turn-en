"""ebootw.py: write English into the plain EBOOT ELF, patch its code, re-sign it (docs/re/text.md §EBOOT).

Every write goes into Writer.log once: writes may not overlap. A pool of released slots is assembled in a buffer of its
own and logged with its final bytes by finish().

Strings: every text string is reached only through its start address, from pointer words (R_MIPS_32) or lui/addiu pairs
(tests/test_insert.py). A replaced string gives its slot to a pool; new strings take the pool first, then a blob behind
.bss (the data segment gets file bytes for .bss and the blob; sections and relocations move back in the file).

Card rules text: the game joined up to 11 numbered pieces per ability (function 0x1BDE8). The patched function returns
one whole string per ability record from TABLE, so a sentence is written as one. The keyword pieces stay as they are:
card searches compare them (0x660D8), nothing draws them any more.

Line breaks: the text renderer keeps a run of digits on one line (0x134D4-0x134F4). The run is widened to every
character from "!" to "~", so English breaks at spaces."""
import bisect
import struct
import tempfile
from pathlib import Path

import eboot

BLOB_MAX = 0x80000            # 0xA0000 of added memory was played without trouble (docs/re/text.md)
JOIN, JOIN_SIZE = 0x270B20, 4096
RECORDS, RECORD_COUNT, RECORD_SIZE = eboot.RECORDS, eboot.RECORD_COUNT, eboot.RECORD_SIZE
TABLE = eboot.EFFECTS[0] + 0xCC          # 0x160CB4: the piece pointers behind the keywords, 1256 relocated words

R_WORD, R_HI16, R_LO16 = 2, 5, 6

# Word wrap. The line breaker at 0x13470 keeps a run of digits together, but only when the character that did not fit is
# closing punctuation. Here the run is any printable ASCII and all signs up to 》 (“ ” ① ♪ 《), so not kana, kanji or the
# icons, which have kanji codes; checked every time; and a space never overflows, so no line starts with one. A word wider than its box is drawn nowhere: the width gate (boxes.py) must refuse it.
WRAP = [      # address, old instruction, new instruction (None: inside the composer, dead since ability_code)
    (0x134C4, 0x52A00017, 0),            # beql s5, zero, 0x13524 -> nop
    (0x134D4, 0x28A60030, 0x28A60021),   # slti a2, char, '0' -> '!'
    (0x134DC, 0x28A5003A, 0x28A5300C),   # slti a1, char, '9' + 1 -> '》' + 1
    (0x134EC, 0x28A60030, 0x28A60021),   # the same two for the character before
    (0x134F4, 0x28A5003A, 0x28A5300C),
    (0x1351C, 0x28A60030, 0x28A60021),   # and for the ones further back
    (0x1359C, 0x26B5FFFF, 0),            # addiu s5, s5, -1 -> nop    a word moved to the next line is wiped a column too far
                                         # left: the last column of its last letter stayed (blank in the game's letters)
    (0x10E24, 0x16400012, 0x16402CC1),   # glyph does not fit: bnez s2, 0x10E70 -> 0x1C12C
    (0x1C12C, None, 0x96840000),         # lhu a0, 0(s4)
    (0x1C130, None, 0x34050020),         # ori a1, zero, ' '
    (0x1C134, None, 0x1485D34E),         # bne a0, a1, 0x10E70    not a space: end the line
    (0x1C138, None, 0x34050008),         # ori a1, zero, 8
    (0x1C13C, None, 0x1000D33B),         # b 0x10E2C              a space: go on as if it fitted
    (0x1C140, None, 0),
]


class Writer:
    def __init__(self, data):
        self.elf = eboot.Elf(data)
        self.orig = data
        self.data = bytearray(data)
        self.log = []                    # (file offset, original bytes, new bytes, what)
        self.blob = bytearray()
        self.free = []                   # [next free, end, pool start] link addresses
        self.pools = {}                  # pool start -> its bytes, written by finish()
        self.spans = []                  # sorted (start, end) file offsets written
        self.known = {}                  # bytes -> address
        self.pointers = {}               # target -> pointer word addresses
        for at, target in self.elf.words.items():
            self.pointers.setdefault(target, []).append(at)
        self.code = code_references(self.elf)
        start, size = self.elf.segments[1][1], self.elf.memory[1]
        self.blob_at = (start + size + 15) // 16 * 16

    def put(self, address, new, what, old=None):
        off = self.elf.offset(address)
        before = self.orig[off:off + len(new)]
        if old is not None and before != old:
            raise ValueError(f"{what}: {address:#x} holds {before.hex()}, expected {old.hex()}")
        end = off + len(new)
        k = bisect.bisect_left(self.spans, (off, end))
        if k < len(self.spans) and self.spans[k] == (off, end) and self.data[off:end] == new:
            return                       # the same write again: a lui that two low halves share
        if k and self.spans[k - 1][1] > off or k < len(self.spans) and self.spans[k][0] < end:
            raise ValueError(f"{what}: {address:#x} is written twice")
        self.spans.insert(k, (off, end))
        self.log.append((off, before, bytes(new), what))
        self.data[off:off + len(new)] = new

    def word(self, address, value, what):
        self.put(address, struct.pack("<I", value & 0xFFFFFFFF), what)

    # ---- strings ----
    def release(self, address):
        """Give a string's slot to the pool."""
        self.free.append((address, address + self.elf.slot(address) + 1))

    def merge_pool(self):
        merged = []
        for start, end in sorted(self.free):
            if merged and start <= merged[-1][1]:
                merged[-1][1] = max(end, merged[-1][1])
            else:
                merged.append([start, end])
        self.free = [[start, end, start] for start, end in merged]
        self.pools = {start: bytearray(end - start) for start, end in merged}   # nothing Japanese stays in the slots

    def flush(self):
        for start, data in sorted(self.pools.items()):
            self.put(start, data, "pool")
        self.pools, self.free = {}, []

    def place(self, raw):
        """The address of the string raw, stored once."""
        if raw in self.known:
            return self.known[raw]
        need = (len(raw) + 4) // 4 * 4
        best = min((r for r in self.free if r[1] - r[0] >= need), key=lambda r: r[1] - r[0], default=None)
        if best:
            at, _, start = best
            best[0] += need
            self.pools[start][at - start:at - start + len(raw)] = raw
        else:
            at = self.blob_at + len(self.blob)
            self.blob += raw.ljust(need, b"\0")
        self.known[raw] = at
        return at

    def point(self, old, new):
        """Every reference to the string at old now reads the string at new."""
        for at in self.pointers.get(old, ()):
            base = self.elf.bases[at]
            self.word(at, new - base, "pointer")
        for luis, lo, base in self.code.get(old, ()):
            value = new - base
            for at, half in (*((p, (value + 0x8000) >> 16) for p in luis), (lo, value & 0xFFFF)):
                off = self.elf.offset(at)
                w = struct.unpack_from("<I", self.orig, off)[0]
                self.word(at, w & 0xFFFF0000 | half & 0xFFFF, "code reference")

    def replace(self, strings):
        """{address: bytes}: replace the strings, moving each."""
        for at in strings:
            if at not in self.pointers and at not in self.code:
                raise ValueError(f"string {at:#x}: no reference found")
        fixed = {at for at in strings if any(ref is None for ref in self.code.get(at, ()))}
        for at in fixed:                 # a lui shared with another string: stays in its slot
            if len(strings[at]) > self.elf.slot(at):
                raise ValueError(f"string {at:#x} cannot move and is longer than {self.elf.slot(at)} bytes")
        for at in strings:
            if at not in fixed:
                self.release(at)
        self.merge_pool()
        for at in fixed:
            self.put(at, strings[at].ljust(self.elf.slot(at) + 1, b"\0"), "string in place")
        for at in sorted(set(strings) - fixed, key=lambda a: -len(strings[a])):
            self.point(at, self.place(strings[at]))

    # ---- card rules text ----
    def abilities(self, texts):
        """texts[k] = bytes of ability record k + 1. Call after replace(): the piece slots join the pool there."""
        if len(texts) != RECORD_COUNT:
            raise ValueError(f"{len(texts)} ability texts, expected {RECORD_COUNT}")
        for k, raw in enumerate(texts):
            at = TABLE + 4 * k
            self.word(at, self.place(raw) - self.elf.bases[at], "ability pointer")
        for at in range(TABLE + 4 * RECORD_COUNT, eboot.EFFECTS[1], 4):     # unused pointers into cleared slots
            self.word(at, self.place(b"") - self.elf.bases[at], "unused pointer")
        self.ability_code()

    def ability_code(self):
        """0x1BDE8(object): object[4] = record -> TABLE[(record - RECORDS) / 20]. The new code sits between the words
        the loader relocates: two lui/addiu pairs are reused, no jal word is touched or run."""
        a0, a1, a2, v0, zero, ra = 4, 5, 6, 2, 0, 31

        def imm(op, rs, rt, value):
            return op << 26 | rs << 21 | rt << 16 | value & 0xFFFF

        def branch(at, to):
            return imm(4, zero, zero, (to - at - 4) >> 2)

        def pair(at, value):
            return [(at, imm(0x0F, 0, a1, (value + 0x8000) >> 16)), (at + 4, imm(0x09, a1, a1, value))]

        new = [
            (0x1BDE8, branch(0x1BDE8, 0x1BE24)),
            (0x1BDEC, imm(0x23, a0, a2, 4)),                 # lw a2, 4(a0)
            *pair(0x1BE24, RECORDS),
            (0x1BE2C, branch(0x1BE2C, 0x1BE50)),
            (0x1BE30, a2 << 21 | a1 << 16 | a2 << 11 | 0x23),   # subu a2, a2, a1
            (0x1BE50, imm(0x0D, zero, a1, RECORD_SIZE // 4)),   # ori a1, zero, 5
            (0x1BE54, a2 << 21 | a1 << 16 | 0x1B),              # divu a2, a1
            (0x1BE58, a2 << 11 | 0x12),                         # mflo a2
            (0x1BE5C, 0), (0x1BE60, 0),
            *pair(0x1BE64, TABLE),
            (0x1BE6C, branch(0x1BE6C, 0x1BE90)),
            (0x1BE70, a1 << 21 | a2 << 16 | a2 << 11 | 0x21),   # addu a2, a1, a2
            (0x1BE90, ra << 21 | 0x08),                         # jr ra
            (0x1BE94, imm(0x23, a2, v0, 0)),                    # lw v0, 0(a2)
        ]
        for at, w in new:
            if at in self.elf.fixups and at not in (0x1BE24, 0x1BE28, 0x1BE64, 0x1BE68):
                raise ValueError(f"{at:#x} is relocated")
            self.word(at, w, "ability code")

    def join_buffer(self):
        """The game joins text (a card's abilities, among others) in 512 bytes at JOIN without checking the length. The
        random number generator follows, then the hash table of all names: 600 bytes stop every script. Bigger buffer."""
        self.blob += bytes(-len(self.blob) % 16)
        at = self.blob_at + len(self.blob)
        self.blob += bytes(JOIN_SIZE)
        self.point(JOIN, at)

    def wrap_code(self):
        for at, old, new in WRAP:
            if at in self.elf.fixups:
                raise ValueError(f"{at:#x} is relocated")
            self.put(at, struct.pack("<I", new), "word wrap", None if old is None else struct.pack("<I", old))

    # ---- output ----
    def finish(self):
        if len(self.blob) > BLOB_MAX:
            raise ValueError(f"{len(self.blob)} bytes of new strings, limit {BLOB_MAX}")
        self.flush()
        return grow(bytes(self.data), self.blob_at, bytes(self.blob)) if self.blob else bytes(self.data)


def code_pairs(elf):
    """{address of a low-half instruction: (addresses of its luis, target, base)}. The relocation table lists the high
    halves (several when code paths join) right before a low half; further low halves of the same lui come without one and
    take the nearest lui of their register above them."""
    groups, waiting, luis = {}, [], ()                # lui -> all luis of its group; low halves without a group
    pairs = {}

    def pair(at, luis):
        base, low = elf.fixups[at][1], elf.word(at) & 0xFFFF
        targets = {((elf.word(p) & 0xFFFF) << 16) + low - (0x10000 if low & 0x8000 else 0) + base for p in luis}
        if len(targets) != 1:
            raise ValueError(f"{at:#x}: its high halves disagree")
        pairs[at] = luis, targets.pop(), base

    for at, (kind, _) in elf.fixups.items():
        if kind == R_HI16:
            luis += (at,)
        elif kind == R_LO16 and luis:
            groups.update((p, luis) for p in luis)
            pair(at, luis)
            luis = ()
        elif kind == R_LO16:
            waiting.append(at)
    for at in waiting:
        register = elf.word(at) >> 21 & 31
        for p in range(at - 4, max(at - 4000, 0), -4):
            if p in groups and elf.word(p) >> 16 & 31 == register:
                pair(at, groups[p])
                break
    return pairs


def code_references(elf):
    """{target: [(lui addresses, address of the low half, base) or None]}. None: a lui also serves another address, so
    the reference cannot move."""
    pairs = code_pairs(elf)
    targets = {}
    for luis, target, _ in pairs.values():
        for p in luis:
            targets.setdefault(p, set()).add(target)
    out = {}
    for at, (luis, target, base) in pairs.items():
        alone = all(len(targets[p]) == 1 for p in luis)
        out.setdefault(target, []).append((luis, at, base) if alone else None)
    return out


def grow(data, blob_at, blob):
    """The ELF with the data segment filled out in the file up to blob_at and the blob behind it."""
    out = bytearray(data)
    phoff, shoff = struct.unpack_from("<II", data, 28)
    phsize, phnum, shsize, shnum = struct.unpack_from("<4H", data, 42)
    heads = [struct.unpack_from("<8I", data, phoff + i * phsize) for i in range(phnum)]
    at = [i for i, h in enumerate(heads) if h[0] == 1][-1]
    _, offset, address, _, filesz, _, _, _ = heads[at]
    cut = offset + filesz
    size = blob_at - address + len(blob)
    move = (size - filesz + 63) // 64 * 64
    for i, h in enumerate(heads):
        if h[1] >= cut:
            struct.pack_into("<I", out, phoff + i * phsize + 4, h[1] + move)
    struct.pack_into("<2I", out, phoff + at * phsize + 16, size, size)
    for i in range(shnum):
        pos = shoff + i * shsize
        kind, off = struct.unpack_from("<I", out, pos + 4)[0], struct.unpack_from("<I", out, pos + 16)[0]
        if kind != 8 and off >= cut:     # .bss keeps its header: nothing reads its file offset
            struct.pack_into("<I", out, pos + 16, off + move)
    struct.pack_into("<I", out, 32, shoff + move)
    middle = bytes(blob_at - address - filesz) + blob
    return bytes(out[:cut]) + middle.ljust(move, b"\0") + bytes(out[cut:])


def sign(elf):
    """The ~PSP EBOOT.BIN of a plain ELF; it decrypts back to the same bytes."""
    import pyeboot
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp) / "eboot.elf", Path(tmp) / "EBOOT.BIN"
        src.write_bytes(elf)
        pyeboot.sign(str(src), str(dst), "1")
        return dst.read_bytes()

