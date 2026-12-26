import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import brp  # noqa: E402
import unpack  # noqa: E402


class Names(unittest.TestCase):
    def test_paths_that_leave_the_folder_are_dropped(self):
        paths = [b"../x.bin", b"/abs.bin", b"a/../b.bin", b"a//b.bin", b"LUA/OK.LUA"]
        names = unpack.name_index({brp.name_hash(p) for p in paths}, [b"\0".join(paths)])
        self.assertEqual(list(names.values()), ["LUA/OK.LUA"])


if __name__ == "__main__":
    unittest.main()
