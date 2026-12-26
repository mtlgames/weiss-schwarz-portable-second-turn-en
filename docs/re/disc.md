# Disc, editions, archives

## The disc
- **verified** (PARAM.SFO, UMD_DATA.BIN): ULJS00427, disc version 1.02, title ヴァイスシュヴァルツ ポータブル ２ターン目.
- **verified** (cold boot, `tools/routes/boot.txt`): it starts as a *limited edition*: with no save the title says
  この限定版をプレイするには本編のセーブデータが必要です, then opens the system Load dialog.
- **verified** (scripts): `LUA/CORESTART.LUA` (in FINAL) asks `SYSTEM ROMTYPEL`: true runs the loose
  `LUA/LOGOLIMITED.LUA`, false runs `LUA/LOGO.LUA`. LOGOLIMITED calls `SETROMTYPE L`. Other scripts branch on
  `ROMTYPEW` / `ROMTYPES` (two editions of the main game share this code).
- **verified** (scratch ISO with that one constant changed to `LUA/LOGO.LUA`, PPSSPP): the whole main game is in the
  archive and runs: title, はじめから / つづきから / データインストール, the story prologue. The logo reads ブーストシュヴァルツ.
- **verified** (`LUA/DECKEDIT.LUA` listing): from the limited menu nothing leads back to the main game:
  `DECKEDITBACKSTAGE` 0 -> SPOTMYROOM (main game), 1 -> NETWORKMENU, 2 -> LOGOLIMITED. So a player of this disc
  never sees the story.
- **guess**: ROMTYPE is fixed by the EBOOT build, not by the save (CORESTART reads it before any save is loaded).
- The EBOOT names `ms0:PSP/GAME/ULJS00420/EDATA0.EDAT`; web snippets give ULJS00420 = Schwarz edition of the first game.

## Text scope
Reachable by a player: the limited menus (loose `FILES/MENU/LIMITED*`, `FILES/LIMITEDCHARA/`), LIMITED CHALLENGE,
LIMITED SEPARATE, deck edit, battles, cards, system messages. Unreachable: main-game story (946 Lua scripts, ~630k
Japanese characters), school map, my room. See docs/decisions.md D10.

## Archives (`tools/brp.py`)
- **verified** (`tests/test_brp.py`): `_X.BRH` = u32 n twice, then u32[n] arrays: name hash (sorted, unique), byte
  offset in `__X.BRP` (multiple of 2048), size, fourth word. FINAL 11396 entries, VOICE 3060.
- **verified** (tests; 7367 FINAL entries named): name hash = CRC-32 MSB-first, poly 04C11DB7, init 0, inverted, over
  the upper-case path (`brp.name_hash`, EBOOT 0001a738). Unnamed entries are mostly story scripts.
- Fourth word: meaning unknown. It is no checksum of the content (identical entries have different words), and
  **verified** that the game loads changed entries with the old word (CORESTART; the recompression test below).
- 3236 entries are one gzip member each (FRP containers, GIM, OMG models, some BIN). `tools/unpack.py` gunzips them.
  The disc's deflate is .NET's (stream starts `ed bd 07 60`), so zlib cannot give the same bytes back.
- The filler between entries is not zeros, and VOICE ends with 743 MiB of a counting byte pattern.
- **verified** (`tests/test_identity.py`): `brp.rebuild` keeps stored bytes and filler for every unchanged entry, so no
  edits rebuild BRH, BRP and the image byte for byte.
- **verified** (PPSSPP, all 29 debug scenes rendered): with all 3236 gzip entries of FINAL recompressed by zlib -9 and
  every offset moved (BRP 289.7 -> 237.1 MB), the game loads and draws them. An edited entry needs nothing special.
- FINAL also holds 2040 Lua and 109 WAV; VOICE 3045 WAV and 15 PMF movies. BXI files are BIN tables listing files.

## Free space
No fixed limit for data: entries are found through BRH offset/size, so the BRP can be rebuilt with any entry longer
(2048-byte alignment), and `iso9660.patch` moves a grown file to the end of the image. Recompress gzip entries. EBOOT
strings must fit their slot unless the data segment is grown (platform-psp.md). The EBOOT must be re-signed.
