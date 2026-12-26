"""unpack.py: unpack the disc to work/unpacked/ under the game's own paths, gzip members decompressed.

    python -X utf8 tools/skill.py iso9660.py x rom/wsp2.iso work/iso   (once)
    python -X utf8 tools/unpack.py

Names come from name_index(): every path-like string in the archive entries and the EBOOT, plus %d expansions, hashed
with brp.name_hash. Unnamed entries go to _unnamed/<hash>.<ext>. Writes work/re/names.tsv (hash, path, size, gzip).
Needs work/re/eboot.elf (pyeboot.decrypt of PSP_GAME/SYSDIR/EBOOT.BIN; made here when missing).
"""
import gzip
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import brp  # noqa: E402
import disc  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DISC = ROOT / "work/iso/PSP_GAME"
TOKEN = re.compile(rb"[A-Za-z0-9_%/.\-]{3,}")


def gunzip(data):
    return (gzip.decompress(data), True) if data[:2] == b"\x1f\x8b" else (data, False)


def eboot():
    path = ROOT / "work/re/eboot.elf"
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(disc.decrypt((DISC / "SYSDIR/EBOOT.BIN").read_bytes()))
    return path.read_bytes()


def safe(rel):
    """True for a plain relative path: names come from strings on the disc, so none may leave the output folder."""
    return all(part not in ("", ".", "..") for part in rel.split("/"))


def name_index(hashes, blobs):
    """{hash: path} for every candidate path found in the blobs whose hash is in the archive."""
    tokens = set()
    for data in blobs:
        tokens.update(TOKEN.findall(data))
    names = {}

    def add(t):
        h = brp.name_hash(t)
        if h in hashes and safe(t.decode("ascii")):
            names[h] = t.decode("ascii")

    for t in tokens:
        add(t)
        spec = re.findall(rb"%0?\d?d", t)
        if len(spec) == 1 and t.count(b"%") == 1 and b"." in t:
            for n in range(3000):
                add(t.replace(spec[0], (spec[0].decode() % n).encode()))
    return names


def entries(name="FINAL"):
    files = DISC / "USRDIR/FILES"
    with open(files / f"__{name}.BRP", "rb") as f:
        for h, off, size, _ in brp.index((files / f"_{name}.BRH").read_bytes()):
            f.seek(off)
            yield h, f.read(size)


def main():
    out = ROOT / "work/unpacked"
    data = {h: gunzip(d) for h, d in entries()}
    loose = {p: p.read_bytes() for p in (DISC / "USRDIR/FILES").rglob("*")
             if p.is_file() and p.suffix not in (".BRP", ".BRH")}
    loose_plain = {p: gunzip(d) for p, d in loose.items()}
    blobs = [d for d, _ in data.values()] + [d for d, _ in loose_plain.values()] + [eboot()]
    names = name_index(set(data), blobs)
    rows = []
    for h, (d, z) in data.items():
        rel = names.get(h) or f"_unnamed/{h:08x}.{brp.ext(d)}"
        rows.append((f"{h:08x}", rel, str(len(d)), str(int(z))))
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_bytes(d)
    for p, (d, _) in loose_plain.items():
        rel = "_disc" + os.sep + str(p.relative_to(DISC / "USRDIR/FILES"))
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_bytes(d)
    (ROOT / "work/re").mkdir(parents=True, exist_ok=True)
    (ROOT / "work/re/names.tsv").write_text("".join("\t".join(r) + "\n" for r in sorted(rows, key=lambda r: r[1])),
                                            encoding="ascii")
    print(f"{len(data)} entries, {len(names)} named; {len(loose)} loose files -> {out}")


if __name__ == "__main__":
    main()
