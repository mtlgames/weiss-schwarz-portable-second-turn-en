"""writes.py: the build writes only where it means to. Compares build/wsp2_en.iso with the original image.

    python -X utf8 tools/writes.py check [ISO]

What may differ is worked out from the sources (script/, gfx/, the card and movie tables), not from what build.py did:
- the image: every sector that differs belongs to a file or directory record that changed, or lies behind the old end;
- loose files and archive entries: only those the sources name; every other one has its old bytes;
- string tables and Lua scripts: only the strings that have English;
- pictures in larger files: only inside the images of gfx/*.tsv and the climax demos, at the same length;
- file listings (BXI): only the length of a file that changed it;
- the EBOOT: the plain ELF of the writer, whose changes before it grows all stand in its write log;
- PARAM.SFO: the title; the climax movies: in place, same size."""
import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bfont  # noqa: E402
import bintbl  # noqa: E402
import brp  # noqa: E402
import cardart  # noqa: E402
import codec  # noqa: E402
import disc  # noqa: E402
import gfx  # noqa: E402
import gimw  # noqa: E402
import insert  # noqa: E402
import iso9660  # noqa: E402
import luac  # noqa: E402
import pmf  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "wsp2_en.iso"
SECTOR = 2048
CHUNK = 1 << 20
ARCHIVES = ("FINAL", "VOICE")


def differs(a, b):
    """Offsets of the bytes that differ in two byte strings of one length."""
    import numpy as np
    return np.flatnonzero(np.frombuffer(a, np.uint8) != np.frombuffer(b, np.uint8))


def outside(old, new, spans):
    """How many bytes differ outside [start, end) spans; -1 when the lengths differ."""
    if len(old) != len(new):
        return -1
    at = differs(old, new)
    for start, end in spans:
        at = at[(at < start) | (at >= end)]
    return len(at)


class Plan:
    """What the sources say may change: {path under FILES/: (kind, detail)}."""

    def __init__(self, d):
        self.docs = insert.load()
        self.texts = insert.english(self.docs)
        self.files = {}
        for doc in self.docs.values():
            strings = collections.defaultdict(set)
            for e in doc["entries"]:
                if e["id"] in self.texts and doc.get("bins"):
                    _, _, t, i = e["id"].split(":")
                    strings[int(t)].add(int(i))
            if strings:
                for path in doc["bins"]:
                    self.files[path] = ("bin", strings)
        for e in self.docs["lua"]["entries"]:
            if e["id"] in self.texts:
                for at in e["at"]:
                    path, proto, index = at.rsplit(" ", 2)
                    self.files.setdefault(path, ("lua", set()))[1].add((proto, int(index)))
        for path in bfont.FACES:
            self.files[path] = ("whole", None)
        self.pictures(d)

    def span(self, path, start, end):
        self.files.setdefault(path, ("spans", []))[1].append((start, end))

    def pictures(self, d):
        copies = collections.defaultdict(list)
        for r in gfx.table(gfx.GFX / "copies.tsv"):
            copies[r["source"], r["offset"]].append((r["copy"], r["copy_offset"]))
        for name in gfx.groups():
            for source, offset, _ in gfx.group(name):
                size = len(gimw.cut(d.read(gfx.path_of(source)), int(offset, 16)))
                for path, at in [(source, offset)] + copies.get((source, offset), []):
                    self.span(gfx.path_of(path), int(at, 16), int(at, 16) + size)
        cards = cardart.load(d)
        for name in cards:
            for side in "LM":
                self.files[cardart.path_of(name, side)] = ("whole", None)
        for name, path, offset, _ in cardart.demos(d):
            if name in cards:
                self.span(path, offset, offset + len(gimw.cut(d.read(path), offset)))


