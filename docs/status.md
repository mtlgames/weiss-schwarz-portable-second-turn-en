# Status

Updated at the end of every session. Keep it to what the next session needs; history is in git.

- **Phase:** 6. Translate, not started. Phases 0-5 done 2026-12-27.
- **Done:** recon in `docs/re/`. Readers/writers with byte-exact tests. Debug tool `tools/debug/` with fixed random draws:
  43 limited-mode scenes from a cold boot, message viewer, a filled deck editor (docs/re/scripts.md).
  `tools/extract.py` -> `script/*.json`: 5166 strings, ~147k Japanese characters (card abilities are whole sentences).
  Insertion (`tools/insert.py`, `ebootw.py`): BIN, Lua, EBOOT and SFO text, narrower Latin fonts, word wrap, longer
  ability texts. `build.py` puts in every `en`; there is no English yet. `build.py --marker` = every string shows its tag.
  Every box is measured (`docs/boxes.tsv`, shots in `docs/boxes/`); `tools/textboxes.py check` is the width gate.
- **Next (phase 6):**
  1. Copy the skill's `batches.py` to `tools/` with `NEWLINE = "§"`; add `textboxes.py check` and the lints below to
     `tools/check.py`. Fill `glossary.md` first: card titles, traits, characters, ability keywords (official English
     Weiss Schwarz wording exists for most rules text).
  2. Translate `script/*.json` (the `en` fields). Skip what `textboxes.UNUSED` lists (main game, network, never shown):
     `textboxes.py list` counts them. `[xxxx]` tokens are button and ability icons and stay.
  3. Lints to write: entries sharing a `dup` get the same English; the match rule for names and traits (docs/re/text.md
     §EBOOT: `T_en in N_en` exactly when `T_jp in N_jp`), or card effects stop finding their cards.
  4. Redraw the graphics text beside the script batches (`docs/re/graphics.tsv`; phase headings, menu buttons, the
     anti-piracy notice and the cards themselves are pictures).
- **Tight boxes:** traits 88 px (about 11 letters), battle key labels 80 px beside their icon, card names 213 px in the
  battle side panel (D11: longer names are only cut there), deck names 159 px. Rules text: 9 lines on the detail screen.
- **Not seen in the emulator:** attack, level-up and refresh steps, and a battle played to its end. Their texts use boxes
  measured elsewhere. Phase 8 should play whole battles.
- **Open bugs:** none.
- **Waiting on the user** (not blocking):
  - This ISO is the limited-edition disc: it needs the main game's save and only plays the limited modes. The whole
    main game, story included (~630k Japanese characters), is also on it but unreachable. Default: translate only what
    is reachable. Say if you want the story translated too (and whether the patch should unlock it).
  - D11 and D12 in `docs/decisions.md` are defaults you may overrule.
