# Decisions

The user's rulings on scope, style and trade-offs, newest last. Read before asking the user anything; if a later
decision replaces one, mark the old one "replaced by D<n>" instead of deleting it. Binding term spellings live in
`glossary.md`; this file holds the why.

D1-D9 are the owner's standing answers, given with the run's prompt on 2026-12-27.

| # | Date | Question | Options offered | Decision and reason |
|---|---|---|---|---|
| D1 | 2026-12-27 | Honorifics and name order | keep (-san), drop; JP or Western order | Keep honorifics; Western order (given name first). |
| D2 | 2026-12-27 | Romanization source for names | official art, earlier patch, Hepburn | Official English names where they exist, else an earlier fan patch, else Hepburn without macrons. |
| D3 | 2026-12-27 | Credits | stay Japanese, translate | English. |
| D4 | 2026-12-27 | Abbreviations | engine work first (default), abbreviate | Skill default: full names and terms, engine work before shortening. |
| D5 | 2026-12-27 | Graphics text left in Japanese | none (default), list | Translate all of it (titles, menus, banners, cards); the original logo stays only if it has no official English version. |
| D6 | 2026-12-27 | Specs and plans | need approval, pre-approved | Pre-approved; go through every checkpoint without asking. |
| D7 | 2026-12-27 | Existing saves | provide, none | None; build the debug tool as usual. |
| D8 | 2026-12-27 | Review agent | claude, codex, opencode, antigravity | codex, through the skill's `review_agent.py`. |
| D10 | 2026-12-27 | Scope: the disc also holds the whole main game, which normal play never reaches (docs/re/disc.md) | reachable content only (agent default); everything on the disc; everything plus unlocking the main game | **Default taken by the agent, owner may overrule**: translate what a player of this disc can reach. The story (~630k characters) is not translated and the patch does not change which game boots. Widening later reuses all tools. |
| D11 | 2026-12-27 | Card names wider than the battle side panel (213 px, about 28 letters) | shorten them; let that one panel cut them; squeeze the text there | **Default taken by the agent, owner may overrule**: keep the full name (D4). Only that panel cuts it, as it cuts 20 names in Japanese; the detail screen (triangle), deck editor and effect window show it whole up to 255 px. |
| D12 | 2026-12-27 | Rules text of cards | translate the game's numbered pieces; one whole text per ability | Agent default: whole texts, through a small code patch, because Japanese word order makes joined pieces unreadable in English. |
| D13 | 2026-12-27 | Series logos (涼宮ハルヒの憂鬱, とある魔術の禁書目録 ...) as decoration on play mats, card sleeves, deck holders and the corner of cards | redraw 60 trademark logos; keep | **Replaced by D17.** Kept, as the original logo is in D5. Wherever a series name is something to read (challenge screens, search list, item names) it is English. |
| D14 | 2026-12-27 | The 15 climax movies end on a card with Japanese text | leave; English card in the movie | English, by encoding only those last two seconds again (`tools/pmf.py`). Song lyrics burned into the anime footage of one clip stay. |
| D17 | 2026-12-27 | Series logos again: a blanket exemption contradicts D5, because most of these series have an official English version | redraw in English; keep | English (D5), lettered in the look of the original: on cards, climax demos and movies (`tools/cardlogo.py`), play mats, sleeves and deck boxes (`gfx/series.tsv`, designs in `gfx/logos.tsv`). What stays, each with its reason, is in `gfx/scope.tsv` (rows "kept") and `cardlogo.KEPT`: logos already in Latin letters (their Japanese reading was removed where it can be read), and Shiyoko, who has no English logo. |
| D18 | 2026-12-27 | Japanese writing inside the illustration of a card (the survey names three: a banner on MK_S11_104, a sign on NA_W12_050, a blackboard on SY_W08_050) | redraw all; keep all; redraw what is there to be read | All English, as D5 asks for (`cardart.SIGNS`), on the card, its climax demo and, where it has one, its movie: the banner; the sign with its small line すずか書 ("Written by Suzuka"); the blackboard (どんぐり, the café's name, reads "Acorn" beside the drawn acorn) with the papers and the menu line beside it (焼きソバ, "Yakisoba"). Half a price tag behind a head stays: no word can be read on it. **Default taken by the agent, owner may overrule**: the survey only looked at climax demos; the art of the other cards was not searched for writing. |
| D15 | 2026-12-27 | Traits and names wider than their box | shorten; narrower letters | Full words (D4) in condensed letters (the list: `cardlint.CONDENSED`). A card effect that looks for a trait or name finds the same cards as in Japanese (checked by `tools/cardlint.py`). |
| D16 | 2026-12-27 | Story pass (reading every chapter in order) | - | Not applicable: no story can be reached on this disc (D10). |
| D9 | 2026-12-27 | Publishing | - | The run ends at a built, verified release zip: never `gh release create`, never change the repo's visibility. Commits go to main. |
| D19 | 2026-12-27 | Abbreviations in deck names (ＡＢ＆クドトライアル, ｉＭ＠Ｓ, ＴＤ改) | full words; as the Japanese | As the Japanese: "Angel Beats! & Kud TD Custom" is 209 px in a box of 159 px, and in the partner screens only 120 px show. Everywhere else (deck holders, search list, rivals) the series names are whole (D4). |
