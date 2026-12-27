"""regzip: the member unpacks to the new data, and the unchanged parts are still the original's bytes."""
import gzip
import random
import sys
import zlib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import regzip  # noqa: E402


def sample(n=200000):
    r = random.Random(5)
    words = [bytes(r.randrange(256) for _ in range(r.randrange(2, 9))) for _ in range(3000)]
    out = bytearray()
    while len(out) < n:
        out += r.choice(words)
    return bytes(out[:n])


def stored(data, level=9, strategy=zlib.Z_DEFAULT_STRATEGY):
    z = zlib.compressobj(level, zlib.DEFLATED, -15, 8, strategy)
    return b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x04\x00" + z.compress(data) + z.flush() + \
        zlib.crc32(data).to_bytes(4, "little") + len(data).to_bytes(4, "little")


def edit(data):
    new = bytearray(data)
    for at in (0, 40000, 40500, 120000, len(new) - 60):
        new[at:at + 60] = bytes(range(60))
    return bytes(new)


@pytest.mark.parametrize("level,strategy", [(9, zlib.Z_DEFAULT_STRATEGY), (1, zlib.Z_DEFAULT_STRATEGY),
                                            (0, zlib.Z_DEFAULT_STRATEGY), (9, zlib.Z_FIXED)])
def test_unpacks_and_keeps_the_original_bytes(level, strategy):
    old = sample()
    new = edit(old)
    member = stored(old, level, strategy)
    got = regzip.pack(member, new)
    assert gzip.decompress(got) == new
    empty = [b for b in regzip.parse(got[10:-8])[0] if b.raw and not b.raw[2]]
    assert not empty        # the game's inflater never ends on one: the build crashed at boot
    seen = {member[i:i + 32] for i in range(len(member) - 31)}
    kept = sum(got[i:i + 32] in seen for i in range(0, len(got) - 31, 32)) / (len(got) // 32)
    assert kept > 0.9


def test_no_edit_and_another_length():
    old = sample(5000)
    member = stored(old)
    assert regzip.pack(member, old) == member
    assert gzip.decompress(regzip.pack(member, old + b"x")) == old + b"x"
