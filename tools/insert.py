"""insert.py: script/*.json -> edited game files, for build.py. An entry with empty `en` keeps its Japanese."""
import gzip
import json
import struct
from pathlib import Path

import bfont
import bintbl
import cardlint
import codec
import disc
import eboot
import ebootw
import luac

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "script"


def load(folder=SCRIPT):
    """{file stem: document}"""
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))}


def english(docs):
    """{id: str} of every translated entry; names as the card effects need them (cardlint.guard)."""
    entries = [e for doc in docs.values() for e in doc["entries"]]
    cards = cardlint.Cards(entries)
    return {e["id"]: cards.guard(e["jp"], e["en"]) if e["jp"] in cards.any and e["jp"] not in cards.traits else e["en"]
            for e in entries if e.get("en")}


def bins(d, docs, texts):
    """{path under FILES/: new BIN file}"""
    out = {}
    for doc in docs.values():
        edits = [(e["id"].split(":"), texts[e["id"]]) for e in doc["entries"] if e["id"] in texts]
        if not edits:
            continue
        for path in doc.get("bins", ()):
            tables = bintbl.load(d.read(path))
            for (_, _, t, i), text in edits:
                tables[int(t)][0][int(i)] = codec.encode(text)
            out[path] = bintbl.dump(tables)
    return out


SKIN = "BATTLESKIN/BATTLESKIN1/INTEGRATE.BXI"
NARROW = (b"SUBFEATURE1", b"SUBFEATURE2")      # the trait plates of the battle side panel


def narrow_traits(d):
    """The battle layout with the traits of the side panel in the narrower font: its plates are 88 px wide."""
    tables, done = bintbl.load(d.read(SKIN)), 0
    for t, (strings, records) in enumerate(tables):
        for kind, _, name, values, at in bintbl.fields(strings, records):
            if kind == bintbl.FIELD and name == b"INFONAME" and values[0] in NARROW:
                strings = [*strings, b"GLYPHNAME", b"FONTSTORY2"]
                first = len(bintbl.BUILTIN) + len(strings) - 2
                field = struct.pack("<5I", bintbl.FIELD, first, 1, 1, first + 1)
                tables[t] = strings, records[:at[0] + 4] + field + records[at[0] + 4:]
                done += 1
                break
    if done != len(NARROW):
        raise ValueError(f"{SKIN}: {done} trait plates found")
    return {SKIN: bintbl.dump(tables)}


def add_listings(d, files):
    """Add to files {path: bytes} the listings that give the length of one that changed it."""
    for path in list(files):
        listed = resize(d, path, len(files[path]))
        if listed:
            if listed[0] in files:
                raise ValueError(f"{listed[0]}: listing edited twice")
            files[listed[0]] = listed[1]
    return files


def fonts(d):
    """The game's fonts with narrower Latin letters."""
    return {path: bfont.latin(d.read(path), face) for path, face in bfont.FACES.items()}


def resize(d, path, size):
    """(listing path, its new bytes) for a file that changed length, or None. X/Y/INTEGRATE.BXI is listed in X/Y.BXI
    with its unpacked length, and the game reads that many bytes: a longer file hangs the loader without this."""
    old = len(d.read(path))
    if size == old:
        return None
    name = path.rsplit("/", 1)[0] + ".BXI"
    data = d.read(name)
    if data[:6] == b"<ROOT>":            # the loose files' listings are XML
        entry = f"{path},{old}<".encode("ascii")
        if data.count(entry) != 1:
            raise ValueError(f"{name} does not list {path} with {old} bytes")
        return name, data.replace(entry, f"{path},{size}<".encode("ascii"))
    (strings, records), = bintbl.load(data)
    places = [at for *_, values, at in bintbl.fields(strings, records) if values[:1] == (path.encode("ascii"),)]
    if len(places) != 1 or len(places[0]) != 2:
        raise ValueError(f"{name} does not list {path} once")
    at = struct.unpack_from("<I", data, 12)[0] + places[0][1]
    listed = struct.unpack_from("<I", data, at)[0]
    if listed == 0:                      # no length given: the game reads the whole file
        return None
    if listed != old:
        raise ValueError(f"{name} gives {path} {listed} bytes, it has {old}")
    return name, data[:at] + struct.pack("<I", size) + data[at + 4:]


def scripts(d, docs, texts):
    """{path under FILES/: new Lua script}"""
    places = {}
    for e in docs["lua"]["entries"]:
        if e["id"] in texts:
            for at in e["at"]:
                path, proto, index = at.rsplit(" ", 2)
                name, where = cardlint.AS_NAME.get(e["jp"], ("", ()))
                places.setdefault(path, []).append((proto, int(index), codec.encode(name if path in where else texts[e["id"]])))
    out = {}
    for path, edits in places.items():
        top = luac.load(d.read(path))
        protos = dict(luac.walk(top))
        for proto, index, raw in edits:
            protos[proto].consts[index] = raw
        out[path] = luac.dump(top)
    return out


def elf(data, docs, texts):
    """The Writer holding the plain EBOOT with its English and patches."""
    w = ebootw.Writer(data)
    strings = {}
    for name in ("eboot_cards", "eboot_ui"):
        for e in docs[name]["entries"]:
            if e["id"] in texts:
                strings[int(e["id"][3:], 16)] = codec.encode(texts[e["id"]])
    keep = eboot.keywords(w.elf)
    for at in eboot.effects(w.elf) - keep:
        w.release(at)
    w.replace(strings)
    rules = [None] * eboot.RECORD_COUNT
    for e in docs["eboot_abilities"]["entries"]:
        for n in e["records"]:
            rules[n - 1] = codec.encode(texts.get(e["id"], e["jp"]))
    w.abilities(rules)
    w.join_buffer()
    w.wrap_code()
    return w


def sfo(data, title):
    """PARAM.SFO with a new TITLE in its slot."""
    out = bytearray(data)
    keys, values, count = struct.unpack_from("<III", data, 8)
    for i in range(count):
        entry = 20 + 16 * i
        key, _, _, room, offset = struct.unpack_from("<HHIII", data, entry)
        if data[keys + key:data.index(b"\0", keys + key)] == b"TITLE":
            raw = title.encode("utf-8") + b"\0"
            if len(raw) > room:
                raise ValueError(f"title is {len(raw)} bytes, room {room}")
            struct.pack_into("<I", out, entry + 4, len(raw))
            out[values + offset:values + offset + room] = raw.ljust(room, b"\0")
            return bytes(out)
    raise ValueError("PARAM.SFO has no TITLE")


def edits(d, docs, texts):
    """The build's changes for texts {entry id: str}: (loose files {path in the image: bytes}, FINAL entries
    {hash: bytes}, EBOOT writer). An entry without a text keeps its Japanese."""
    loose, final = {}, {}
    files = {**add_listings(d, {**bins(d, docs, texts), **fonts(d), **narrow_traits(d)}), **scripts(d, docs, texts)}
    for path, data in files.items():
        if disc.FILES + path in d.files:
            packed = d.file(disc.FILES + path)[:2] == b"\x1f\x8b"      # the game hangs on a plain copy of a packed file
            loose[disc.FILES + path] = gzip.compress(data, 9, mtime=0) if packed else data
        else:
            final[disc.brp.name_hash(path.encode("ascii"))] = data
    w = elf(d.eboot(), docs, texts)
    loose[disc.EBOOT] = ebootw.sign(w.finish())
    if "sfo:TITLE" in texts:
        loose[disc.SFO] = sfo(d.file(disc.SFO), texts["sfo:TITLE"])
    return loose, final, w
