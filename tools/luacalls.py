"""luacalls.py: every be.com(...) call of a script as one readable line, to see which message goes to which box.

    python -X utf8 tools/luacalls.py [REGEX] [--in PATH_REGEX]     # over the reachable scripts (extract.lua_scripts)

A straight walk over each function in code order: branches are not followed, a register that depends on one shows its
last value. Unknown values print as names (globals, parameters p0..., table fields)."""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import disc  # noqa: E402
import extract  # noqa: E402
import luac  # noqa: E402

BINARY = {"ADD": "+", "SUB": "-", "MUL": "*", "DIV": "/", "MOD": "%", "POW": "^"}


def show(v):
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    if isinstance(v, bytes):
        return "'" + v.decode("cp932", "backslashreplace") + "'"
    return str(v) if not isinstance(v, tuple) else v[1]


def calls(f):
    """[(pc, text)] of the function's calls of the engine; a call used inside another one is shown there too."""
    reg = {i: ("x", f"p{i}") for i in range(f.flags[1])}
    ups, out, top = [], [], 0

    def rk(x):
        return f.consts[x - 256] if x >= 256 else reg.get(x, ("x", "?"))

    for pc, i in enumerate(f.code):
        op, a, c, b = luac.OPS[i & 63], i >> 6 & 255, i >> 14 & 511, i >> 23
        if op == "MOVE":
            reg[a] = reg.get(b, ("x", "?"))
        elif op == "LOADK":
            reg[a] = f.consts[i >> 14]
        elif op == "LOADBOOL":
            reg[a] = bool(b)
        elif op == "LOADNIL":
            for r in range(a, b + 1):
                reg[r] = None
        elif op == "GETGLOBAL":
            reg[a] = ("x", f.consts[i >> 14].decode("cp932"))
        elif op == "GETUPVAL":
            reg[a] = ("x", f"up{b}")
        elif op == "SETGLOBAL":
            out.append((pc, f"{f.consts[i >> 14].decode('cp932')} = {show(reg.get(a, ('x', '?')))}"))
        elif op == "GETTABLE":
            key = rk(c)
            field = "." + key.decode("cp932") if isinstance(key, bytes) else f"[{show(key)}]"
            reg[a] = ("x", show(reg.get(b, ("x", "?"))) + field)
        elif op == "SETTABLE":
            if not show(reg.get(a, ("x", "?"))).startswith("{"):
                out.append((pc, f"{show(reg.get(a, ('x', '?')))}[{show(rk(b))}] = {show(rk(c))}"))
            else:
                reg[a] = ("x", show(reg[a])[:-1] + f"{show(rk(b))}={show(rk(c))}, " + "}")
        elif op == "SETLIST":
            reg[a] = ("x", show(reg.get(a, ("x", "{}")))[:-1]
                      + ", ".join(show(reg.get(a + k, ("x", "?"))) for k in range(1, b + 1)) + "}")
        elif op == "NEWTABLE":
            reg[a] = ("x", "{}")
        elif op in BINARY:
            reg[a] = ("x", f"({show(rk(b))}{BINARY[op]}{show(rk(c))})")
        elif op == "CONCAT":
            reg[a] = ("x", "..".join(show(reg.get(r, ("x", "?"))) for r in range(b, c + 1)))
        elif op == "CLOSURE":
            reg[a] = ("x", f"function{i >> 14}")
        elif op in ("CALL", "TAILCALL"):
            count = b - 1 if b else top - a - 1
            args = [show(reg.get(a + 1 + k, ("x", "?"))) for k in range(max(count, 0))]
            name = show(reg.get(a, ("x", "?")))
            text = f"{name}({', '.join(args)})".replace("be.com", "com")
            out.append((pc, text))
            if c != 1:
                reg[a] = ("x", text)
                top = a + 1
                for k in range(1, max(c - 1, 1)):
                    reg[a + k] = ("x", f"{text}#{k + 1}")
        elif op in ("UNM", "NOT", "LEN"):
            reg[a] = ("x", {"UNM": "-", "NOT": "not ", "LEN": "#"}[op] + show(reg.get(b, ("x", "?"))))
        elif op == "RETURN" and b > 1:
            out.append((pc, "return " + ", ".join(show(reg.get(a + k, ("x", "?"))) for k in range(b - 1))))
        elif op == "FORPREP":
            reg[a + 3] = ("x", f"i{pc}")
    del ups
    return out


def scripts():
    d = disc.Disc()
    try:
        return extract.lua_scripts(d, d.eboot())
    finally:
        d.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("regex", nargs="?", default="")
    ap.add_argument("--in", dest="path", default="")
    a = ap.parse_args()
    for path, data in scripts().items():
        if not re.search(a.path, path):
            continue
        for proto, f in luac.walk(luac.load(data)):
            for pc, text in calls(f):
                if re.search(a.regex, text):
                    print(f"{path.removeprefix('LUA/')}:{proto}:{pc}\t{text}")


if __name__ == "__main__":
    main()
