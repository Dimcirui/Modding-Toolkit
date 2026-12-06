"""core/gen_slot_plan.py: the branch each preset slot takes in the generators.

The order is the one both generator loops tested before the plan was pulled out
(2026-10-13); the dialog's "slot results" draws the same call.
"""

import _harness


def run():
    pm = _harness.load_standalone("gen_slot_plan", "core/gen_slot_plan.py")
    maps = {"ALBD": {"R": ("color", 0), "A": ("alpha", 0)},
            "NRRO": {"R": ("normal", 0), "A": ("roughness", 0)},
            "EMI":  {"R": ("emissive", 0)}}
    nulls = {"ALBD": "null_ALBD", "EMI": "NullBlack", "FX": "NullBlack_Alpha_MSK4"}

    def plan(slots, **kw):
        args = dict(emissive_slots={"EMI"}, use_toon=False, emi_zero=False,
                    slot_direct={}, prefer_direct=False, skip_textures=False,
                    null_for=lambda st: nulls.get(st, ""), downgrade=lambda st: None)
        args.update(kw)
        return {st: p.kind for st, p in pm.plan_slots(slots, maps, **args).items()}

    assert plan(["ALBD", "NRRO"]) == {"ALBD": "COMPOSE", "NRRO": "COMPOSE"}
    p = pm.plan_slots(["NRRO"], maps, emissive_slots=set(), use_toon=False, emi_zero=False,
                      slot_direct={}, prefer_direct=False, skip_textures=False,
                      null_for=lambda st: "", downgrade=lambda st: None)["NRRO"]
    assert p.sources == ("normal", "roughness")
    print("  compose + sources            OK")

    # emissive: toon beats everything, zero strength -> null (or keep without one)
    assert plan(["EMI"], use_toon=True, slot_direct={"EMI": ("e.png", None)},
                prefer_direct=True)["EMI"] == "TOON"
    assert plan(["EMI"], emi_zero=True)["EMI"] == "NULL"
    assert plan(["EMI"], emi_zero=True, null_for=lambda st: "")["EMI"] == "KEEP"
    print("  emissive                     OK -> toon > zero strength")

    # recipe-less slots: direct source, keep-vanilla, null, keep
    assert plan(["FX"], slot_direct={"FX": ("fx.png", None)})["FX"] == "DIRECT"
    assert plan(["FX"], keep_unlisted=lambda st: True)["FX"] == "KEEP"
    assert plan(["FX"])["FX"] == "NULL"
    assert plan(["XX"])["XX"] == "KEEP"
    print("  recipe-less                  OK -> direct / keep / null")

    # materials only
    assert plan(["ALBD", "FX"], skip_textures=True,
                slot_direct={"FX": ("fx.png", None)}) == {"ALBD": "PATH", "FX": "PATH"}
    print("  materials only               OK -> PATH")

    # constants: solid, or the null when it holds that very pixel
    solid = lambda st: (1.0, 1.0, 1.0, 1.0)
    assert plan(["ALBD"], downgrade=solid)["ALBD"] == "SOLID"
    assert plan(["ALBD"], downgrade=solid, null_rgba=solid)["ALBD"] == "NULL"
    assert plan(["ALBD"], downgrade=solid,
                null_rgba=lambda st: (0.5, 0.5, 0.5, 1.0))["ALBD"] == "SOLID"
    assert plan(["ALBD"], downgrade=solid, null_rgba=lambda st: None)["ALBD"] == "SOLID", \
        "an unmeasured null is never substituted"
    assert plan(["NRRO"], downgrade=solid, null_rgba=solid)["NRRO"] == "SOLID", \
        "no null for the slot -> the solid is written"
    print("  constants                    OK -> solid / measured-null")

    _real_tables(pm)


def _real_tables(pm):
    """The rule on the real channel maps and the measured null pixels: the
    cases where "equals the all-defaults material" and "equals the null" part
    ways (the reason the rule was changed, 2026-10-13)."""
    import sys
    bpy, ns = _harness.setup()
    for name, rel in (("slot_resolver", "core/slot_resolver.py"),
                      ("slot_sources", "core/slot_sources.py"),
                      ("mdf_tex_processor_base", "core/mdf_tex_processor_base.py"),
                      ("mdf_generator_base", "core/mdf_generator_base.py")):
        setattr(sys.modules["mtk.core"], name, _harness.load(f"mtk.core.{name}", rel, "mtk.core"))
    g = sys.modules["mtk.core.mdf_generator_base"]
    base = sys.modules["mtk.core.mdf_tex_processor_base"]
    px = _harness.load_standalone("null_pixels", "core/null_pixels.py")
    mhwi = _harness.load("mtk.games.mhwi.mrl3_tex_processor", "games/mhwi/mrl3_tex_processor.py",
                         "mtk.games.mhwi")
    defaults = {pt: ('SOLID', tuple(v)) for pt, v in base.PBR_DEFAULTS.items()}

    def kind(slot, maps, nulls, strategies):
        return pm.plan_slots(
            [slot], maps, emissive_slots=set(), use_toon=False, emi_zero=False,
            slot_direct={}, prefer_direct=False, skip_textures=False,
            null_for=nulls.get, downgrade=lambda st: g._try_downgrade_slot(st, strategies, {}, maps),
            null_rgba=lambda st: px.null_pixel(nulls.get(st)))[slot].kind

    re_maps, re_nulls = base.BASE_SLOT_CHANNEL_MAPS, base.BASE_NULL_TEX_BY_TYPE
    # NRRO: defaults have roughness 1, the null 0.5 -> the solid; roughness 0.5 -> the null
    assert kind("NormalRoughnessOcclusionMap", re_maps, re_nulls, defaults) == "SOLID"
    half = dict(defaults, roughness=('SOLID', 0.5))
    assert kind("NormalRoughnessOcclusionMap", re_maps, re_nulls, half) == "NULL"
    # ACOT at defaults is cavity 1 / translucency 0; NullATOS is 0 / 1 -> the solid
    acot = "AlphaCavityOcclusionTranslucentMap"
    nulls_acot = dict(re_nulls, **{acot: "systems/rendering/NullATOS.tex"})
    assert kind(acot, re_maps, nulls_acot, defaults) == "SOLID"
    # black albedo, opaque -> NullBlack
    assert kind("BaseDielectricMap", re_maps, re_nulls, defaults) == "NULL"
    # MHWI: albedo / normal / emissive at defaults -> their nulls; RMT's null has B = 1
    m_maps, m_nulls = mhwi.MHWI_SLOT_CHANNEL_MAPS, mhwi.MHWI_NULL_TEX
    for st, want in (("AlbedoMap", "NULL"), ("NormalMap", "NULL"), ("EmissiveMap", "NULL"),
                     ("RMTMap", "SOLID")):
        assert kind(st, m_maps, m_nulls, defaults) == want, (st, want)
    # NullGray is deliberately unmeasured (0.5 linear vs an sRGB solid)
    assert px.null_pixel("systems/rendering/NullGray.tex") is None
    assert px.null_pixel("Assets\\default_tex\\null_black") == (0.0, 0.0, 0.0, 1.0)
    print("  real tables                  OK -> NRRO/ACOT-style mismatches write the solid")


if __name__ == "__main__":
    run()
    print("PASS")
