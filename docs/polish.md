# Polish

Small faults to settle in phase 7, before the emulator QA: tick `[x]` when fixed, or add `waived: reason`.

- [x] _disc/MENU/LIMITEDMENU/INTEGRATE.FRP 86564 - a white spur is left below the vertical Portable logo: one erase rect
  now takes the whole foot of the logo (it cut a small diamond of the frame in half, which was the spur).
- [x] gfx.py audit - checked against the exact rects with `tools/rects.py`; the exceptions are listed in
  docs/re/graphics.md (outlines of the English 1-2 px past a box, art that touches the lettering).
- [x] textboxes.py check - 129 width warnings, read: all card names between 213 and 255 px, which only the battle side
  panel cuts (D11). The warning now measures the names with their condensed letters, as drawn.
