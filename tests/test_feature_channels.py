"""Per-channel inputs of mask slots (FxMap, DetailMaskMap ...).

The rule worth pinning: a channel nobody set is written with the slot's vanilla
null value there, so it behaves as if the slot were null -- DetailMask.A = 1 or
FxMap.A (XM's fuzz gate) = 1 would switch an effect on across the whole material.
"""

import json
import os
import types

import _harness

# Decoded 2026-10-12 from the vanilla files (first BC block / raw RGBA8).
NULL_PIXELS = {
    "mastermaterial/textures/nullblack_alpha_msk4.tex": (0.0, 0.0, 0.0, 0.0),
    "systems/rendering/nullnormal.tex":                 (0.5, 0.5, 1.0, 0.0),
    "systems/rendering/nullblack.tex":                  (0.0, 0.0, 0.0, 1.0),
    "systems/rendering/nullwhite.tex":                  (1.0, 1.0, 1.0, 1.0),
    # BC1 block 0x87f0/0x7fef, every index 2 -> (0.505, 1, 0.505): "up".
    "mastermaterial/textures/null_fur_up_msk3.tex":     (0.5, 1.0, 0.5, 1.0),
    # A real gradient, not a constant: no unset value can stand in for it, so
    # the slot's input must have no neutral (unset = the slot stays null).
    "mastermaterial/textures/gradation_msk1.tex":       None,
    # MHW Model Editor's null_black, RGBA8 00 00 00 ff (no survey for MHWI).
    "assets/default_tex/null_black":                    (0.0, 0.0, 0.0, 1.0),
}


def _pixel(null_path):
    return NULL_PIXELS[null_path.replace("\\", "/").lower()]


def _slot(**kw):
    s = types.SimpleNamespace()
    for c in "rgba":
        setattr(s, f"feat_{c}", kw.get(c, ""))
        setattr(s, f"feat_{c}_ch", kw.get(c + "_ch", "R"))
        setattr(s, f"feat_{c}_inv", kw.get(c + "_inv", False))
    return s