def content(d, path, old, new, kind, detail):
    """What is wrong with the change of one file, as plain bytes."""
    if kind == "spans":
        n = outside(old, new, detail)
        return [f"{path}: {n} bytes changed outside its pictures" if n > 0 else f"{path}: length changed"] if n else []
    if kind == "bin":
        tables, made = bintbl.load(old), bintbl.load(new)
        if len(tables) != len(made):
            return [f"{path}: {len(made)} tables, not {len(tables)}"]
        for t, indices in detail.items():
            for i in indices:
                tables[t][0][i] = made[t][0][i]
        return [] if bintbl.dump(tables) == new else [f"{path}: more than the translated strings changed"]
    if kind == "lua":
        top, made = luac.load(old), luac.load(new)
        protos, others = dict(luac.walk(top)), dict(luac.walk(made))
        for proto, index in detail:
            protos[proto].consts[index] = others[proto].consts[index]
        return [] if luac.dump(top) == new else [f"{path}: more than the translated constants changed"]
    return []


def files(d, built, plan):
    """Loose files and FINAL entries."""
    problems, wanted, listings = [], {}, {}
    for path, (kind, detail) in plan.files.items():
        old, new = d.read(path), built.read(path)
        if old is None or new is None:
            problems.append(f"{path}: not on the disc")
            continue
        wanted[disc.FILES + path if disc.FILES + path in d.files else brp.name_hash(path.encode("ascii"))] = path
        problems += content(d, path, old, new, kind, detail)
        if kind == "whole" and path not in bfont.FACES and len(old) != len(new):
            problems.append(f"{path}: a card picture changed length")
        if (kind == "bin" or path in bfont.FACES) and len(old) != len(new):    # the files insert.add_listings covers
            listed = insert.resize(d, path, len(new))
            if listed:
                if listed[0] in listings:
                    problems.append(f"{listed[0]}: lists two files that changed length")
                listings[listed[0]] = listed[1]
    for path, data in listings.items():
        wanted[disc.FILES + path if disc.FILES + path in d.files else brp.name_hash(path.encode("ascii"))] = path
        if built.read(path) != data:
            problems.append(f"{path}: not the old listing with the new lengths")
    skip = {disc.EBOOT, disc.SFO, *gfx.PNGS} | {f"{disc.FILES}{x}{n}.{e}" for n in ARCHIVES
                                                for x, e in (("_", "BRH"), ("__", "BRP"))}
    if set(d.files) != set(built.files):
        problems.append(f"file list differs: {sorted(set(d.files) ^ set(built.files))[:5]}")
    for path in sorted(set(d.files) & set(built.files) - skip - set(wanted)):
        if d.files[path][1] != built.files[path][1] or not same(d, d.files[path][0], built, built.files[path][0],
                                                               d.files[path][1]):
            problems.append(f"{path}: changed, the sources do not name it")
    return problems, wanted


def same(a, at, b, bt, size):
    while size > 0:
        n = min(size, CHUNK)
        if a._at(at, n) != b._at(bt, n):
            return False
        at, bt, size = at + n, bt + n, size - n
    return True


def archives(d, built, wanted):
    problems = []
    movies = {h for h in pmf.MOVIES}
    for name in ARCHIVES:
        brh, blob = f"{disc.FILES}_{name}.BRH", f"{disc.FILES}__{name}.BRP"
        a, b = brp.index(d.file(brh)), brp.index(built.file(brh))
        if [(e[0], e[3]) for e in a] != [(e[0], e[3]) for e in b]:
            problems.append(f"{name}: the index has other entries")
            continue
        for (h, off, size, _), (_, to, new, _) in zip(a, b):
            if size == new and same(d, d.files[blob][0] + off, built, built.files[blob][0] + to, size):
                continue
            label = f"{name} {wanted.get(h, f'{h:08x}')}"
            if name == "VOICE":
                if h not in movies or size != new or off != to:
                    problems.append(f"{label}: changed, only the climax movies may, in place")
            elif h not in wanted:
                problems.append(f"{label}: changed, the sources do not name it")
        if name == "VOICE":
            spans = sorted((off, off + size) for h, off, size, _ in a if h in movies)
            problems += rest(d, built, blob, spans)
    return problems


