"""review.py: independent review of every text and every redrawn picture by the review agent (docs/decisions.md D8).

    python -X utf8 tools/review.py run [text|gfx] [--jobs 4] [--agent codex]   reviews what has no current review
    python -X utf8 tools/review.py list [--minor]          open findings: review, severity, id, Japanese, now, suggested
    python -X utf8 tools/review.py rule ID "why"           the finding on this entry's present English is not a fault
    python -X utf8 tools/review.py check                   exit 1 unless everything is reviewed as it stands now and
                                                           every Critical and Important finding is settled

What must be reviewed comes from the repo itself, so a fresh clone checks the same: every entry of script/*.json with
English (id as there), every picture of gfx/*.tsv (`SOURCE OFFSET`), every series logo (`LOGO NAME`, on two cards) and
every sign inside a card's art (`SIGN CARD`). A picture counts as reviewed only with the same pixels. A text is a pair of Japanese and English: entries with the
same pair need one review.

script/review/ holds the results:
  reviewed.tsv    hash<TAB>id<TAB>review: the hash of what the review saw. Changed text has another hash and is
                  reviewed again by the next run
  <review>.tsv    severity<TAB>id<TAB>problem<TAB>suggestion<TAB>what was reviewed (the English, or a picture's hash)
  ruled.tsv       id<TAB>hash<TAB>why it stays: a ruling ends when the English changes
Briefs: docs/reviewer-brief.md, docs/graphics-reviewer-brief.md. What the agent saw and said: work/review/."""
import argparse
import concurrent.futures
import hashlib
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batches  # noqa: E402
import gfx  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT, WORK = ROOT / "script/review", ROOT / "work/review"
LEDGER, RULED = OUT / "reviewed.tsv", OUT / "ruled.tsv"
SEVERITIES = ("Critical", "Important", "Minor")
CHARS, ENTRIES, PICTURES = 11000, 110, 9        # the most one review is asked to read
SIDE = 520                                      # pixels of a picture on the reviewer's sheet


def digest(*parts):
    return hashlib.sha1("\n".join(parts).encode("utf-8")).hexdigest()[:12]


