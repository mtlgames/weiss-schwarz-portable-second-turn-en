# Game flow scripts and the debug tool

## Flow (verified: script listings with `tools/luac.py list`, and in PPSSPP)
- `LUA/LOGOLIMITED.LUA` (loose file): title, "main game save needed" dialog (message 1087 / 1073 when the save check
  finds none), START → system Load dialog, then the limited menu. Menu entries DOSTAGE `LIMITEDCHALLENGE` (normal
  and super), `LIMITEDSEPARATE`, `DECKEDIT`. SELECT on the menu saves.
- `LIMITEDCHALLENGE` / `LIMITEDSEPARATE` → `BATTLEEDITSTATUS` → `BATTLEFIELD` (engine native, `WSBATTLEFIELD`;
  phases in `BATTLEFIELD/BATTLEPHASE/`) → `PHASEINTRBATTLEEND` → `BATTLERESULT` (or `ONEGAIPARTNERRESULT`) → back.
- `DBRAMNAMESTAGE` flags: `BATTLERESULT` 1 win / 2 loss, `BATTLERULEMODE` 6/7 challenge/super, 8 separate,
  `CHALLENGESTEP` 0-7, `LIMITEDCHALLENGE1..8` (opponent order), `LIMITEDBATTLECHARA`.
  `DBRAMNAMEGAME` `LMITEDCHARAOPEN` (bit mask) and `LIMITEDWINCOUNT<title>` unlock the characters.
- With no deck the game makes a trial deck, so battles work with no save.
- The game's Lua has no base library: no `pairs`, `ipairs`, `type`, `string`. A script that calls one dies silently
  (black screen, empty log).

## Debug tool (`tools/debug/`)
- `warp.py` patches a copy of the build: `LOGOLIMITED.LUA` loses the save check and load, gets every unlock, and
  runs `warp.lua` first (compiled with lupa, rewritten to the game's 4-byte size_t). `warp.lua` wraps `be.com` to
  set RAM flags, redirect the next stage, or show any message id / text in the title's message box.
- `scenes.tsv` + `warp.py regen`: cold boot per scene, savestate in `work/states/`, proof = a 16x9 grey thumbnail of
  the last frame. After a change that should alter a screen, look at `work/debug/<scene>/final.png`, then `--update`.
- **Fixed draws:** the game seeds its random numbers once from the clock (0x1C514). The debug image seeds them with a
  constant (`warp.fixed_draws`), so hands and opponent order no longer follow load timing.
- `{"decks":true}` in a scene's cfg makes the menu's third item open the deck editor with eight filled decks
  (`tools/debug/decks.lua`), which a fresh save does not have.
- Battle buttons: circle = pick, square = end selection, triangle = card detail, R = switch between moving a card and
  its ability, START = pause (with Give Up).
- Not covered yet: level up and refresh. Their texts use boxes already measured (battle.prompt, battle.question).
- **Battle skin** (banners, HUD, attack coins) = the player's `OPTIONSKINID` in the main game's save, not the rival's deck.
  Warp to one with cfg `{"stage":"LUA/LIMITEDCHALLENGE.LUA","game":{"OPTIONSKINID":S},"ram":{"CHALLENGESTEP":1,
  "LIMITEDCHALLENGE2":R}}`: S = 1 standard, 3 NA, 4 SY, 5 ID, 6 RG, 7 AB, 8 KW, 9 IM, 10 FS, 11 MK, 12 MF, 13 BN (2 has no
  file and hangs on the loading screen); R = 1-8 the rival (step 0 deals new ones).
- Never kill `warp.py` from outside (`timeout`): its emulators go on and lock the image.
- `tools/luacalls.py` lists every `be.com(...)` call of the scripts with its arguments: which text goes to which box.
- **Reachable battles** are `BATTLERULEMODE` 6 (challenge), 7 (super) and 8 (separate): no partner, no requests, no
  confirm screen. The prize window opens after winning step 8 of mode 6.
