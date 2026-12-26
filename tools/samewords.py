"""samewords.py: rules text that says the same thing in different English words.

    python -X utf8 tools/samewords.py [--all]

Abilities are compared as templates: names, traits and numbers replaced by placeholders. Listed are templates with the
same Japanese and different English, and then sentences: a Japanese sentence that stands in many abilities, next to the
English sentences that ever stand at the same place in abilities of as many sentences. Advisory: singular and plural
differ by number."""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NUMBER = re.compile(r"\d+")


def template(text, english):
    """The text without its names, traits and numbers above 1 (1 and more differ in English grammar)."""
    text = re.sub('"[^"]*"' if english else "「[^」]*」", "N", text)
    text = re.sub("《[^》]*》", "T", text)
    return NUMBER.sub(lambda m: "1" if m[0] == "1" else "#", text)


def sentences(text, english):
    text = re.sub(r"\s+", " ", text)
    cut = r"(?<=[.)])\s+(?=[A-Z(\[])" if english else r"(?<=[。）])\s*"
    return [s.strip() for s in re.split(cut, text) if s.strip()]


def main():
    entries = [e for e in json.loads((ROOT / "script/eboot_abilities.json").read_text(encoding="utf-8"))["entries"]
               if e["en"]]
    whole = defaultdict(lambda: defaultdict(list))
    for e in entries:
        whole[template(e["jp"], False)][template(e["en"], True)].append(e["id"])
    n = 0
    for jp, by in whole.items():
        if len(by) > 1:
            n += 1
            print("\n" + jp)
            for en, ids in sorted(by.items(), key=lambda x: -len(x[1])):
                print(f"  {len(ids)}x {' '.join(ids[:6])}: {en}")
    print(f"\n{n} whole texts with several translations")
    if "--all" in sys.argv:
        parts = defaultdict(Counter)
        for e in entries:
            jp, en = sentences(template(e["jp"], False), False), sentences(template(e["en"], True), True)
            if len(jp) == len(en):
                for a, b in zip(jp, en):
                    parts[a][b] += 1
        for a, by in sorted(parts.items(), key=lambda x: -sum(x[1].values())):
            if len(by) > 1:
                print("\n" + a)
                for b, k in by.most_common():
                    print(f"  {k}x {b}")


if __name__ == "__main__":
    main()
