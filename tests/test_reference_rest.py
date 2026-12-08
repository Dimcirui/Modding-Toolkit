"""Phase 5 step 6b: every bundled reference FBX has a rest table
(``<stem>.rest.json``) that core.ref_skeleton.build_from_rest rebuilds it from.

The Blender half -- the rebuild equals the import value for value -- is checked by
tests/blender_dump_reference_bones.py each time it writes the tables.  This pins
what needs no Blender:

- every .fbx has a rest table of the current format, naming that .fbx;
- its bones are the bone table's (.bones.json), same names, same parents, parents
  listed before children, so the two files cannot drift apart unnoticed;
- every recorded bone has the edit fields and flags the rebuild sets, and every
  posed bone the channels it sets.
"""

import json
import os

import _harness


def main():
    _harness.setup(version=(4, 3, 0))
    rs = _harness.load_standalone("ref_skeleton", "core/ref_skeleton.py")
    root = os.path.join(_harness.ROOT, "assets", "reference_skeletons")
    n = 0
    for game in sorted(os.listdir(root)):
        for fbx in sorted(f for f in os.listdir(os.path.join(root, game)) if f.endswith(".fbx")):
            data = rs.load_rest(game, fbx)
            assert data is not None, (game, fbx)
            assert data["source"] == fbx, (game, fbx, data["source"])
            stem = os.path.splitext(fbx)[0]
            with open(os.path.join(root, game, stem + ".bones.json"), encoding="utf-8") as f:
                table = {name: parent for name, parent, _h in json.load(f)["bones"]}
            seen = set()
            for b in data["bones"]:
                assert table.get(b["name"], None) == b["parent"], (game, fbx, b["name"])
                assert not b["parent"] or b["parent"] in seen, (game, fbx, b["name"])
                seen.add(b["name"])
                for k in ("head", "tail", "roll") + rs.REST_BONE_FLAGS:
                    assert k in b, (game, fbx, b["name"], k)
            assert seen == set(table), (game, fbx, sorted(set(table) ^ seen)[:5])
            for name, pose in data["pose"].items():
                assert name in seen and all(k in pose for k in rs.REST_POSE_CHANNELS), name
            ob = data["object"]
            assert all(k in ob for k in ("name", "data_name", "rotation_mode", "location",
                                         "rotation_euler", "rotation_quaternion",
                                         "rotation_axis_angle", "scale")), (game, fbx)
            n += 1
    assert rs.load_rest("re4", "nobody.fbx") is None
    print(f"  {n} rest tables match their bone tables")
    print("PASS")


if __name__ == "__main__":
    main()
