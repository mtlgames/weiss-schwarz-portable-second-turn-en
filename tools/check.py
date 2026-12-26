"""check.py: the repo's one-command check (the pre-commit hook runs it).

Runs every test file under tests/, the text lint (`batches.py lint`), the English
of every message the limited modes can show (`reach.py check`), the width gate (`textboxes.py check`), the review
gate (`review.py check`: every batch reviewed, no finding open), the graphics gate (`gfx.py check`: every row of the survey
drawn or ruled out in gfx/scope.tsv), the fit of the card pictures (`cardart.py check`) and the layout of the climax
movies (`pmf.py check`), each in its own process and side by side (they only read the ROM and the repo).

Then it builds a fresh English image from those sources into a temporary folder under build/ and checks that image
(`writes.py check`: every translation and picture in it, nothing else written, no Japanese left without a reason). The
folder is deleted afterwards; build/wsp2_en.iso is not touched. The emulator smoke test is a separate command (AGENTS.md).
Exit non-zero on any failure."""
import concurrent.futures
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JOBS = 6            # some start pools of their own: ten at a time crowded a 16 GB machine and one died without a message


TEXT = [ROOT / f"tools/{x}.py" for x in ("batches", "reach", "textboxes", "review", "gfx", "cardart", "pmf")]


def run(path):
    command = "lint" if path.stem == "batches" else "check"
    args = [str(path), command] if path in TEXT else ["-m", "pytest", "-q", str(path)]
    return (path.name, *python(args))


def python(args):
    """(exit code, output) of a Python command run from the repo root."""
    # stdin: a harness may start us with an invalid stdin handle, which Windows can't pass on (WinError 6)
    # faulthandler: a crash in a library (cv2, FreeType) leaves no Python traceback otherwise
    r = subprocess.run([sys.executable, "-X", "utf8", "-X", "faulthandler", *args], cwd=ROOT, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr


def image():
    """Build the English image from the sources as they are and check it."""
    (ROOT / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="check-", dir=ROOT / "build") as tmp:
        iso = str(Path(tmp) / "wsp2_en.iso")
        for name, args in (("build.py", ["build.py", "--out", iso]), ("writes.py", ["tools/writes.py", "check", iso])):
            code, out = python(args)
            yield name, code, out
            if code:
                return


def report(name, code, out):
    lines = [x for x in out.splitlines() if x.strip() and "ecryption successful" not in x]
    summary = next((x for x in reversed(lines) if " passed" in x), lines[-1] if lines else "no output")
    print(f"{'FAIL' if code else 'ok  '} {name}: " + (f"exit {code}\n" + "\n".join(lines) if code else summary),
          flush=True)
    return bool(code)


def main():
    files = sorted((ROOT / "tests").glob("test_*.py")) + TEXT
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(JOBS) as pool:
        for result in pool.map(run, files):
            bad += report(*result)
    for result in image():          # after the others: the build and its check start pools of their own
        bad += report(*result)
    print("check:", "FAIL" if bad or not files else "ok")
    return 1 if bad or not files else 0


if __name__ == "__main__":
    sys.exit(main())