def rows(path):
    return [x.split("\t") for x in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


# ---- what there is to review: {id: (hash, what a finding notes, Japanese, English)}

def texts():
    return {k: (digest(e["jp"], e["en"]), batches.flat(e["en"]), batches.flat(e["jp"]), batches.flat(e["en"]))
            for k, e in batches.index().items() if e.get("en")}


def logo_rows():
    out = {}
    for r in gfx.table(gfx.GFX / "logos.tsv"):
        out.setdefault(r["logo"], []).append(r)
    return out


def pictures():
    """The hash is of the drawn pixels: a change in the drawing code needs a review as much as one in a table."""
    import cardart
    japanese = {(r["source"], r["offset"]): r["japanese"] for r in gfx.survey()}
    logos, named, wanted = logo_rows(), {}, {}
    for name in gfx.groups():
        for source, offset, drawn in gfx.group(name):
            id_ = f"{source} {offset}"
            used = [logos[w[5:]] for r in drawn for w in r["words"] if w.startswith("logo=")]
            english = " / ".join(dict.fromkeys(r["text"] for r in drawn if r["text"] != "-"))
            named[id_] = japanese.get((source, offset), ""), english or "(only removed)"
            wanted[id_] = [drawn, used]
    for name, design in logos.items():
        named[f"LOGO {name}"] = "series logo", " ".join(r["text"] for r in design)
    for name, signs in cardart.SIGNS.items():
        named[f"SIGN {name}"] = ("hand-written signs in the art of the card, on its picture and in its climax demo",
                                 " / ".join(t for _, texts_, *_ in signs for _, t, *_ in texts_))
    # Cards: always from the finished pictures, which cardart keeps by all they are drawn from, the card's text included.
    hashes = {**pixel_hashes(wanted), **draw_hashes([i for i in named if i not in wanted])}
    return {id_: (hashes[id_], hashes[id_], *names) for id_, names in named.items()}


def pixel_hashes(wanted):
    """{id: hash of the English picture} of menu pictures; wanted: {id: what it is drawn from}. Drawn again only when
    that, the code or a font changed (work/review/pixels.json)."""
    import cardart
    from concurrent.futures import ProcessPoolExecutor
    path = WORK / "pixels.json"
    known = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    code = cardart.tools().hex()
    keys = {id_: digest(code, id_, json.dumps(v, ensure_ascii=False, sort_keys=True)) for id_, v in wanted.items()}
    todo = [id_ for id_, key in keys.items() if key not in known]
    if todo:
        with ProcessPoolExecutor(8) as pool:
            for found in pool.map(draw_hashes, [p for p in (todo[n::16] for n in range(16)) if p]):
                known.update((keys[i], h) for i, h in found.items())
        gfx.keep(path, json.dumps({k: known[k] for k in keys.values()}).encode())
    return {id_: known[key] for id_, key in keys.items()}


def draw_hashes(ids):
    return {id_: hashlib.sha1(b"".join(after.tobytes() for _, after, _ in shown)).hexdigest()[:12]
            for id_, shown in drawn_pictures(ids).items()}


def drawn_pictures(ids):
    """{id: [(original, English, how it is turned)]}, turned upright for cards."""
    import cardart
    import disc
    import gimw
    d, out = disc.Disc(), {}
    images = {f"{s} {o}": rows_ for g in gfx.groups() for s, o, rows_ in gfx.group(g)}
    on = {i: example_cards(d, i) for i in ids if i.startswith(("LOGO ", "SIGN "))}
    cards, demos = {}, {}
    if on:
        for kind, job in cardart.jobs(d, {n for names in on.values() for n in names}):
            if kind == "card":
                new = cardart.cached(kind, job)[0][1]
                cards[job[0]] = [(*(cardart.upright(gimw.read(x)[1], job[1]) for x in (job[2], new)), "card")]
            elif job[0] in cardart.SIGNS:
                new = cardart.cached(kind, job)[0][1]
                demos[job[0]] = [(*(gimw.read(x, at)[1] for x in (job[4], new)), "demo") for at, _ in job[3]]
    for id_ in ids:
        if id_ in on:
            out[id_] = [p for n in on[id_] for p in cards[n] + (demos.get(n, []) if id_.startswith("SIGN ") else [])]
        else:
            source, offset = id_.rsplit(" ", 1)
            old = gimw.read(d.read(gfx.path_of(source)), int(offset, 16))[1]
            out[id_] = [(old, gfx.redraw(old, images[id_]), images[id_][0]["turn"])]
    return out


def example_cards(d, id_):
    """The cards that show a logo (one with it on the plate, one with it on the art) or a sign."""
    import cardart
    kind, name = id_.split(" ")
    if kind == "SIGN":
        return [name]
    named = {n: c for n, c in cardart.load(d).items() if cardart.cardlogo.name_of(n) == name}
    return [n for climax in (False, True) for n in [n for n, c in named.items() if (c["type"] == "CX") == climax][:1]]


def unreviewed(subjects):
    """The ids without a review of their present state; one id for each pair of texts."""
    seen, out = {r[0] for r in rows(LEDGER) if (OUT / f"{r[2]}.tsv").is_file()}, {}
    for id_, (hash_, *_) in subjects.items():
        if hash_ not in seen:
            out.setdefault(hash_, id_)
    return list(out.values())


# ---- text

def text_chunks(todo):
    subjects, chunk, size = texts(), [], 0
    for id_ in todo:
        n = len(subjects[id_][2]) + len(subjects[id_][3])
        if chunk and (size + n > CHARS or len(chunk) == ENTRIES):
            yield chunk
            chunk, size = [], 0
        chunk.append(id_)
        size += n
    if chunk:
        yield chunk


def text_prompt(name, ids):
    """`>> id | Japanese` and the English on the next line, with two entries before and after as context."""
    want, out = set(ids), []
    for path, _, entries in batches.docs():
        keys = [batches.entry_key(e) for e in entries]
        show = sorted({j for n, k in enumerate(keys) if k in want for j in range(max(0, n - 2), min(len(keys), n + 3))})
        if show:
            out.append(f"## {path.name}")
        for before, n in zip([None, *show], show):
            if before is not None and n != before + 1:
                out.append("   ...")
            e = entries[n]
            out += [f"{'>>' if keys[n] in want else '  '} {keys[n]} | {batches.flat(e['jp'])}",
                    f"   {batches.flat(e.get('en') or '')}"]
    return "\n".join([(ROOT / "docs/reviewer-brief.md").read_text(encoding="utf-8"), "## Glossary",
                      (ROOT / "glossary.md").read_text(encoding="utf-8"), f"## Batch {name}", *out]), []


# ---- pictures

def pair(before, after, turn):
    """The part of a picture that changed, original and English side by side."""
    import cv2
    import numpy as np
    from PIL import Image
    a, b = (gfx.upright(x, turn) for x in (before, after))
    changed = cv2.dilate((a != b).any(2).astype(np.uint8), np.ones((25, 25), np.uint8))
    ys, xs = np.nonzero(changed)
    part = slice(ys.min(), ys.max() + 1), slice(xs.min(), xs.max() + 1)
    ims = [gfx.on_grey(np.ascontiguousarray(x[part])) for x in (a, b)]
    scale = min(3, SIDE / max(ims[0].size))
    size = [max(1, round(v * scale)) for v in ims[0].size]
    ims = [i.resize(size, Image.LANCZOS) for i in ims]
    out = Image.new("RGB", (size[0] * 2 + 6, size[1]), (255, 0, 255))
    out.paste(ims[0], (0, 0))
    out.paste(ims[1], (size[0] + 6, 0))
    return out


def whole_card(before, after, demo):
    """A whole card, original and English side by side. A climax card lies: its art is wider than high. In a climax demo
    it stands at twice the size at the top of the texture."""
    import numpy as np
    from PIL import Image
    climax = bool((before[128:, 200:, :3].max(2) * (before[128:, 200:, 3] > 0)).any())   # beside a high card: clear or black
    part = (0, 0, 512, 366) if demo else (0, 73, 256, 256) if climax else (0, 0, 183, 256)
    ims = [Image.fromarray(np.ascontiguousarray(x[..., :3])).crop(part) for x in (before, after)]
    zoom = 1 if demo else 2
    out = Image.new("RGB", (ims[0].width * 2 * zoom + 6, ims[0].height * zoom), (255, 0, 255))
    for k, i in enumerate(ims):
        out.paste(i.resize((i.width * zoom, i.height * zoom), Image.LANCZOS), (k * (i.width * zoom + 6), 0))
    return out


def sheet(name, ids):
    """The numbered pictures of one review."""
    from PIL import Image, ImageDraw
    drawn, out = drawn_pictures(ids), []
    for n, id_ in enumerate(ids, 1):
        cards = id_.startswith(("LOGO ", "SIGN "))
        parts = [whole_card(a, b, how == "demo") if cards else pair(a, b, how) for a, b, how in drawn[id_]]
        im = Image.new("RGB", (max(p.width for p in parts) + 4, sum(p.height + 4 for p in parts) + 18))
        ImageDraw.Draw(im).text((2, 2), f"#{n}  original | English", fill=(255, 255, 0))
        y = 18
        for p in parts:
            im.paste(p, (0, y))
            y += p.height + 4
        path = WORK / f"{name}_{n}.png"
        im.save(path)
        out.append(path)
    return out


def picture_prompt(name, ids):
    subjects = pictures()
    lines = [f">> {id_} | image {n}: {jp}\n   {en}" for n, id_ in enumerate(ids, 1) for _, _, jp, en in [subjects[id_]]]
    return "\n".join([(ROOT / "docs/graphics-reviewer-brief.md").read_text(encoding="utf-8"), f"## Pictures {name}",
                      *lines]), sheet(name, ids)


# ---- the review agent

def ask(name, prompt, images, ids, agent):
    """The agent's findings on one chunk: rows, or a str that says what went wrong."""
    answer = WORK / f"{name}.answer.txt"
    (WORK / f"{name}.txt").write_text(prompt, encoding="utf-8", newline="\n")
    r = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "tools/skill.py"), "review_agent.py", agent, "--out",
                        str(answer), *[x for i in images for x in ("--image", str(i))]], input=prompt, cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode or not answer.is_file():
        return f"{name}: the agent failed: {(r.stderr or r.stdout)[-300:]}"
    found = [x.split("\t") for x in answer.read_text(encoding="utf-8").splitlines() if x.strip()]
    if not found or found[-1][0] != "DONE" or found[-1][1].strip() != str(len(ids)):
        return f"{name}: no DONE {len(ids)} at the end: {found[-1:]}"
    bad = [x for x in found[:-1] if len(x) != 4 or x[0] not in SEVERITIES or x[1] not in ids]
    return f"{name}: not a finding: {bad[0]}" if bad else found[:-1]


