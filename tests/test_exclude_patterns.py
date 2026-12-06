"""Preset ``exclude``: literal names plus ``*`` wildcards.

MMD control handles follow naming conventions (X操作 / X調整 / X親 / XＩＫ) whose X
differs per model, so MMD.json lists them as wildcards.  Checked here: the loader
splits the two kinds, wildcards are case-sensitive and do not reinterpret ``[`` in
literal entries, and the shipped MMD.json keeps every deform / physics bone that real
models carry out of the excluded set.
"""
import json
import os
import tempfile

import _harness


def run():
    _harness.setup(version=(4, 3, 0))
    bm = _harness.load_standalone("bone_mapper", "core/bone_mapper.py")

    # --- loader semantics -----------------------------------------------------
    tmp = tempfile.mkdtemp()
    os.makedirs(os.path.join(tmp, "assets", "presets", "import"))
    path = os.path.join(tmp, "assets", "presets", "import", "t.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"preset_info": {"name": "t"}, "mappings": {},
                   "exclude": ["全ての親", "a[1]", "*操作", "*操作.L", "*IK"]}, f,
                  ensure_ascii=False)
    m = bm.BoneMapManager()
    m.get_preset_path = lambda fn, is_x=False: path
    assert m.load_preset("t.json", True)
    assert m.exclude_bones == {"全ての親", "a[1]"}, m.exclude_bones
    assert set(m.exclude_patterns) == {"*操作", "*操作.L", "*IK"}

    names = ["全ての親", "a[1]", "a1", "首リボン操作", "耳操作.L", "耳操作.R",
             "操作中心", "足IK", "足ik", "SPIKE", "頭"]
    hit = m.exclude_matches(names)
    assert hit == {"全ての親", "a[1]", "首リボン操作", "耳操作.L", "足IK"}, hit

    # --- shipped MMD.json -----------------------------------------------------
    mmd = bm.BoneMapManager()
    assert mmd.load_preset("MMD.json", True)
    controls = ["全ての親", "センター", "グルーブ", "操作中心", "足IK親.L", "足ＩＫ.R",
                "つま先ＩＫ.L", "耳操作.L", "耳操作.R", "首リボン操作", "耳親.L",
                "調整ボーン親", "センター調整", "足ＩＫ調整.L", "胸親.R", "wing親.L",
                "髪IK", "ネクタイＩＫ"]
    keep = ["下半身", "上半身", "上半身2", "上半身3", "首", "頭", "親指０.L", "親指１.R",
            "胸.L", "耳1.L", "耳2.R", "首リボンA_1.L", "スカートA_1", "しっぽ1",
            "小翼1親1", "大翼輔親3", "SPIKE_01", "腰キャンセル.L"]
    hit = mmd.exclude_matches(controls + keep)
    assert hit == set(controls), sorted(set(controls) ^ hit)

    # 上半身3 is a weighted spine bone, now spine_03 -- not physics, not excluded
    assert "上半身3" in mmd.mapping_data["spine_03"]["main"]
    print("exclude patterns: OK")


if __name__ == "__main__":
    run()
