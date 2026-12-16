"""core.mrl3_port -- what one MHWI material becomes in MHWilds.

Two things are pinned here that no amount of care in the operator would catch:

* every parameter target actually exists in the shipped ``basic`` prefab -- a typo'd
  destination name does not raise, it silently migrates nothing,
* the flag rules reproduce the four coefficient patterns measured in game.

The archetype decision itself is a constant, and it is pinned too: it was arrived at
by measuring a model hand-ported to both games, and "just classify it properly" is a
tempting later edit that the data does not support.
"""

import json
import os

import _harness

mp = _harness.load("mtk.core.mrl3_port", "core/mrl3_port.py")


def _check_materials_by_name():
    """The relay's shared name-keying helper, used on both sides of the second
    hop (the real repack in ``mrl3_port_ops.relay`` and the paths_only fallback
    in ``relay_texture_paths``).
    """
    class M:
        def __init__(self, name):
            self.materialName = name
            self.textureBindingList_items = []

    class O(dict):
        def __init__(self, name, data=None, typed=True):
            super().__init__({"~TYPE": "RE_MDF_MATERIAL"} if typed else {})
            self.name, self.re_mdf_material = name, data

    class C:
        def __init__(self, objs):
            self.objects = objs

    body, hair = M("Body"), M("")
    col = C([O("a", body), O("b", hair), O("c", None), O("d", M("x"), typed=False)])
    got = mp._materials_by_name(col)
    assert set(got) == {"Body", "b"}, got
    assert got["Body"] is body
    # An object with no materialName falls back to its own object name.
    assert got["b"] is hair
    print("  _materials_by_name          OK -> keyed by materialName, falls back to object name")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def prefab_props(archetype):
    path = os.path.join(ROOT, "assets", "mdf_presets", "mhws", archetype + ".json")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {p["Property Name"]: p["Data Type"] for p in data["Property List"]}


def run():
    props = prefab_props(mp.TARGET_ARCHETYPE)

    # ── 1. The destination is the one-for-all material, not a specialisation ──
    path = os.path.join(ROOT, "assets", "mdf_presets", "mhws",
                        mp.TARGET_ARCHETYPE + ".json")
    with open(path, "r", encoding="utf-8") as f:
        mmtr = json.load(f)["Material Header"]["Master Material Path"]
    assert mmtr.replace("\\", "/").endswith("Base_Equip.mmtr"), mmtr
    print(f"  target archetype            OK -> {mp.TARGET_ARCHETYPE} = Base_Equip.mmtr")

    # ── 2. Every parameter target exists, with a compatible type ─────────────
    kinds = {"scalar": "FLOAT", "color4": "COLOR", "color3": "COLOR",
             "bool": "BOOL", "bool_as_float": "FLOAT", "uint_as_float": "FLOAT"}
    for src, dst, conv in mp.param_pairs("ALL"):
        assert conv in mp.CONVERTERS, (src, conv)
        assert dst in props, f"{src} -> {dst}: not in the {mp.TARGET_ARCHETYPE} prefab"
        assert props[dst] == kinds[conv], (dst, props[dst], conv)
    for dst in mp.EMISSIVE_TARGETS:
        assert dst in props, dst
    print(f"  param targets exist         OK -> {len(mp.param_pairs('ALL'))} + emissive pair")

    # ── 3. The two tiers, and what separates them ────────────────────────────
    basic = mp.param_pairs("BASIC")
    assert [s for s, _d, _c in basic] == [
        "fMetalic__uiUNorm", "fRoughness__uiUNorm", "fTranslucency__uiUNorm"], basic
    assert set(basic).issubset(set(mp.param_pairs("ALL")))
    assert len(mp.param_pairs("ALL")) > len(basic)
    print(f"  tiers                       OK -> basic {len(basic)}, all {len(mp.param_pairs('ALL'))}")

    # ── 4. Flags, against the four measured coefficient patterns ─────────────
    # (surfaceCoef, alphaCoef, two_side, alpha_test) -- the combinations the user
    # measured in game, plus the two off-pattern ones the reference model carries.
    cases = [
        ([0, 17], [128, 112, 4, 0], False, False),   # 1100  single, opaque
        ([0, 225], [128, 112, 4, 0], True, False),   # -1f00 double, opaque
        ([1, 17], [128, 112, 5, 0], False, True),    # 1101  single, alpha from map A
        ([11, 225], [128, 112, 5, 0], True, True),   # -1ef5 double, alpha from factor A
        ([0, 17], [128, 96, 1, 0], False, True),     # Metal: the other alpha value
        ([11, 225], [128, 112, 4, 0], True, False),  # Corset: off-pattern surf[0]
    ]
    for surf, alpha, two, at in cases:
        got = mp.decode_flags(surf, alpha)
        assert got["two_side"] is two, (surf, alpha, got)
        assert got["alpha_test"] is at, (surf, alpha, got)
    # surfaceCoef[0] must not enter the decision: it varies (0 / 1 / 11) across
    # materials that agree on both flags.
    assert (mp.decode_flags([0, 225], [128, 112, 4, 0])
            == mp.decode_flags([11, 225], [128, 112, 4, 0]))
    # Short or malformed coefs must not raise -- they come from a parsed file.
    assert mp.decode_flags([], []) == {"two_side": False, "alpha_test": False}
    print("  flag decode                 OK -> 6 measured patterns, surf[0] ignored")

    # ── 5. Emissive: magnitude has to leave the colour ───────────────────────
    # Emissive_Power is a base-2 exponent: 8x is power 3, not power 8 (= 256x).
    rgba, power = mp.split_emissive([8.0, 8.0, 8.0])
    assert rgba == [1.0, 1.0, 1.0, 1.0], rgba
    assert power == 3.0, power
    # Below 1 the factor is a plain colour and the power stays neutral (0 = x1); folding
    # a dim colour up to peak 1 would brighten every unlit material.
    rgba, power = mp.split_emissive([0.5, 0.25, 0.0])
    assert rgba == [0.5, 0.25, 0.0, 1.0], rgba
    assert power == 0.0, power
    # A tinted over-bright factor keeps its hue: (2, 1, 0) is orange at 2x, not red.
    rgba, power = mp.split_emissive([2.0, 1.0, 0.0])
    assert rgba == [1.0, 0.5, 0.0, 1.0], rgba
    assert power == 1.0, power
    assert mp.split_emissive([0.0, 0.0, 0.0]) == ([0.0, 0.0, 0.0, 1.0], 0.0)
    print("  emissive split              OK -> hue preserved, magnitude lifted out")

    # ── 6. Exclusions ────────────────────────────────────────────────────────
    for name in ("fSnowControl", "fSnowTile", "fMaterialSnowBlendA", "align0",
                 "fFakeLight__uiDirection", "bBypass", "iGBufferId"):
        assert mp.is_excluded(name), name
    for name in ("fMetalic__uiUNorm", "fBaseMapFactor__uiColor", "fAnimEmitMin"):
        assert not mp.is_excluded(name), name
    assert not any(mp.is_excluded(s) for s, _d, _c in mp.param_pairs("ALL"))
    print("  exclusions                  OK -> snow/padding/pipeline state kept out")

    _check_materials_by_name()
    _check_nuki_dissolve()