def run(kind, jobs, agent):
    subjects = texts() if kind == "text" else pictures()
    todo = unreviewed(subjects)
    chunks = list(text_chunks(todo)) if kind == "text" else [todo[i:i + PICTURES] for i in range(0, len(todo), PICTURES)]
    letter = "r" if kind == "text" else "g"
    last = max((int(p.stem[1:]) for p in OUT.glob(f"{letter}[0-9]*.tsv")), default=0)
    WORK.mkdir(parents=True, exist_ok=True)
    named = [(f"{letter}{last + n:03}", chunk) for n, chunk in enumerate(chunks, 1)]
    print(f"{kind}: {len(todo)} of {len(subjects)} to review, in {len(named)} reviews", flush=True)
    asked = [(name, *(text_prompt if kind == "text" else picture_prompt)(name, chunk), chunk, agent) for name, chunk in named]
    failed = 0
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        for (name, chunk), found in zip(named, pool.map(lambda a: ask(*a), asked)):
            if isinstance(found, str):
                failed += 1
                print(found, flush=True)
                continue
            (OUT / f"{name}.tsv").write_text("".join("\t".join([*x, subjects[x[1]][1]]) + "\n" for x in found),
                                             encoding="utf-8", newline="\n")
            with open(LEDGER, "a", encoding="utf-8", newline="\n") as f:
                f.writelines(f"{subjects[id_][0]}\t{id_}\t{name}\n" for id_ in chunk)
            print(f"{name}: " + ", ".join(f"{sum(x[0] == s for x in found)} {s}" for s in SEVERITIES), flush=True)
    return failed


