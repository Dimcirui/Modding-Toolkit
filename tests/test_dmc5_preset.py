"""assets/presets/{bone,import}/dmc5.json -- one DMC5 preset, the game's own names.

The two DMC5 presets were merged into one carrying only the names DMC5's rigs use
(Hip / L_UpperArm / Head ...).  The numbered set the old dmc5.json held (Waist_00 /
L_Arm_01 / Head_00, MH Rise's naming) matched no DMC5 rig and is gone.  A port
renames to ``main[0]``, so every name has to be one the shipped reference rigs have.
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
        # one name per entry, and every name (main and aux) real on some rig
        assert all(len(e["main"]) == 1 for e in maps.values())
        assert maps["head"]["main"] == ["Head"], maps["head"]
        every = {n for e in maps.values() for k in ("main", "aux") for n in e.get(k) or []}
        assert every <= set().union(*rigs.values()), sorted(every - set().union(*rigs.values()))
        assert not os.path.exists(os.path.join(ROOT, "assets", "presets", kind, "dmc5_alt.json"))
        print(f"  {kind}/dmc5.json            OK -> 51 entries, every name real on {len(rigs)} rigs")

    # the DMC5 face-triangulation toggle finds the head through this preset
    prep = _harness.load_standalone("export_prep", "core/export_prep.py")
    assert prep.head_bone_names("dmc5") == {"Head"}, prep.head_bone_names("dmc5")
    print("  export_prep head bones      OK -> dmc5: Head")
    print("PASS")


if __name__ == "__main__":
    run()
