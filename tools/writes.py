"""writes.py: the built image holds every translation and picture of the sources, and nothing else was written.

    python -X utf8 tools/writes.py check [ISO]      (default build/wsp2_en.iso)

What the image must hold is made here again from the original disc and the sources (script/, gfx/, the card and movie
tables), then compared with what is in the image, unpacked:
- every translated slot (BIN string, Lua constant, EBOOT reference, ability, title) and every redrawn picture, its
  copies included; successful writes are counted per table. A picture that is still the original fails;
- every file that holds a picture against the original disc: same length, nothing changed outside its pictures;
- every edited file whole, so nothing else in it changed; the FINAL archive as a rebuild of the original one;
- the image: each directory record (both byte orders) and the volume size have the planned values, moved files lie end
  to end behind the old image with zero padding, and every other byte, the sectors they left included, is the original's;
- the EBOOT: the writer's log holds disjoint writes, each inside a place that may be written (found from the original ELF
  and script/), with the right old and final bytes; the log applied to the original and grown is the built EBOOT;
- leftover Japanese (leftover.py) in the built text and program."""
import bisect
import collections
import io
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bfont  # noqa: E402
import bintbl  # noqa: E402
import brp  # noqa: E402
import cardart  # noqa: E402
import cardlint  # noqa: E402
import codec  # noqa: E402
import disc  # noqa: E402
import eboot  # noqa: E402
import ebootw  # noqa: E402
import gfx  # noqa: E402
import gimw  # noqa: E402
import insert  # noqa: E402
import iso9660  # noqa: E402
import leftover  # noqa: E402
import luac  # noqa: E402
import regzip  # noqa: E402
import pmf  # noqa: E402
import romdiff  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "wsp2_en.iso"
SECTOR = 2048
CHUNK = 1 << 20
BRH, BRP = f"{disc.FILES}_FINAL.BRH", f"{disc.FILES}__FINAL.BRP"
VOICE_BRH, VOICE = f"{disc.FILES}_VOICE.BRH", f"{disc.FILES}__VOICE.BRP"
# The words ebootw.ability_code writes and the pointer words 0x1BDE8 reads (docs/re/text.md §EBOOT), listed here so the
# audit does not take them from the writer.
ABILITY_CODE = (0x1BDE8, 0x1BDEC, 0x1BE24, 0x1BE28, 0x1BE2C, 0x1BE30, 0x1BE50, 0x1BE54, 0x1BE58, 0x1BE5C, 0x1BE60,
                0x1BE64, 0x1BE68, 0x1BE6C, 0x1BE70, 0x1BE90, 0x1BE94)


