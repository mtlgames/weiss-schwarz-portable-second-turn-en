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
- platform-psp.md: a loose file can be listed with its length in another file; a longer one hangs the loader (black
  screen, no log) until the listing is updated.
- platform-psp.md: in the EBOOT relocation table, HI16 entries stand right before their LO16. Pairing by "nearest lui
  above" picks the wrong one when a lui sits in a branch delay slot. Never patch a word with a relocation (a `jal`).
- platform-psp.md: text that works in Japanese can overrun a fixed join buffer in English. The game then freezes with
  all threads waiting and an empty log. Bisect with longer texts on part of the entries, then look for the writer.
- platform-psp.md: the game's line breaker may only keep digits together: widen that rule instead of writing a wrapper.
- emulator-qa.md: `emu.py` exits 0 while the game is stuck: a proof shot must show the expected screen.
- emulator-qa.md: `emu.py` on PPSSPP: "Memory init failed", "debugger port never opened" or a missed key press under
  load means too many emulators at once, not a bad build. Three at a time work in 16 GB.
- emulator-qa.md: an outer `timeout` around a script that starts emulators leaves them running, and they lock the ISO.
- emulator-qa.md: many memory read breakpoints crash PPSSPPHeadless qa-4.
