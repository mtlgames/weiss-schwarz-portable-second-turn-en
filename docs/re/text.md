# Text

All game text is Shift-JIS (cp932). No pointer tables to patch in data files: both formats refer to strings by index.

## Encoding (`tools/codec.py`)
- **verified** (the DECKEDIT help line reads with a button before each label; `tests/test_extract.py`): codes
  0xEA40-0xEA9E, the unused end of JIS level 2, are redrawn as PSP buttons and ability icons. In `script/` they are
  tokens like `[ea54]`, kept as they are.
- Line breaks: `§` in BIN and EBOOT card text, `\n` in Lua and engine messages. `＃` in BIN tables: **guess** page
  break. `<主人公名前>` etc.: name placeholders.

## Lua scripts (`tools/luac.py`)
- **verified** (`tests/test_luac.py`: all 2040 archive scripts and the 3 loose ones rebuild byte for byte): compiled
  Lua 5.1, little-endian, int/size_t/instruction 4 bytes, lua_Number 8-byte double. Text sits in string constants
  (u32 length with NUL, bytes, NUL); a constant can change length freely.
- Speaker names are their own constants; `<主人公苗字>`-style tags and `<name>` markers appear in story lines; line
  breaks are `\n`.
- Volume: 1411 scripts hold Japanese, 732k characters, of which story (unnamed, unreachable) 718k. In named scripts:
  STAFFROLL 10.8k, card effect captions 2.2k, tutorial 0.3k, DECKEDIT / CARDCOLLECTION / NETWORKTRADE ~270 each.

## BIN tables (`tools/bintbl.py`)
- **verified** (all 6273 tables in the disc rebuild byte for byte): `BIN\0`, u32 n, n pairs of u32 (string pool,
  record block). Pool = u32 count, u32 offsets[count] from the pool start, NUL strings, padded to 4. Records hold
  string indices, so strings can grow; `bintbl.dump` rewrites the offsets.
- Japanese by folder (characters): TUTORIAL 18.9k, DATABASE 18.7k, MENU 15.3k, STORY 7.2k, BATTLEFIELD 3.2k, loose
  disc files 1.0k, SYSTEM 0.8k (includes strings that are asset names, not shown text: filter at extraction).

## EBOOT (`tools/eboot.py`)
- **verified**: `pyeboot.decrypt(in path, out path)` gives the plain ELF (1923329 bytes), same size as BOOT.BIN.
- **verified** (tests): every Japanese string sits at link addresses 0x109940-0x13EF40 (file offset = address + 0xC0).
  Outside it, kana bytes occur only in two cp932 code tables. No UTF-8 or UTF-16 Japanese.
- **verified** (relocations followed): the card database is here, 1203 records of 15 words from 0x149588: id, number,
  name, rarity, type, color, two traits, flavor line, 6 data words. Card names, traits and flavor lines are strings,
  not only pictures.
- **verified** (relocations): 0x160BE8-0x162054 is a table of 1307 pointers to the pieces (timing, cost, effect)
  card effect text is composed from. **guess**: ability records before it pick the pieces by number (phase 5/6).
- A string is found by scanning the range, not by its pointers: some are reached by `lui`/`addiu` only. Those equal
  to part of a card name or trait (`フェイト`, `魔法`, `ランカ`) are what effects **guess** match on by substring: they
  carry `dup` and a note.

## Scope of `script/` (decisions.md D10)
`tools/extract.py` lists it: the BIN files of the limited menus, battle, deck edit, network and system; the Lua
reached from the limited stages plus every card effect; the whole EBOOT text range (its few main-game messages
included); the title in PARAM.SFO. `tests/test_extract.py` accounts for every table and script on the disc with
Japanese: extracted, listed as main game only, or a story scene (a script using PICTURE and DBRAMNAMESTAGE).
FRP, GIM, GMO and AT3 files hold no text strings (kana byte runs in them are pixel data).

## Fonts (`tools/bfont.py`)
- **verified** (rendered "Hello, World!" from the files): `FONT/*.PGF` and `SYSTEM/FONTDEFAULT` are not Sony PGF:
  u16 0x1001, u16 0, u16 height 16, u16 glyph count, 8 bytes, 16-byte entries (u16 UTF-16 code, u16 width,
  u32 width*height, u32 first pixel, 0), then 8-bit pixels (values 0..15). Width is per glyph, all 94 ASCII present
  (i 5-8, a 9-11, W 14, space 6).
- Five fonts: FONTDEFAULT and STORY1 (2626 glyphs), STORY2 and BATTLE2 (4496), BATTLE1 (1293); FONTNUMBER is a GIM.
- **guess**: the game advances by the entry's width (proportional); confirm with a marker build. ASCII is wide for
  English, so phase 5 should regenerate the Latin glyphs narrower.
- Card names, rules text and flavor lines are also drawn into the card images (graphics.md): both need English.
