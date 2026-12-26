# Graphics reviewer brief - Weiss Schwarz Portable: Second Turn (PSP, 2011)

You review pictures of a Japanese to English fan translation of a trading card game. Text that was drawn into a picture was
removed and drawn again in English. Read-only: no edits, no git, no subagents, no commands. Everything you need is in this
message and its images.

## Input
One image per entry, in order; its corner says `#n`. The left half is the original, the right half (behind a magenta line)
the English version of the same part, enlarged. The list below gives per entry `>> id | image n: Japanese` and on the next
line the English that was drawn, `/` between texts. The Japanese in the list was read from thumbnails and may be incomplete:
the image counts.

## Judge what the player sees
- **Missing or wrong letters:** a word spelled wrong, a letter cut off, letters that touch the edge of their plate.
- **Japanese left:** readable kana or kanji on the right side that the left side has in the same place.
- **Meaning:** the English says something else than the Japanese.
- **Art:** a visible patch, smear or hole where the Japanese was, or art outside the text that is damaged.
Not faults: a battle banner is stored letter by letter on several sprites, which the game puts together, so gaps, the order
and different sizes there are normal (`G A ME S TA RT !` is GAME START!). Tiny pictures (deck boxes 64 px, card plates) can't
show small print sharply. The mats, sleeves and cards show series logos: the English one replaces the Japanese one. Logos
that were in Latin letters stay, and so do illustrations with drawn sound effects.

## Answer
Only lines of this form, tab separated, nothing else, one per finding, only real problems:
`SEVERITY<TAB>id<TAB>what is wrong<TAB>what it should look like or read`
The id is everything between `>> ` and ` |`. SEVERITY is Critical (says something wrong, unreadable), Important (misspelled,
cut off, Japanese left, damage a player notices) or Minor (small blemish). A correct set has none. End with exactly one line:
`DONE<TAB>number of >> entries you looked at`
