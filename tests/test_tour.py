"""The QA tour's text log (tools/drawlog.py), route plan (tools/tour.py) and viewer hooks (tools/debug/hooks.lua)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/debug")]
import drawlog  # noqa: E402

LONG = "Choose a card in your hand to put into your clock."


def ram(*texts):
    """RAM with text objects: UTF-16 between other words."""
    out = b"\x03\x00\x00\x00" * 4
    for t in texts:
        out += t.encode("utf-16-le") + b"\0\0" + b"\x04\x00\x01\x00"
    return out


@pytest.fixture(scope="module")
def log():
    return drawlog.Drawlog()


def one(log, text):
    return {i for i, t in log.texts.items() if t == text}


def test_a_text_on_screen_is_found(log):
    assert one(log, LONG)
    assert one(log, LONG) <= log.read(ram(LONG))[0]


def test_a_freed_text_lost_its_first_two_letters(log):
    freed = b"\x03\x00\x00\x00" * 4 + b"\x60\xfb\xb2\x08" + LONG[2:].encode("utf-16-le") + b"\0\0"
    assert one(log, LONG) <= log.read(freed)[0]


def test_a_cut_text_does_not_count(log):
    assert not one(log, LONG) & log.read(ram(LONG[:-6]))[0]


def test_a_short_text_inside_a_sentence_does_not_count(log):
    short = next(t for t in log.by_text if t.isalpha() and len(t) <= 6)
    assert not one(log, short) & log.read(ram(f"There is {short} here"))[0]
    assert one(log, short) <= log.read(ram(f"There is\n{short}\nhere"))[0]


def test_japanese_on_screen_is_reported(log):
    assert log.read(ram("カードを選んでください"))[1] == ["カードを選んでください"]
    assert log.read(ram(LONG))[1] == []


def test_numbers_are_unique(log):
    assert len({drawlog.number(i) for i in log.texts}) == len(log.texts)


def test_a_wait_is_sampled_at_its_end():
    tour = pytest.importorskip("tour")
    route = [(10, {"circle"}), (300, set()), (10, {"start"}), (60, set())]
    got = tour.stops(route, 100)
    assert [f for f, _, sample in got if sample] == [110, 210, 310, 380]
    assert [f for f, _, sample in tour.stops(route, 0) if sample] == [310, 380]


def test_every_question_of_the_viewer_has_the_question_box():
    """Message 356 stood in the list of the one-line prompts, so the width gate missed that its window cut it."""
    tour = pytest.importorskip("tour")
    asked = {int(t.split()[0]) for t in tour.CHOICES.replace("\n", "|").split("|")}
    assert asked <= set(tour.group_messages("battle.question"))


def test_hooks_compile():
    pytest.importorskip("lupa")
    import luac
    import warp
    cfg = {"pages": {"trigger": ["FONT", "SET", "X"], "hold": 1, "list": [[["X", [1]], ["Y", {"s": "a"}]]]}, "cards": [1, 2]}
    source = b"local CFG = " + warp.lua(cfg) + b"\n" + (ROOT / "tools/debug/hooks.lua").read_bytes()
    assert luac.compile_source(source).code
