"""review.py: independent review of translated batches by the review agent (docs/decisions.md D8, docs/reviewer-brief.md).

    python -X utf8 tools/review.py run [bNNN ...] [--jobs 4] [--agent codex]   reviews each batch without a current review
    python -X utf8 tools/review.py list [--minor]                             open findings: id, severity, JP, now, suggested
    python -X utf8 tools/review.py check                                      exit 1 unless every batch is reviewed and
                                                                              every Critical/Important one is settled

A review is work/review/bNNN.txt (the pairs file) and script/review/bNNN.tsv (severity, id, problem, suggestion, English
when reviewed). A finding is settled when the entry's English changed since, or script/review/ruled.tsv names it:
id<TAB>why the English stays."""
import argparse
import concurrent.futures
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batches  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT, PAIRS = ROOT / "script/review", ROOT / "work/review"
RULED = OUT / "ruled.tsv"
SEVERITIES = ("Critical", "Important", "Minor")


def review(batch, agent):
    """Run the agent on one batch; '' or what went wrong."""
    pairs, answer = PAIRS / f"{batch}.txt", PAIRS / f"{batch}.answer.txt"
    prompt = (ROOT / "docs/reviewer-brief.md").read_text(encoding="utf-8")
    prompt += "\n## Glossary\n" + (ROOT / "glossary.md").read_text(encoding="utf-8")
    prompt += f"\n## Batch {batch}\n" + pairs.read_text(encoding="utf-8")
    r = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "tools/skill.py"), "review_agent.py", agent, "--out",
                        str(answer)], input=prompt, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode or not answer.is_file():
        return f"{batch}: the agent failed: {(r.stderr or r.stdout)[-300:]}"
    rows = [x.split("\t") for x in answer.read_text(encoding="utf-8").splitlines() if x.strip()]
    want = pairs.read_text(encoding="utf-8").count("\n>> ") + pairs.read_text(encoding="utf-8").startswith(">> ")
    if not rows or rows[-1][0] != "DONE" or rows[-1][1].strip() != str(want):
        return f"{batch}: no DONE {want} at the end: {rows[-1:]}"
    entries, found = batches.index(), []
    for r_ in rows[:-1]:
        if len(r_) != 4 or r_[0] not in SEVERITIES or r_[1] not in entries:
            return f"{batch}: not a finding: {r_}"
        found.append([*r_, batches.flat(entries[r_[1]]["en"])])
    OUT.mkdir(exist_ok=True)
    (OUT / f"{batch}.tsv").write_text("".join("\t".join(x) + "\n" for x in found), encoding="utf-8", newline="\n")
    print(f"{batch}: " + ", ".join(f"{sum(x[0] == s for x in found)} {s}" for s in SEVERITIES), flush=True)
    return ""


def findings():
    ruled = {x.split("\t")[0] for x in RULED.read_text(encoding="utf-8").splitlines()} if RULED.is_file() else set()
    entries = batches.index()
    for path in sorted(OUT.glob("b*.tsv")):
        for line in path.read_text(encoding="utf-8").splitlines():
            severity, id_, problem, better, was = line.split("\t")
            if batches.flat(entries[id_]["en"]) == was and id_ not in ruled:
                yield path.stem, severity, id_, problem, better, entries[id_]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("run", "list", "check"))
    ap.add_argument("batch", nargs="*")
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--agent", default="codex")
    ap.add_argument("--minor", action="store_true")
    a = ap.parse_args()
    if a.cmd == "run":
        todo = a.batch or [p.stem for p in batches.existing() if not (OUT / f"{p.stem}.tsv").is_file()]
        for b in todo:
            batches.pairs([b], PAIRS / f"{b}.txt")
        with concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
            bad = [x for x in pool.map(lambda b: review(b, a.agent), todo) if x]
        print("\n".join(bad + [f"{len(todo) - len(bad)} of {len(todo)} reviewed"]))
        return 1 if bad else 0
    rows = [f for f in findings() if a.minor or f[1] != "Minor"]
    if a.cmd == "list":
        for batch, severity, id_, problem, better, e in rows:
            print(f"{batch} {severity} {id_}\n  JP  {batches.flat(e['jp'])}\n  now {batches.flat(e['en'])}\n  new {better}\n  {problem}")
    missing = [p.stem for p in batches.existing() if not (OUT / f"{p.stem}.tsv").is_file()]
    print(f"{len(rows)} open findings, {len(missing)} batches without a review: {' '.join(missing[:12])}")
    return 1 if a.cmd == "check" and (rows or missing) else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