class Expected:
    """What the sources make of the original disc."""

    def __init__(self, d):
        self.docs = insert.load()
        self.texts = insert.english(self.docs)
        self.files = {}                                     # path under FILES/: new plain bytes
        for path, data in self.bins(d).items():
            self.add(path, data)
        fonts = {path: bfont.latin(d.read(path), face) for path, face in bfont.FACES.items()}
        for path, data in fonts.items():
            self.add(path, data)
        for path in list(self.files):                       # the listings of the files that changed length
            listed = insert.resize(d, path, len(self.files[path]))
            if listed:
                self.add(*listed)
        for path, data in [*self.scripts(d).items(), *gfx.edits(d).items(), *cardart.edits(d).items()]:
            self.add(path, data)
        self.loose, self.final, self.names = {}, {}, {}     # as stored: {image path: bytes}, {hash: plain bytes}
        for path, data in self.files.items():
            if disc.FILES + path in d.files:
                stored = d.file(disc.FILES + path)
                packed = stored[:2] == b"\x1f\x8b"
                self.loose[disc.FILES + path] = regzip.pack(stored, data) if packed else data
            else:
                h = brp.name_hash(path.encode("ascii"))
                self.final[h], self.names[h] = data, path
        self.pngs = gfx.pngs(d)
        self.loose.update(self.pngs)
        title = self.texts.get("sfo:TITLE")
        if title:
            self.loose[disc.SFO] = insert.sfo(d.file(disc.SFO), title)
        self.plain = d.eboot()
        self.writer = insert.elf(self.plain, self.docs, self.texts)
        self.elf = self.writer.finish()
        self.movies = pmf.patches(d)

    def add(self, path, data):
        if path in self.files:
            raise ValueError(f"{path}: two edits of one file")
        self.files[path] = data

    def bins(self, d):
        out = {}
        for doc in self.docs.values():
            edits = [e for e in doc["entries"] if e["id"] in self.texts]
            for path in doc.get("bins", ()) if edits else ():
                tables = bintbl.load(d.read(path))
                for e in edits:
                    t, i = map(int, e["id"].split(":")[2:])
                    if codec.decode(tables[t][0][i]) != e["jp"]:
                        raise ValueError(f"{path} {t}:{i}: not the string {e['id']} was extracted from")
                    tables[t][0][i] = codec.encode(self.texts[e["id"]])
                out[path] = bintbl.dump(tables)
        return out

    def constants(self):
        """(entry id, script, proto, index, bytes) of every Lua constant with English."""
        for e in self.docs["lua"]["entries"]:
            if e["id"] in self.texts:
                for at in e["at"]:
                    path, proto, index = at.rsplit(" ", 2)
                    name, where = cardlint.AS_NAME.get(e["jp"], ("", ()))
                    yield e["id"], path, proto, int(index), codec.encode(name if path in where else self.texts[e["id"]])

    def scripts(self, d):
        places, out = collections.defaultdict(list), {}
        for _, path, proto, index, raw in self.constants():
            places[path].append((proto, index, raw))
        for path, edits in places.items():
            top = luac.load(d.read(path))
            protos = dict(luac.walk(top))
            for proto, index, raw in edits:
                protos[proto].consts[index] = raw
            out[path] = luac.dump(top)
        return out


class Count:
    """Successful writes per table, and what failed."""

    def __init__(self):
        self.done, self.total, self.problems = collections.Counter(), collections.Counter(), []

    def __call__(self, table, what, ok, why="not the translation"):
        self.total[table] += 1
        self.done[table] += bool(ok)
        if not ok:
            self.problems.append(f"{what}: {why}")

    def report(self):
        return [f"  {table}: {self.done[table]}/{n}" for table, n in sorted(self.total.items())]


def guarded(get):
    """get(), or None when the built data is too broken to read there."""
    try:
        return get()
    except (ValueError, KeyError, IndexError, struct.error, OSError, EOFError):
        return None


def slots(d, built, want, count):
    """Every translated string, in every copy, read from the unpacked built files."""
    for name, doc in want.docs.items():
        for path in doc.get("bins", ()):
            tables = guarded(lambda: bintbl.load(built.read(path)))
            for e in doc["entries"]:
                if e["id"] in want.texts:
                    t, i = map(int, e["id"].split(":")[2:])
                    got = guarded(lambda: tables[t][0][i])
                    count(name, f"{path} {t}:{i} ({e['id']})", got == codec.encode(want.texts[e["id"]]))
    protos = {}
    for key, path, proto, index, raw in want.constants():
        if path not in protos:
            protos[path] = guarded(lambda: dict(luac.walk(luac.load(built.read(path))))) or {}
        count("lua", f"{path} {proto} {index} ({key})", guarded(lambda: protos[path][proto].consts[index]) == raw)
    program_slots(built, want, count)


