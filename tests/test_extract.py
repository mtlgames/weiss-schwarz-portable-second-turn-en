"""Phase 4: script/ holds the reachable text of the original image, its encoding round-trips, nothing is missed."""
import json
import re
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import bintbl  # noqa: E402
import codec  # noqa: E402
import disc  # noqa: E402
import eboot  # noqa: E402
import extract  # noqa: E402
import luac  # noqa: E402

KANA_RUN = re.compile(rb"(?:\x82[\x9f-\xf1]|\x83[\x40-\x96]){2,}")
# Kana in the EBOOT that is no string of ours: (start, end) link addresses, with the reason
EBOOT_NOT_TEXT = [(0x144530, 0x144620, "cp932 code table"), (0x162F00, 0x163400, "cp932 code table")]


class Codec(unittest.TestCase):
    def test_round_trip(self):
        for raw in (b"", b"abc\n", "§＃、ー".encode("cp932"), b"\xea\x54" + "決定".encode("cp932"),
                    b"\x87\x54", b"\xfa\x5b"):
            self.assertEqual(codec.encode(codec.decode(raw)), raw)

    def test_icons_are_tokens(self):
        self.assertEqual(codec.decode(b"\xea\x54\xea\xa3"), "[ea54]凜")

    def test_japanese(self):
        for s in ("決定", "……", "！？", "Ａ", "[ea54]戻る"):
            self.assertTrue(codec.japanese(s), s)
        for s in ("BGM_", "[ea64]", "　", "＃", "☆", "§"):
            self.assertFalse(codec.japanese(s), s)