def findings(subjects):
    """(review, severity, id, problem, suggestion) of the findings on what stands there now, without a ruling."""
    ruled = {(id_, hash_) for id_, hash_, _ in rows(RULED)}
    for path in sorted(OUT.glob("[bgr][0-9]*.tsv")):
        for severity, id_, problem, better, was in rows(path):
            now = subjects.get(id_)
            if now and now[1] == was and (id_, now[0]) not in ruled:
                yield path.stem, severity, id_, problem, better


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("run", "list", "rule", "check"))
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--agent", default="codex")
    ap.add_argument("--minor", action="store_true")
    a = ap.parse_args()
    if a.cmd == "run":
        return 1 if sum(run(kind, a.jobs, a.agent) for kind in a.rest or ("text", "gfx")) else 0
    text, drawn = texts(), pictures()
    subjects = {**text, **drawn}
    if a.cmd == "rule":
        id_, why = a.rest
        with open(RULED, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"{id_}\t{subjects[id_][0]}\t{why}\n")
        return 0
    open_ = [f for f in findings(subjects) if a.minor or f[1] != "Minor"]
    if a.cmd == "list":
        for review, severity, id_, problem, better in open_:
            print(f"{review} {severity} {id_}\n  JP  {subjects[id_][2]}\n  now {subjects[id_][3]}\n  new {better}\n  {problem}")
    missing = unreviewed(text), unreviewed(drawn)
    print(f"review: {len(text)} texts ({len({s[0] for s in text.values()})} different), {len(drawn)} pictures; "
          f"{len(open_)} open findings; not reviewed: {len(missing[0])} texts, {len(missing[1])} pictures "
          + " ".join([*missing[0][:6], *missing[1][:3]]))
    return 1 if a.cmd == "check" and (open_ or any(missing)) else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