def program_slots(built, want, count):
    old = eboot.Elf(want.plain)
    new = guarded(lambda: eboot.Elf(built.eboot()))
    if new is None:
        count("eboot", "EBOOT", False, "cannot be read")
        return
    pairs, references = ebootw.code_pairs(new), ebootw.code_references(old)
    pointers = collections.defaultdict(list)
    for at, target in old.words.items():
        pointers[target].append(at)
    for name in ("eboot_cards", "eboot_ui"):
        for e in want.docs[name]["entries"]:
            if e["id"] in want.texts:
                at, raw = int(e["id"][3:], 16), codec.encode(want.texts[e["id"]])
                got = [guarded(lambda: new.raw(new.words[w])) for w in pointers.get(at, ())]
                got += [guarded(lambda: new.raw(pairs[r[1]][1]) if r else new.raw(at)) for r in references.get(at, ())]
                count(name, f"EBOOT {e['id']}", got and all(x == raw for x in got))
    for e in want.docs["eboot_abilities"]["entries"]:
        for n in e["records"]:
            raw = codec.encode(want.texts.get(e["id"], e["jp"]))
            got = guarded(lambda: new.raw(new.words[ebootw.TABLE + 4 * (n - 1)]))
            count("eboot_abilities", f"EBOOT ability {n} ({e['id']})", got == raw)


def outside(path, old, new, spans):
    """Problems of a file that holds pictures: it keeps the original's length, and every byte outside the [start, end)
    of its original pictures. Held to the original disc, not to the redraw the build also used."""
    if new is None or len(new) != len(old):
        return [f"{path}: {'unreadable' if new is None else f'{len(new)} bytes'}, the original has {len(old)}"]
    rest = bytearray(new)
    for start, end in spans:
        rest[start:end] = old[start:end]
    return [] if rest == old else [f"{path}: bytes changed outside its pictures"]


def pictures(d, built, want, count):
    """Every picture of gfx/*.tsv and its copies, the cards, the demos, the menu PNGs and the movies."""
    copies = collections.defaultdict(list)
    for r in gfx.table(gfx.GFX / "copies.tsv"):
        copies[r["source"], r["offset"]].append((r["copy"], r["copy_offset"]))
    cache, spans = {}, collections.defaultdict(list)

    def read(path):
        if path not in cache:
            cache[path] = d.read(path), want.files.get(path), built.read(path)
        return cache[path]

    def check(table, path, at, size):
        spans[path].append((at, at + size))
        old, new, got = read(path)
        what = f"{path} {at:X}"
        if new is None or new[at:at + size] == old[at:at + size]:
            count(table, what, False, "the sources do not redraw it")
        else:
            count(table, what, got is not None and got[at:at + size] == new[at:at + size],
                  "still the original" if got and got[at:at + size] == old[at:at + size] else "not the redrawn picture")

    for name in gfx.groups():
        for source, offset, _ in gfx.group(name):
            size = len(gimw.cut(d.read(gfx.path_of(source)), int(offset, 16)))
            for path, at in [(source, offset)] + copies.get((source, offset), []):
                check(f"gfx/{name}", gfx.path_of(path), int(at, 16), size)
    cards = cardart.load(d)
    for name in cards:
        for side in "LM":
            path = cardart.path_of(name, side)
            check("cards", path, 0, len(d.read(path)))
    notes = [r["pattern"] for r in gfx.table(gfx.GFX / "scope.tsv") if r["verdict"] == "developer note"]
    for name, path, offset, _ in cardart.demos(d):
        if name not in cards:
            continue
        size = len(gimw.cut(d.read(path), offset))
        if any(re.search(p, f"{path} {offset:X} ") for p in notes):
            spans[path].append((offset, offset + size))
        else:
            check("climax demos", path, offset, size)
    for path, places in spans.items():
        old, _, got = read(path)
        count.problems += outside(path, old, got, places)
    for path, data in want.pngs.items():
        got = built.file(path) if path in built.files else None
        count("menu pictures", path, data != d.file(path) and got == data,
              "still the original" if got == d.file(path) else "not the redrawn picture")
    for at, data in want.movies:
        old, got = d._at(at, len(data)), built._at(at, len(data))
        count("climax movies", f"movie at {at:#x}", data != old and got == data,
              "still the original" if got == old else "not the new movie")


def same(a, at, b, bt, size):
    while size > 0:
        n = min(size, CHUNK)
        if a._at(at, n) != b._at(bt, n):
            return False
        at, bt, size = at + n, bt + n, size - n
    return True


