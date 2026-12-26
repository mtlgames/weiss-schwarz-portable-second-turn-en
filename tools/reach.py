"""reach.py: every message a player of this disc can be shown has English, proven from the scripts' own branches.

    python -X utf8 tools/reach.py check    # reachable messages without English (exit 1 when there are any)
    python -X utf8 tools/reach.py list     # every reachable message number, with a script that asks for it

Each script of the limited modes is walked from its start with `battlerulemode` fixed at 6, 7 and 8 (challenge, super
challenge, single battle; docs/re/scripts.md): a comparison of it with a number goes one way only, every other branch
goes both. A message counts when its number is loaded right after be.com('MESSAGE', 'TEXT'. A number that comes from a
variable, a table or the EBOOT is not seen: for those textboxes.UNUSED is the only record."""
import functools
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batches  # noqa: E402
import disc  # noqa: E402
import extract  # noqa: E402
import luac  # noqa: E402
import textboxes  # noqa: E402

MODES = (6, 7, 8)
NETWORK = "LUA/NETWORK"             # only the main game opens the network screens
# Reached by the walk, yet never shown: a guard it cannot see.
PARTNER = "partner list of BATTLEEDITSTATUS: modes 3, 6, 7 and 8 refuse its row (instructions 3702-3718)"
GUARDED = {440: PARTNER, 441: PARTNER, 442: PARTNER, 443: PARTNER,
           358: "the limited modes never open the window of the partner's request",
           846: "MENUCONFIRM of BATTLEEDITSTATUS: only modes 4 and 5 switch to it (instructions 4105-4117)",
           909: "asked only when NETWORK ISMULTIPLAY is true"}
MODE = b"battlerulemode"


def decode(word):
    return luac.OPS[word & 63], word >> 6 & 255, word >> 23, word >> 14 & 511, word >> 14


def messages(proto, mode):
    """Message numbers the function can ask for when battlerulemode is `mode`."""
    code, consts = [decode(w) for w in proto.code], proto.consts
    found, seen, todo = set(), set(), [0]

    def loaded(pc, op):
        return consts[code[pc][4]] if 0 <= pc < len(code) and code[pc][0] == op else None

    def value(pc, operand):
        """The number an operand of the test at pc holds: a constant, or a register one of the two loads before it set."""
        if operand >= 256:
            return consts[operand - 256]
        for at in (pc - 1, pc - 2):
            if at >= 0 and code[at][1] == operand:
                return mode if loaded(at, "GETGLOBAL") == MODE else loaded(at, "LOADK")
        return None

    while todo:
        pc = todo.pop()
        if pc in seen or pc >= len(code):
            continue
        seen.add(pc)
        op, a, b, c, bx = code[pc]
        jump = pc + 1 + bx - 131071
        if loaded(pc, "LOADK") == b"TEXT" and loaded(pc - 1, "LOADK") == b"MESSAGE":
            number = loaded(pc + 1, "LOADK")
            if isinstance(number, float):
                found.add(int(number))
        if op == "JMP":
            todo.append(jump)
        elif op in ("FORLOOP", "FORPREP"):
            todo += [pc + 1, jump]
        elif op == "LOADBOOL" and c:
            todo.append(pc + 2)
        elif op == "EQ" and MODE in (loaded(pc - 1, "GETGLOBAL"), loaded(pc - 2, "GETGLOBAL")) \
                and all(isinstance(value(pc, x), (int, float)) for x in (b, c)):
            todo.append(pc + 1 if (value(pc, b) == value(pc, c)) == bool(a) else pc + 2)
        elif op in ("EQ", "LT", "LE", "TEST", "TESTSET", "TFORLOOP"):
            todo += [pc + 1, pc + 2]
        elif op != "RETURN":
            todo.append(pc + 1)
    return found


@functools.lru_cache(None)
def reachable():
    """{message number: a script that asks for it}."""
    d, out = disc.Disc(), {}
    for path, data in extract.lua_scripts(d, d.eboot()).items():
        if path.startswith(NETWORK) or b"MESSAGE" not in data:
            continue
        for _, proto in luac.walk(luac.load(data)):
            for mode in MODES:
                out.update(dict.fromkeys(messages(proto, mode), path))
    d.close()
    return out


def untranslated(entries):
    """[(message number, script, entry id, jp)] of the messages shown without English; entries: {id: entry}."""
    return sorted((n, reachable()[n], i, entries[i]["jp"]) for i, numbers in textboxes.message_ids().items()
                  if i in entries and batches.JAPANESE.search(entries[i]["jp"]) and not entries[i].get("en")
                  for n in numbers if n in reachable() and n not in GUARDED)


def main():
    if sys.argv[1:] == ["list"]:
        for n, path in sorted(reachable().items()):
            print(n, path, GUARDED.get(n, ""), sep="\t")
        return 0
    bad = untranslated(batches.index())
    for row in bad:
        print(*row, sep="\t")
    print(f"{len(reachable())} messages reachable in the limited modes, {len(bad)} without English")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
