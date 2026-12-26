"""extract.py: the original image -> script/*.json (the text a player of this disc can reach, decisions.md D10).

    python -X utf8 tools/extract.py            write or update script/; English and other fields are carried over
    python -X utf8 tools/extract.py --summary  counts only

Ids name the location:
  eb:ADDR          EBOOT string at link address ADDR (card database, engine messages)
  ab:N             rules text of ability record N as the game composes it (eboot.ability); "records" lists its copies
  bin:KEY:T:I      string I of table T of the BIN files listed under KEY in the file's "bins"
  lua:HASH         a Japanese constant of the Lua scripts, one entry per distinct string, places in "at"
  sfo:TITLE        the title the console menu shows
"dup" marks strings that must get the same English: the game compares some of them (card traits, names)."""
import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bintbl  # noqa: E402
import codec  # noqa: E402
import disc  # noqa: E402
import eboot  # noqa: E402
import luac  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "script"

# ---- scope: docs/re/text.md §Scope ----
BINS = {
    "limited_menu": ["MENU/LIMITEDMENU/INTEGRATE.BXI"],
    "limited_challenge": ["MENU/LIMITEDCHALLENGE/INTEGRATE.BXI"],
    "limited_separate": ["MENU/LIMITEDSEPARATE/INTEGRATE.BXI"],
    "system_utility": ["SYSTEM/UTILITY/INTEGRATE.BXI", "SYSTEM/UTILITYS/INTEGRATE.BXI",
                       "SYSTEM/UTILITYL/INTEGRATE.BXI"],
    "battlefield": ["BATTLEFIELD/BATTLEFIELDBASE/INTEGRATE.BXI"],
    "deck": ["DATABASE/DECK/INTEGRATE.BXI"],
    "supply": ["DATABASE/SUPPLYBASE/INTEGRATE.BXI"],
    "datainstall": ["DATABASE/DATAINSTALLINFO/INTEGRATE.BXI"],
    "deckedit": ["MENU/DECKEDIT/INTEGRATE.BXI"],
    "deckselect": ["MENU/DECKSELECT/INTEGRATE.BXI"],
    "network_menu": ["MENU/NETWORKMENU/INTEGRATE.BXI"],
    "network_trade": ["MENU/NETWORKTRADE/INTEGRATE.BXI"],
    "battle_result": ["MENU/ONEGAIRESULT/INTEGRATE.BXI"],
}
# Stage scripts of the limited edition; the scripts they name are followed, except into LUA_EXCLUDED.
LUA_ROOTS = ["LUA/CORESTART.LUA", "LUA/LOGOLIMITED.LUA", "LUA/LIMITEDCHALLENGE.LUA", "LUA/LIMITEDSEPARATE.LUA",
             "LUA/DECKEDIT.LUA", "LUA/NETWORKMENU.LUA", "LUA/NETWORKSEARCH.LUA", "LUA/NETWORKTRADE.LUA",
             "LUA/BATTLEEDITSTATUS.LUA", "LUA/BATTLEFIELD.LUA", "LUA/BATTLERESULT.LUA"]
CARD_EFFECTS = ["TEXTEFFECT", "PAYCOST", "PAYSTOCK", "COSTCHALLENGE"]     # LUA/CARDEFFECT/K/Knnnn.LUA
# Main game only: nothing in the limited edition leads there (docs/re/disc.md).
LUA_EXCLUDED = re.compile(r"LUA/(LOGO|SPOTMYROOM|SPOTBOOT|SCHOOLMAP|STORYPORTAL|STAFFROLL|NEWGAME|CHARAMAKE|GALLERY|"
                          r"GAMEEND|CARDCOLLECTION|BATTLEMODESTART|BATTLEMODERESULT|FREEBATTLESELECTCPU|"
                          r"TUTORIALSELECT|TUTORIALSHORT|TOKUBETUNAONEGAI|ONEGAIPARTNERRESULT|DATAINSTALL|"
                          r"BATTLEFIELD/TUTORIAL/.*|COMPONENTS/DEMOALLOWANCE|COMPONENTS/PAUSEMENU4MYROOM|"
                          r"COMPONENTS/RAMINITRESTART)\.LUA")
# Files holding Japanese that are main game only, so not extracted.
UNREACHED = (
    [f"MENU/{n}/INTEGRATE.BXI" for n in ("BATTLEMODERESULT", "BATTLEMODESTART", "CARDCOLLECTION", "CHARAMAKE",
                                          "FREEBATTLESELECTCPU", "GALLERY", "ONEGAIPARTNERRESULT",
                                          "TOKUBETUNAONEGAI", "TUTORIALSELECT")]
    + [f"STORY/{n}/INTEGRATE.BXI" for n in ("SCHOOLMAP", "SPOTCOFFINROOM", "SPOTMYROOM", "SPOTSHOP")]
    + [f"TUTORIAL/TUTORIAL{n}/INTEGRATE.BXI" for n in [1, 2, 3, 4, 5, 7, *range(601, 616)]]
    + [f"DATABASE/{n}/INTEGRATE.BXI" for n in ("CARDPACKBASE", "CARDPACKBASES")]
    + ["DATABASE/DBTOKUBETUNAONEGAI/DBONEGAISPEC.BXI", "DATABASE/USEITEMBASE/DBUSEITEMLIST.BXI"])