def files(d, built, want):
    """Every edited file whole, and the two archives."""
    problems = []
    if set(d.files) != set(built.files):
        return [f"file list differs: {sorted(set(d.files) ^ set(built.files))[:5]}"]
    for path, data in want.loose.items():
        if built.file(path) != data:
            problems.append(f"{path}: not the file the sources make")
    if want.final:
        out = io.BytesIO()
        with open(disc.ISO, "rb") as f:
            brh = brp.rebuild(d.file(BRH), brp.Window(f, *d.files[BRP]), out, want.final)
        if built.file(BRH) != brh:
            problems.append(f"{BRH}: not the planned index")
        expected = out.getbuffer()
        if built.files[BRP][1] != len(expected) or any(
                built._at(built.files[BRP][0] + k, min(CHUNK, len(expected) - k)) != expected[k:k + CHUNK]
                for k in range(0, len(expected), CHUNK)):
            problems.append(f"{BRP}: not the original archive with the expected entries")
            for h, data in want.final.items():
                if guarded(lambda: built.entry(h)) != data:
                    problems.append(f"FINAL {want.names[h]}: not the file the sources make")
    if d.file(VOICE_BRH) != built.file(VOICE_BRH):
        problems.append(f"{VOICE_BRH}: changed")
    (at, size), (to, new) = d.files[VOICE], built.files[VOICE]
    if size != new:
        return problems + [f"{VOICE}: length changed"]
    lengths = {at + off: n for _, off, n, _ in brp.index(d.file(pmf.VOICE[1]))}
    problems += [f"movie at {start:#x}: {len(data)} bytes, the original has {lengths.get(start)}"
                 for start, data in want.movies if len(data) != lengths.get(start)]
    pos = 0
    for start, data in sorted(want.movies) + [(at + size, b"")]:
        if not same(d, pos + at, built, to + pos, start - at - pos):
            problems.append(f"{VOICE}: changed outside the movies, between {pos:#x} and {start - at:#x}")
        pos = start - at + len(data)
    return problems


def program(built, want):
    """The EBOOT: the writer's one, and nothing in it but the writes the audit allows."""
    got = guarded(built.eboot)
    if got is None:
        return ["EBOOT: cannot be decrypted"]
    problems = [] if got == want.elf else ["EBOOT: not the writer's ELF"]
    w = want.writer
    return problems + audit(want.plain, got, w.log, w.blob_at, bytes(w.blob), want.docs, want.texts)


def permitted(plain, docs, texts):
    """{(start, end) file offsets} of the places the EBOOT patch may write, from the original ELF and script/."""
    elf = eboot.Elf(plain)
    translated = {int(e["id"][3:], 16) for name in ("eboot_cards", "eboot_ui") for e in docs[name]["entries"]
                  if e["id"] in texts}
    moved = translated | {ebootw.JOIN}
    spans = []

    def place(address, size=4):
        spans.append((elf.offset(address), elf.offset(address) + size))

    for at in translated | (eboot.effects(elf) - eboot.keywords(elf)):          # string slots
        place(at, elf.slot(at) + 1)
    for at, target in elf.words.items():                                          # relocated pointer words
        if target in moved:
            place(at)
    for target, refs in ebootw.code_references(elf).items():                      # lui/addiu pairs
        if target in moved:
            for luis, lo, _ in filter(None, refs):
                for at in (*luis, lo):
                    place(at)
    for at in (*range(ebootw.TABLE, eboot.EFFECTS[1], 4), *(a for a, _, _ in ebootw.WRAP), *ABILITY_CODE):
        place(at)
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(end, merged[-1][1])
        else:
            merged.append([start, end])
    return merged


