# Skill gotchas

- platform-psp.md: `gim.py`/`showgim.py` see only gzip-unpacked files; unpack the game's containers before `gim.py scan`.
- platform-psp.md: `showgim.py` reads only `work/gim/`, whatever `--out` `gim.py scan` was given.
- platform-psp.md: `gim.to_rgba` returns (w, h, list of RGBA row bytes), not nested pixel tuples.
- cases.md: rea has no provider for a PSP MIPS ELF on Windows; `disasm.py xref` works on the raw PT_LOAD segment.
- emulator-qa.md: `translate-retro-game:visual-qa` agents used for another image task look for `docs/visual-qa-brief.md`
  in the repo and report it missing.
- platform-psp.md: a game with Lua scripts can be warped by patching a script (lupa's `string.dump`, size_t rewritten
  8 -> 4) when PPSSPP has no hooks; this game's Lua has no base library (`pairs` kills the script, black screen).
- emulator-qa.md: `scene_states.py` has no PSP support; `tools/debug/warp.py` (debug ISO per scene, thumbnail proof)
  is one replacement. A scene ISO copy is 1.2 GB and takes seconds: delete it after the run.
