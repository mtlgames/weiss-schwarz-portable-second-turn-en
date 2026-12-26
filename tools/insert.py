"""insert.py: script/*.json -> edited game files, for build.py.

An entry with empty `en` keeps its Japanese. `marker(entry)` gives the text of the marker build: the entry's short tag
and filler, so a screen shows which string it draws and where its box ends."""
import gzip
import json
import re
import struct
from pathlib import Path

import bintbl
import codec
import disc
import eboot
import ebootw
import luac

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "script"
FILLER = "The quick brown fox jumps over the lazy dog while seven wizards mix big potions. "


def load(folder=SCRIPT):
    """{file stem: document}"""
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))}


def tags(docs):
    """{entry id: tag}: a letter per file, then the entry's number in it. Entries with the same Japanese under one `dup`
    share the first one's tag, as they must share their English."""
    out, shared = {}, {}
    for letter, (_, doc) in zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", sorted(docs.items())):
        for n, e in enumerate(doc["entries"]):
            tag = f"{letter}{n}"
            out[e["id"]] = shared.setdefault(e["dup"], tag) if "dup" in e else tag
    return out


# Marker length per box: about the English a translation needs there, longer than the Japanese in every case.
MARKER_FACTOR = {"card.ability": 2.4, "card.flavor": 2.4}


def marker(entry, tag):
    """Same line count and same icon tokens as the Japanese; single-line labels stay near label length."""
    jp = entry["jp"]
    if "\n" not in jp and "§" not in jp and "＃" not in jp and entry["box"] not in MARKER_FACTOR:
        icons = "".join(f"[{t}]" for t in codec.TOKEN.findall(jp))
        if icons:
            parts = codec.TOKEN.split(jp)
            return "".join(f"[{p}]" if k % 2 else (f"{tag} label" if p.strip("　 ") else p)
                           for k, p in enumerate(parts))
        return f"{tag} " + FILLER[:max(4, round(len(jp) * 1.6))].strip()
    if entry["box"] in MARKER_FACTOR and "§" not in jp:
        head = codec.TOKEN.match(jp)
        return (head.group() + " " if head else "") + f"{tag} " + fill(round(len(jp) * MARKER_FACTOR[entry["box"]]))
    out = []
    for line in split(jp):
        out.append(line if line in ("\n", "§", "＃") else fill(round(len(line) * 1.7)))
    return f"{tag} " + "".join(out)


def fill(n):
    return (FILLER * (n // len(FILLER) + 1))[:n].strip()


def split(text):
    """The text cut at its line and page codes, codes kept."""
    parts = [""]
    for c in text:
        if c in "\n§＃":
            parts += [c, ""]
        else:
            parts[-1] += c
    return parts


def text_of(docs, marked=False):
    """{id: str} of every entry that changes. marked: True, or the names of the only files to mark (to bisect)."""
    if marked:
        names = tags(docs)
        return {e["id"]: marker(e, names[e["id"]]) for name, doc in docs.items() for e in doc["entries"]
                if marked is True or name in marked}
    return {e["id"]: e["en"] for doc in docs.values() for e in doc["entries"] if e.get("en")}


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
    for path in list(out):
        listed = resize(d, path, len(out[path]))
        if listed:
            name, data = listed
            if name in out:
                raise ValueError(f"{name}: listing edited twice")
            out[name] = data
    return out


# A record of a listing with two values: the file name (string number) and the file's length
LISTED = re.compile(rb"\xcc{4}.{4}\x02\0\0\0\x01\0\0\0.{4}.{4}", re.S)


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
    files = list(LISTED.finditer(data))
    if data.count(path.encode("ascii")) != 1 or not files:
        raise ValueError(f"{name} does not list {path}")
    at = files[-1].end() - 4             # the FRP comes first, the BXI last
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
                places.setdefault(path, []).append((proto, int(index), codec.encode(texts[e["id"]])))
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


def edits(d, docs, marked=False):
    """(loose files {path in the image: bytes}, FINAL entries {hash: bytes}, EBOOT writer)"""
    texts = text_of(docs, marked)
    loose, final = {}, {}
    for path, data in {**bins(d, docs, texts), **scripts(d, docs, texts)}.items():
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
