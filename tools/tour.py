"""tour.py: the QA tour. Plays every scene, whole battles and text viewers from a cold boot, keeps each different screen and logs
which texts of script/ the game had on screen (tools/drawlog.py).

    python -X utf8 tools/tour.py run [NAME...] [--jobs 4]      # all of `list`, or the named ones -> work/qa/runs/NAME/
    python -X utf8 tools/tour.py jp [NAME...] [--jobs 4]       # the same frames of the original game -> work/qa/runs_jp/
    python -X utf8 tools/tour.py sheets                        # each different screen once -> work/qa/tour/ (and tour_jp/)
    python -X utf8 tools/tour.py check                         # every tour ran on this build; questions are centred
    python -X utf8 tools/tour.py list                          # names, and what each is for

A run is skipped while the build, the debug tool and its own steps are the same; naming it runs it again. Each run folder holds
f<frame>.png, log.txt ("TEXT <hex>", for the skill's textcover.py with build/strings.tsv), frames.json and japanese.txt
(Japanese still drawn; `run` fails on it).
"""
import argparse
import concurrent.futures
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT / "tools/debug")]
import codec  # noqa: E402
import drawlog  # noqa: E402
import eboot  # noqa: E402
import insert  # noqa: E402
import pmf  # noqa: E402
import textboxes  # noqa: E402
import warp  # noqa: E402
from skill import SKILL  # noqa: E402

sys.path.append(SKILL + "/scripts")
import psp  # noqa: E402

QA = ROOT / "work/qa"
BUILD, ORIGINAL = ROOT / "build/wsp2_en.iso", ROOT / "rom/wsp2.iso"
STRINGS, UNSHOWN = ROOT / "build/strings.tsv", ROOT / "docs/text_unshown.tsv"
SOURCES = [ROOT / p for p in ("tools/drawlog.py", "tools/debug/warp.py", "tools/debug/warp.lua", "tools/debug/hooks.lua",
                              "tools/debug/decks.lua", "tools/routes/boot.txt")]
QUESTION_RECTS = ((48, 92, 384, 20), (48, 138, 384, 16), (48, 158, 384, 16))    # question, answers: centred on the screen
SAME = 3                 # mean difference (0-255) of two 80x45 thumbnails that count as one screen
HIDDEN = "おねがいされていません"      # message 358, set in every battle for a window the limited modes never open (docs/re/text.md)
COMPONENTS = "LUA/BATTLEFIELD/COMPONENTS/"
HELP = COMPONENTS + "HELPWINDOW.LUA"
READY = "LUA/BATTLEFIELD/BATTLEPHASE/PHASE0READY.LUA"
DONE = "Every demo of this tour has played."
HOLD = 30               # game frames a viewer page stays
CARDS_A_RUN, SHOTS_A_SHEET, DEMOS_A_RUN = 154, 6, 26
SETTLE = 4               # frames from a text's drawing until it is surely on the screen
MOVING = 18              # the same for played battles and demos, where cards and cameras always move
SKINS = (1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13)
CARD_INDEX = 0x148950    # 1564 halfwords: card number -> record of the card table, -1 for a number without a card


def repeat(steps, times):
    return ";".join([steps] * times)


def stored(text):
    """A text as a cp932-safe str for a viewer page."""
    return codec.encode(text).decode("cp932")


def group_texts(group):
    docs = insert.load()
    texts = insert.english(docs)
    return list(dict.fromkeys(stored(texts[i]) for i, g, _, _ in textboxes.rows(docs) if g == group and i in texts))


def group_messages(group):
    ids = textboxes.message_ids()
    return sorted({n for i, g, _, _ in textboxes.rows(insert.load()) if g == group for n in ids.get(i.split("#")[0], ())})


