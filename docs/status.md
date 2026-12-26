# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 5. Engine spike and marker build, not started. Phases 0-4 done 2026-12-27.
- **Done:** recon in `docs/re/`. Readers/writers with byte-exact tests (BRH/BRP, Lua 5.1, BIN tables, EBOOT strings).
  Debug tool `tools/debug/` (docs/re/scripts.md): 29 limited-mode scenes from a cold boot, plus a message viewer.
  Identity build. `tools/extract.py` -> `script/*.json`: 5373 strings, ~114k Japanese characters, of which the EBOOT
  holds 88k (1203 cards' names, traits, flavor lines; effect text pieces). `build.py` still replaces nothing.
- **Next (phase 5):**
  1. Insertion: fill `loose_edits()` / `archive_edits()` from `script/` (BIN and Lua rebuild with longer strings;
     `lua` entries list their places in `at`; `bin_*` files list theirs in `bins`; loose BIN files are not in FINAL).
     EBOOT: patch within `slot` bytes or grow the data segment and repoint (platform-psp.md; `eboot.Elf.words` has
     the pointers, `lui`/`addiu` references are not read yet), then re-sign with `pyeboot.sign`.
  2. Marker build, font decision (text.md §Fonts: ASCII is wide), measure every box (`boxes` groups: the entries'
     `box` field), `boxes.py` as the phase check. Add debug scenes for battle main/attack/level-up/refresh and the
     reward windows. Battle scenes' random draws shift when load times change (docs/re/scripts.md, "Known limit").
  3. Confirm how card effects match names and traits (entries with `dup`/`note`) and how effect pieces combine.
- **For phase 6:** entries sharing a `dup` must get the same English (add that to the lint); `[xxxx]` tokens are
  button icons and stay; copy the skill's `batches.py` to `tools/` with `NEWLINE = "§"`.
- **Open bugs:** none.
- **Waiting on the user** (not blocking):
  - This ISO is the limited-edition disc: it needs the main game's save and only plays the limited modes. The whole
    main game, story included (~630k Japanese characters), is also on it but unreachable. Default: translate only what
    is reachable. Say if you want the story translated too (and whether the patch should unlock it).
