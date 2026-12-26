"""build.py: rom/wsp2.iso + script/ -> build/wsp2_en.iso.

Checks the dump against rom.sha1, writes the English into the game's files (tools/insert.py), redraws the text that is
part of pictures (tools/gfx.py, gfx/*.tsv; the cards: tools/cardart.py, about a minute when their text or the tool
changed, else from work/cards/), rebuilds the archives that hold any edit (tools/brp.py) and swaps the results into a
copy of the image (tools/iso9660.py patch: a file that outgrows its sectors moves to the end of the image). The climax
movies (tools/pmf.py) keep their size and are written over the originals in place.

    python -X utf8 build.py [--out ISO]
    python -X utf8 build.py --marker        build/wsp2_marker.iso: every string shows its tag (work/marker.tsv)"""
import argparse
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
import brp  # noqa: E402
import cardart  # noqa: E402
import check_rom  # noqa: E402
import disc  # noqa: E402
import gfx  # noqa: E402
import insert  # noqa: E402
import iso9660  # noqa: E402
import pmf  # noqa: E402
import textboxes  # noqa: E402

ORIG = ROOT / "rom" / "wsp2.iso"
OUT = ROOT / "build" / "wsp2_en.iso"
MARKER = ROOT / "build" / "wsp2_marker.iso"
FILES = "PSP_GAME/USRDIR/FILES"


def archive(f, name):
    """(BRH bytes, the BRP as a file) of an archive inside the open image."""
    files = {p.lstrip("/"): (sector * 2048, size) for p, sector, size, _ in iso9660.listing(f)}
    start, size = files[f"{FILES}/_{name}.BRH"]
    f.seek(start)
    return f.read(size), brp.Window(f, *files[f"{FILES}/__{name}.BRP"])


def overwrite(out, patches):
    """Write [(offset in the image, bytes)] into the built image: movies that keep their size and place."""
    with open(out, "r+b") as f:
        for at, data in patches:
            f.seek(at)
            f.write(data)


def disc_edits(loose, archives):
    """{path in the image: new bytes} for the loose edits and the rebuilt archives."""
    repl = dict(loose)
    with open(ORIG, "rb") as f:
        for name, entries in archives.items():
            brh, blob = archive(f, name)
            out = io.BytesIO()
            repl[f"{FILES}/_{name}.BRH"] = brp.rebuild(brh, blob, out, entries)
            repl[f"{FILES}/__{name}.BRP"] = out.getvalue()
    return repl


def marker_list(docs, texts):
    tags = textboxes.tags(docs)
    rows = [f"{tags[e['id']]}\t{e['id']}\t{e['box']}\t" + "\t".join(
        s.replace("\n", "\\n") for s in (e["jp"], texts[e["id"]])) for doc in docs.values() for e in doc["entries"]
        if e["id"] in texts]
    out = ROOT / "work" / "marker.tsv"
    out.parent.mkdir(exist_ok=True)
    out.write_text("tag\tid\tbox\tjp\tmarker\n" + "\n".join(rows) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--marker", nargs="*", metavar="FILE", help="mark all of script/, or only the named files")
    a = ap.parse_args()
    if a.marker is not None:
        a.marker = set(a.marker) or True
    out = a.out or (MARKER if a.marker else OUT)
    check_rom.check()
    out.parent.mkdir(parents=True, exist_ok=True)
    docs = insert.load()
    texts = textboxes.markers(docs, a.marker) if a.marker else insert.english(docs)
    d = disc.Disc(ORIG)
    movies = []
    try:
        loose, final, writer = insert.edits(d, docs, texts)
        if not a.marker:
            insert.place(d, gfx.edits(d), loose, final)
            insert.place(d, cardart.edits(d), loose, final)
            loose.update(gfx.pngs(d))
            movies = pmf.patches(d)
    finally:
        d.close()
    if a.marker:
        marker_list(docs, texts)
    repl = disc_edits(loose, {"FINAL": final} if final else {})
    iso9660.patch(str(ORIG), str(out), repl)
    overwrite(out, movies)
    print(f"{out}: {len(loose)} loose files, {len(final)} archive entries, {len(writer.blob)} bytes of strings added "
          f"to the EBOOT")


if __name__ == "__main__":
    main()
