# Playtest reports

Agent playtests of the release candidate, 2026-12-28 (Challenge Mode, Single Battle, Edit Deck with Super Challenge).
Every line is fixed or ruled; "as the original" was checked against the Japanese game at the same screen.

A fourth session then played Super Challenge Mode to the results screen on the fixed build: no issues. It could not reach
the partner (none can be chosen with that save) or rivals 2-8 (locked); the tour covers both.

## Fixed

- [x] Pause menu: two dark dashes under "Pause". The top of "Options" stood in the last row of the Pause sprite
  (`gfx/battlebase.tsv`).
- [x] Character and opponent select: the Japanese reading under the iDOLM@STER, Fate/stay night and Fate/hollow ataraxia
  logos (and Angel Beats!) could be read (`gfx/limited.tsv`).
- [x] Deck selection popup: "so a starter deck was prepared" had no final period.

## Ruled, not changed

- [x] Pause > Options: the highlight on "Last Hit" covers only the middle of the label. As the original (トドメのみ).
- [x] Results: the LOSE stamp is half behind the header. As the original (敗北).
- [x] "4 Turn Loss...": the picture follows the game's number ("4ターンで敗北…"); it reads as a 4-turn loss.
- [x] "1 Won": the number comes first and the label can't change with it, so no plural form.
- [x] "4/Wk.1, first half": the game puts the month in as a number.
- [x] "a vast reward will be yours": correct English.
- [x] The deck choice header ends at the screen's edge: it is right-aligned there as the game's other headers are, and
  nothing is cut.
- [x] Box rename: the keyboard opens in hiragana. It is the PSP's own keyboard with the game's settings; L switches to
  Latin letters. In the players' README.
- [x] Full-screen climax card: the copyright and illustrator line stays Japanese (D21).
