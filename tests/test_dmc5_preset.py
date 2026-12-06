"""assets/presets/{bone,import}/dmc5.json -- one DMC5 preset, real names first.

The two DMC5 presets (dmc5.json with numbered L_Arm_00 / L_Finger_03 / Head_00 names,
dmc5_alt.json with the names the game's rigs carry) were merged into one.  Order
matters: a port renames to ``main[0]``, so the first name of every entry has to be one
the shipped DMC5 reference rigs actually have; the numbered names follow as fallbacks
for source detection.
"""

import glob
import json
import os

import _harness

ROOT = _harness.ROOT


def _load(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return json.load(f)


def run():
    rigs = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "assets", "reference_skeletons", "dmc5", "*.bones.json"))):
        rigs[os.path.basename(path)] = {b[0] for b in _load(path)["bones"]}
    assert len(rigs) == 4, sorted(rigs)

    for kind, ptype in (("bone", "Y_PRESET"), ("import", "X_PRESET")):
        data = _load(f"assets/presets/{kind}/dmc5.json")
        info = data["preset_info"]
        assert info["game_code"] == "DMC5" and info["type"] == ptype, info
        maps = data["mappings"]
        assert len(maps) == 51, len(maps)
        for rig, names in rigs.items():
            missing = [k for k, e in maps.items() if e["main"][0] not in names]
            assert not missing, f"{kind}/{rig}: main[0] not in the rig for {missing}"
        # every entry keeps the old numbered name as a later fallback
        assert all(len(e["main"]) == 2 for e in maps.values())
        assert maps["head"]["main"] == ["Head", "Head_00"], maps["head"]
        fallback = {e["main"][1] for e in maps.values()}
        assert not any(fallback & names for names in rigs.values()), "a fallback name is real"
        assert not os.path.exists(os.path.join(ROOT, "assets", "presets", kind, "dmc5_alt.json"))
        print(f"  {kind}/dmc5.json            OK -> 51 entries, main[0] real on {len(rigs)} rigs")

    # the DMC5 face-triangulation toggle finds the head through this preset
    prep = _harness.load_standalone("export_prep", "core/export_prep.py")
    assert prep.head_bone_names("dmc5") == {"Head", "Head_00"}, prep.head_bone_names("dmc5")
    print("  export_prep head bones      OK -> dmc5: Head, Head_00")
    print("PASS")


if __name__ == "__main__":
    run()
