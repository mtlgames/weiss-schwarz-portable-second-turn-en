"""strings.py: list printable runs (ASCII, UTF-8 Japanese) in a binary, with offsets. Recon helper.

    python -X utf8 tools/strings.py FILE [--min 5] [--jp] [--grep REGEX]
"""
import argparse
import re

RUN = re.compile(rb"(?:[\x20-\x7e\t\n\r]|[\xc2-\xdf][\x80-\xbf]|[\xe2-\xef][\x80-\xbf]{2})+")


def runs(data, least=5):
    for m in RUN.finditer(data):
        if len(m.group()) >= least:
            try:
                yield m.start(), m.group().decode("utf-8")
            except UnicodeDecodeError:
                pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--min", type=int, default=5)
    ap.add_argument("--jp", action="store_true", help="only runs with kana or kanji")
    ap.add_argument("--grep")
    a = ap.parse_args()
    with open(a.file, "rb") as f:
        data = f.read()
    for off, s in runs(data, a.min):
        if a.jp and not re.search(r"[\u3040-\u30ff\u4e00-\u9fff]", s):
            continue
        if a.grep and not re.search(a.grep, s, re.I):
            continue
        print(f"{off:07x} {s!r}")


if __name__ == "__main__":
    main()
