"""core/mdf_generator_base.re_name_map: one RE material name per Blender material.

2026-12-17: an MMD model with materials ``04coat_skirts`` and ``04coat_skirts+``
got the same slug for both, so the MDF held two materials of one name and RE Mesh
Editor refused to export it (quick make crashed in background on the error popup).
"""

import ast
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load():
    """The three pure functions, without importing the bpy-heavy module."""
    path = os.path.join(ROOT, "core", "mdf_generator_base.py")
    src = open(path, encoding="utf-8").read()
    tree = ast.parse(src)
    want = {"_slugify", "_strip_blender_suffix", "re_name_map"}
    ns = {"re": re}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in want:
            exec(compile(ast.Module([node], []), path, "exec"), ns)
    return ns["re_name_map"]


def run():
    m = _load()

    got = m(["04coat_skirts", "04coat_skirts+", "02body_skin"])
    assert got == {"04coat_skirts": "04coat_skirts", "04coat_skirts+": "04coat_skirts_1",
                   "02body_skin": "02body_skin"}, got
    print("  slug collision               OK -> second gets _1")

    got = m(["Body", "Body.001", "Body.002"])
    assert set(got.values()) == {"Body"}, got
    print("  .001 duplicates              OK -> share one name")

    # a numbered name must not land on an existing slug
    got = m(["a+", "a", "a_1"])
    assert sorted(got.values()) == ["a", "a_1", "a_2"], got
    assert got["a_1"] == "a_1", got
    print("  no landing on a real name    OK")

    # mixed: duplicates of each colliding base stay together
    got = m(["x", "x.001", "x+", "x+.001"])
    assert got["x"] == got["x.001"] == "x" and got["x+"] == got["x+.001"] == "x_1", got
    print("  duplicates within a clash    OK")

    # deterministic regardless of input order
    assert m(["b+", "b"]) == m(["b", "b+"])
    print("  order independent            OK")
    print("PASS")


if __name__ == "__main__":
    run()
