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
- **Known limit:** a run is repeatable per build, but the game's random draws (opponent order, hands, first player)
  follow load timing: when changed files load faster or slower, battle and character scenes show other cards and a
  route can end on the opponent's turn (8 of 29 did with a recompressed archive). Check the shot, then `--update`; if
  routes drift, fix the draws in the debug image (scripts call `be.com('SYSTEM','RANDOM',a,b)`, which `warp.lua` can
  answer; the battle engine's shuffle is native, seed not found yet).
- Menu buttons: triangle = card detail, square = end selection, START = pause (with Give Up) in battle.
- Not covered yet: later battle phases (main, attack, level up, refresh) and the reward windows. Add scenes when
  phase 5/8 needs their boxes.
