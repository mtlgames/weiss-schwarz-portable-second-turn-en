"""The debug tool's script injection (tools/debug/warp.py)."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools/debug"))
import luac  # noqa: E402
import warp  # noqa: E402

pytest.importorskip("lupa")
MENU = ROOT / "work/iso/PSP_GAME/USRDIR/FILES/LUA/LOGOLIMITED.LUA"


def test_compiled_source_is_rewritten_for_the_game():
    data = luac.dump(luac.compile_source(b"local x = 'abc' .. 1.5"))
    assert data[:12] == luac.HEADER
    assert luac.dump(luac.load(data)) == data
    assert b"abc" in luac.load(data).consts


@pytest.mark.skipif(not MENU.is_file(), reason="disc not extracted")
def test_menu_patch_prepends_the_prologue():
    original = luac.load(MENU.read_bytes())
    patched = luac.load(warp.patch_menu(MENU.read_bytes(), {"stage": "LUA/BATTLERESULT.LUA"}))
    assert len(patched.protos) == len(original.protos) + 1
    assert len(patched.code) == len(original.code) + 2
    assert 1087.0 not in patched.consts and 1073.0 not in patched.consts
    changed = [n for n, (a, b) in enumerate(zip(original.code, patched.code[2:])) if a != b]
    assert len(changed) == 2   # the load call and the load-failed flag


@pytest.mark.skipif(not MENU.is_file(), reason="disc not extracted")
def test_viewer_keeps_the_dialog():
    patched = luac.load(warp.patch_menu(MENU.read_bytes(), {"view": [[{"s": "x"}]]}))
    assert 1073.0 in patched.consts
