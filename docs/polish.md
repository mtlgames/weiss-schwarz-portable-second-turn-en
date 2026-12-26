# Polish

Small faults to settle in phase 7, before the emulator QA: tick `[x]` when fixed, or add `waived: reason`.

- [ ] _disc/MENU/LIMITEDMENU/INTEGRATE.FRP 86564 - a white spur is left below the vertical Portable logo
  (`gfx/limited.tsv`, row `border:3.5`; `tools/review.py list --minor`, picture `work/review/g034_1.png`): trim the outline.
- [ ] gfx.py audit - it widens every rect by 2 px, skips pixels that were transparent before and looks for crumbs only after
  transparent clears. The skill's `rectcover.check` names 53 possible spills in 1018 clear rects (the right and bottom edge
  of the row "Single Battle" in `gfx/limited.tsv` among them), and a comparison with the exact rects 21 of 230 pictures with
  changes outside (24 pixels on `gfx/skinSY.tsv`, 1B6C50). Check both ways against the exact rects, widen the boxes of
  strokes that are meant to stand out, and list the exceptions.
- [ ] textboxes.py check - 129 width warnings: read them once.