@unittest.skipUnless(disc.ISO.is_file(), "no ROM")
class Extract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.disc = disc.Disc()
        cls.addClassCleanup(cls.disc.close)
        cls.elf_data = cls.disc.eboot()
        cls.elf = eboot.Elf(cls.elf_data)
        cls.scripts = extract.lua_scripts(cls.disc, cls.elf_data)
        cls.docs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "script").glob("*.json")}
        cls.entries = [e for doc in cls.docs.values() for e in doc["entries"]]

    def test_script_is_current(self):
        """The committed script is what the extractor writes, English aside."""
        fresh = extract.extract()
        self.assertEqual(sorted(fresh), sorted(self.docs))
        for name, doc in fresh.items():
            with self.subTest(name):
                got = [{k: e[k] for k in extract.KEPT if k in e} for e in self.docs[name]["entries"]]
                want = [{k: e[k] for k in extract.KEPT if k in e} for e in doc["entries"]]
                self.assertEqual(got, want)

    def test_flavor_line_that_is_also_a_name(self):
        """SY_W08_042's flavor line is the name of the climax SY_W08_049, which card effects look for; Nagato's
        flavor line "I am fine." only looks like the trait 《元気》."""
        by_id = {e["id"]: e for e in self.entries}
        shared, line = by_id["eb:118a20"], by_id["eb:11fd68"]
        self.assertEqual((shared["box"], shared["dup"]), ("card.name", "term:禁則事項です"))
        self.assertEqual(line["box"], "card.flavor")
        self.assertNotIn("dup", line)

    def test_ids_are_unique(self):
        ids = [e["id"] for e in self.entries]
        self.assertEqual(len(ids), len(set(ids)))

    def test_eboot_round_trip(self):
        for e in self.entries:
            if e["id"].startswith("eb:"):
                self.assertEqual(codec.encode(e["jp"]), self.elf.raw(int(e["id"][3:], 16)), e["id"])

    def test_bin_round_trip(self):
        """Writing every entry's Japanese back into its table rebuilds the file byte for byte."""
        for name, doc in self.docs.items():
            for path in doc.get("bins", ()):
                data = self.disc.read(path)
                tables = bintbl.load(data)
                for e in doc["entries"]:
                    _, _, t, i = e["id"].split(":")
                    tables[int(t)][0][int(i)] = codec.encode(e["jp"])
                self.assertEqual(bintbl.dump(tables), data, f"{name} {path}")

    def test_lua_round_trip(self):
        protos = {}
        for e in self.docs["lua"]["entries"]:
            for place in e["at"]:
                path, proto, index = place.rsplit(" ", 2)
                if path not in protos:
                    top = luac.load(self.scripts[path])
                    protos[path] = (top, dict(luac.walk(top)))
                protos[path][1][proto].consts[int(index)] = codec.encode(e["jp"])
        for path, (top, _) in protos.items():
            self.assertEqual(luac.dump(top), self.scripts[path], path)

    def test_bins_and_lua_covered(self):
        """Every Japanese string of an extracted file is in script/."""
        have = {e["jp"] for name, doc in self.docs.items() if name == "lua" for e in doc["entries"]}
        for path, data in self.scripts.items():
            for _, _, raw in extract.lua_constants(data):
                if KANA_RUN.search(raw) or extract.text_of(raw):
                    self.assertIn(codec.decode(raw), have, path)
        for key, paths in extract.BINS.items():
            ids = {e["id"] for e in self.docs.get("bin_" + key, {"entries": []})["entries"]}
            for t, strings in enumerate(extract.bin_strings(self.disc.read(paths[0]))):
                for i, raw in enumerate(strings):
                    if KANA_RUN.search(raw) or extract.text_of(raw):
                        self.assertIn(f"bin:{key}:{t}:{i}", ids, paths[0])

    def test_every_file_accounted_for(self):
        """Every table and script of the disc with Japanese is extracted, main game only, or a story scene."""
        def hashed(path):
            return extract.disc.brp.name_hash(path.encode("ascii"))

        known = {hashed(p) for paths in extract.BINS.values() for p in paths} | {hashed(p) for p in self.scripts}
        known |= {hashed(p) for p in extract.UNREACHED} | set(extract.UNREACHED_HASHES)
        known |= {hashed(p) for p in self.excluded_scripts()}
        unknown = []
        for h in self.disc.entries:
            data = self.disc.entry(h)
            if data[:4] == b"BIN\0":
                raws = [s for strings in extract.bin_strings(data) for s in strings]
                story = False
            elif data[:4] == b"\x1bLua":
                raws = [c for _, _, c in extract.lua_constants(data)]
                story = b"PICTURE" in raws and b"DBRAMNAMESTAGE" in raws
            else:
                continue
            if h not in known and not story and any(map(extract.text_of, raws)):
                unknown.append(f"{h:08x}")
        self.assertEqual(unknown, [])
        for path in self.disc.loose():
            data = self.disc.read(path)
            if data[:4] == b"BIN\0":
                raws = [s for strings in extract.bin_strings(data) for s in strings]
            elif data[:4] == b"\x1bLua":
                raws = [c for _, _, c in extract.lua_constants(data)]
            else:
                continue
            if any(map(extract.text_of, raws)):
                self.assertIn(hashed(path), known, path)

    def excluded_scripts(self):
        """Main-game scripts named by a reachable script or one another."""
        todo = [m.decode() for data in self.scripts.values() for m in extract.LUA_PATH.findall(data)]
        todo += [m.decode() for m in extract.LUA_PATH.findall(self.elf_data)]
        seen = set()
        while todo:
            path = todo.pop()
            if path in seen or path in self.scripts:
                continue
            data = self.disc.read(path)
            if data is None:
                continue
            seen.add(path)
            todo += [m.decode() for m in extract.LUA_PATH.findall(data)]
        self.assertEqual([p for p in seen if not extract.LUA_EXCLUDED.fullmatch(p)], [], "neither side of the scope")
        return seen

    def test_abilities(self):
        """Every ability record is in exactly one entry, holding every piece the record points at."""
        entries = [e for e in self.entries if e["id"].startswith("ab:")]
        self.assertEqual(sorted(n for e in entries for n in e["records"]), list(range(1, eboot.RECORD_COUNT + 1)))
        self.assertLessEqual(max(eboot.ability_cards(self.elf)), eboot.RECORD_COUNT)
        for e in entries:
            for n in e["records"]:
                at = self.elf.offset(eboot.RECORDS + eboot.RECORD_SIZE * (n - 1))
                for off, kind, table in eboot.RECORD_FIELDS:
                    index = struct.unpack_from(kind, self.elf_data, at + off)[0]
                    if index:
                        piece = codec.decode(self.elf.raw(self.elf.words[table + 4 * (index - 1)]))
                        self.assertIn(piece.strip(), e["jp"], n)

    def test_eboot_covered(self):
        """Every run of kana in the EBOOT lies inside a string in script/, or in a listed table."""
        spans = []
        for e in self.entries:
            if e["id"].startswith("eb:"):
                start = self.elf.offset(int(e["id"][3:], 16))
                spans.append((start, start + len(codec.encode(e["jp"]))))
        # pieces of rules text: shown only as part of an ability (test_abilities)
        spans += [(self.elf.offset(a), self.elf.offset(a) + len(self.elf.raw(a))) for a in eboot.effects(self.elf)]
        spans += [(self.elf.offset(a), self.elf.offset(b)) for a, b, _ in EBOOT_NOT_TEXT]
        spans.sort()
        missed = []
        import bisect
        starts = [a for a, _ in spans]
        for m in KANA_RUN.finditer(self.elf_data):
            i = bisect.bisect_right(starts, m.start()) - 1
            if i < 0 or m.end() > spans[i][1]:
                missed.append((hex(m.start()), m.group()[:40].decode("cp932", "replace")))
        self.assertEqual(missed, [])


if __name__ == "__main__":
    unittest.main()
