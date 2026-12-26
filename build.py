"""build.py: rom/wsp2.iso -> build/wsp2_en.iso.

Checks the dump against rom.sha1, collects the edited disc files and swaps them into a copy of the image
(tools/iso9660.py patch: a file that outgrows its sectors moves to the end of the image).

    python -X utf8 build.py [--out ISO]

No edits exist yet (phase 0), so the output is the dump itself."""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
import check_rom  # noqa: E402
import iso9660  # noqa: E402

ORIG = ROOT / "rom" / "wsp2.iso"
OUT = ROOT / "build" / "wsp2_en.iso"


def edits():
    """{path in the image: new bytes}"""
    return {}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    check_rom.check()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    repl = edits()
    iso9660.patch(str(ORIG), str(a.out), repl)
    print(f"{a.out}: {len(repl)} files replaced")


if __name__ == "__main__":
    main()
