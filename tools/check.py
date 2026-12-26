"""check.py: the repo's one-command check (the pre-commit hook runs it).

Runs every test under tests/. Text lint (`batches.py lint`) joins once script/ exists. Exit non-zero on any failure."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    rc = subprocess.call([sys.executable, "-X", "utf8", "-m", "pytest", "-q", "tests"], cwd=ROOT)
    print("check:", "FAIL" if rc else "ok")
    return 1 if rc else 0


if __name__ == "__main__":
    sys.exit(main())
