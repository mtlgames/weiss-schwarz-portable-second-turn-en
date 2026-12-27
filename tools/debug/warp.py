"""warp.py: the debug tool. Boots a debug copy of the disc cold and lands on any limited-mode scene, no save data.

The debug image is the build (--base) with LUA/LOGOLIMITED.LUA patched: the "main game save needed" check and the
save load are skipped, every limited character is unlocked, and tools/debug/warp.lua runs first (RAM flags, stage
redirect, string viewer). It is never released. PPSSPP has no Lua hooks, so warps live in the game's own scripts.

    python -X utf8 tools/debug/warp.py run SCENE [--steps "10 down;60 -"] [--every 150]   # sheet in work/debug/SCENE
    python -X utf8 tools/debug/warp.py regen [SCENE...] [--jobs 3] [--update]              # all scenes.tsv rows
    python -X utf8 tools/debug/warp.py view ID[:LINE] | "literal text" ...                 # string viewer

A cfg with "decks" makes the menu's third item open the deck editor with eight filled decks (decks.lua); with "cards" (a
list of card numbers) too, each card window it opens shows the next of them. "hooks" {archive script: cfg of hooks.lua} puts the text viewer of
hooks.lua in front of battle scripts. tools/tour.py uses both to show every text in its own box.

scenes.tsv: name, cfg (JSON for warp.lua), steps after the boot route (route-str syntax), proof (thumbnail of the
final frame, written by --update and compared by regen). regen keeps a savestate per scene in work/states/.
"""
import argparse
import concurrent.futures
import hashlib
import json
import struct
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import disc  # noqa: E402
import ebootw  # noqa: E402
import iso9660  # noqa: E402
import luac  # noqa: E402

HERE = ROOT / "tools/debug"
SCENES = HERE / "scenes.tsv"
WORK = ROOT / "work/debug"
TARGET = "PSP_GAME/USRDIR/FILES/LUA/LOGOLIMITED.LUA"
EBOOT = "PSP_GAME/SYSDIR/EBOOT.BIN"
THIRD_ITEM = "PSP_GAME/USRDIR/FILES/LUA/LIMITEDSEPARATE.LUA"     # a loose file; DECKEDIT.LUA itself is in the archive
DONOR = "LUA/DECKEDIT.LUA"
BRH = disc.FILES + "_FINAL.BRH"
# (address, old instruction, new instruction). 0x1C514 runs before every native draw and starts the generator from the
# clock the first time; here from a constant (docs/re/scripts.md). The jal before it is relocated: never replace that.
SEEDS = ((0x1C540, 0x00402825, 0x34050000 | 20101),)     # move a1, v0 -> ori a1, zero, 20101
BOOT = ROOT / "tools/routes/boot.txt"
CHARAS = ("NA1 SY1 IDRG1 ABKW1 FS1 IM1 MK1 MF1 NA2 SY2 IDRG2 ABKW2 FS2 IM2 MK2 MF2").split()
UNLOCK = dict({"LMITEDCHARAOPEN": 65535}, **{f"LIMITEDWINCOUNT{c}": 1 for c in CHARAS})
THUMB = (16, 9)
THUMB_LIMIT = 14   # mean absolute grey difference; wrong screens differ by 30 and more


def lua(value):
    """A Python value as Lua source (cp932 bytes for strings)."""
    if value is None:
        return b"nil"
    if isinstance(value, bool):
        return b"true" if value else b"false"
    if isinstance(value, (int, float)):
        return repr(value).encode()
    if isinstance(value, str):
        return b'"' + b"".join(b"\\%d" % c for c in value.encode("cp932")) + b'"'
    if isinstance(value, list):
        return b"{" + b",".join(lua(v) for v in value) + b"}"
    if isinstance(value, dict):
        return b"{" + b",".join(b"[" + lua(k) + b"]=" + lua(v) for k, v in value.items()) + b"}"
    raise TypeError(type(value))


def patch_menu(data, cfg):
    """LOGOLIMITED.LUA with the save check off and the prologue in front."""
    p = luac.load(data)
    if not cfg.get("view"):
        p.consts = [0.0 if c in (1087.0, 1073.0) else c for c in p.consts]
    op = [luac.OPS[i & 63] for i in p.code]
    start = next(n for n, i in enumerate(p.code)
                 if op[n] == "LOADK" and p.consts[i >> 14] == b"BACKUPLOAD")
    call = next(n for n in range(start, len(p.code)) if op[n] == "CALL")
    p.code[call] = luac.OPS.index("JMP") | (131071 << 14)      # no system load dialog
    failed = next(n for n in range(call, len(p.code)) if op[n] == "LOADBOOL" and p.code[n] >> 23 == 0)
    p.code[failed] |= 1 << 23                                   # isloading = true whatever the load said
    cfg = {"game": [list(kv) for kv in {**UNLOCK, **cfg.get("game", {})}.items()],
           "ram": [list(kv) for kv in cfg.get("ram", {}).items()],
           **{k: cfg[k] for k in ("stage", "view") if cfg.get(k)}}
    source = b"local CFG = " + lua(cfg) + b"\n" + (HERE / "warp.lua").read_bytes()
    luac.prepend_call(p, luac.compile_source(source))
    return luac.dump(p)


