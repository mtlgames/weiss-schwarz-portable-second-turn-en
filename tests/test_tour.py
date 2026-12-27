"""The QA tour's text log (tools/drawlog.py), route plan (tools/tour.py) and viewer hooks (tools/debug/hooks.lua)."""
import sys
import threading
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/debug")]
import drawlog  # noqa: E402

LONG = "Choose a card in your hand to put into your clock."


def drawn(*texts):
    """Strings as the game gives them to its boxes."""
    return [t.encode("cp932") for t in texts]


@pytest.fixture(scope="module")
def log():
    return drawlog.Drawlog()


def one(log, text):
    return {i for i, t in log.texts.items() if t == text}


def test_a_drawn_text_is_found(log):
    assert one(log, LONG)
    assert one(log, LONG) <= log.read(drawn(LONG))[0]


def test_every_text_is_found_when_drawn_alone(log):
    import codec
    import insert
    texts = insert.english(insert.load())
    some = dict(list(texts.items())[::97])
    assert [i for i, t in some.items() if log.texts[i] and i not in log.read([codec.encode(t)])[0]] == []


def test_key_hints_in_a_row_and_dialog_lines_are_found(log):
    icon = drawlog.ICONS[0]
    hints = [t for t in log.by_text if t[:1] and t[0] in drawlog.ICONS and t[1:].isalpha()][:2]
    assert one(log, hints[0]) | one(log, hints[1]) <= log.read(drawn("Look".join((icon, "")) + "".join(hints)))[0]
    dialog = next(t for t in log.by_text if "＃" in t.strip("＃"))
    assert one(log, dialog) <= log.read(drawn(*dialog.split("＃")))[0]
    assert not one(log, dialog) & log.read(drawn(dialog.split("＃")[0]))[0]


def test_a_cut_text_does_not_count(log):
    assert not one(log, LONG) & log.read(drawn(LONG[:-6]))[0]


def test_a_short_text_inside_a_sentence_does_not_count(log):
    short = next(t for t in log.by_text if t.isalpha() and len(t) <= 6)
    assert not one(log, short) & log.read(drawn(f"There is {short} here"))[0]
    assert one(log, short) <= log.read(drawn(f"There is§{short}§here"))[0]


def test_indented_options_amounts_and_prefixes_are_found(log):
    window = next(t for t in log.by_text if "\n\u3000Yes, delete" in t)
    assert one(log, window) <= log.read(drawn("Nanoha Trial§\u3000" + window.replace("\n", "§")))[0]
    prize, prefix = "Prize money", "Added power: "
    assert one(log, prize) and one(log, prefix)
    assert one(log, prize) <= log.read(drawn(f"{prize} 50000 CVP 5000 earned!!"))[0]
    assert one(log, prefix) <= log.read(drawn(f"{prefix}500§Added soul: 1"))[0]


def test_japanese_given_to_a_box_is_reported(log):
    assert log.read(drawn("カードを選んでください", "色"))[1] == ["カードを選んでください", "色"]
    assert log.read(drawn(LONG))[1] == []


def test_icons_and_colors_are_not_japanese(log):
    assert log.read(drawn(drawlog.COLORS + drawlog.ICONS + "OK"))[1] == []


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


def test_a_crash_ends_the_emulator(tmp_path):
    """The line may be written in two parts, and a flood of others follows it."""
    ended = threading.Event()
    run = types.SimpleNamespace(over=threading.Event(), crash="", p=types.SimpleNamespace(kill=ended.set))
    log = tmp_path / "ppsspp.log"
    log.write_bytes(b"I: all is well\nE: SIG")
    watcher = threading.Thread(target=drawlog.Run.watch, args=(run, log))
    watcher.start()
    assert not ended.wait(1.5)
    with open(log, "ab") as f:
        f.write(b"SEGV at 08812345\n" + b"E: bad read\n" * 1000)
    assert ended.wait(5)
    watcher.join(5)
    assert run.crash == "E: SIGSEGV at 08812345"


def test_the_watcher_of_a_closed_run_ends(tmp_path):
    run = types.SimpleNamespace(over=threading.Event(), crash="", p=None)
    watcher = threading.Thread(target=drawlog.Run.watch, args=(run, tmp_path / "none.log"))
    watcher.start()
    run.over.set()
    watcher.join(5)
    assert not watcher.is_alive() and run.crash == ""


def test_every_rival_is_met():
    tour = pytest.importorskip("tour")
    met = {(t[1]["ram"]["LIMITEDCHALLENGE2"], t[1]["ram"]["ISSUPERCHALLENGEMODE"]) for n, t in tour.tours().items()
           if n.startswith("skin_")}
    assert len(met) == 16


def test_hooks_compile():
    pytest.importorskip("lupa")
    import luac
    import warp
    cfg = {"pages": {"trigger": ["FONT", "SET", "X"], "hold": 1, "list": [[["X", [1]], ["Y", {"s": "a"}]]]}, "cards": [1, 2]}
    source = b"local CFG = " + warp.lua(cfg) + b"\n" + (ROOT / "tools/debug/hooks.lua").read_bytes()
    assert luac.compile_source(source).code
