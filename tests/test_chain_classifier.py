"""GUESS mode: chain_classifier's types and physics_presets.json agree, and names land
on the part chain-skill 06 / 08 has a starting value for.

Checked here: every type the rules or the fallbacks can return has a preset and every
preset is reachable; the four dampings are equal unless the preset sets Min Damping
on purpose; the fields chain-skill fixes (Spring Limit Rate, Second Reduce Distance,
Stretch Interaction Ratio, collision default) hold; and a set of real-world bone
names classify as intended, including the cases rule order exists for (earring before
ear, ahoge before fur, long skirt before skirt, cuff before sleeve).
"""
import json
import os
import types

import _harness


def run():
    _harness.setup(version=(4, 3, 0))
    cc = _harness.load_standalone("chain_classifier", "core/chain_classifier.py")
    chest = types.SimpleNamespace(name="Chest", parent=None)
    heads = {n: types.SimpleNamespace(name=n, parent=chest, children=[]) for n in ("XYZ", "Bust_L")}
    assert cc.classify_heads(heads, set(heads))["XYZ"] == "body_jiggle"
    assert cc.classify_heads(heads, set(heads), region_defaults=False) == {"XYZ": None, "Bust_L": "body_jiggle"}
    with open(os.path.join(_harness.ROOT, "assets/presets/physics/physics_presets.json"),
              encoding="utf-8") as f:
        presets = json.load(f)["types"]

    # --- rules <-> presets ----------------------------------------------------
    reachable = {t for t, _l, _c in cc._RULES}
    reachable |= {cc._generic_hair(), "accessory_ribbon_long"}
    reachable |= {d for d in cc._REGION_DEFAULT.values() if d not in (None, "hair")}
    missing = reachable - set(presets)
    assert not missing, f"types without a preset: {sorted(missing)}"
    orphan = set(presets) - reachable
    assert not orphan, f"presets no rule returns: {sorted(orphan)}"

    # --- preset values ----------------------------------------------------------
    own_min = {"hair_short", "cloth_cape", "cloth_hood", "accessory_ribbon_long"}
    for name, entry in presets.items():
        p = types.SimpleNamespace(**entry["params"])
        assert p.damping == p.secondDamping and p.minDamping == p.secondMinDamping, name
        if name not in own_min:
            assert p.damping == p.minDamping, name
        assert p.springLimitRate == 0.0, name
        assert p.springMaxVelocity == 0.0 and p.velocityLimit == 0.0, name
        assert p.secondReduceDistanceRate == 0.5 and p.stretchInteractionRatio == 0.5, name
        assert p.groupDefaultAttr in (0, 65536), (name, p.groupDefaultAttr)
        assert p.springCalcType in (0, 1), name
        assert len(p.gravity) == 3 and p.gravity[0] == 0.0 and p.gravity[2] == 0.0, name
    # chain-skill 06's rows, spot-checked against the table
    g = lambda t: presets[t]["params"]
    assert g("hair_front_bangs")["gravity"][1] == -6 and g("hair_front_bangs")["damping"] == 0.2
    assert g("body_jiggle")["damping"] == 0.4 and g("body_jiggle")["groupDefaultAttr"] == 0
    assert g("cloth_coat")["motionForce"] == 3 and g("fur_tail")["gravity"][1] == -10
    assert g("ear")["damping"] == 0.35

    # --- names --------------------------------------------------------------------
    cases = {
        "Ear_L_00": "ear", "兔耳_L": "ear", "Earring_L": "accessory_bouncy",
        "耳环_R": "accessory_bouncy", "Ahoge_00": "hair_ahoge", "呆毛": "hair_ahoge",
        "Fur_Neck_00": "fur_dense", "Tail_00": "fur_tail", "Ponytail_00": "hair_twintail",
        "Skirt_F_00": "cloth_skirt", "LongSkirt_B_00": "cloth_skirt_long",
        # MMD (Japanese) names
        "スカート_0_0": "cloth_skirt", "しっぽ1": "fur_tail", "アホ毛1": "hair_ahoge",
        "前髪A1": "hair_front_bangs", "もみあげ1": "hair_medium", "左耳1": "ear",
        "耳横髪": "hair_medium", "左耳飾り": "accessory_bouncy", "左リボン1": "accessory_ribbon",
        "マント1": "cloth_cape", "フード": "cloth_hood", "L_tits": "body_jiggle",
        "长裙_后": "cloth_skirt_long", "Dress_L_00": "cloth_skirt_long",
        "Cuff_L_00": "cloth_cuff", "袖口_L": "cloth_cuff", "Sleeve_L_00": "cloth_sleeves",
        "Cape_00": "cloth_cape", "Hood_00": "cloth_hood", "Coat_B_00": "cloth_coat",
        "Brim_00": "cloth_brim", "Apron_00": "cloth_hanging", "Armor_L_00": "armor_plate",
        "KneePad_L": "kneepad", "Mask_00": "mask", "锁链_00": "chain_metal",
        "Knife_00": "rigid_hanger", "Bag_00": "bag_belt", "Belt_00": "bag_belt",
        "Tentacle_00": "tentacle", "Eyelid_L": "eyelid", "Cheek_L": "flesh_jiggle",
        "Float_00": "floating", "Breast_L": "body_jiggle", "Bangs_00": "hair_front_bangs",
        "Hair_Side_L": "hair_medium", "Hair_00": "hair_generic",
        "Hair_ear_3_L": "hair_generic", "耳朵毛_L": "ear",
        "Bone_Chain_00": None, "physics_chain_01": None,
    }
    for name, want in cases.items():
        got = cc.infer_physics_type(name, 3)
        assert got == want, (name, got, want)
    assert cc.infer_physics_type("Ribbon_00", 2) == "accessory_ribbon"
    assert cc.infer_physics_type("Ribbon_00", cc.LONG_RIBBON_DEPTH) == "accessory_ribbon_long"
    assert cc.infer_physics_type("飘带_L", 8) == "accessory_ribbon_long"

    # an ear guessed under the waist is dropped, as hair is
    assert "ear" in cc._REGION_IMPLAUSIBLE["waist"]
    print(f"chain classifier: OK ({len(presets)} presets, {len(cases)} names)")


if __name__ == "__main__":
    run()
