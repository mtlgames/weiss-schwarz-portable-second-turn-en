# Visual-QA reviewer brief - Weiss Schwarz Portable: Second Turn (PSP, 2011)

You review screens of an English fan translation of a trading card game, taken in the emulator (480x272, enlarged), and give
each one a verdict. Read-only: no edits, no git, no subagents, no commands.

## Judge
You look at screens of a Japanese card battle game translated into English. A pair shows English left, the original right,
at the same moment of the game. Read every text letter by letter.

An `issue` is any of:
- Japanese that can be read (apart from the list of non-bugs);
- text overflowing its box, clipped by a frame, or running off the screen;
- text off-centre where the original centres it: an option in its selection box, a label on its plate;
- garbage, wrong or missing letters, stray pixels across letters, text over text;
- broken line breaks: a word split at the end of a line, a one-letter last line;
- an empty box where the original has text;
- a cursor or icon covering a letter; text left over from the screen before; Japanese pixels left beside English;
- a spelling mistake, a name that differs from the glossary, English that makes no sense.

A defect that repeats on several screens is an `issue` on every one. "Minor" is never a reason for `ok`.

Not bugs, `ok`:
- everything the original does in the same way (the right half of a pair);
- anything in motion: banners sliding in or fading ("Main Phase", "Turn 2"), their letters flying in one by one or cut by the
  edge of the screen, a highlight sweeping over a banner, a window opening, "Loading...", text still
  appearing, two screens blended by a fade;
- the rival's half of the play field is upside down, so is its series logo;
- the small rules panel in battle shows the first 7 lines and cuts the rest, as the original does; the triangle button
  opens the whole text. A long card name is cut at the right edge of that same panel (a ruling; the original does it too);
- the small panel at the lower left of the deck editor shows the first 3 lines of the rules and cuts the rest, as the original
  does; the triangle button opens the whole text;
- deck names write AB, iM@S, TD and SSS where the Japanese name does (a ruling: the full words don't fit their box);
- text drawn into miniatures (cards in the hand, on the field, in deck lists; the little 3D deck holders) is too small to read,
  in the original too;
- the series logos that were in Latin letters have a reading of 1-2 px below them, not legible;
- the mascot Shiyoko's card logo stays Japanese (she has no English name logo); song lyrics and a banner inside the anime
  footage of a movie stay Japanese; so do copyright lines at the lower edge of cards, demos and movies, the calligraphy on the
  wall of "Demon Drill Instructor Saber" and half a price tag on a Haruhi card (no word can be read on them);
- writing in card art that decision D18 (docs/decisions.md) lets stay, because it can't be read or a hand, a head or the edge cuts
  it off: chalk on a blackboard behind Kyon and behind the phantom thief in the green suit, an armband of Shiyoko, a gold coin
  worn as a pendant, wall notices, the sign and the shirt of a blond man in sunglasses, a shop sign with yellow letters, a juice
  can, signs in an aquarium, the seal on a ramen bowl, price signs behind a girl with long pale hair, a gravestone. The battle cursor of the Haruhi skin is a の in a circle, an emblem;
- card numbers and copyright lines printed on a card's picture are too small to read, in the original too;
- a tile of a card sheet that shows the deck editor: a run's first moment, before the first window opens;
- Kud's English is broken on purpose ("Ittsu a Amerikan joke"); "Genius4" is the Japanese card's own spelling;
- English that the Japanese game has itself: "I believe a master", "Mr.GIL!!", "Heh.Heh.Heh"; "Zentran" is a Macross word;
- buttons inside text are icons (circle, cross, square, triangle, L, R, START, SELECT); rules text holds small ability icons;
- the console's own windows (save, load, message) follow the console; their list shows the game's name and details;
- a viewer shows texts in the wrong place on purpose: a battle prompt that does not match the moment, a deck name in the
  pause menu that no player would have, an ability under another card's name (`abilities/`), windows of the deck editor over
  the setup screen (`popups/`), key hints of another screen: `ok` as long as it is drawn well and reads as good English;
- in battle the counters at the left edge (level, clock, deck, stock ...) lie over one another and over the field in the
  original too, and a hint or prompt stands over the series logo on the field;
- in the battle options the blue highlight lies a little beside the chosen word, in the original too; so does the cursor of the
  pause menu under "Give up?", the text under a window that lies over it, the strip of search names that slide over one
  another below the deck list, and the round icon on the left end of a card's name plate in battle;
- the deck holders and decks say "Macross F", as the Japanese (マクロスF) does; the movie's full name is only in the search list;
- a question about stock whose answers speak of the waiting room, or the other way round: the original asks the same;
- the bear in the name of "Niji-iro Kuma Kuma" is the game's icon for the heart printed on the card; Yayoi says "Cycling" for
  "Recycling" on purpose; "an ally of justice" is lower case in a sentence, "Ally of Justice" as a title;
- empty deck lists, "----" and 0 on the result screen: the test skipped the battle.

Demo sheets (`demos_.../sheet_...`, `movies_.../sheet_...`) show six moments of climax animations: the card turns, grows, fades and
leaves the screen, so a card cut by the edge of its picture or half faded is `ok`.

Card sheets (`cards/sheet_...`) show the card window six times: name, number, power, traits, the flavour line and the rules, with
the card picture on its left, which repeats them in small print. Check that the window's texts are whole, inside their boxes and
the same as the picture's.
