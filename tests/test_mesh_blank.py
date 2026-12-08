"""core/mesh_blank.py: blank .mesh detection before import.

What this pins:
- the header rule on the boundary cases measured on real mods: a one-triangle
  blank, a one-face-per-material blank (RE4 cha002_01: 37 materials, 114
  indices), the thinnest real mesh (DMC5 wp01_009_03, a 1.8 m line 0.1 mm across),
  an unreadable box (NaN) falling back to the triangle rule;
- a file the addon ships as a blank is BLANK by its bytes alone, with no header
  reader -- every shipped blank of every game;
- without a reader and without a byte match the answer is UNKNOWN, which callers
  treat as real.
"""

import math
import os

import _harness

ROOT = _harness.ROOT


def main():
    mb = _harness.load_standalone("mesh_blank", "core/mesh_blank.py")
    c = mb.classify_facts

    # Header boxes.
    assert c({"extent": 0.0, "verts": 3, "indices": 4}) == mb.BLANK
    assert c({"extent": 0.0, "verts": 114, "indices": 114}) == mb.BLANK  # RE4 cha002_01
    assert c({"extent": 1.8, "verts": 27, "indices": 48}) == mb.REAL     # DMC5 wp01_009_03
    assert c({"extent": 0.0009, "verts": 9, "indices": 12}) == mb.BLANK
    assert c({"extent": 0.001, "verts": 9, "indices": 12}) == mb.REAL
    # No usable box: the one-triangle rule.
    assert c({"extent": None, "verts": 3, "indices": 6}) == mb.BLANK
    assert c({"extent": math.nan, "verts": 4, "indices": 6}) == mb.BLANK
    assert c({"extent": math.nan, "verts": 114, "indices": 114}) == mb.REAL
    assert c({"extent": None, "verts": None, "indices": None}) == mb.UNKNOWN
    assert c(None) == mb.UNKNOWN

    # Every shipped blank mesh is recognised by its bytes, no reader needed.
    class NoReader:
        pass
    blank_root = os.path.join(ROOT, "assets", "blank_files")
    n = 0
    for game in sorted(os.listdir(blank_root)):
        md5s = mb.shipped_blank_md5s(game)
        for dirpath, _dirs, files in os.walk(os.path.join(blank_root, game)):
            for name in files:
                if ".mesh" not in name.lower():
                    continue
                path = os.path.join(dirpath, name)
                got = mb.classify_file(path, md5s, module=NoReader())
                assert got == mb.BLANK, (path, got)
                n += 1
    assert n > 40, n

    # Not a shipped blank, no reader: UNKNOWN, never BLANK.
    me = os.path.join(ROOT, "core", "mesh_blank.py")
    assert mb.classify_file(me, mb.shipped_blank_md5s("re4"), module=NoReader()) == mb.UNKNOWN
    assert mb.read_header_facts(me + ".221108797", module=NoReader()) is None

    print(f"test_mesh_blank: OK ({n} shipped blanks)")


if __name__ == "__main__":
    main()
