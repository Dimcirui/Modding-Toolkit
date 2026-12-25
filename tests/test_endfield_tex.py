"""games/mhwi/endfield_tex.py: pairing Endfield materials with textures and the
channel maths of the MHWI maps made from them."""

import json
import os
import re
import tempfile

import numpy as np

import _harness

SHADER = {"skin": 4484747192473637154, "hair": -8095970123935614097,
          "cloth": -7822190029627442914, "eye": -1706220712117210762, "vfx": 1546063667905006563}


def material(name, kind, tex, floats=None, colors=None, form="dict"):
    """(JSON data, .slots.json data or None) in one of the two export forms."""
    env = {k: {"m_Texture": {"Name": v, "IsNull": False},
               "m_Scale": {"X": 1.0, "Y": 1.0}, "m_Offset": {"X": 0.0, "Y": 0.0}}
           for k, v in tex.items()}
    colors = {k: dict(zip("rgba", v)) for k, v in (colors or {}).items()}
    slots = None
    if form == "list":
        slots = {"slots": [{"slot": k, "texture": v} for k, v in tex.items()]}
        env = [{"Key": k, "Value": {"m_Texture": {"m_PathID": 1}, "m_Scale": {"x": 1.0, "y": 1.0},
                                    "m_Offset": {"x": 0.0, "y": 0.0}}} for k in tex]
        floats = [{"Key": k, "Value": v} for k, v in (floats or {}).items()]
        colors = [{"Key": k, "Value": v} for k, v in colors.items()]
    return {"m_Name": name, "m_Shader": {"m_PathID": SHADER[kind]},
            "m_SavedProperties": {"m_TexEnvs": env, "m_Floats": floats or {},
                                  "m_Colors": colors}}, slots


def flat(*rgba, size=8):
    return np.tile(np.array(rgba, dtype=np.float32), (size, size, 1))


def scan(et, textures, mats):
    """et.scan over a throwaway folder of empty images and material JSON."""
    with tempfile.TemporaryDirectory() as d:
        for t in textures:
            open(os.path.join(d, t + ".png"), "wb").close()
        md = os.path.join(d, "Material")
        if mats:
            os.mkdir(md)
            for data, slots in mats:
                base = os.path.join(md, data["m_Name"])
                json.dump(data, open(base + ".json", "w", encoding="utf-8"))
                if slots:
                    json.dump(slots, open(base + ".slots.json", "w", encoding="utf-8"))
        assert et.find_material_dir(d) == (md if mats else "")
        return et.scan(d)


def test_pairing(et):
    tex = ["T_actor_bob_body_01_D", "T_actor_ann_face_01_D", "T_actor_ann_cloth_01_D",
           "T_actor_ann_cloth_01_M", "T_actor_ann_cloth_01_E", "T_actor_ann_hair_01_D",
           "T_actor_ann_iris_01_D"]
    cloth = {"_BaseMap": tex[2], "_MetallicGlossMap": tex[3], "_EmissionMap": tex[4]}
    glow = {"_UseEmission": 1.0, "_EmissionBrightness": 2.0}
    for form in ("dict", "list"):
        mats = [
            material("M_actor_ann_body_01", "skin", {"_BaseMap": tex[0]}, form=form),
            material("M_actor_ann_face_01", "skin", {"_BaseMap": tex[1]}, form=form),
            material("M_actor_ann_brow_01", "eye", {"_BaseMap": tex[1]}, form=form),
            material("M_actor_ann_cloth_01", "cloth", cloth, glow, form=form),
            material("M_actor_ann_cloth_02", "cloth", cloth, glow, form=form),
            material("M_actor_ann_cloth_03", "cloth", cloth, {"_SurfaceType": 1.0}, form=form),
            material("M_actor_ann_cloth_04", "hair", cloth, form=form),
            material("M_actor_ann_cloth_05", "cloth", {"_BaseMap": "T_gone_D"}, form=form),
            material("M_actor_ann_hair_01", "hair", {"_BaseMap": tex[5], "_SplitNormalMap": "T_gone_HN"},
                     form=form),
            material("M_actor_ann_hairt_01", "hair", {"_BaseMap": tex[5], "_SplitNormalMap": "T_gone_HN"},
                     {"_SurfaceType": 1.0}, form=form),
            material("M_actor_ann_iris_01", "eye", {"_BaseMap": tex[6]}, {"_UseMatcap": 1.0}, form=form),
            material("M_actor_ann_fur_01", "cloth", cloth, {"_UseCharacterFur": 1.0}, form=form),
            material("M_actor_lod_ann_body_01", "skin", {"_BaseMap": tex[0]}, form=form),
            material("M_fx_ann_01", "vfx", {}, form=form),
            material("M_hairshadow_common_03", "vfx", {}, form=form),
        ]
        plan, code, guessed = scan(et, tex, mats)
        assert not guessed and code == "ann"
        e = {x.name: x for x in plan.rows}
        assert set(e) == {"body", "face", "brow", "cloth", "cloth2", "cloth3", "cloth4", "hair",
                          "hairt", "iris", "hairshadow"}, (form, set(e))
        # named after the material, not the borrowed texture
        assert os.path.basename(plan.recipes["body_BML"]["D"]) == tex[0] + ".png"
        assert e["brow"].files == e["face"].files
        assert e["cloth2"].files == e["cloth"].files
        assert e["cloth"].files["EmissiveMap"] == "cloth_EMI"
        # only the emission differs: everything else is shared
        assert e["cloth3"].files == {"AlbedoMap": "cloth_BML", "RMTMap": "cloth_RMT"}
        # same textures under another shader: a set of its own
        assert e["cloth4"].files["AlbedoMap"] == "cloth4_BML"
        assert plan.recipes["cloth4_RMT"]["metal"] is False
        # a transparent sibling makes D.a the opacity of the shared map
        assert plan.recipes["cloth_BML"]["alpha"] and plan.recipes["hair_BML"]["alpha"]
        assert not plan.recipes["body_BML"]["alpha"]
        assert e["hairt"].files == e["hair"].files and e["hair"].missing == ["T_gone_HN"]
        assert e["iris"].files == {"AlbedoMap": "iris_BML", "EmissiveMap": "iris_BML"}
        assert e["hairshadow"].files == {}
        assert dict(plan.skipped) == {"M_actor_ann_cloth_05": "missing_base",
                                      "M_actor_ann_fur_01": "fur", "M_fx_ann_01": "unsupported"}
        needed = {f for x in plan.rows for f in x.files.values()}
        assert needed == set(plan.recipes), needed ^ set(plan.recipes)
        preset = {n: (et.preset_name(x), et.blend_mode(x)) for n, x in e.items()}
        assert preset["body"] == ("Efld_body", "OPAQUE") and preset["face"][0] == "Efld_face"
        assert preset["cloth"] == ("Efld_cloth", "OPAQUE")
        assert preset["cloth3"] == ("Efld_cloth_alpha", "BLEND")
        assert preset["hair"] == ("Efld_hair", "OPAQUE") and preset["hairt"] == ("Efld_hair", "BLEND")
        assert preset["brow"][0] == "Efld_brow" and preset["hairshadow"][0] == "Efld_hairshadow"
    print("  pairing                      OK -> shared, borrowed, missing, both JSON forms")