UNREACHED_HASHES = {0x7f0ab041: "unnamed copy of a deck list script", 0xd973d26a: "unnamed copy of a deck list script"}

LUA_PATH = re.compile(rb"LUA/[A-Z0-9_/]+\.LUA")
CHECK_BOX = "battlefield.245"          # the box name of table CHECKTEXTSTRING of BATTLEFIELDBASE
MATCH_NOTE = "the game compares this string: same English everywhere, and names that contain it must keep it"


def bin_strings(data):
    return [strings for strings, _ in bintbl.load(data)]


def lua_constants(data):
    """[(proto path, index, bytes)] of every string constant."""
    return [(path, i, c) for path, f in luac.walk(luac.load(data))
            for i, c in enumerate(f.consts) if isinstance(c, bytes)]


def lua_scripts(d, elf_data):
    """Paths of the reachable scripts: the roots, the scripts they or the EBOOT name, and every card effect."""
    todo = list(LUA_ROOTS) + [m.decode() for m in LUA_PATH.findall(elf_data)]
    todo += [f"LUA/CARDEFFECT/{k}/{k}{n:04d}.LUA" for k in CARD_EFFECTS for n in range(10000)]
    seen = {}
    while todo:
        path = todo.pop()
        if path in seen or LUA_EXCLUDED.fullmatch(path):
            continue
        data = d.read(path)
        if data is None:
            continue
        seen[path] = data
        todo += [m.decode() for _, _, c in lua_constants(data) for m in LUA_PATH.findall(c)]
    return dict(sorted(seen.items()))


def text_of(raw):
    """The decoded string when it is something to translate, else None."""
    try:
        text = codec.decode(raw)
    except (ValueError, UnicodeError):
        return None
    return text if codec.japanese(text) else None


def term(jp):
    return "term:" + jp


def sfo_title(data):
    keys, values, count = struct.unpack_from("<III", data, 8)
    for i in range(count):
        key, _, used, _, offset = struct.unpack_from("<HHIII", data, 20 + 16 * i)
        if data[keys + key:data.index(b"\0", keys + key)] == b"TITLE":
            return data[values + offset:values + offset + used - 1].decode("utf-8")
    raise ValueError("PARAM.SFO has no TITLE")


def words_outside(elf, address):
    """Pointers to a string from outside the effect table."""
    return [at for at, t in elf.words.items() if t == address and not eboot.EFFECTS[0] <= at < eboot.EFFECTS[1]]


def extract_abilities(elf):
    """One entry per distinct ability text, named after its first record."""
    users = eboot.ability_cards(elf)
    seen = {}
    for n in range(1, eboot.RECORD_COUNT + 1):
        jp = eboot.ability(elf, n)
        e = seen.setdefault(jp, {"id": f"ab:{n:04d}", "jp": jp, "en": "", "box": "card.ability", "records": [],
                                 "cards": []})
        e["records"].append(n)
        e["cards"] += users.get(n, [])
    for e in seen.values():
        e["cards"] = " ".join(dict.fromkeys(e["cards"]))
    return list(seen.values())


def extract_eboot(elf):
    """{script file: entries} from the EBOOT, and the set of terms (strings the game matches)."""
    found = eboot.strings(elf)
    cards, fields = {}, {}                  # address -> card ids, box
    for card, refs in eboot.cards(elf):
        for k, at in refs.items():
            cards.setdefault(at, []).append(card)
            if fields.get(at, "card.flavor") == "card.flavor":      # one card's flavor line can be another's name
                fields[at] = eboot.CARD_FIELDS[k]
    effects = eboot.effects(elf)
    words = set(elf.words.values())
    # the engine's own match strings: short strings the code reaches directly, equal to (part of) a card field
    card_text = {found[a] for a in cards if a in found}
    matched = {t for a, t in found.items() if a not in words and a not in cards and len(t) <= 16
               and any(t in c for c in card_text)}
    terms = matched | {found[a] for a, box in fields.items() if box == "card.trait" and a in found}
    files = {"eboot_cards": [], "eboot_abilities": extract_abilities(elf), "eboot_ui": []}
    for at, jp in sorted(found.items()):
        if at in effects:                   # pieces of rules text: whole abilities are extracted instead
            if at in cards or words_outside(elf, at):
                raise ValueError(f"effect piece {at:#x} is used on its own")
            continue
        entry = {"id": f"eb:{at:06x}", "jp": jp, "en": ""}
        if at in cards:
            name, entry["box"] = "eboot_cards", fields[at]
            entry["cards"] = " ".join(dict.fromkeys(cards[at]))
        else:
            name, entry["box"] = "eboot_ui", "eboot.ui"
        if jp in terms:
            entry["dup"] = term(jp)
            if jp in matched:
                entry["note"] = MATCH_NOTE
        entry["slot"] = elf.slot(at)
        files[name].append(entry)
    return files, terms


