# Reverse-engineering notes

One file per subsystem. Every finding is marked with how far it is proven, so a later session doesn't build on a guess:
**verified** (and how) or **guess** (and why). Addresses are for the dump in `rom.sha1`; `work/re/eboot.elf` file offset
= address + 0xc0.

| File | What |
|---|---|
| `disc.md` | Editions, what the disc runs, scope, archives, name hash, free space |
| `text.md` | Lua scripts, BIN tables, EBOOT strings, fonts: formats, text volume |
| `graphics.md` | Graphics-text survey (`graphics.tsv` = one row per Japanese image) |
| `scripts.md` | Game flow between Lua scripts, battle flags, the debug tool |

Unpack everything first: `python -X utf8 tools/skill.py iso9660.py x rom/wsp2.iso work/iso`, then
`python -X utf8 tools/unpack.py` (-> `work/unpacked/` under the game's own paths).
