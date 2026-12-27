"""drawlog.py: which texts of script/ the game gives to its text boxes, caught by a breakpoint in the emulator.

Every text is turned from cp932 into UTF-16 by one function of the EBOOT when a box gets it (docs/re/text.md §Text objects).
Run stops there and keeps the string; the image and the game's timing stay as they are.

    run = Run(emulator, iso, folder)     # psp.Run of the skill; run.take() = the strings drawn since the last take()
    log = Drawlog()                      # the English of script/ as the build stores it
    ids, japanese = log.read(run.take())

A short text ("OK") must fill a line of its box; a long one may stand between others. `japanese` holds the strings with kana
or kanji in them. write_strings() and log lines "TEXT <hex>" are the input of the skill's textcover.py.
"""
import re
import sys
import threading
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import codec  # noqa: E402
import insert  # noqa: E402
from skill import SKILL  # noqa: E402

sys.path.append(SKILL + "/scripts")
import psp  # noqa: E402

CONVERT = 0x08835D5C     # (a0 = cp932 string, a1 = where its UTF-16 goes); its one caller builds the text object
LONGEST = 2048
PATIENCE = 300           # seconds for one answer of the emulator: it runs at idle priority on a shared machine
LOG_PART = 1 << 24       # bytes of the emulator's log read every second
ICONS = "".join(bytes((0xEA, b)).decode("cp932") for b in range(0x40, 0x9F) if b != 0x7F)
COLORS = "鹽鸛"
EDGE = f"[\n{COLORS}{ICONS}]"
SHORT = 12
JAPANESE = re.compile("[\u3041-\u3096\u30a1-\u30fa\u4e00-\u9fff]")


class Run(psp.Run):
    def __init__(self, *args, **more):
        self.drawn, self.crash, self.over = [], "", threading.Event()       # first: a failed start calls close()
        super().__init__(*args, **more)
        threading.Thread(target=self.watch, args=(Path(args[2]) / "ppsspp.log",), daemon=True).start()
        self.ws.s.settimeout(PATIENCE)
        self.ws.call("cpu.breakpoint.add", address=CONVERT, enabled=True, log=False)

    def watch(self, log):
        """A crashed game runs on: it never answers again and fills the disk with its log. End it, and keep the line."""
        at, rest = 0, b""
        while not self.over.wait(1):
            if not log.is_file():
                continue
            with open(log, "rb") as f:
                f.seek(at)
                new = f.read(LOG_PART)
            at += len(new)
            hit = re.search(rb"[^\n]*SIGSEGV[^\n]*", rest + new)
            if hit:
                self.crash = hit[0].decode("utf-8", "replace").strip()
                self.p.kill()
                return
            rest = new[-200:]

    def close(self):
        self.over.set()
        super().close()

    def wait_stop(self, target):
        super().wait_stop(target)
        if self.ws.call("cpu.status")["pc"] == CONVERT:
            at = self.ws.call("cpu.getReg", name="a0")["uintValue"]
            self.drawn.append(self.ws.mem(at, LONGEST).split(b"\0")[0])

    def take(self):
        out, self.drawn = self.drawn, []
        return out


def number(id_):
    return zlib.crc32(id_.encode())


def lines(raw):
    """A cp932 string as its box shows it: § and \\n break lines."""
    return raw.decode("cp932", "replace").replace("§", "\n").replace("\\n", "\n")


def shown(text):
    """A text of script/ the same way."""
    return lines(codec.encode(text))


class Drawlog:
    def __init__(self):
        docs = insert.load()
        self.texts = {i: shown(t).strip("\n") for i, t in insert.english(docs).items()}
        self.by_text = {}
        for i, t in self.texts.items():
            self.by_text.setdefault(t, []).append(i)
        self.patterns = {}

    def pattern(self, text):
        if text not in self.patterns:
            left, right = (EDGE, EDGE) if len(text) < SHORT else (f"(?:{EDGE}| )", f"(?:{EDGE}| )")
            # a value may follow a label ("Turn 3"), amounts may stand around it ("Prize money 50000 ..."), a prefix ("Temp: ")
            # before a name, an indent before an option; key hints stand in a row: icon, name, icon, name
            left = "" if text[0] in ICONS else f"(?:^\u3000?|: |[0-9] |(?<={left}))"
            right = "" if text[-1] == " " else f"(?:$| ?[0-9]+(?:$| )|(?={right}))"
            self.patterns[text] = re.compile(f"{left}{re.escape(text)}{right}", re.M)
        return self.patterns[text]

    def read(self, drawn):
        found = {lines(raw) for raw in drawn}
        blob = "\0".join(found)

        def there(text):
            return text in blob and any(self.pattern(text).search(t) for t in found if text in t)

        ids = set()
        for text, owners in self.by_text.items():
            parts = [p for p in text.split("＃") if p]      # a dialog's lines go to a box each
            if parts and all(map(there, parts)):
                ids.update(owners)
        return ids, sorted(t for t in found if is_japanese(t))


def is_japanese(text):
    return bool(JAPANESE.search("".join(c for c in text if c not in ICONS + COLORS)))


def write_strings(path, texts):
    Path(path).write_text("".join(f"{i}\t{number(i):x}\n" for i in texts), encoding="utf-8", newline="\n")