def grown(patched, blob_at, blob):
    """patched with the blob behind the data segment, made here without ebootw.grow: program headers, section headers and
    their offsets move, the rest stays byte for byte."""
    phoff, shoff = struct.unpack_from("<II", patched, 28)
    phsize, phnum, shsize, shnum = struct.unpack_from("<4H", patched, 42)
    loads = [phoff + i * phsize for i in range(phnum) if struct.unpack_from("<I", patched, phoff + i * phsize)[0] == 1]
    _, offset, address, _, filesz = struct.unpack_from("<5I", patched, loads[-1])
    cut, size = offset + filesz, blob_at - address + len(blob)
    move = (size - filesz + 63) // 64 * 64
    out = bytearray(patched)
    fields = [(phoff + i * phsize + 4) for i in range(phnum)]
    fields += [shoff + i * shsize + 16 for i in range(shnum)
               if struct.unpack_from("<I", patched, shoff + i * shsize + 4)[0] != 8]     # not .bss
    for at in fields:
        value = struct.unpack_from("<I", patched, at)[0]
        if value >= cut:
            struct.pack_into("<I", out, at, value + move)
    struct.pack_into("<2I", out, loads[-1] + 16, size, size)
    struct.pack_into("<I", out, 32, shoff + move)
    return bytes(out[:cut]) + (bytes(blob_at - address - filesz) + blob).ljust(move, b"\0") + bytes(out[cut:])


def audit(plain, built, log, blob_at, blob, docs, texts):
    """Problems of the EBOOT patch: its log (disjoint writes, old and final bytes, permitted places), the strings it
    holds, and the built ELF, which must be the original with the log applied, then grown."""
    patched = bytearray(plain)
    for off, _, new, _ in log:
        patched[off:off + len(new)] = new
    patched = bytes(patched)
    problems, _ = romdiff.check(plain, patched, [], log)
    spans = permitted(plain, docs, texts)
    starts = [a for a, _ in spans]
    strings = {codec.encode(t) for t in texts.values()} | {codec.encode(e["jp"]) for e in docs["eboot_abilities"]["entries"]
                                                            if e["id"] not in texts}
    elf = eboot.Elf(plain)
    for off, old, new, what in log:
        k = bisect.bisect_right(starts, off) - 1
        if k < 0 or off + len(new) > spans[k][1]:
            problems.append(f"0x{off:06X}: {what} writes outside the places it may")
        if what in ("pool", "string in place") and not set(new.split(b"\0")) <= strings | {b""}:
            problems.append(f"0x{off:06X}: {what} holds bytes that are no translation")
        if what == "code reference" and old[2:] != new[2:]:
            problems.append(f"0x{off:06X}: {what} changes the instruction, not only its immediate")
        if what == "pointer" and elf.words.get(off - elf.offset(0)) is None:
            problems.append(f"0x{off:06X}: {what} is not a relocated word")
    if not set(blob.split(b"\0")) <= strings | {b""}:
        problems.append("EBOOT: the added data holds bytes that are no translation")
    if grown(patched, blob_at, blob) != built:
        problems.append("EBOOT: not the original with the logged writes and the added data")
    return problems


def records(path):
    with open(path, "rb") as f:
        return {"/".join(p.split("/")[1:]): (lba, size, pos) for p, lba, size, pos in iso9660.listing(f)}


