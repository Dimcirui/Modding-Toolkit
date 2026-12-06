"""games.mhwi.mrl3_coef_rules -- the transparency fixup on a generated MHWI material.

The rule is three lines, and all three are the kind that look redundant until they
are gone: it must not fire on an unmeasured master material, it must not fire when
the albedo could not be measured at all, and it must never turn a transparent
preset back into an opaque one.

The bundled fallback preset is pinned here too. It is the floor under "MHW Model
Editor ships MaterialPresets/ empty", so it has to stay a valid MRL3 preset with
the mmtr the rule is written for -- a silently renamed or re-captured file would
turn both features off at once, with no error anywhere.
"""

import json
import os

import _harness

cr = _harness.load("mtk.games.mhwi.mrl3_coef_rules", "games/mhwi/mrl3_coef_rules.py")

BUNDLED = os.path.join(_harness.ROOT, "assets", "mhwi", "mrl3_presets", "Standard.json")


def _check_fires_on_measured_mmtrs():
    """Both master materials the values were measured under, either casing."""
    for mmtr in ("PL_Mt", "pl_mt", "Npc_Mt", "NPC_MT"):
        got = cr.transparent_coefs(mmtr, False)
        assert got == ((1, 17), (128, 112, 5, 0)), (mmtr, got)
    print("  fires on PL_Mt / Npc_Mt     OK -> (1, 17) / (128, 112, 5, 0), any casing")


def _check_other_mmtrs_left_alone():
    """A coefficient verified under one shader says nothing about another."""
    for mmtr in ("Standard_Mt", "env_decal", "", None):
        assert cr.transparent_coefs(mmtr, False) is None, mmtr
    print("  other mmtr left alone       OK -> 4 rejected")


def _check_white_and_unmeasured_left_alone():
    """False means measured-and-not-white; True and None must both do nothing.

    None is the "Materials Only" case: no texture was written, so there is
    nothing to measure -- and guessing there would silently make every opaque
    material transparent on a materials-only run.
    """
    assert cr.transparent_coefs("PL_Mt", True) is None
    assert cr.transparent_coefs("PL_Mt", None) is None
    print("  white / unmeasured albedo   OK -> preset kept in both cases")


def _check_bundled_preset_is_usable():
    with open(BUNDLED, encoding="utf-8") as f:
        preset = json.load(f)

    assert preset["presetType"] == "MHW_MRL3_MATERIAL", preset["presetType"]
    header = preset["Material Header"]
    # readPresetJSON refuses the file outright if any of these are missing.
    for field in ("materialName", "materialNameHash", "mmtrHash", "mmtrName",
                  "shaderHash", "surfaceCoef", "alphaCoef"):
        assert header.get(field), field

    # The rule only fires for these, so a fallback outside the set would ship a
    # preset the transparency fixup can never apply to.
    assert header["mmtrName"].strip().lower() in cr.TRANSPARENT_MMTRS, header["mmtrName"]

    # It is the opaque capture the rule exists to correct.
    assert header["alphaCoef"][2] == 4, header["alphaCoef"]
    assert preset.get("Map List"), "no Map List -- the generator has no slots to fill"
    print(f"  bundled preset usable       OK -> {header['mmtrName']}, "
          f"{len(preset['Map List'])} slots, opaque capture")


def run():
    _check_fires_on_measured_mmtrs()
    _check_other_mmtrs_left_alone()
    _check_white_and_unmeasured_left_alone()
    _check_bundled_preset_is_usable()


if __name__ == "__main__":
    run()
    print("PASS")