def run():
    _harness.setup(version=(4, 3, 0))
    for m in ("slot_resolver", "re_normal_pack", "mdf_tex_slot_status", "slot_defaults",
              "mdf_tex_processor_base"):
        _harness.load(f"mtk.core.{m}", f"core/{m}.py", "mtk.core")
    import sys
    base = sys.modules["mtk.core.mdf_tex_processor_base"]
    st = sys.modules["mtk.core.mdf_tex_slot_status"]
    from test_mdf_port_tex import _load_game_tex_processor
    feats = _load_game_tex_processor("mhws").MHWS_FEATURE_CHANNELS

    # ── 1. resolver: a set channel makes AUTO compose ────────────────────────
    files = {"/t/film.png"}
    def res(mode, fi):
        return st.resolve_slot("FxMap", mode, "", "MasterMaterial/Textures/NullBlack_Alpha_MSK4.tex",
                               {}, {}, {"FxMap": "x"}, lambda p: True,
                               exists=files.__contains__, feature_inputs=fi)
    r = res("AUTO", {"R": "/t/film.png", "G": "", "B": "", "A": ""})
    assert (r.mode, r.sources) == ("COMPOSE", ("ch:R",)), r
    assert res("AUTO", {c: "" for c in "RGBA"}).mode == "DEFAULT"      # untouched: null, as before
    assert res("AUTO", {"R": "/t/gone.png", "G": "", "B": "", "A": ""}).mode == "DEFAULT"
    assert res("COMPOSE", {c: "" for c in "RGBA"}).problem == "no_inputs"   # not "no_recipe"
    print("  resolver                     OK -> a set channel composes, none = null as before")

    # ── 2. the channel map export composes from ──────────────────────────────
    m, paths = base.feature_channel_map(
        _slot(r="/t/film.png", r_ch="G", a="/t/fuzz.png", a_inv=True), feats["FxMap"])
    assert m == {"R": ("feat_R", 1), "G": 0.0, "B": 0.0, "A": ("feat_A", 0, True)}, m
    assert paths == {"feat_R": "/t/film.png", "feat_A": "/t/fuzz.png"}
    m, _ = base.feature_channel_map(_slot(g="/t/d2.png"), feats["FurFlowMap"])
    assert m == {"R": 0.5, "G": ("feat_G", 0), "B": 1.0, "A": 0.0}, m
    # A direction field: one file feeds R and G, its own R and G, no channel pick.
    m, paths = base.feature_channel_map(_slot(r="/t/flow.png", r_ch="B", g_inv=True),
                                        feats["HairFlowMap"])
    assert m == {"R": ("feat_R", 0), "G": ("feat_R", 1, True), "B": 0.5, "A": 1.0}, m
    assert paths == {"feat_R": "/t/flow.png"}
    m, paths = base.feature_channel_map(_slot(), feats["HairFlowMap"])
    assert (m, paths) == ({"R": 0.5, "G": 1.0, "B": 0.5, "A": 1.0}, {}), m
    print("  channel map                  OK -> chosen channel, invert, neutral, fixed, vec2")

    # ── 3. every unset value is the slot's vanilla null pixel ────────────────
    slots = json.load(open(os.path.join(_harness.ROOT, "assets", "mhws",
                                        "vanilla_slot_defaults.json"), encoding="utf-8"))["slots"]
    for slot_type, chans in feats.items():
        null = slots[slot_type]["default"].lower()
        pix = NULL_PIXELS[null]
        if pix is None:
            assert all(s[2] is None for s in chans.values() if s[0] == "input"), slot_type
            continue
        for i, c in enumerate("RGBA"):
            spec = chans[c]
            value = (spec[2][0] if spec[0] == "vec2" else chans[spec[1]][2][1]
                     if spec[0] == "vec2_y" else spec[2] if spec[0] == "input" else spec[1])
            assert abs(value - pix[i]) < 0.01, f"{slot_type}.{c}: {value} vs null {pix[i]} ({null})"
    print(f"  unset = vanilla null         OK -> {len(feats)} MHWS slots match their null's pixels")

    # ── 4. MHRS (survey nulls) and MHWI (its own table) follow the same rule ──
    rs = _load_game_tex_processor("mhrs")
    rslots = json.load(open(os.path.join(_harness.ROOT, "assets", "mhrs",
                                         "vanilla_slot_defaults.json"), encoding="utf-8"))["slots"]
    tp = _harness.load("mtk.games.mhwi.mrl3_tex_processor", "games/mhwi/mrl3_tex_processor.py",
                       "mtk.games.mhwi")
    cases = [(rs.MHRS_FEATURE_CHANNELS, lambda t: rslots[t]["default"]),
             (tp.MHWI_FEATURE_CHANNELS, lambda t: tp.MHWI_NULL_TEX[t])]
    for table, null_of in cases:
        for slot_type, chans in table.items():
            pix = _pixel(null_of(slot_type))
            for i, c in enumerate("RGBA"):
                spec = chans[c]
                value = spec[2] if spec[0] == "input" else spec[1]
                assert abs(value - pix[i]) < 0.01, f"{slot_type}.{c}: {value} vs {pix[i]}"
    # FX means the same everywhere; only the unset values differ (Wilds' null A = 0).
    labels = lambda d: [s[1] if s[0] == "input" else s[2] for s in d.values()]
    assert labels(feats["FxMap"]) == labels(rs.MHRS_FEATURE_CHANNELS["FxMap"])         == labels(tp.MHWI_FEATURE_CHANNELS["FxMap"])
    assert feats["FxMap"]["A"][2] == 0.0 and tp.MHWI_FEATURE_CHANNELS["FxMap"]["A"][2] == 1.0
    assert "NormalMap" not in tp.MHWI_FEATURE_CHANNELS            # EFX mask stays black
    print("  MHRS / MHWI                  OK -> FX/CMM shared meanings, per-game null values")


if __name__ == "__main__":
    run()
    print("PASS")
