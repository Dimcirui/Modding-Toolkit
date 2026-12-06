"""core.slot_defaults -- the vanilla-measured null rule, and the MHWS facts it
was built to get right (assets/mhws/vanilla_slot_defaults.json, from all 11703
vanilla .mdf2, 2026-10-12).
"""

import json
import os

import _harness


def run():
    sd = _harness.load_standalone("slot_defaults", "core/slot_defaults.py")

    # ── 1. lookup order on synthetic data ────────────────────────────────────
    survey = {"slots": {
        "S": {"default": "A.tex", "seen": ["A.tex", "B.tex"], "by_mmtr": {"m/x.mmtr": "C.tex"}},
    }}
    n = sd.SlotNulls({"S": "HAND.tex", "H": "H.tex"}, survey)
    assert n.null_for("S", current="b.TEX") == "b.TEX"            # vanilla-seen: kept
    assert n.null_for("S", "M/X.mmtr", "nope.tex") == "C.tex"     # mmtr beats slot-wide
    assert n.null_for("S", "other.mmtr", "nope.tex") == "A.tex"
    assert n.null_for("H") == "H.tex"                              # hand table fallback
    assert n.null_for("unknown") is None
    assert "S" in n and "H" in n and "unknown" not in n
    assert n.is_null("natives/STM/C.tex") and not n.is_null("art/x_albd.tex")
    # No survey file -> exactly the hand table, as before.
    h = sd.SlotNulls({"S": "HAND.tex"})
    assert h.null_for("S", "m/x.mmtr", "A.tex") == "HAND.tex"
    print("  lookup order                 OK -> seen current, mmtr, slot, hand")

    # ── 2. MHWS: the corrections the survey exists for ───────────────────────
    hand = {"DetailMaskMap": "systems/rendering/NullBlack.tex",
            "BaseDielectricMap": "systems/rendering/NullBlack.tex"}
    mh = sd.SlotNulls.for_game("mhws", hand)
    # NullBlack has A = 1 (detail set A on everywhere); vanilla's has A = 0. An
    # old export that wrote NullBlack is *not* a vanilla choice, so it is fixed.
    assert mh.null_for("DetailMaskMap", current="systems/rendering/NullBlack.tex") \
        == "MasterMaterial/Textures/NullBlack_Alpha_MSK4.tex"
    # ...while NullWhite, which vanilla itself uses there, is left alone.
    assert mh.null_for("DetailMaskMap", current="systems/rendering/NullWhite.tex") \
        == "systems/rendering/NullWhite.tex"
    assert mh.null_for("BaseDielectricMap") == "systems/rendering/NullGray.tex"
    # The engine's own spelling, and its B = 0 null rather than NRRO's B = 1.
    assert mh.null_for("NormalRoughnessTranlucentMap") == "MasterMaterial/Textures/null_NRRT.tex"
    # A real per-mmtr override (one of 42 for EmissiveMap).
    mm = "materialshader/variation/base_atos_detail_emit_fx.mmtr"
    assert mh.null_for("EmissiveMap") == "MasterMaterial/Textures/NullBlack_Alpha_MSK4.tex"
    assert mh.null_for("EmissiveMap", mm) == "systems/rendering/NullBlack.tex"
    print("  MHWS corrections             OK -> DetailMask A=0, ALBD gray, NRRT typo, mmtr override")

    # ── 2b. runtime resources and the game's own textures ────────────────────
    r9 = sd.SlotNulls.for_game("re9", {})
    mirror = "@Event/Resource/System/CutSceneMirror.rtex"
    assert r9.null_for("Mirror_RTT", current=mirror) == mirror     # a null would kill the mirror
    assert r9.is_vanilla("Character/Textures/Glass/Glass_FakeSpecular_ALB.tex")
    assert not r9.is_vanilla("MK_MODS/Eku/Public/skin.tex")
    # Vanilla RE9 ACOT null is NullWhite -- not NullATOS, whose G = 0 means cavity 0.
    assert r9.null_for("AlphaCavityOcclusionTranslucentMap") == "systems/rendering/NullWhite.tex"
    print("  runtime / vanilla keep       OK -> rtex kept, own textures recognised, RE9 ACOT white")

    # ── 3. every shipped default is a texture that game really has ───────────
    for game in sorted(os.listdir(os.path.join(_harness.ROOT, "assets"))):
        path = os.path.join(_harness.ROOT, "assets", game, "vanilla_slot_defaults.json")
        if not os.path.isfile(path):
            continue
        with open(os.path.join(_harness.ROOT, "assets", game, "vanilla_tex_paths.txt"),
                  encoding="utf-8") as f:
            have = {ln.strip().lower() for ln in f}
        slots = json.load(open(path, encoding="utf-8"))["slots"]
        paths = [p for e in slots.values()
                 for p in ([e["default"]] if "default" in e else [])
                 + list(e.get("by_mmtr", {}).values()) + list(e.get("seen", []))]
        missing = sorted({p for p in paths if p.lower() not in have})
        assert not missing, f"{game}: defaults not in the vanilla list: {missing[:5]}"
        print(f"  {game:5s} survey                 OK -> {len(paths)} default paths, all vanilla")


if __name__ == "__main__":
    run()
    print("PASS")
