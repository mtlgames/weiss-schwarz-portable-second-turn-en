# Reverse-engineering notes

One file per subsystem (text engine, pointers, compression, font, graphics). Mark every finding with how far it is
proven, so a later session doesn't build on a guess:

- **verified** - and how: a decoded known string, a corrupt-and-boot test, a breakpoint hit on the drawing path, a
  passing roundtrip test. Name the test or savestate.
- **guess** - and why it seems likely (byte pattern, another game, an earlier patch's notes). Promote it to verified
  before code depends on it.

Addresses are for the dump in `rom.sha1` unless a note says otherwise. No per-subsystem files yet; first look from setup:

## Disc
- **verified** (PARAM.SFO, UMD_DATA.BIN): ULJS00427, disc version 1.02, title ヴァイスシュヴァルツ ポータブル ２ターン目.
- **verified** (cold boot, `tools/routes/boot.txt`): the disc starts as the *limited edition*: on a fresh memstick the
  title shows セーブデータがありません / この限定版をプレイするには / 本編のセーブデータが必要です, and after dismissing it, pressing on
  opens the system Load dialog ("There is no data").
- Its menus are the loose files `FILES/LUA/{LOGOLIMITED,LIMITEDCHALLENGE,LIMITEDSEPARATE}.LUA`, `FILES/MENU/LIMITED*`,
  `FILES/LIMITEDCHARA/`. LOGOLIMITED references `LUA/DECKEDIT.LUA`, `SETROMTYPE`, `BACKUPLOAD`.
- **guess**: the archive also carries the main game's content (tutorial and battle paths in the EBOOT, story dialogue in
  `FINAL`). Whether this disc can reach it is not tested. Settle it first in phase 1: it decides which text is in scope.
- The EBOOT names `ms0:PSP/GAME/ULJS00420/EDATA0.EDAT` (0x13d410): ULJS00420 is probably the main game's ID (guess).

## Archives (`tools/brp.py`)
- **verified** (`tests/test_brp.py`): `_X.BRH` = u32 n twice, then u32[n] arrays: name hash (sorted, unique), byte offset
  in `__X.BRP` (multiple of 2048), size, fourth word. FINAL has 11396 entries, VOICE 3060.
- Fourth word: unknown (guess: checksum). Hash function: unknown; the EBOOT holds plain names such as `LUA/CORESTART.LUA`.
- FINAL by first bytes: 9247 binary (3236 of them gzip), 2040 Lua, 109 WAV. The gzip ones unpack to 2510 GIM (`MIG.`),
  208 `OMG.` models, 249 `BIN\0`, the rest small-header containers. VOICE: 3045 WAV, 15 PMF movies.

## Text
- **verified** (decoded): scripts are compiled Lua 5.1 (`1b 4c 75 61 51`, little-endian, 4-byte size_t and number,
  format byte 0), and Japanese sits in their string constants as Shift-JIS: `008db046` 今日は、この夏最高の暑さ、らしい.
- The EBOOT has almost no UTF-8 Japanese; its Shift-JIS strings are not surveyed. `BIN\0` tables not surveyed.

## EBOOT
- **verified**: `pyeboot.decrypt` gives the plain ELF (1923329 bytes, `work/re/eboot.elf`), the same size as BOOT.BIN.