def read_file(iso, path):
    with open(iso, "rb") as f:
        for name, lba, length, _ in iso9660.listing(f):
            if name.lstrip("/") == path:
                f.seek(lba * 2048)
                return f.read(length)
    raise SystemExit(f"{iso}: no {path}")


def fixed_draws(eboot):
    """The EBOOT with the random generator started from a constant: shuffles, first player and opponents repeat."""
    plain = bytearray(disc.decrypt(eboot))
    for address, old, new in SEEDS:
        at = address + 0xC0
        found = struct.unpack_from("<I", plain, at)[0]
        if found != old:
            raise SystemExit(f"EBOOT {address:#x}: {found:#010x}, not the seed code this patch replaces")
        struct.pack_into("<I", plain, at, new)
    return ebootw.sign(bytes(plain))


def hooked(d, path, prologues, cfg):
    """The build's script `path` with Lua files in front of it, each called on its own (every script has its own Lua)."""
    p = luac.load(d.read(path))
    source = b"local CFG = " + lua(cfg) + b"\n" + b"".join((HERE / f).read_bytes() for f in prologues)
    luac.prepend_call(p, luac.compile_source(source))
    return luac.dump(p)


def archive_scripts(d, scripts):
    """(new index, [(offset in the image, bytes)]) that put scripts {path: bytes} of the FINAL archive into the slot of
    the deck editor's script, which a battle never loads: nothing else in the archive moves."""
    at, room = d.entries[disc.brp.name_hash(DONOR.encode())]
    index = bytearray(d.file(BRH))
    hashes = [e[0] for e in disc.brp.index(bytes(index))]
    writes, end = [], at + room
    for path, data in scripts.items():
        if at + len(data) > end:
            raise SystemExit(f"{path}: no room left in the slot of {DONOR}")
        n = hashes.index(disc.brp.name_hash(path.encode()))
        struct.pack_into("<I", index, 8 + 4 * (len(hashes) + n), at)
        struct.pack_into("<I", index, 8 + 4 * (2 * len(hashes) + n), len(data))
        writes.append((d.base + at, data))
        at += (len(data) + 2047) // 2048 * 2048
    return bytes(index), writes


def build(base, cfg, out, eboot):
    files, writes = {TARGET: patch_menu(read_file(base, TARGET), cfg), EBOOT: eboot}, []
    d = disc.Disc(base)
    try:
        if cfg.get("decks"):
            files[THIRD_ITEM] = hooked(d, DONOR, ("hooks.lua", "decks.lua"), {"cards": cfg.get("cards")})
        if cfg.get("hooks"):
            files[BRH], writes = archive_scripts(d, {
                path: hooked(d, path, ("hooks.lua",), own) for path, own in cfg["hooks"].items()})
    finally:
        d.close()
    iso9660.patch(str(base), str(out), files)
    with open(out, "r+b") as f:
        for at, data in writes:
            f.seek(at)
            f.write(data)


def route(steps):
    lines = [s.strip() for s in steps.split(";") if s.strip()]
    return BOOT.read_text(encoding="utf-8") + "".join(s + "\n" for s in lines)


def emu(iso, out, steps, extra):
    out.mkdir(parents=True, exist_ok=True)
    (out / "route.txt").write_text(route(steps), encoding="utf-8")
    cmd = [sys.executable, "-X", "utf8", str(ROOT / "tools/skill.py"), "emu.py", str(iso), "--out", str(out),
           "--route", str(out / "route.txt"), *extra]
    r = subprocess.run(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"emu.py exit {r.returncode}: {r.stdout[-800:]} {r.stderr[-800:]}")
    return r.stdout


def thumb(png):
    from PIL import Image
    with Image.open(png) as im:
        return im.convert("L").resize(THUMB, Image.BOX).tobytes()


def scenes():
    rows = []
    for line in SCENES.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            name, cfg, steps, proof = (line.split("\t") + [""])[:4]
            rows.append([name, json.loads(cfg), steps, proof])
    return rows


class Images:
    """Debug images (1.2 GB each), one per cfg: scenes with the same cfg share it. Deleted at the end."""

    def __init__(self, base):
        self.base, self.made, self.lock = base, {}, threading.Lock()
        self.eboot = fixed_draws(read_file(base, EBOOT))

    def __enter__(self):
        return self

    def get(self, cfg):
        key = hashlib.sha1(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:10]
        with self.lock:
            if key not in self.made:
                WORK.mkdir(parents=True, exist_ok=True)
                iso = WORK / f"debug-{key}.iso"
                build(self.base, cfg, iso, self.eboot)
                self.made[key] = iso
            return self.made[key]

    def __exit__(self, *_):
        for iso in self.made.values():
            iso.unlink(missing_ok=True)