def rest(d, built, path, spans):
    """VOICE keeps its place and size: nothing may differ outside its movies, the filler between entries included."""
    (at, size), (to, new) = d.files[path], built.files[path]
    if size != new:
        return [f"{path}: length changed"]
    pos = 0
    for start, end in spans + [(size, size)]:
        if not same(d, at + pos, built, to + pos, start - pos):
            return [f"{path}: changed outside the movies, between {pos:#x} and {start:#x}"]
        pos = end
    return []


def program(d, built, plan):
    problems = []
    writer = insert.elf(d.eboot(), plan.docs, plan.texts)
    elf = writer.finish()
    if built.eboot() != elf:
        problems.append("EBOOT: not the writer's ELF")
    covered = [(off, off + len(new)) for off, _, new, _ in writer.log]
    n = outside(writer.orig, bytes(writer.data), covered)
    if n:
        problems.append(f"EBOOT: {n} bytes changed that no write is logged for")
    title = plan.texts.get("sfo:TITLE")
    want = insert.sfo(d.file(disc.SFO), title) if title else d.file(disc.SFO)
    if built.file(disc.SFO) != want:
        problems.append("PARAM.SFO: more than the title changed")
    return problems


def records(path):
    with open(path, "rb") as f:
        return {"/".join(p.split("/")[1:]): (lba, size, pos) for p, lba, size, pos in iso9660.listing(f)}


def image(orig, out):
    """Every sector that differs belongs to something that changed."""
    import numpy as np
    a, b = records(orig), records(out)
    size_a, size_b = orig.stat().st_size, out.stat().st_size
    allowed = np.zeros(size_a // SECTOR, bool)
    patched = collections.defaultdict(list)          # sector -> byte spans that may differ in it
    patched[16].append((80, 88))                     # the volume size
    problems = []
    with open(orig, "rb") as f, open(out, "rb") as g:
        def read(h, lba, size):
            h.seek(lba * SECTOR)
            return h.read(size)
        for path, (lba, size, pos) in a.items():
            if path not in b:
                continue
            to, new, at = b[path]
            if at != pos:
                problems.append(f"{path}: its directory record moved")
            if (lba, size) == (to, new) and all(
                    read(f, lba + k // SECTOR, min(CHUNK, size - k)) == read(g, lba + k // SECTOR, min(CHUNK, size - k))
                    for k in range(0, size, CHUNK)):
                continue
            if to != lba and to * SECTOR < size_a:
                problems.append(f"{path}: moved inside the old image, to sector {to}")
            allowed[lba:lba + -(-size // SECTOR)] = True
            patched[pos // SECTOR].append((pos % SECTOR + 2, pos % SECTOR + 18))     # its sector and length
        f.seek(0)
        g.seek(0)
        sector = 0
        while x := f.read(CHUNK):
            y = g.read(len(x))
            if x != y:
                for k in range(0, len(x), SECTOR):
                    n = sector + k // SECTOR
                    if x[k:k + SECTOR] == y[k:k + SECTOR] or allowed[n]:
                        continue
                    if outside(x[k:k + SECTOR], y[k:k + SECTOR], patched.get(n, [])):
                        problems.append(f"sector {n}: changed, no file or record there did")
                        if len(problems) > 20:
                            return problems
            sector += len(x) // SECTOR
    appended = sum(-(-new // SECTOR) for path, (to, new, _) in b.items() if to * SECTOR >= size_a) * SECTOR
    if size_b != size_a + appended:
        problems.append(f"the image grew by {size_b - size_a} bytes, the moved files take {appended}")
    return problems


def check(out=OUT):
    d, built = disc.Disc(), disc.Disc(out)
    try:
        plan = Plan(d)
        problems, wanted = files(d, built, plan)
        problems += archives(d, built, wanted)
        problems += program(d, built, plan)
    finally:
        d.close()
        built.close()
    return problems + image(disc.ISO, Path(out)), len(plan.files)


def main(args):
    if not args or args[0] != "check":
        sys.exit(__doc__)
    problems, named = check(Path(args[1]) if len(args) > 1 else OUT)
    for p in problems[:40]:
        print(p)
    print(f"writes: {named} files may change, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
