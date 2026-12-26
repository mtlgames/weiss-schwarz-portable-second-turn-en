"""luac.py: read and write the game's compiled Lua 5.1 scripts (little-endian, int/size_t 4, number = double).

    python -X utf8 tools/luac.py list FILE           # disassembly with constants
    python -X utf8 tools/luac.py strings FILE...     # string constants (Shift-JIS), one per line

load(bytes) -> Proto tree; dump(proto, header) -> bytes (byte-exact when nothing changed).
"""
import struct
import sys
from dataclasses import dataclass

HEADER = bytes.fromhex("1b4c75615100010404040800")

OPS = ("MOVE LOADK LOADBOOL LOADNIL GETUPVAL GETGLOBAL GETTABLE SETGLOBAL SETUPVAL SETTABLE NEWTABLE SELF ADD SUB "
       "MUL DIV MOD POW UNM NOT LEN CONCAT JMP EQ LT LE TEST TESTSET CALL TAILCALL RETURN FORLOOP FORPREP TFORLOOP "
       "SETLIST CLOSE CLOSURE VARARG").split()


@dataclass
class Proto:
    source: bytes | None
    linedefined: int
    lastline: int
    flags: bytes            # nups, numparams, is_vararg, maxstacksize
    code: list
    consts: list            # None, bool, float or bytes (without the NUL)
    protos: list
    lines: list
    locvars: list           # (name, startpc, endpc)
    upvalues: list


class Reader:
    def __init__(self, data, pos=0, size_t=4):
        self.d, self.p, self.size_t = data, pos, size_t

    def take(self, n):
        b = self.d[self.p:self.p + n]
        if len(b) != n:
            raise ValueError(f"truncated at {self.p:#x}")
        self.p += n
        return b

    def int(self):
        return struct.unpack("<I", self.take(4))[0]

    def string(self):
        n = int.from_bytes(self.take(self.size_t), "little")
        if not n:
            return None
        b = self.take(n)
        if b[-1]:
            raise ValueError(f"string without NUL at {self.p - n:#x}")
        return b[:-1]

    def const(self):
        t = self.take(1)[0]
        if t == 0:
            return None
        if t == 1:
            return bool(self.take(1)[0])
        if t == 3:
            return struct.unpack("<d", self.take(8))[0]
        if t == 4:
            return self.string()
        raise ValueError(f"constant type {t} at {self.p - 1:#x}")

    def proto(self):
        source = self.string()
        linedefined, lastline = self.int(), self.int()
        flags = self.take(4)
        code = [self.int() for _ in range(self.int())]
        consts = [self.const() for _ in range(self.int())]
        protos = [self.proto() for _ in range(self.int())]
        lines = [self.int() for _ in range(self.int())]
        locvars = [(self.string(), self.int(), self.int()) for _ in range(self.int())]
        upvalues = [self.string() for _ in range(self.int())]
        return Proto(source, linedefined, lastline, flags, code, consts, protos, lines, locvars, upvalues)


def load(data):
    if data[:12] != HEADER:
        raise ValueError(f"unexpected Lua header {data[:12].hex()}")
    r = Reader(data, 12)
    p = r.proto()
    if r.p != len(data):
        raise ValueError(f"{len(data) - r.p} trailing bytes")
    return p


def _s(s):
    return struct.pack("<I", 0) if s is None else struct.pack("<I", len(s) + 1) + s + b"\0"


def _const(c):
    if c is None:
        return b"\0"
    if isinstance(c, bool):
        return bytes([1, c])
    if isinstance(c, float):
        return b"\x03" + struct.pack("<d", c)
    return b"\x04" + _s(c)


def _list(items, fn):
    return struct.pack("<I", len(items)) + b"".join(fn(i) for i in items)


def _int(i):
    return struct.pack("<I", i)


def _proto(p):
    return b"".join((
        _s(p.source), _int(p.linedefined), _int(p.lastline), p.flags,
        _list(p.code, _int), _list(p.consts, _const), _list(p.protos, _proto), _list(p.lines, _int),
        _list(p.locvars, lambda v: _s(v[0]) + _int(v[1]) + _int(v[2])), _list(p.upvalues, _s)))


def dump(p):
    return HEADER + _proto(p)


def compile_source(source):
    """Proto for Lua 5.1 source (bytes), compiled with lupa (host size_t, rewritten to 4 by dump)."""
    import lupa.lua51
    rt = lupa.lua51.LuaRuntime(encoding=None)
    data = rt.eval(b"function(s) return string.dump(assert(loadstring(s))) end")(source)
    r = Reader(data, 12, size_t=data[8])
    return r.proto()


def prepend_call(p, chunk):
    """Make p run the proto `chunk` (no arguments, no upvalues) before its own code. Jumps are relative."""
    p.protos.append(chunk)
    closure = OPS.index("CLOSURE") | ((len(p.protos) - 1) << 14)
    call = OPS.index("CALL") | (1 << 23) | (1 << 14)
    p.code[:0] = [closure, call]
    if p.lines:
        p.lines[:0] = [0, 0]


def walk(p, path="0"):
    """(path, proto) for the proto and every nested one."""
    yield path, p
    for i, q in enumerate(p.protos):
        yield from walk(q, f"{path}.{i}")


def text(c):
    if isinstance(c, bytes):
        return repr(c.decode("cp932", "backslashreplace"))
    if isinstance(c, float) and c == int(c):
        return str(int(c))
    return str(c)


def listing(p):
    def rk(p_, x):
        return f"K({text(p_.consts[x - 256])})" if x >= 256 else f"R{x}"

    for path, f in walk(p):
        yield f"== function {path} line {f.linedefined} params {f.flags[1]} upvalues {[text(u) for u in f.upvalues]}"
        for pc, ins in enumerate(f.code):
            op, a = ins & 63, (ins >> 6) & 255
            c, b, bx = (ins >> 14) & 511, ins >> 23, ins >> 14
            name = OPS[op]
            if name in ("LOADK", "GETGLOBAL", "SETGLOBAL"):
                args = f"R{a} {text(f.consts[bx])}"
            elif name in ("JMP", "FORLOOP", "FORPREP"):
                args = f"R{a} -> {pc + 1 + bx - 131071}"
            elif name in ("GETTABLE", "SELF"):
                args = f"R{a} R{b} {rk(f, c)}"
            elif name in ("SETTABLE", "EQ", "LT", "LE", "ADD", "SUB", "MUL", "DIV", "MOD"):
                args = f"{'R' if name not in ('EQ', 'LT', 'LE') else ''}{a} {rk(f, b)} {rk(f, c)}"
            elif name == "CLOSURE":
                args = f"R{a} {path}.{bx}"
            else:
                args = f"{a} {b} {c}"
            yield f"{pc:4} {name:9} {args}"


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ("list", "strings"):
        sys.exit(__doc__)
    for name in sys.argv[2:]:
        with open(name, "rb") as f:
            p = load(f.read())
        if sys.argv[1] == "list":
            print("\n".join(listing(p)))
        else:
            for path, f in walk(p):
                for i, c in enumerate(f.consts):
                    if isinstance(c, bytes):
                        print(f"{name}\t{path}\t{i}\t{text(c)}")


if __name__ == "__main__":
    main()