def sectors(size):
    return -(-size // SECTOR)


def image(orig, out, replaced, spans=()):
    """The layout of the image. replaced: {path: new length} of the files the build replaces; spans: [(start, end)] byte
    ranges written in place. Every byte that is not one of those, a directory record of a replaced file, the volume size
    or a moved file must be the original's."""
    a, b = records(orig), records(out)
    size_a, size_b = Path(orig).stat().st_size, Path(out).stat().st_size
    if set(a) != set(b):
        return [f"file list differs: {sorted(set(a) ^ set(b))[:5]}"]
    problems, moved = [], []
    allowed = [(16 * SECTOR + 80, 16 * SECTOR + 88), *spans]
    with open(orig, "rb") as f, open(out, "rb") as g:
        def read(h, at, size):
            h.seek(at)
            return h.read(size)

        def zeros(at, size, what):
            for k in range(0, size, CHUNK):
                if read(g, at + k, min(CHUNK, size - k)).strip(b"\0"):
                    problems.append(f"{what}: its padding is not zeros")
                    return

        both = iso9660.both
        if read(g, 16 * SECTOR + 80, 8) != both(size_b // SECTOR) or size_b % SECTOR:
            problems.append(f"volume size: not {size_b // SECTOR} sectors in both byte orders")
        for path, (lba, size, pos) in a.items():
            to, new, at = b[path]
            want = replaced.get(path, size)
            if at != pos:
                problems.append(f"{path}: its directory record moved")
                continue
            if new != want:
                problems.append(f"{path}: {new} bytes, not {want}")
            move = path in replaced and sectors(want) > sectors(size)
            if (to < size_a // SECTOR) if move else (to != lba):
                problems.append(f"{path}: at sector {to}, " + ("not behind the old image" if move else f"not {lba}"))
            if path in replaced:
                if read(g, pos + 2, 16) != both(to) + both(want):
                    problems.append(f"{path}: its directory record does not give sector {to} and {want} bytes")
                allowed.append((pos + 2, pos + 18))
                if move:
                    moved.append((to, want, path))
                    zeros(to * SECTOR + want, sectors(want) * SECTOR - want, path)
                else:
                    allowed.append((lba * SECTOR, (lba + sectors(size)) * SECTOR))
                    zeros(lba * SECTOR + want, sectors(size) * SECTOR - want, path)
        end = size_a // SECTOR
        for to, size, path in sorted(moved):
            if to != end:
                problems.append(f"{path}: at sector {to}, the moved files before it end at {end}")
            end = to + sectors(size)
        if end * SECTOR != size_b:
            problems.append(f"the image has {size_b} bytes, the planned layout ends at {end * SECTOR}")
        allowed.sort()
        for base in range(0, size_a, CHUNK):
            x = read(f, base, CHUNK)
            y = read(g, base, len(x))
            if x == y:
                continue
            if len(x) != len(y):
                problems.append("the image is shorter than the original")
                break
            pos = 0
            for start, stop in [r for r in allowed if r[0] < base + len(x) and r[1] > base] + [(base + len(x),) * 2]:
                start, stop = start - base, stop - base
                if start > pos and x[pos:start] != y[pos:start]:
                    first = next(i for i in range(pos, start) if x[i] != y[i])
                    problems.append(f"byte {base + first:#x} (sector {(base + first) // SECTOR}): changed, "
                                    "nothing there may")
                pos = max(pos, stop)
            if len(problems) > 20:
                break
    return problems


def planned(d, built, want):
    """{path in the image: length} of the files the build replaces."""
    out = {path: len(data) for path, data in want.loose.items()}
    out[disc.EBOOT] = len(ebootw.sign(want.elf))   # its bytes are held to what they decrypt to, its length to this
    if want.final:
        out[BRH], out[BRP] = d.files[BRH][1], built.files[BRP][1]      # files() holds the archive to its length
    return out


def check(out=OUT):
    """(problems, lines of counts)"""
    d, built = disc.Disc(), disc.Disc(out)
    try:
        want, count = Expected(d), Count()
        slots(d, built, want, count)
        pictures(d, built, want, count)
        problems = count.problems + files(d, built, want) + program(built, want)
        left, kept = leftover.check(d, built, want.docs, want.writer)
        problems += left
        replaced = planned(d, built, want)
        spans = [(at, at + len(data)) for at, data in want.movies]
    finally:
        d.close()
        built.close()
    problems += image(disc.ISO, Path(out), replaced, spans)
    return problems, count.report() + [f"  Japanese left, each with a reason: {kept}"]


def main(args):
    if not args or args[0] != "check":
        sys.exit(__doc__)
    problems, report = check(Path(args[1]) if len(args) > 1 else OUT)
    for p in problems[:60]:
        print(p)
    print("\n".join(report))
    print(f"writes: {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main(sys.argv[1:]))