def test_guess(et):
    plan, code, guessed = scan(et, ["T_actor_ann_cloth_02_D", "T_actor_ann_cloth_02_P",
                              "T_actor_ann_body_01_D", "T_actor_bob_body_01_D",
                              "T_actor_common_matcap_01_D", "T_actor_ann_hair_01_HN"], [])
    assert guessed
    assert {r.name for r in plan.rows} == {"cloth2", "body", "body_01"}
    # opacity is unknown from names: the opaque preset, with D.a kept in the map
    assert all(et.blend_mode(r) == "OPAQUE" for r in plan.rows)
    assert plan.recipes["cloth2_BML"]["alpha"]
    assert plan.recipes["cloth2_RMT"]["P"]
    print("  file-name fallback           OK")


def test_maths(et):
    img = {}
    load = img.__getitem__
    make = lambda slot, r, **o: et.make(dict(r, slot=slot), load, et.Options(**o))
    shadow = {"lut": None, "brightness": 0.5, "saturation": 1.0}
    bml = {"kind": "cloth", "D": "d", "P": "p", "tint": [1, 1, 1], "alpha": False, "shadow": shadow}

    img["d"], img["p"] = flat(0.8, 0.4, 0.2, 0.3), flat(0.7, 0.5, 1.0, 0.9)
    lit = make("AlbedoMap", bml)
    assert np.allclose(lit[0, 0], (0.8, 0.4, 0.2, 1.0), atol=2e-3), lit[0, 0]
    assert np.allclose(make("AlbedoMap", dict(bml, alpha=True))[..., 3], 0.3)
    # mask 0 at full strength is exactly the shadow colour; at 0 nothing happens
    img["p"] = flat(0.7, 0.5, 0.0, 0.9)
    full = make("AlbedoMap", bml, shadow=1.0)
    want = et.to_srgb(et.to_linear(img["d"][..., :3]) * 0.5)
    assert np.allclose(full[..., :3], want, atol=1e-3)
    assert np.allclose(make("AlbedoMap", bml, shadow=0.0)[..., :3], lit[..., :3])
    # skin takes the mask from D.a and never writes it as opacity
    skin = make("AlbedoMap", dict(bml, kind="skin", P=None), shadow=1.0)
    assert skin[0, 0, 0] < 0.79 and skin[0, 0, 3] == 1.0
    # hair highlight: screened by P.g
    hair = make("AlbedoMap", dict(bml, kind="hair"), shadow=0.0, hair_highlight=0.2)
    assert np.allclose(hair[..., 0], 0.8 + 0.2 * 0.5 * 0.2, atol=2e-3)

    # an identity LUT returns its input
    g = np.arange(32, dtype=np.float32) / 31.0
    lut = np.zeros((32, 1024, 3), dtype=np.float32)
    for b in range(32):
        lut[:, b * 32:b * 32 + 32, 0] = g[None, :]
        lut[:, b * 32:b * 32 + 32, 1] = g[::-1, None]
        lut[:, b * 32:b * 32 + 32, 2] = g[b]
    lin = et.to_linear(np.random.default_rng(1).random((300, 5, 3)).astype(np.float32))
    assert np.allclose(et.shadow_lut(lin, lut), et.to_srgb(lin), atol=2e-3)

    # RMT: roughness = 1 - smoothness, metal only on cloth, translucency 0
    rmt = make("RMTMap", {"P": "p", "metal": True})
    assert np.allclose(rmt[0, 0], (0.1, 0.7, 0.0, 1.0), atol=1e-6)
    assert make("RMTMap", {"P": "p", "metal": False})[0, 0, 1] == 0.0
    assert np.allclose(make("RMTMap", {"P": None, "metal": False, "rough": 0.75})[0, 0], (0.75, 0, 0, 1))
    img["m"] = flat(1, 0, 0, 1)
    img["m"][:4] = 0.0
    img["rough"] = flat(0, 0, 0, 0.2)
    coat = make("RMTMap", {"P": "rough", "metal": True, "coat": 0.1, "coat_mask": "m"})
    assert np.allclose(coat[0, 0, 0], 0.8) and np.allclose(coat[7, 0, 0], 0.1)

    # NM: x = r * a, green flipped on request, B stays 0 (EFX emissive mask)
    img["n"] = flat(1.0, 0.7, 0.9, 0.6)
    n = {"N": "n", "split": False, "scale": 1.0}
    assert np.allclose(make("NormalMap", n)[0, 0], (0.6, 0.3, 0.0, 1.0), atol=1e-6)
    assert np.allclose(make("NormalMap", n, flip_g=False)[0, 0, 1], 0.7)
    assert np.allclose(make("NormalMap", dict(n, split=True))[0, 0, 0], 1.0)

    # iris: the cap shows turned by 180 degrees, inside the disc only
    img["d"], img["cap"] = flat(0, 0, 0, 0, size=64), flat(0, 0, 0, 0, size=64)
    img["cap"][40:56, 8:24] = (0, 0, 0, 1)                      # bottom left of the cap
    iris = make("AlbedoMap", {"kind": "eye", "D": "d", "tint": [1, 1, 1], "alpha": False,
                              "scatter": [1, 1, 1], "cap": "cap", "cap_color": [1, 1, 1, 1],
                              "cap_scale": 1.0, "cap_st": [1, 1, 0, 0]})[..., 0]
    ys, xs = np.nonzero(iris > 0.5)
    assert len(ys) and ys.mean() < 32 < xs.mean(), (ys.mean(), xs.mean())
    assert iris[0, 0] == 0.0 and iris[-1, -1] == 0.0

    # sources of different sizes meet at the largest
    img["small"], img["big"] = flat(0.5, 0.5, 0.5, 1, size=4), flat(0.5, 0.5, 1, 1, size=16)
    assert make("AlbedoMap", dict(bml, D="small", P="big")).shape == (16, 16, 4)
    ramp = np.arange(16, dtype=np.float32).reshape(1, 16, 1).repeat(16, 0)
    assert np.allclose(et.resize(ramp, 8, 8)[0, :, 0], np.arange(8) * 2 + 0.5)
    print("  channel maths                OK")


