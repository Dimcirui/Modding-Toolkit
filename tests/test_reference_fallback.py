"""Phase 5 step 3e: a reference skeleton whose FBX is missing falls back to the
generated stand-in (core/ref_skeleton.py).  The Blender half -- the stand-in
armature matches the imported FBX after the port's T-pose (0.001 mm, 0 degrees on
all 13 references) and the T-pose leaves it untouched -- was checked in Blender
on 2026-12-07; this pins the parts that need no Blender:

- every bundled reference with a spec can be generated, MHWI's and ONI's face
  skeleton cannot;
- the stand-in's bones are build_skeleton's with that character's own proportions;
- the reference list offers a reference even when only its stand-in exists.
"""

import os

import _harness


def main():
    _harness.setup(version=(4, 3, 0))
    rs = _harness.load_standalone("ref_skeleton", "core/ref_skeleton.py")
    sb = _harness.load_standalone("skeleton_build", "core/skeleton_build.py")
    total = 0
    for sub, code in rs._SPEC_GAME.items():
        fbx = sorted(f for f in os.listdir(rs.get_reference_skeleton_dir(sub)) if f.endswith(".fbx"))
        assert rs._generated_references(sub) == fbx, (sub, fbx)
        for f in fbx:
            bones = rs.built_reference_bones(sub, f)
            ref = sb.build_skeleton(code, f, sb.reference_proportions(code, f)).bones
            assert [b.name for b in bones] == [b.name for b in ref], (sub, f)
            total += 1
        items = [i[0] for i in rs.get_reference_skeleton_items(sub)]
        assert items == fbx, (sub, items)
    assert rs.built_reference_bones("mhwi", "f_face000.fbx") is None
    assert rs.built_reference_bones("oni_face", "musashi_face.fbx") is None
    assert rs.built_reference_bones("re4", "nobody.fbx") is None
    # with the FBX gone the list still offers the reference
    orig = rs.get_reference_skeleton_dir
    rs.get_reference_skeleton_dir = lambda g: os.path.join(orig(g), "__missing__")
    try:
        assert [i[0] for i in rs.get_reference_skeleton_items("re4")] == \
            ["ada.fbx", "ashley.fbx", "leon.fbx"]
        assert [i[0] for i in rs.get_reference_skeleton_items("mhwi")] == ["NONE"]
    finally:
        rs.get_reference_skeleton_dir = orig
    print(f"  reference fallback           OK -> {total} references can be generated")
    print("test_reference_fallback: PASS")


if __name__ == "__main__":
    main()