def _check_nuki_dissolve():
    """The MHRS flat-dissolve rule's assembly half.

    The pixel measurements live in ``test_mrl3_port_tex``; what is checked here is
    that both halves are *required*, since either one alone would fire on materials
    the rule does not describe.
    """
    # The case: a flatly translucent material. 0.5 opacity x 0.6 factor alpha.
    assert abs(mp.nuki_dissolve(0.5, True, 0.6) - 0.3) < 1e-9

    # Either half missing means no write at all -- the prefab's own value stands.
    assert mp.nuki_dissolve(None, True, 0.6) is None
    assert mp.nuki_dissolve(0.5, False, 0.6) is None
    print("  nuki rule                   OK -> both halves required")

    # mrl3 authors push factors past 1; the destination is a 0..1 dissolve.
    assert mp.nuki_dissolve(1.0, True, 7.0) == 1.0
    assert mp.nuki_dissolve(1.0, True, -0.2) == 0.0
    assert mp.nuki_dissolve(0.0, True, 1.0) == 0.0   # fully dissolved, not "no rule"
    print("  nuki clamp                  OK -> out-of-range factors land in 0..1")

    # The stand-ins have to be told apart, not just detected: a black albedo is not
    # the white case, and _is_null_tex in the ops layer cannot make that distinction.
    assert mp.null_tex_kind("Assets\\default_tex\\null_white") == "white"
    assert mp.null_tex_kind("Assets\\default_tex\\null_black") == "black"
    assert mp.null_tex_kind("Dimcirui\\AiriSeraphim\\Body_BML") is None
    assert mp.null_tex_kind("") is None
    assert mp.null_tex_kind(None) is None
    print("  null stand-ins              OK -> white and black distinguished")

    # The property must exist in the MHRS prefab, and must NOT exist in the MHWS one
    # the relay builds against -- which is why it is written after the relay.
    mhrs = _load_mdf_preset("mhrs", "standard")
    mhws = _load_mdf_preset("mhws", mp.TARGET_ARCHETYPE)
    mhrs_props = {p["Property Name"] for p in mhrs["Property List"]}
    mhws_props = {p["Property Name"] for p in mhws["Property List"]}
    assert mp.NUKI_TARGET_PROP in mhrs_props, sorted(mhrs_props)
    assert mp.NUKI_TARGET_PROP not in mhws_props
    # Left alone deliberately: the prefab already enables it.
    assert "UseNuki_Dissolve" in mhrs_props
    print("  nuki target property        OK -> in MHRS' prefab, absent from MHWS'")

    # The factor field has to be one the port can actually read off a material.
    assert mp.NUKI_FACTOR_FIELD in {s for s, _d, _c in mp.param_pairs("ALL")}
    assert not mp.is_excluded(mp.NUKI_FACTOR_FIELD)


def _load_mdf_preset(game, stem):
    import json
    import os

    path = os.path.join(_harness.ROOT, "assets", "mdf_presets", game, stem + ".json")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    run()
    print("PASS")
