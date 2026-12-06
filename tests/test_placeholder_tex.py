"""SkinMap gets the bundled placeholder DDS; BlendNormalMap gets NullNormal.

User's choices, 2026-10-13: vanilla's SkinMap01_skin_ALB is a dark skin-tone
palette, so the bundled light tone is written instead, NullGray when it cannot
be; the old BlendNormalMap placeholder was NRRO-packed while vanilla's blend
normals are plain RGB normals (it read as a ~23 degree tilt), so it is gone.
"""

import os
import re

import _harness


def run():
    ph = _harness.load_standalone("placeholder_tex", "core/placeholder_tex.py")
    st = _harness.load_standalone("mdf_tex_slot_status", "core/mdf_tex_slot_status.py")

    assert ph.PLACEHOLDER_SLOT_TYPES == {'SkinMap'}
    assert ph.PLACEHOLDER_FALLBACK == {'SkinMap': 'systems/rendering/NullGray.tex'}
    assert ph.PREFAB_PATH_FALLBACK['BlendNormalMap'] == 'systems/rendering/NullNormal.tex'
    assert ph.placeholder_dds('SkinMap') and os.path.isfile(ph.placeholder_dds('SkinMap'))
    assert ph.placeholder_dds('BlendNormalMap') is None
    assert not os.path.exists(os.path.join(_harness.ROOT, "assets/mdf_presets/mhws/BlendNormalMap.dds"))
    # The prefab's borrowed MK_MODS/... paths are recognised -- and only those.
    assert ph.is_prefab_borrowed("BlendNormalMap", "MK_MODS/Eku/Public/nrro180.tex")
    assert ph.is_prefab_borrowed("SkinMap", r"mk_mods\eku\public\skin.tex")
    assert not ph.is_prefab_borrowed("BlendNormalMap", "Art/Author/body_NRM.tex")
    print("  placeholder set              OK -> SkinMap DDS, fallback NullGray; no BlendNormalMap DDS")

    # AUTO: direct image > composed > placeholder; explicit modes untouched.
    def res(mode, direct=""):
        return st.resolve_slot("SkinMap", mode, direct, "MK_MODS/Eku/Public/skin.tex", {}, {},
                               {"SkinMap": "x"}, lambda p: False, exists=lambda p: True,
                               placeholder=True).mode
    assert res("AUTO") == "PLACEHOLDER"
    assert res("AUTO", direct="/t/skin.png") == "DIRECT"
    assert res("DEFAULT") == "DEFAULT"          # an explicit null stays a null
    assert res("SKIP") == "SKIP"
    print("  resolver                     OK -> AUTO writes the placeholder, overrides win")

    # Only MHWS declares it -- Rise's SkinMap is bound to its own engine texture.
    def src(rel):
        return open(os.path.join(_harness.ROOT, rel), encoding="utf-8").read()
    for rel in ("games/mhws/mdf_tex_processor.py", "games/mhws/mdf_tex_processor_ui.py",
                "games/mhws/mdf_generator.py"):
        assert "_placeholder_slots" in src(rel) and "PLACEHOLDER_SLOT_TYPES" in src(rel), rel
    for g in ("mhrs", "re4", "re9"):
        for rel in (f"games/{g}/mdf_tex_processor.py", f"games/{g}/mdf_generator.py"):
            assert "_placeholder_slots" not in src(rel), rel
    # Generator: the placeholder is decided before any null lookup can claim the slot.
    gen = src("core/mdf_generator_base.py")
    assert "placeholder_slots=cls._placeholder_slots" in gen
    plan = src("core/gen_slot_plan.py")
    assert plan.index("if st in placeholder_slots:") < plan.index("if st not in channel_maps:")
    pm = _harness.load_standalone("gen_slot_plan", "core/gen_slot_plan.py")
    kw = dict(emissive_slots=set(), use_toon=False, emi_zero=False, slot_direct={},
              prefer_direct=False, null_for=lambda st: "systems/rendering/NullGray.tex",
              downgrade=lambda st: None, placeholder_slots={"SkinMap"})
    assert pm.plan_slots(["SkinMap"], {}, skip_textures=False, **kw)["SkinMap"].kind == "PLACEHOLDER"
    assert pm.plan_slots(["SkinMap"], {}, skip_textures=True, **kw)["SkinMap"].kind == "PATH"
    assert not re.search(r"elif slot_type in PLACEHOLDER_SLOT_TYPES", gen), "dead branch is back"
    print("  per-game, before nulls       OK -> MHWS only; generator branch reachable")


if __name__ == "__main__":
    run()
    print("PASS")
