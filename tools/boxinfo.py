"""boxinfo.py: every text box the game declares (FONTINFO records of the layout tables; docs/re/text.md §Boxes).

    python -X utf8 tools/boxinfo.py [REGEX]        # one row per box of the reachable screens (extract.BINS)"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bintbl  # noqa: E402
import disc  # noqa: E402
import extract  # noqa: E402


def infos(data, wanted=b"FONTINFO"):
    """[(table number, {field: values})] of the records of one class in a BIN file."""
    out = []
    for t, (strings, records) in enumerate(bintbl.load(data)):
        row = {}
        for kind, depth, name, values, _ in bintbl.fields(strings, records):
            if kind == bintbl.FIELD and depth == 1:
                row[name.decode("cp932")] = values
        if row.get("CLASSNAME") == (wanted,):
            out.append((t, row))
    return out


def value(v):
    if isinstance(v, bytes):
        return v.decode("cp932")
    return str(v - (v >> 31 << 32))


def main():
    pattern = re.compile(sys.argv[1] if len(sys.argv) > 1 else "")
    d = disc.Disc()
    keys = ["INFONAME", "MODELNAME", "PICTURENO", "GLYPHNAME", "WIDTH", "HEIGHT", "PX", "PY", "ALIGN"]
    print("\t".join(["file", "table"] + keys + ["other"]))
    for name, paths in extract.BINS.items():
        for t, row in infos(d.read(paths[0])):
            cells = [",".join(map(value, row.get(k, ()))) for k in keys]
            other = " ".join(f"{k}={','.join(map(value, v))}" for k, v in row.items()
                             if k not in keys and k not in ("CLASSNAME", "TYPE"))
            line = "\t".join([name, str(t)] + cells + [other])
            if pattern.search(line):
                print(line)
    d.close()


if __name__ == "__main__":
    main()
