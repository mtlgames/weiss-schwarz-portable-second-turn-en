"""eboot.py: the text of the plain EBOOT ELF: NUL-terminated strings, the card database, the effect text table.

Layout (docs/re/text.md). The EBOOT is a relocatable PSP ELF; its R_MIPS_32 relocations mark every pointer word, so
the tables are found by following them. Addresses here are link addresses (file offset = address + 0xC0 in the first
segment)."""
import re
import struct

import codec

TEXT = (0x109940, 0x13EF40)       # every string of text sits in this range of .rodata
EFFECTS = (0x160BE8, 0x162054)    # pointer table of the pieces card effect text is composed from
CARD_ID = re.compile(rb"[A-Z]{2}_[0-9A-Z]+_[0-9A-Z]+")
CARD_NO = re.compile(rb"[A-Z]{2}/")
# Pointer words of one card record: id, number, name, rarity, type, color, trait, trait, flavor (then 6 data words)
CARD_FIELDS = {2: "card.name", 6: "card.trait", 7: "card.trait", 8: "card.flavor"}

# Strings in the text range that are not text the player reads. address: reason
DATA = {
    0x109B8C: "a pointer table that decodes as one kanji",
    0x109B90: "a pointer table that decodes as one kanji",
    0x109BA4: "a pointer table that decodes as one kanji",
    0x109C70: "a table that decodes as one kanji",
    0x109CE4: "a pointer table that decodes as one kanji",
    0x109DD0: "line-break rule table (closing characters)",
    0x109DE8: "line-break rule table (opening characters)",
}
NAME_TAG = re.compile(r"<[^<>]*>")   # placeholders the scripts carry, replaced with the player's names at run time


class Elf:
    def __init__(self, data):
        self.data = data
        phoff, shoff = struct.unpack_from("<II", data, 28)
        phsize, phnum, shsize, shnum = struct.unpack_from("<4H", data, 42)
        heads = [struct.unpack_from("<8I", data, phoff + i * phsize) for i in range(phnum)]
        self.segments = [(h[1], h[2], h[4]) for h in heads if h[0] == 1]     # offset, address, file size
        self.words = {}                                                      # pointer word address -> target address
        for i in range(shnum):
            sh = struct.unpack_from("<10I", data, shoff + i * shsize)
            if sh[1] != 0x700000A0:
                continue
            for k in range(sh[5] // 8):
                off, info = struct.unpack_from("<II", data, sh[4] + 8 * k)
                if info & 0xFF == 2:                                         # R_MIPS_32
                    at = self.segments[(info >> 8) & 0xFF][1] + off
                    base = self.segments[(info >> 16) & 0xFF][1]
                    self.words[at] = struct.unpack_from("<I", data, self.offset(at))[0] + base

    def offset(self, address):
        for off, start, size in self.segments:
            if start <= address < start + size:
                return address - start + off
        raise ValueError(f"address {address:#x} is in no segment")

    def raw(self, address):
        off = self.offset(address)
        return self.data[off:self.data.index(b"\0", off)]

    def slot(self, address):
        """Bytes a replacement may take in place: the string and the zeros after it, less the terminator."""
        off = self.offset(address)
        end = self.data.index(b"\0", off)
        while end < len(self.data) and not self.data[end]:
            end += 1
        return end - off - 1


def clean(text):
    return all(c.isprintable() or c in "\n\r\t　" for c in text) and not re.search("[｡-ﾟ]", text)


def read(elf, address):
    """The text of the string at address, or None when the bytes are no text."""
    try:
        text = codec.decode(elf.raw(address))
    except (ValueError, UnicodeError):
        return None
    return text if clean(text) else None


def strings(elf):
    """{address: text} of every Japanese string in the text range that the player can read."""
    start, end = TEXT
    base = elf.offset(start)
    targets = sorted({t for t in elf.words.values() if start <= t < end})
    found = {}
    for m in re.finditer(rb"[^\0]+", elf.data[base:base + end - start]):
        at = start + m.start()
        cuts = [at]
        if read(elf, at) is None:       # bytes of a table in front of a string: start at the pointers into the run
            cuts = [t for t in targets if at <= t < start + m.end()]
        for a in cuts:
            text = read(elf, a)
            if text is not None and codec.japanese(text) and a not in DATA and not NAME_TAG.fullmatch(text):
                found[a] = text
    return found


def cards(elf):
    """[(card id, {field index: string address})] in table order."""
    out = []
    for at, target in sorted(elf.words.items()):
        nxt = elf.words.get(at + 4)
        if nxt is None or not (TEXT[0] <= target < TEXT[1] and TEXT[0] <= nxt < TEXT[1]):
            continue
        if CARD_ID.fullmatch(elf.raw(target)) and CARD_NO.match(elf.raw(nxt)):
            out.append((elf.raw(target).decode("ascii"),
                        {k: elf.words[at + 4 * k] for k in CARD_FIELDS if at + 4 * k in elf.words}))
    return out


def effects(elf):
    """Addresses of the strings the effect table points at."""
    return {t for at, t in elf.words.items() if EFFECTS[0] <= at < EFFECTS[1]}
