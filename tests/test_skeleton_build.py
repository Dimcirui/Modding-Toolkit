"""core/skeleton_build.py (phase 5 step 3c): generate an RE Engine game's skeleton
from its spec.  Nothing in the addon calls it yet.

What this pins:
- every bundled reference rebuilds from its own proportions exactly: every bone
  it has at its T-pose head (< 0.001 mm) with its T-pose rotation;
- a build has every bone of the structure's ``parents``, parents first, each with
  the structure's parent;
- with no proportions the anchors sit on the generic skeleton and the root on the
  floor (MHRS's root is at the character's centre by design, ONI's toes sit 5 cm
  under its floor);
- the one bone no reference has (MHWS UpperArmTwist_HJ_00) is placed at its twist t.
"""

import math

import _harness

GAMES = ("MHWS", "RE4", "RE9", "ONI", "DMC5", "MHRS")


def main():
    _harness.setup(version=(4, 3, 0))
    ss = _harness.load_standalone("skeleton_spec", "core/skeleton_spec.py")
    sb = _harness.load_standalone("skeleton_build", "core/skeleton_build.py")
    rebuilt = 0
    for code in GAMES:
        parents = ss.structure(code)["parents"]
        tab = sb.tpose_table(code)
        assert tab, code
        for f, ref in tab.items():
            b = sb.build_skeleton(code, f, sb.reference_proportions(code, f))
            assert [x.name for x in b.bones] == list(parents), (code, f)
            seen = set()
            for x in b.bones:
                assert x.parent == parents[x.name], (code, x.name)
                assert not x.parent or x.parent in seen, (code, x.name)
                seen.add(x.name)
                if x.name in ref:
                    assert math.dist(x.head, ref[x.name][0]) < 1e-6, (code, f, x.name)
                    assert [list(r) for r in x.rotation] == ref[x.name][1], (code, f, x.name)
                    rebuilt += 1
        g = sb.build_skeleton(code)
        joints = ss.generic()["joints"]
        for x in g.bones:
            if x.name in g.anchors:
                assert math.dist(x.head, joints[g.anchors[x.name]]) < 1e-9, (code, x.name)
        root = g.bones[0]
        assert not root.parent
        if code == "MHRS":
            assert abs(root.head[2] - joints["pelvis"][2]) < 0.05, root.head
        else:
            assert abs(root.head[2]) < 0.08, (code, root.head)
    tw = [x for x in sb.build_skeleton("MHWS").bones if x.name == "L_UpperArmTwist_HJ_00"]
    assert tw and tw[0].source == "twist_t"
    print(f"  skeleton build               OK -> {rebuilt} reference bones rebuilt exactly")
    print("test_skeleton_build: PASS")


if __name__ == "__main__":
    main()