def extract_bins(d, terms):
    out = {}
    for key, paths in BINS.items():
        tables = None
        for path in paths:
            data = d.read(path)
            if data is None:
                raise ValueError(f"{path} is not on the disc")
            here = bin_strings(data)
            if tables is not None and here != tables:
                raise ValueError(f"{path} differs from {paths[0]}: give it its own key")
            tables = here
        entries = []
        for t, strings in enumerate(tables):
            for i, raw in enumerate(strings):
                jp = text_of(raw)
                if jp is not None:
                    e = {"id": f"bin:{key}:{t}:{i}", "jp": jp, "en": "", "box": f"{key}.{t}"}
                    if jp in terms:
                        e["dup"] = term(jp)
                    entries.append(e)
        if entries:
            out[key] = entries
    return out


def extract_lua(scripts, terms):
    seen = {}
    for path, data in scripts.items():
        for proto, i, raw in lua_constants(data):
            jp = text_of(raw)
            if jp is None:
                continue
            if jp not in seen:
                e = {"id": "lua:" + hashlib.sha1(raw).hexdigest()[:8], "jp": jp, "en": "", "box": "lua", "at": []}
                if jp in terms or "CARDEFFECT" in path:
                    e["dup"] = term(jp)
                    e["note"] = MATCH_NOTE
                seen[jp] = e
            seen[jp]["at"].append(f"{path} {proto} {i}")
    return sorted(seen.values(), key=lambda e: e["at"][0])


def mark_compared(docs):
    """Give every string the game compares, and every string equal to one, the same `dup`. The compared ones: noted by
    extract_eboot and extract_lua, and the table CHECKTEXTSTRING, which the card effect engine reads its names from. Never
    a flavor line, which nothing compares: Nagato's 元気 ("I am fine.") is not the trait 《元気》."""
    entries = [e for doc in docs.values() for e in doc["entries"]]
    for e in entries:
        if e["box"] == CHECK_BOX:
            e["note"] = MATCH_NOTE
    compared = {e["jp"] for e in entries if "note" in e or "dup" in e}
    for e in entries:
        if e["box"] == "card.flavor":
            e.pop("dup", None)
        elif e["jp"] in compared:
            e["dup"] = term(e["jp"])


def extract(iso=disc.ISO):
    """{script file name: document}, from the image alone."""
    d = disc.Disc(iso)
    try:
        elf_data = d.eboot()
        eb_files, terms = extract_eboot(eboot.Elf(elf_data))
        docs = {name: {"entries": entries} for name, entries in eb_files.items()}
        for key, entries in extract_bins(d, terms).items():
            docs["bin_" + key] = {"bins": BINS[key], "entries": entries}
        docs["lua"] = {"entries": extract_lua(lua_scripts(d, elf_data), terms)}
        docs["disc"] = {"entries": [{"id": "sfo:TITLE", "jp": sfo_title(d.file(disc.SFO)), "en": "", "box": "sfo"}]}
        mark_compared(docs)
        return docs
    finally:
        d.close()


KEPT = ("id", "jp", "box", "records", "cards", "dup", "note", "slot", "at")         # fields the extractor owns


def merge(new, old, name):
    """Carry the English and any field the extractor does not own from the old document into the new one."""
    before = {e["id"]: e for e in old["entries"]}
    for e in new["entries"]:
        prev = before.pop(e["id"], None)
        if prev is None:
            continue
        if prev["jp"] != e["jp"] and prev.get("en"):
            raise SystemExit(f"{name}: {e['id']} changed its Japanese but has English; resolve by hand")
        e.update({k: v for k, v in prev.items() if k not in KEPT})
    lost = [i for i, e in before.items() if e.get("en")]
    if lost:
        raise SystemExit(f"{name}: {len(lost)} translated ids are gone, e.g. {lost[:3]}; resolve by hand")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    docs = extract()
    for name, doc in docs.items():
        print(f"{name:24} {len(doc['entries']):5} strings {sum(len(e['jp']) for e in doc['entries']):6} characters")
    total = [e for doc in docs.values() for e in doc["entries"]]
    print(f"{'total':24} {len(total):5} strings {sum(len(e['jp']) for e in total):6} characters")
    if a.summary:
        return
    SCRIPT.mkdir(exist_ok=True)
    for name, doc in docs.items():
        path = SCRIPT / f"{name}.json"
        if path.is_file():
            merge(doc, json.loads(path.read_text(encoding="utf-8")), name)
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    stale = sorted(p.name for p in SCRIPT.glob("*.json") if p.stem not in docs)
    if stale:
        raise SystemExit(f"script files the extractor no longer writes: {stale}")


if __name__ == "__main__":
    main()