def card_numbers():
    elf = textboxes.memory()
    at = elf.offset(CARD_INDEX)
    records = [int.from_bytes(elf.data[at + 2 * n:at + 2 * n + 2], "little", signed=True)
               for n in range((eboot.CARDS - CARD_INDEX) // 2)]
    return [n for n, record in enumerate(records) if 0 <= record < eboot.CARD_COUNT]


def viewer(script, trigger, pages):
    return {"hooks": {script: {"pages": {"trigger": trigger, "hold": HOLD, "list": pages}}}}


# question, two answers: as the scripts ask them (tools/luacalls.py --in "BATTLEFIELD/|CARDEFFECT")
CHOICES = """44 45 46|41 42 43|506 507 508|386 387 388|189 190 191|105 106 107|329 330 331|337 338 328|312 313 314|186 187 188
183 184 185|102 103 104|305 306 107|368 323 107|380 187 188|381 313 314|369 370 371|356 313 314|382 187 188|333 334 107
374 375 376|335 106 107|336 323 107|332 187 188|307 308 107|310 306 107|309 187 188|336 313 314|383 106 107|372 103 373
446 323 107|320 321 107|339 340 341|322 323 107|357 330 331|377 378 379|353 323 107|307 308 325|326 327 328|354 323 107
4 39 40|37 39 40|38 39 40|244 39 40|245 39 40|258 39 40|259 39 40|311 313 314|965 39 40|60 39 40|61 39 40|62 39 40|63 39 40"""


def tours():
    """{name: (what it shows, cfg, steps after the boot route, frames between samples in long waits, frames of those steps
    before the first sample)}"""
    scenes = {name: (cfg, steps) for name, cfg, steps, _ in warp.scenes()}
    out = {name: ("scene", cfg, steps, 120, 0) for name, (cfg, steps) in scenes.items()}

    def on(scene, what, more, cfg=None, every=120, early=0):
        base, steps = scenes[scene]
        before = sum(n for n, _ in psp.parse_route(steps)) - early      # the scene's own run shows these
        return what, {**base, **(cfg or {})}, f"{steps};{more}", every, before

    def on_pages(scene, what, script, trigger, pages):
        """The viewer starts within the scene's last wait. Its frames are the game's: two of the screen each."""
        return on(scene, what, f"{(2 * HOLD + 4) * len(pages) + 200} -", every=30, early=1200,
                  cfg=viewer(script, trigger, pages))

    out["rivals_separate"] = on("separate_select", "all 16 rivals of Single Battle",
                                repeat("8 rtrigger;150 -;8 down;150 -", 8))      # two to a row
    out["holders_all"] = on("deckedit_holder", "every deck holder with its text", repeat("8 down;60 -", 39),
                            cfg={"game": {"HAVEDECKHOLDER1": -1, "HAVEDECKHOLDER2": 255}})      # all 32 bits, all 8
    out["search_all"] = on("deckedit_search", "every tab of the search panel", repeat("8 rtrigger;150 -", 10))
    tick = "10 circle;60 -;8 rtrigger;100 -"        # the list of what was searched has 7 rows, then "... and more"
    out["search_found"] = on("deckedit_search", "a search by something of every tab", repeat(tick, 11) + ";10 select;900 -")
    out["search_found_late"] = on("deckedit_search", "a search by something of the last tabs",
                                  repeat("8 rtrigger;100 -", 5) + ";" + repeat(tick, 6) + ";10 select;900 -")
    out["config_all"] = on("battle_config", "every row of the battle options", repeat("8 down;60 -;8 right;60 -", 6))
    most = {"game": {f"LIMITEDWINCOUNT{c}": 999 for c in warp.CHARAS}}       # the game stops counting there
    out["stress_wins"] = on("separate_select", "999 wins against every rival", repeat("8 up;150 -", 3), cfg=most)
    out["stress_prize"] = on("result_win_separate", "the reward after 999 wins", "10 circle;600 -", cfg=most)
    out["save_all"] = on("menu_save", "saving, the save's details, and leaving the list",
                         "10 circle;300 -;10 left;60 -;10 circle;900 -;10 circle;300 -;10 select;600 -;10 cross;400 -;10 circle;400 -")
    out["data_install"] = ("the data install screen, which only the main game opens", {"stage": "LUA/DATAINSTALL.LUA"},
                           # canceled soon: a whole install writes 700 MB
                           "10 start;400 -;10 circle;700 -;10 circle;300 -;10 circle;400 -;10 cross;400 -;10 circle;300 -", 60, 400)
    prompts = [[["HELPTEXT", [n]]] for n in group_messages("battle.prompt")]
    out["prompts"] = on_pages("battle_mulligan", "every battle prompt", READY, ["LUA2", "DOFILE", HELP], prompts)
    triples = [[int(n) for n in t.split()] for t in re.split(r"[|\n]", CHOICES)]
    pages = [[[box, [n]] for box, n in zip(("MESSAGEQUESTION", "MESSAGECHOICE1", "MESSAGECHOICE2"), t)] for t in triples]
    out["choices"] = on_pages("battle_question", "every question with its answers", COMPONENTS + "CHOICESELECTPLAYER.LUA",
                              ["FONT", "SET", "MESSAGECHOICE2"], pages)
    names = group_texts("deck.name") + group_texts("deck.trial")
    pause = group_messages("battle.pause")
    pages = [[["PAUSEPLAYERDECK", {"s": a}], ["PAUSERIVALDECK", {"s": b}], ["PAUSEPHASE", [pause[n % len(pause)]]]]
             for n, (a, b) in enumerate(zip(names[::2], names[1::2] + names[:1]))]
    out["deck_names"] = on_pages("battle_pause", "every deck name, in the pause menu", COMPONENTS + "PAUSEMENU.LUA",
                                 ["FONT", "SET", "PAUSEPHASE"], pages)
    # Texts no scene above shows, in the boxes they belong to; the first characters are the color the scripts put there.
    abilities, places, keys = (group_texts(g) for g in ("card.ability", "battle.place", "battle.key"))
    printed = "\n".join(stored(t) for _, _, t in textboxes.card_texts(textboxes.memory(), insert.load(), "en")) + "\n"
    given = [t for t in abilities if f"{t}\n" not in printed]   # by the effects of other cards: no card window has them
    out["abilities"] = on_pages(
        "battle_effect", "every ability only an effect gives, with every place and key hint", COMPONENTS + "ABILITYSELECTPLAYER.LUA",
        ["ASQ", "SET", "CARDABILITYSELECT1"],
        [[["CARDABILITYCARDTEXT1", {"s": "鹽" + t}], ["CARDABILITYCARDPLACE1", {"s": "鸛" + places[n % len(places)]}],
          ["HELPTEXT2", {"s": keys[n % len(keys)]}]] for n, t in enumerate(given)])
    added = [t + v for t, v in zip((t for t in group_texts("card.rules") if t.endswith(": ")), ("500", "1", "1", "Magic", abilities[0]))]
    out["card_added"] = on_pages("battle_cardinfo", "what effects add to a card", COMPONENTS + "CARDINFOWINDOW.LUA",
                                 ["ASQ", "SET", "CARDINFOMATION"],      # the script's own pages: bonuses, then abilities
                                 [[["CARDINFOTEXT", {"s": "麋" + "§".join(t)}]] for t in (added[:4], added[4:])])
    out["popups"] = on_pages("status_edit_newdeck", "every window of the deck screens", "LUA/BATTLEEDITSTATUS.LUA",
                             ["ASQ", "SET", "INFOMATIONWINDOW"],      # the same window; no viewer fits into DECKEDIT.LUA
                             [[["INFOMATIONTEXT", {"s": f"鹽Nanoha Trial§　{t}"}]] for t in group_texts("deck.popup")])
    out["setup_texts"] = on_pages("status_edit", "a prompt and key hints of the setup screens", "LUA/BATTLEEDITSTATUS.LUA",
                                  ["FONT", "SET", "FBATTLE_SUBTEXT"], [[["FBATTLE_SUBTEXT", [480]], ["HELPTEXT", [434]]]])
    dialogs = {"view": [[[n, line] for line in (1, 2, 3)] for n in (1087, 1088, 1089)]
               + [[{"s": stored(insert.english(insert.load())["bin:limited_challenge:94:20"])}]]}
    out["dialogs"] = on("message_nosave", "the title's other messages", repeat("10 circle;120 -", 3), cfg=dialogs)
    climax = [name for name, cx, _ in textboxes.card_texts(textboxes.memory(), insert.load(), "jp") if cx]
    films = [name for name in climax if name in pmf.MOVIES.values()]
    stills = [name for name in climax if name not in films]
    # frames: more than they need; a run ends at DONE
    for kind, all_, size, frames in (("demos", stills, DEMOS_A_RUN, 640), ("movies", films, 5, 1900)):
        for n in range(0, len(all_), size):
            part = all_[n:n + size]
            demos = viewer(READY, ["LUA2", "DOFILE", HELP], [])
            next(iter(demos["hooks"].values()))["pages"].update(demos=[[c[:2], c] for c in part], done=DONE)
            out[f"{kind}_{n // size + 1}"] = on("battle_mulligan", f"the climax {kind} of {part[0]} to {part[-1]}",
                                                f"{frames * len(part)} -", every=50, cfg=demos)
    numbers = card_numbers()
    for n in range(0, len(numbers), CARDS_A_RUN):
        part = numbers[n:n + CARDS_A_RUN]
        out[f"cards_{n // CARDS_A_RUN + 1}"] = on(
            "deckedit_card", f"the card window of cards {part[0]}-{part[-1]}", repeat("6 triangle;44 -;6 triangle;84 -", len(part) - 1),
            cfg={"cards": part}, every=0)
    # every battle skin and every rival, eight as such and eight in the harder mode: a rival's deck name once crashed the game
    for n in range(16):
        skin = SKINS[n % len(SKINS)]
        out[f"skin_{skin}" + ("_again" if n >= len(SKINS) else "")] = on(
            "battle_clock", f"the first turns in battle skin {skin} against rival {n % 8 + 1}",
            "10 square;600 -;10 circle;200 -;10 circle;300 -;10 up;320 -;10 square;300 -;10 circle;900 -", every=60, cfg={
                "stage": "LUA/LIMITEDCHALLENGE.LUA", "game": {"OPTIONSKINID": skin},
                # all eight opponents: with one alone the screen waits for ever
                "ram": {"CHALLENGESTEP": 1, "ISSUPERCHALLENGEMODE": n >= 8,
                        **{f"LIMITEDCHALLENGE{k}": (n + k - 2) % 8 + 1 for k in range(1, 9)}}})
    # Whole battles, any key at every stop: circle plays and attacks, square ends a phase.
    fight = repeat("6 circle;40 -;6 circle;40 -;6 square;50 -", 300)
    out["battle_full"] = on("battle_mulligan", "a battle played to its end", fight, every=0)
    return out


def thumbnail(png):
    import numpy as np
    from PIL import Image
    with Image.open(png) as im:
        return np.asarray(im.convert("L").resize((80, 45), Image.BOX), dtype="int16")


def stops(steps, every):
    """[(frame, keys from there, take a sample first)] of a route."""
    out, at = [], 0
    for frames, keys in steps:
        out.append((at, keys, at > 0 and not out[-1][1]))       # the end of a wait: the screen has settled
        if not keys and every:
            out += [(at + n, keys, True) for n in range(every, frames - every // 2, every)]
        at += frames
    return out + [(at, set(), True)]


def play(images, name, tour, out, log):
    """Play one tour; keep every screen unlike the ones kept before, and the ids of the texts on it."""
    _, cfg, steps, every, before = tour
    if name.startswith(("demos_", "movies_")):
        steps += ";9000 -"              # some demos are longer; the run ends at DONE
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    run = drawlog.Run(psp.find_emu(None), str(images.get(cfg)), str(out / "emu"))
    kept, frames, seen, again, japanese, last = [], {}, set(), set(), set(), b""
    boot = psp.parse_route(warp.BOOT.read_text(encoding="utf-8"))
    offset = sum(n for n, _ in boot) - 1 + before
    limit = SAME
    if name.startswith(("battle_full", "skin_", "demos_", "movies_")):
        limit = MOVING
    elif name in ("config_all", "search_all"):
        limit = 0                       # small panels and marks: keep every stop
    drawn, done = [], False

    def read(strings):
        ids, jp = log.read(strings)
        japanese.update(t for t in jp if t.strip(drawlog.COLORS) != HIDDEN)
        strings.clear()
        return ids

    try:
        for frame, keys, sample in stops(boot + psp.parse_route(steps), every):
            run.run_to(max(frame - SETTLE, 0))
            drawn += run.take()                 # what comes later may not be on the screen yet: it counts for the next shot
            run.run_to(frame)
            if frame < offset:                  # the scene's own run shows these
                sample = False
                if drawn:
                    ids = read(drawn)
                    seen |= ids
                    if name == "choices":       # some questions read like a prompt shown before
                        again |= ids
            shot = Path(run.shot("now.png")) if sample else None
            if shot and shot.read_bytes() != last:
                last = shot.read_bytes()
                if DONE.encode() in drawn:
                    done = True
                    break
                new = read(drawn) - (seen - again)
                again -= new
                small = thumbnail(shot)
                if new or all(abs(small - k).mean() > limit for k in kept):
                    kept.append(small)
                    shot.replace(out / f"f{frame:06}.png")
                    frames[frame] = sorted(new)
                seen |= new
            run.press(keys)
        seen |= read(drawn + run.take())
        if name.startswith(("demos_", "movies_")) and not done:
            raise RuntimeError("not every demo played: more frames")
        if name.startswith(("skin_", "battle_full")) and not seen & log.battle:
            raise RuntimeError("the battle never began: no prompt was shown")
    except Exception as e:
        if run.crash:
            raise RuntimeError(f"the game crashed: {run.crash}") from e
        raise
    finally:
        run.close()
        if (out / "emu/ppsspp.log").is_file():
            shutil.copyfile(out / "emu/ppsspp.log", out / "ppsspp.log")
        (out / "japanese.txt").write_text("\n".join(sorted(japanese)), encoding="utf-8")
        shutil.rmtree(out / "emu", ignore_errors=True)
    (out / "log.txt").write_text("".join(f"TEXT {drawlog.number(i):x}\n" for i in sorted(seen)), encoding="utf-8")
    shutil.copyfile(STRINGS, out / "strings.tsv")
    (out / "frames.json").write_text(json.dumps(frames, indent=0), encoding="utf-8")
    return f"{len(frames)} screens, {len(seen)} texts" + (f", JAPANESE: {sorted(japanese)[:3]}" if japanese else "")


def shoot(images, name, tour, out, frames):
    """The original game at the frames the English run kept."""
    _, cfg, steps, *_ = tour
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    run = psp.Run(psp.find_emu(None), str(images.get(cfg)), str(out / "emu"))
    run.ws.s.settimeout(drawlog.PATIENCE)
    try:
        route = stops(psp.parse_route(warp.BOOT.read_text(encoding="utf-8")) + psp.parse_route(steps), 0)
        for frame, keys in sorted([(f, k) for f, k, _ in route] + [(f, None) for f in frames], key=lambda x: (x[0], x[1] is not None)):
            run.run_to(frame)
            if keys is None:
                Path(run.shot("now.png")).replace(out / f"f{frame:06}.png")
            else:
                run.press(keys)
    finally:
        run.close()
        shutil.rmtree(out / "emu", ignore_errors=True)
    return f"{len(frames)} screens"


def run_keys(base, wanted, jp=False):
    """{name: hash of all a run depends on: the image, the debug tool, the tour itself, and the frames for a JP twin}"""
    with open(base, "rb") as f:
        common = hashlib.file_digest(f, "sha1").hexdigest()
    for path in SOURCES:
        common += hashlib.sha1(path.read_bytes()).hexdigest()
    out = {}
    for name, tour in wanted.items():
        frames = QA / "runs" / name / "frames.json"
        mine = json.dumps(tour[1:], sort_keys=True) + (sorted(json.loads(frames.read_text(encoding="utf-8"))).__repr__()
                                                       if jp and frames.is_file() else "")
        out[name] = hashlib.sha1((common + mine).encode()).hexdigest()
    return out


def stamp(folder):
    path = folder / "key.txt"
    return path.read_text(encoding="utf-8") if path.is_file() else None


def cmd_check(_):
    """Every tour has a run of this build with this tool, without Japanese; every question is centred in its window."""
    everything = tours()
    keys = run_keys(BUILD, everything)
    errors = [f"{n}: no current run" for n in everything if stamp(QA / "runs" / n) != keys[n]]
    return report(errors + centring() + coverage())


def coverage():
    """Every English text was given to a box in some run (textcover.py), or has a reason: its group in textboxes.py is never
    drawn, or docs/text_unshown.tsv names it."""
    docs = insert.load()
    groups = {}
    for i, group, _, _ in textboxes.rows(docs, unboxed=True):
        groups.setdefault(i.split("#")[0], set()).add(group)
    reasons = {**textboxes.UNUSED, **textboxes.NO_BOX}
    waived = [f"{i}\t{reasons[min(g)]}\n" for i, g in groups.items() if g <= set(reasons)]
    path = QA / "text_unshown.tsv"
    path.write_text("".join(waived) + UNSHOWN.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    done = subprocess.run([sys.executable, "-X", "utf8", SKILL + "/scripts/textcover.py", str(QA / "runs"), str(STRINGS),
                           "--waive", str(path)], capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    said = (done.stdout + done.stderr).strip().splitlines()
    print(said[-1] if said else "textcover.py said nothing")
    return [f"never shown: {line}" for line in said[:-1]] if done.returncode else []


def centring():
    """Measure question and answers on each screen that brought a new question (inkbox.py of the skill)."""
    import inkbox
    from sheet import read_png
    english = {i.split("#")[0]: (g, en) for i, g, _, en in textboxes.rows(insert.load()) if g in ("battle.question", "battle.choice")}
    questions = {i for i, (g, _) in english.items() if g == "battle.question"}
    errors, measured = [], set()
    folder = QA / "runs/choices"
    frames = json.loads((folder / "frames.json").read_text(encoding="utf-8")) if folder.is_dir() else {}
    for frame, new in frames.items():
        here = questions & set(new)
        if not here:
            continue
        width, height, bpp, rows = read_png(str(folder / f"f{int(frame):06}.png"))
        for rect in QUESTION_RECTS:
            m = inkbox.margins(rows, bpp, rect, 60, ink=(255, 255, 255))
            icon = any(re.match(r"\[ea|.*\]$", english[i][1]) for i in new if i in english)      # its dark rim is no ink
            if m is None or abs(m[0] - m[1]) > (4 if icon else 2):
                errors.append(f"choices f{int(frame):06} {rect}: {'no text' if m is None else f'left {m[0]}, right {m[1]}'}")
        measured |= here
    print(f"{len(measured)} of {len(questions)} questions measured in their window")
    return errors + [f"question never measured: {i}" for i in sorted(questions - measured)]


def report(errors):
    for e in errors:
        print("ERROR", e)
    print(f"{len(errors)} errors")
    return bool(errors)


def cmd_run(a, jp=False):
    everything = tours()
    folder = QA / ("runs_jp" if jp else "runs")
    base = ORIGINAL if jp else BUILD
    unknown = [n for n in a.name if n not in everything]
    if unknown:
        raise SystemExit(f"no such tour: {', '.join(unknown)}")
    names = a.name or list(everything)
    if jp:       # viewers and whole battles have no twin: their hooks show the texts of our build, their draws drift
        names = [n for n in names if everything[n][0] == "scene" or n.endswith("_all") or n.startswith(
            ("rivals", "skin_", "search_found"))]
    keys = run_keys(base, {n: everything[n] for n in names}, jp)
    if not a.name:
        names = [n for n in names if stamp(folder / n) != keys[n]]
    log = drawlog.Drawlog()
    log.battle = {i for i, group, _, _ in textboxes.rows(insert.load()) if group == "battle.prompt"}
    drawlog.write_strings(STRINGS, log.texts)
    warp.WORK = QA / ("images_jp" if jp else "images")

    def one(name):
        for attempt in (1, 2):
            try:
                if jp:
                    frames = json.loads((QA / "runs" / name / "frames.json").read_text(encoding="utf-8"))
                    said = shoot(images, name, everything[name], folder / name, sorted(int(f) for f in frames))
                else:
                    said = play(images, name, everything[name], folder / name, log)
                good = "JAPANESE" not in said
                if good:
                    (folder / name / "key.txt").write_text(keys[name], encoding="utf-8")
                return name, good, said
            except Exception as e:  # noqa: BLE001  one broken run must not hide the others
                said = f"{type(e).__name__}: {e}"
        return name, False, said

    bad = 0
    with warp.Images(base) as images, concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        for job in concurrent.futures.as_completed([pool.submit(one, n) for n in names]):
            name, good, said = job.result()
            bad += not good
            print(f"{'ok  ' if good else 'FAIL'} {name}: {said}", flush=True)
    print(f"{len(names) - bad}/{len(names)} runs, {len(everything) - len(names)} up to date or skipped")
    return bool(bad)


def cmd_sheets(_):
    """work/qa/tour/<run>/f<frame>.png: each different screen of all runs once. Cards and demos go six to a sheet, in full
    size."""
    import numpy as np
    from PIL import Image
    target, twins = QA / "tour", QA / "tour_jp"
    for folder in (target, twins):
        shutil.rmtree(folder, ignore_errors=True)
    screens, groups = [], {"cards": []}
    for name in tours():
        run = QA / "runs" / name
        if not (run / "frames.json").is_file():
            print(f"{name}: no finished run")
            continue
        new = json.loads((run / "frames.json").read_text(encoding="utf-8"))
        shots = [run / f"f{int(frame):06}.png" for frame in new]
        if name.startswith("cards_"):
            groups["cards"] += shots
        else:
            screens += [(name, shot, set(ids)) for shot, ids in zip(shots, new.values())]
    seen, count = set(), 0
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        thumbs = list(pool.map(thumbnail, [shot for _, shot, _ in screens]))
        kept = np.zeros((len(screens), 45, 80), dtype="int16")
        for (name, shot, ids), small in zip(screens, thumbs):
            if small.max() < 48:            # the middle of a fade
                continue
            if ids <= seen and (abs(kept[:count] - small).mean(axis=(1, 2)) <= 0.6).any():
                continue
            kept[count] = small
            seen |= ids
            count += 1
            if name.startswith(("demos_", "movies_")):
                groups.setdefault(name, []).append(shot)
                continue
            (target / name).mkdir(parents=True, exist_ok=True)
            shutil.copyfile(shot, target / name / shot.name)
            twin = QA / "runs_jp" / name / shot.name
            if twin.is_file():
                (twins / name).mkdir(parents=True, exist_ok=True)
                shutil.copyfile(twin, twins / name / shot.name)

    def six(folder, n):
        sheet = Image.new("RGB", (964, 3 * 276), (64, 0, 64))
        for k, shot in enumerate(groups[folder][n:n + SHOTS_A_SHEET]):
            with Image.open(shot) as im:
                sheet.paste(im.convert("RGB"), (k % 2 * 484, k // 2 * 276))
        sheet.save(target / folder / f"sheet_{n // SHOTS_A_SHEET + 1:03}.png")

    jobs = [(folder, n) for folder, shots in groups.items() for n in range(0, len(shots), SHOTS_A_SHEET)]
    for folder in groups:
        (target / folder).mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda job: six(*job), jobs))
    print(f"{count} screens, {len(groups['cards'])} card windows")
    return 0


def cmd_list(_):
    for name, (what, *_) in tours().items():
        print(f"{name:24}{what}")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("run", "jp"):
        p = sub.add_parser(name)
        p.add_argument("name", nargs="*")
        p.add_argument("--jobs", type=int, default=4)
    for name in ("sheets", "check", "list"):
        sub.add_parser(name)
    a = ap.parse_args()
    return {"run": cmd_run, "jp": lambda x: cmd_run(x, jp=True), "sheets": cmd_sheets, "check": cmd_check,
            "list": cmd_list}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
