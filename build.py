"""build.py: rom/wsp2.iso -> build/wsp2_en.iso.

Checks the dump against rom.sha1, collects the edited files, rebuilds the archives that hold any (tools/brp.py) and
swaps the results into a copy of the image (tools/iso9660.py patch: a file that outgrows its sectors moves to the end
of the image).

    python -X utf8 build.py [--out ISO]

No edits exist yet (phase 3), so the output is the dump itself."""
import argparse
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
import brp  # noqa: E402
import check_rom  # noqa: E402
import iso9660  # noqa: E402

ORIG = ROOT / "rom" / "wsp2.iso"
OUT = ROOT / "build" / "wsp2_en.iso"
FILES = "PSP_GAME/USRDIR/FILES"


def loose_edits():
    """{path in the image: new bytes}"""
    return {}


def archive_edits():
    """{"FINAL" or "VOICE": {entry hash: new unpacked bytes}}"""
    return {}


def archive(f, name):
    """(BRH bytes, the BRP as a file) of an archive inside the open image."""
    files = {p.lstrip("/"): (sector * 2048, size) for p, sector, size, _ in iso9660.listing(f)}
    start, size = files[f"{FILES}/_{name}.BRH"]
    f.seek(start)
    return f.read(size), brp.Window(f, *files[f"{FILES}/__{name}.BRP"])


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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    check_rom.check()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    repl = disc_edits(loose_edits(), archive_edits())
    iso9660.patch(str(ORIG), str(a.out), repl)
    print(f"{a.out}: {len(repl)} files replaced")


if __name__ == "__main__":
    main()
