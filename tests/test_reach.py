"""The branch walk behind the reachability gate (tools/reach.py)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import batches  # noqa: E402
import reach  # noqa: E402

SETTINGS, ALL_SET, WAITING = 349, 869, 870     # BATTLEEDITSTATUS: 869 in modes 1-4 and 6-8, 870 in mode 5 only


def test_mode_decides_the_branch():
    found = reach.reachable()
    assert ALL_SET in found
    assert WAITING not in found


def test_missing_english_is_reported():
    entries = {i: dict(e) for i, e in batches.index().items() if i.startswith("bin:")}
    assert reach.untranslated(entries) == []
    entries["bin:deckselect:300:34"]["en"] = ""
    assert [row[0] for row in reach.untranslated(entries)] == [ALL_SET]
