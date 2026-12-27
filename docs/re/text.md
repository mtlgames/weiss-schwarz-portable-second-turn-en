# Text

All game text is Shift-JIS (cp932). No pointer tables to patch in data files: both formats refer to strings by index.

## Encoding (`tools/codec.py`)
- **verified** (the DECKEDIT help line reads with a button before each label; `tests/test_extract.py`): codes
  0xEA40-0xEA9E, the unused end of JIS level 2, are redrawn as PSP buttons and ability icons. In `script/` they are
  tokens like `[ea54]`, kept as they are.
- Line breaks: `§` in BIN and EBOOT card text, `\n` in Lua and engine messages. `＃` in BIN tables: next line
  of a dialog (§Boxes). `鹽` and `鸛` in Lua: color codes. `<主人公名前>` etc.: name placeholders.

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
- **verified** (relocations followed): the card database is here, 1232 records of 15 words from 0x149588: id, number,
  name, rarity, type, color, two traits, flavor line, data; four ability record numbers (i16) at +0x2C.
- **verified** (played with replaced texts): ability records are at 0x15B648, 20 bytes each. The original joins up to 11
  numbered pieces per ability (function 0x1BDE8, pointer table 0x160BE8-0x162054). The build replaces that function: it
  returns one whole string per record, so `script/eboot_abilities.json` holds whole sentences (`ebootw.ability_code`).
- Strings are reached from pointer words or `lui`/`addiu` pairs. The relocation table groups the pairs, not the order of
  the code: a `lui` in a branch delay slot belongs to another path (`ebootw.code_pairs`). Never overwrite a relocated
  word such as a `jal`: the loader adds the load address to whatever is there.
- **verified** (freeze reproduced and fixed): the game joins a card's abilities in a 512-byte buffer at link address
  0x270B20 without checking the length; 600 bytes in starts the table its name hashing uses, and overwriting that stops
  every script (battle hangs at the first draw, the emulator logs nothing). The longest Japanese card needs 548 bytes.
  The build moves the buffer to 4096 bytes (`ebootw.join_buffer`).
- Every string the scripts touch is interned in a 1 MB heap (0x30DE4; 256 buckets at 0x16C7FC): about 310 KB used in a
  battle. The build may add up to 512 KB to the EBOOT (`BLOB_MAX`); 640 KB of padding played without trouble.
- **verified** (code and scripts): the game compares names and traits as strings, also by substring (`フェイト` in a card
  name). For every match term T and name or trait N, `T_en in N_en` must hold exactly when `T_jp in N_jp` does. Terms:
  Lua constants (`EXTRACTION`, `ADDDISTINCTION`, `ADDCARDNAME`, `searchtable`), EBOOT strings from 0x13E130 and
  0x13E7C0, and BIN battlefield table 245 (`CHECKTEXTSTRING`). Entries that must stay equal share a `dup`.
- When an English name holds a search term its Japanese does not, the build swaps one letter of it for a twin: a
  half-width kana slot of the font that is drawn as the same Latin letter (`bfont.TWINS`, `cardlint.guard`). It reads the
  same and no longer matches. Traits, card names and deck names too wide for their box use a condensed alphabet in
  other such slots (`bfont.CONDENSED`; the texts: `cardlint.CONDENSED`), in every copy, so they still match each other. A
  searched name inside them (Archer, Toma) keeps the normal letters. Signs have no condensed form. Both fonts we redraw
  have the slots.
- **verified** (heap walk at the crash): a letter its font lacks is drawn as a 15 px box. `FONT TEXTRAMSET 'DECKNAME'
  'NIMAGEDECKRIVAL'` (BATTLEEDITSTATUS.LUA, as a battle loads) draws the rival's deck name with FONTSTORY2 into a picture of
  256 px without checking: while that font had no condensed letters, 27 such boxes ran over the heap and the battles against
  rival 5 and super rival 2 crashed. `textboxes.py check` now refuses a letter missing from any font of its boxes.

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
- **verified** (marker build): the game advances by the entry's width, so text is proportional without a patch. The build
  redraws ASCII narrower in FONTDEFAULT (M PLUS 1p) and FONTSTORY2 (Roboto Condensed), the two the reachable screens
  use; everything else in them stays (`bfont.latin`, docs/fonts.md).
- Card names, rules text and flavor lines are also drawn into the card images (graphics.md): both need English.

## Text objects (`tools/drawlog.py`)
- **verified** (RAM of nine scenes): a text given to a box is kept as NUL-ended UTF-16, decoded from cp932, `§` as a line feed,
  icons and color codes as the kanji of their codes. All of them sit in 0x08B48000-0x08DE4000.
- Once drawn into its picture the object is freed. A short text's memory is used again within a few frames, so reading RAM at
  each shot missed most labels.
- **verified** (write breakpoint on an object, `jal` search): all text is converted by one function, 0x8835D5C in RAM (link
  0x31D5C, a0 = the cp932 string, a1 = the UTF-16), called only from the object's setter 0x8835BA8. `drawlog.Run` stops there
  and keeps the string. A hit says "was given to a box", not "is on screen now".

## Boxes (`tools/textboxes.py`, `docs/boxes.tsv`)
- Every box is a FONTINFO record in a layout table (`tools/boxinfo.py` lists them): WIDTH, HEIGHT, glyph set, ALIGN, and
  TURNDOWN when it wraps by itself. `textboxes.BOXES` names the records each group is drawn with; `docs/boxes.tsv` has
  the measured width and a shot of each (the marker text ends in "|" on the last pixel that fits).
- **verified**: a line exactly as wide as the box loses its last glyph, so the limit is width - 1.
- **verified**: the original breaks lines anywhere except before closing punctuation and inside digits. The build widens
  the digit rule to all printable ASCII and the signs up to 》 (“ ” ① 《), and lets a space overflow, so English breaks at
  spaces (`ebootw.WRAP`). A single word wider than its box is not drawn at all.
- **verified** (specks measured before and after): the letters of a word are drawn until one does not fit, then the breaker
  (0x13470) wipes them from the line. It wiped one column too far left (0x1359C), so the last column of the last letter
  stayed as specks at the right edge. The game's own letters have that column blank; ours do not. The build fixes the wipe.
- Line breaks: `§` and newline; `＃` splits a dialog message into its three one-line boxes.
- **Card names**: the battle side panel runs off the screen after 213 px (about 28 letters; 20 Japanese names are cut
  there too); every other place shows 255 px. Names between the two are a warning, not an error, in `textboxes.py check`.
- The side panel in battle shows the first 7 lines of the rules text and cuts the rest, as the original does; triangle
  opens all of it (9 lines of 479 px, climax cards 11 of 383 px).
- One string can serve several message ids and boxes; the narrowest counts.
- `textboxes.UNUSED` are strings no player of this disc sees (main game, network). `tools/reach.py check` proves it for
  every message a script asks for by number, by walking the scripts' branches with modes 6-8 (its GUARDED names the few
  guards it can't follow); 869 準備完了！ had been ruled "network" by hand and was on screen before every battle. The partner's request text (message
  358) is set in every battle, but the limited modes only ever show the rival's portrait there, without text.