def run_scene(images, name, cfg, steps, extra):
    return emu(images.get(cfg), WORK / name, steps, ["--stall", "30", "--timeout", "150", *extra])


def cmd_run(a):
    rows = {r[0]: r for r in scenes()}

    def one(name):
        row = rows.get(name)
        cfg = json.loads(a.cfg) if a.cfg else row[1] if row else {}
        steps = a.steps if a.steps is not None else row[2]
        if a.more:
            steps += ";" + a.more
        return run_scene(images, name, cfg, steps, ["--shot-every", str(a.every), "--sheet"])

    bad = 0
    with Images(a.base) as images, concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        for job in concurrent.futures.as_completed({pool.submit(one, name): name for name in a.scene}):
            try:
                print(job.result(), flush=True)
            except RuntimeError as e:        # the other scenes still run
                bad += 1
                print("FAIL", e, flush=True)
    return bool(bad)


def cmd_regen(a):
    rows = scenes()
    want = [r for r in rows if not a.scene or r[0] in a.scene]
    states = ROOT / "work/states"
    states.mkdir(parents=True, exist_ok=True)

    def one(row):
        name, cfg, steps, proof = row
        try:
            state = states / f"{name}.ppst"
            state.unlink(missing_ok=True)
            run_scene(images, name, cfg, steps, ["--state-out", str(state)])
            got = thumb(WORK / name / "final.png")
            if a.update:
                row[3] = got.hex()
                return name, None if state.is_file() else "no savestate"
            if not proof:
                return name, "no proof recorded (--update)"
            diff = sum(abs(x - y) for x, y in zip(got, bytes.fromhex(proof))) / len(got)
            if diff > THUMB_LIMIT:
                return name, f"wrong screen (difference {diff:.0f}): {WORK / name / 'final.png'}"
            return name, None if state.is_file() else "no savestate"
        except Exception as e:  # one broken scene must not hide the others
            return name, str(e)

    def twice(row):
        """Loading is asynchronous, so a press can fall into a late load: one retry."""
        result = one(row)
        return one(row) if result[1] and not a.update else result

    bad = 0
    with Images(a.base) as images, concurrent.futures.ThreadPoolExecutor(a.jobs) as pool:
        for name, error in pool.map(twice, want):
            print(f"{'FAIL' if error else 'ok  '} {name}" + (f": {error}" if error else ""), flush=True)
            bad += bool(error)
    if a.update:
        head = [x for x in SCENES.read_text(encoding="utf-8").splitlines() if x.startswith("#")]
        body = ["\t".join((n, json.dumps(c, separators=(",", ":")), s, p)) for n, c, s, p in rows]
        SCENES.write_text("\n".join(head + body) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(want) - bad}/{len(want)} scenes reached from a cold boot")
    return 1 if bad or not want else 0


def cmd_view(a):
    """Each argument is one page: a message id (all three lines) or literal text (\\n splits lines)."""
    pages = []
    for s in a.text:
        if s.isdigit():
            pages.append([[int(s), n] for n in (1, 2, 3)])
        else:
            pages.append([{"s": line} for line in s.replace("\\n", "\n").split("\n")[:3]])
    steps = "10 start;400 -;" + ";".join(["60 -;10 circle"] * len(pages)) + ";60 -"
    with Images(a.base) as images:
        print(run_scene(images, "view", {"view": pages}, steps, ["--shot-every", "20", "--sheet"]))


def main():
    global WORK
    ap =argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base", type=Path, default=ROOT / "build/wsp2_en.iso")
    ap.add_argument("--work", type=Path, default=WORK, help="output folder: another one per build, to run side by side")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="one or more scenes of scenes.tsv, or a new one with --cfg and --steps")
    r.add_argument("scene", nargs="+")
    r.add_argument("--jobs", type=int, default=4)
    r.add_argument("--cfg")
    r.add_argument("--steps")
    r.add_argument("--more", help="steps appended to the scene's own")
    r.add_argument("--every", type=int, default=150)
    g = sub.add_parser("regen")
    g.add_argument("scene", nargs="*")
    g.add_argument("--jobs", type=int, default=3)
    g.add_argument("--update", action="store_true", help="record the proof thumbnails (look at the shots first)")
    v = sub.add_parser("view")
    v.add_argument("text", nargs="+")
    a = ap.parse_args()
    WORK = a.work.resolve()
    return {"run": cmd_run, "regen": cmd_regen, "view": cmd_view}[a.cmd](a) or 0


if __name__ == "__main__":
    sys.exit(main())
