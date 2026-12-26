"""leftover.py: Japanese in the built game's text and program, each run with its reason (writes.py runs it).

Scanned, in the built image: every string of the BIN files script/ names (every copy), every string constant of the Lua
scripts the limited modes can run, and the EBOOT's text range and added strings. The scripts and tables of the main game
are not scanned: no player of this disc reaches them (decisions.md D10, tests/test_extract.py).

A run of Japanese is excused only at its own place, by one of
- an entry of script/ without English that still holds the same Japanese and that textboxes.py rules as never shown
  (UNUSED; a term the game only compares is no excuse: it has to match the English names);
- an EBOOT keyword piece, which card searches compare and nothing draws;
- its row in docs/jp_kept.tsv (place, text, reason)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bintbl  # noqa: E402
import codec  # noqa: E402
import eboot  # noqa: E402
import extract  # noqa: E402
import gfx  # noqa: E402
import textboxes  # noqa: E402

KEPT = Path(__file__).resolve().parents[1] / "docs" / "jp_kept.tsv"
KEYWORD = "a keyword piece card searches compare (EBOOT 0x660D8); the patch leaves nothing that draws it"


def japanese(raw):
    """The text of raw when it holds Japanese. The brackets 《》 of traits are part of the English."""
    try:
        text = codec.decode(raw)
    except (ValueError, UnicodeError):
        return None
    return text if codec.japanese(text.replace("《", "").replace("》", "")) else None


def runs(built, docs, writer):
    """(place, entry id, text) of every Japanese string."""
    for name, doc in docs.items():
        for path in doc.get("bins", ()):
            key = name.removeprefix("bin_")
            for t, (strings, _) in enumerate(bintbl.load(built.read(path))):
                for i, raw in enumerate(strings):
                    if text := japanese(raw):
                        yield f"{path} {t}:{i}", f"bin:{key}:{t}:{i}", text
    elf_data = built.eboot()
    lua = {at: e["id"] for e in docs["lua"]["entries"] for at in e["at"]}
    for path, data in extract.lua_scripts(built, elf_data).items():
        for proto, i, raw in extract.lua_constants(data):
            if text := japanese(raw):
                place = f"{path} {proto} {i}"
                yield place, lua.get(place), text
    elf = eboot.Elf(elf_data)
    for at, text in eboot.strings(elf).items():
        if japanese(codec.encode(text)):
            yield f"eb:{at:x}", f"eb:{at:x}", text
    at = elf.offset(writer.blob_at)
    for raw in elf_data[at:at + len(writer.blob)].split(b"\0"):
        if text := japanese(raw):
            yield "eb:added", None, text


def reasons(docs):
    """{entry id: (jp, reason)} of the entries without English that no screen draws."""
    groups = {}
    for i, group, _, en in textboxes.rows(docs, unboxed=True):
        groups.setdefault(i, []).append(group)
    why = textboxes.UNUSED
    return {e["id"]: (e["jp"], "; ".join(why[g] for g in groups[e["id"]])) for doc in docs.values()
            for e in doc["entries"] if not e.get("en") and groups.get(e["id"]) and set(groups[e["id"]]) <= set(why)}


def check(d, built, docs, writer):
    """(problems, number of runs excused)"""
    known = reasons(docs)
    keywords = eboot.keywords(eboot.Elf(d.eboot()))
    listed = {(r["place"], r["text"]): r["reason"] for r in gfx.table(KEPT)}
    used, problems, excused = set(), [], 0
    for place, entry, text in runs(built, docs, writer):
        shown = text.replace("\n", "\\n")
        if (place, shown) in listed and listed[place, shown]:
            used.add((place, shown))
        elif not (entry in known and known[entry][0] == text) and not (
                entry and entry.startswith("eb:") and int(entry[3:], 16) in keywords):
            problems.append(f"Japanese left without a reason: {place}: {shown[:60]}")
            continue
        excused += 1
    problems += [f"{KEPT.name}: no such run any more: {place}: {text}" for place, text in sorted(set(listed) - used)]
    return problems, excused
