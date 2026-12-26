# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 1. Research and recon, not started. Phase 0 (setup) done 2026-12-27.
- **Done:** repo wired (hooks, check, build, smoke, boot route); emulator self-check ok; archive index read
  (`tools/brp.py`); first findings in `docs/re/README.md`. `build.py` replaces nothing yet: its output is a copy of the dump.
- **Next:** settle the scope first. This dump boots as the limited edition, which asks for the main game's save; find out
  whether the main game (story, tutorial) in the archive can be reached on this disc (`CORESTART.LUA`, `SETROMTYPE`).
  Then: archive hash function and fourth word, Lua constant strings, `BIN\0` tables, EBOOT Shift-JIS strings, fonts,
  graphics-text survey (2510 GIM in gzip, plus containers), earlier patches.
- **Local scratch (gitignored):** `work/iso/` (unpacked disc), `work/final/` (FINAL entries by hash), `work/re/eboot.elf`.
- **Open bugs:** none.
- **Waiting on the user:** nothing blocking. FYI: the file is the limited-edition disc (ULJS00427), not a standalone copy of
  the main game; if the main game's own disc was meant, that is a different dump.