def test_slots_exist(et):
    text = open(os.path.join(_harness.ROOT, "games/mhwi/mrl3_tex_processor.py"), encoding="utf-8").read()
    for slot, abbrev in et.ABBREV.items():
        assert re.search(r"'%s':\s+'%s'" % (slot, abbrev), text), (slot, abbrev)
    print("  slot names                   OK -> same as the material processor's")


def test_presets(et):
    folder = os.path.join(_harness.ROOT, "assets", "mhwi", "mrl3_presets")
    for name in list(et._PRESETS.values()) + [et.BLENDED_PRESET, "Efld_body", "Efld_face"]:
        with open(os.path.join(folder, name + ".json"), encoding="utf-8") as f:
            data = json.load(f)
        for m in data["Map List"]:
            assert m["value"].startswith("Assets\\") or m["value"] == "snow_Col_CMM", (name, m)
        names = {m["name"] for m in data["Map List"]}
        assert set(et.SLOTS) <= names, name
    print("  presets                      OK -> bundled, no author paths")


def run():
    et = _harness.load_standalone("endfield_tex", "games/mhwi/endfield_tex.py")
    test_pairing(et)
    test_guess(et)
    test_maths(et)
    test_slots_exist(et)
    test_presets(et)
    print("test_endfield_tex: PASS")


if __name__ == "__main__":
    run()
