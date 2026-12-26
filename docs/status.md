# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 4. Extract, not started. Phases 0-3 done 2026-12-27.
- **Done:** recon recorded in `docs/re/`. Readers/writers with byte-exact tests: BRH index and name hash, Lua 5.1, BIN
  tables; unpacker; glyph font reader; graphics sheets. Debug tool `tools/debug/` (docs/re/scripts.md): 29 limited-mode
  scenes from a cold boot with no save, plus a message viewer. Identity build (`tests/test_identity.py`): `brp.rebuild`
  keeps unchanged entries' stored bytes, so no edits give the original archives and image; edited entries are
  recompressed (proven to load). `build.py` still replaces nothing: fill `loose_edits()` / `archive_edits()`.
- **Scope** (decisions.md D10): what a player of this disc reaches: limited menus, LIMITED CHALLENGE / SEPARATE, deck
  edit, battles, cards (card text is in 1234 card images), system messages. Not the main-game story.
- **Next (phase 4):** list the reachable scripts and filelists from LOGOLIMITED (fixes the extraction ranges), then
  extract Lua constants, BIN tables, EBOOT and loose-file strings into `script/` with a roundtrip and coverage test
  (docs/re/text.md). Set phase 4's check in status.json.
- **Later:** add debug scenes for battle main/attack/level-up/refresh and the reward windows when phase 5 measures
  their boxes. Battle scenes' random draws shift when load times change (docs/re/scripts.md, "Known limit").
- **Open bugs:** none.
- **Waiting on the user** (not blocking):
  - This ISO is the limited-edition disc: it needs the main game's save and only plays the limited modes. The whole
    main game, story included (~630k Japanese characters), is also on it but unreachable. Default: translate only what
    is reachable. Say if you want the story translated too (and whether the patch should unlock it).
