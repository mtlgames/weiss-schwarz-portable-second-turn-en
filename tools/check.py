"""check.py: the repo's one-command check (the pre-commit hook runs it).

Runs every test file under tests/, the text lint (`batches.py lint`), the English
of every message the limited modes can show (`reach.py check`), the width gate (`textboxes.py check`), the review
gate (`review.py check`: every batch reviewed, no finding open), the graphics gate (`gfx.py check`: every row of the survey
drawn or ruled out in gfx/scope.tsv), the fit of the card pictures (`cardart.py check`) and the layout of the climax
movies (`pmf.py check`), each in its own process and side by side (they only read the ROM and the repo). Exit non-zero on any failure."""
import concurrent.futures
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JOBS = 6            # some start pools of their own: ten at a time crowded a 16 GB machine and one died without a message


TEXT = [ROOT / f"tools/{x}.py" for x in ("batches", "reach", "textboxes", "review", "gfx", "cardart", "pmf")]


def run(path):
    command = "lint" if path.stem == "batches" else "check"
    args = [str(path), command] if path in TEXT else ["-m", "pytest", "-q", str(path)]
    # stdin: a harness may start us with an invalid stdin handle, which Windows can't pass on (WinError 6)
    # faulthandler: a crash in a library (cv2, FreeType) leaves no Python traceback otherwise
    r = subprocess.run([sys.executable, "-X", "utf8", "-X", "faulthandler", *args], cwd=ROOT, stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return path, r.returncode, r.stdout + r.stderr


def main():
    files = sorted((ROOT / "tests").glob("test_*.py")) + TEXT
    bad = 0
    with concurrent.futures.ThreadPoolExecutor(JOBS) as pool:
        for path, code, out in pool.map(run, files):
            lines = [x for x in out.splitlines() if x.strip() and "ecryption successful" not in x]
            summary = next((x for x in reversed(lines) if " passed" in x), lines[-1] if lines else "no output")
            print(f"{'FAIL' if code else 'ok  '} {path.name}: " + (f"exit {code}\n" + "\n".join(lines) if code else summary))
            bad += bool(code)
    print("check:", "FAIL" if bad or not files else "ok")
    return 1 if bad or not files else 0


if __name__ == "__main__":
    sys.exit(main())
