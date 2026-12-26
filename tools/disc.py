"""disc.py: read the files of the original image: loose files, FINAL entries by path, the plain EBOOT."""
import gzip
import tempfile
from pathlib import Path

import brp
import iso9660

ISO = Path(__file__).resolve().parents[1] / "rom" / "wsp2.iso"
FILES = "PSP_GAME/USRDIR/FILES/"
EBOOT = "PSP_GAME/SYSDIR/EBOOT.BIN"
SFO = "PSP_GAME/PARAM.SFO"


def plain(data):
    return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data


class Disc:
    def __init__(self, iso=ISO):
        self.f = open(iso, "rb")
        self.files = {p.lstrip("/"): (sector * 2048, size) for p, sector, size, _ in iso9660.listing(self.f)}
        self.base = self.files[FILES + "__FINAL.BRP"][0]
        self.entries = {h: (off, size) for h, off, size, _ in brp.index(self.file(FILES + "_FINAL.BRH"))}

    def close(self):
        self.f.close()

    def _at(self, off, size):
        self.f.seek(off)
        return self.f.read(size)

    def file(self, path):
        return self._at(*self.files[path])

    def loose(self):
        """Paths (under FILES/) of the files outside the archives."""
        return [p[len(FILES):] for p in self.files
                if p.startswith(FILES) and not p.endswith((".BRP", ".BRH"))]

    def entry(self, h):
        off, size = self.entries[h]
        return plain(self._at(self.base + off, size))

    def read(self, path):
        """A loose file of that name, else the FINAL entry; gzip unpacked. None when neither exists."""
        if FILES + path in self.files:
            return plain(self.file(FILES + path))
        h = brp.name_hash(path.encode("ascii"))
        return self.entry(h) if h in self.entries else None

    def eboot(self):
        """The plain ELF of the encrypted EBOOT."""
        return decrypt(self.file(EBOOT))


def decrypt(data):
    import pyeboot
    with tempfile.TemporaryDirectory() as tmp:
        enc, plain_path = Path(tmp) / "EBOOT.BIN", Path(tmp) / "eboot.elf"
        enc.write_bytes(data)
        pyeboot.decrypt(str(enc), str(plain_path))
        return plain_path.read_bytes()
