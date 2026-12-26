# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 3. Identity build, not started. Phases 0-2 done 2026-12-27.
- **Done:** recon recorded in `docs/re/`. Readers/writers with byte-exact tests: BRH index and name hash, Lua 5.1, BIN
  tables; unpacker; glyph font reader; graphics sheets. Debug tool `tools/debug/` (docs/re/scripts.md): 29 limited-mode
  scenes from a cold boot with no save, plus a message viewer. `build.py` still replaces nothing.
- **Scope** (decisions.md D10): what a player of this disc reaches: limited menus, LIMITED CHALLENGE / SEPARATE, deck
  edit, battles, cards (card text is in 1234 card images), system messages. Not the main-game story.
- **Next (phase 3):** identity build: unpack and repack with no edits, byte-identical, as a test. There is no BRP/BRH
  writer yet (`tools/brp.py` only reads): write one (entries 2048-aligned, gzip entries recompressed only when
  changed, so unchanged ones keep their bytes).
- **Later:** add debug scenes for battle main/attack/level-up/refresh and the reward windows when phase 5 measures
  their boxes. List the reachable scripts and filelists from LOGOLIMITED (fixes extraction ranges for phase 4).
- **Open bugs:** none.
- **Waiting on the user** (not blocking):
  - This ISO is the limited-edition disc: it needs the main game's save and only plays the limited modes. The whole
    main game, story included (~630k Japanese characters), is also on it but unreachable. Default: translate only what
    is reachable. Say if you want the story translated too (and whether the patch should unlock it).
