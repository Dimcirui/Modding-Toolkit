"""lilToon material parameters -> MDF edits and textures for the lilToon replica templates.

    python -I converter/lil_mdf_params.py <avatar.json> <unity project root> <out dir>         --index <material>=<mdf2 material index> [...] --tex-prefix Art/<author>/<model>/LIL/ [--game wilds|oni|re4|re9]

Per lilToon group the values are computed as rows (LIL_RimParam, LIL_ShadowParam, ...); --game wilds and re9 then
write them to the v2 interface's named parameters (re9_v2). Per material:
  <name>_LILMASKSHADOW.png  R/G/B = _ShadowBorderMask 1st/2nd/3rd, A = _ShadowStrengthMask      -> LIL_MaskShadow (v2)
  <name>_LILMASKLAYER.png   R/G = _Main2nd/3rdBlendMask, B/A = _MatCap/_MatCap2ndBlendMask      -> LIL_MaskLayer (v2)
  <name>_LILMASKRIM.png     R = _RimColorTex, G = _RimShadeMask, B = _BacklightColorTex, A = _ShadowBlurMask
                                                                                                 -> LIL_MaskRim (v2)
  (oni / re4: the same channels as _LILMASK (rim, matcap, backlight, blur), _LILMASK2 (main2nd, border 1st/2nd,
   strength) and _LILMASK3 (matcap2nd, main3rd, rim shade, border 3rd))
  <name>_LILMASK4.png R = _SmoothnessTex, G = _MetallicGlossMap, B = _Bump2ndScaleMask (only with Reflection or
                      Normal 2nd)                                                                -> LIL_MaskSurface / LIL_Mask4Map
  <name>_GLITTER.png, _REFL.png, _BUMP2.png (RGB, DirectX: Unity's OpenGL green inverted), _SHADOW1/2/3.png,
  _MATCAP.png, _MATCAP2.png, _MAIN2ND.png, _MAIN3RD.png: the lilToon colour maps, only where the effect is used
  <name>_EMI.png      _EmissionMap x _EmissionBlendMask, with Emission 2nd baked in               -> LIL_EmissionTex
mdf_actions.json holds workbench_edit_mdf actions (set_master, set_property, set_slot by name).
Shadow, border colour, backlight, the rim shadow mask, specular and the glitter's light angle need the game's light
script (writes LIL_Auto_LightDir / LIL_LightDir); without it they stay off.
--size 0 (default) writes the masks and the emission map at the largest size of the material's source textures that
feed them; a mask that comes out uniform is written at 8 px. Layer, MatCap, shadow colour and other colour maps keep
their source size.
Convert the PNGs with $SKILL_TOOLS/mdf/png_to_tex.py (--srgb _MATCAP _EMI _EMI2 _MAIN2ND _MAIN3RD _SHADOW1 _SHADOW2 _SHADOW3 _GLITTER _REFL;
the masks and _BUMP2 are linear; _MATCAP also matches _MATCAP2).
--game wilds (default) writes the actions for Wilds_lilToon2 (build/wilds/v2/spec_wilds.py, fragment
shaders/lil_toon_wilds2.hlsl): the RE9 v2 names and masks, _Color into ColorParam (with .a: the alpha of the dither
transparency), AlphaTest_Ref 0.1, no LIL_Auto_Time
(the template reads the engine time); LIL_LightLimit is the --light-limit limit; values the template fixes (the
calibration and strength of the light limit, the Main 2nd / 3rd, MatCap 2nd and glitter ST, --normal-cos /
--normal-view) are reported as not converted when they differ.
--game oni writes actions for Oni_LIL_Toon2 (Onimusha: V_Chara_PL_Cloth_ALP + 59 LIL_* rows and 18 appended LIL_*
slots, fragment shaders/lil_toon_oni.hlsl): textures as {"action": "set_slot", "name", "path"} by slot
name, no native switches, Normal 2nd in DirectX encoding. Emission is not baked: <name>_EMI.png / _EMIMASK.png
(_EmissionMap / _EmissionBlendMask) and <name>_EMI2.png / _EMI2MASK.png (Emission 2nd) keep their source size and
go to LIL_EmissiveMap / LIL_EmissionMaskMap / LIL_Emission2ndMap / LIL_Emission2ndMaskMap, with the Unity ST,
ScrollRotate and Blink values in the LIL_Emission* rows (scrolling and blinking need LIL_Time from the script).
--game re4 writes the same named-slot actions for LIL_Toon_RE4 (Character_Detail_Expensive_8weight + LIL_* rows and
13 appended slots), without LIL_LightLimit (the template has no such row) and with ImperfectDetail_Enable,
WrinkleIntensity and Sheen at 0 (they would read the reused slots or overwrite the emission).
--game re4v2 writes the actions for RE4_lilToon2 (build/re4/v2/spec_re4.py, fragment shaders/lil_toon_re4_2.hlsl):
the RE9 v2 names and masks, _Color into BaseColor, AlphaTestRef 0.1, no LIL_LightLimit (the template has none) and no
LIL_Auto_Time (the template reads the engine time); the native record parameters (blood, stain, scar) keep the
preset's values. --game re4 keeps writing the v1 LIL_Toon_RE4 / RE4_lilToon v3.6 actions.
--game re9 writes the actions for RE9_lilToon_Record (v2: Ch_Default_Record + named LIL_* parameters and 15 slots,
build/re9/v2/spec_v2.py, fragment shaders/lil_toon_re9_record.hlsl): the rows computed per lilToon group go to the
named parameters (RE9_V2), the masks are regrouped into <name>_LILMASKSHADOW (R/G/B _ShadowBorderMask 1st/2nd/3rd,
A _ShadowStrengthMask), _LILMASKLAYER (R/G _Main2nd/3rdBlendMask, B/A _MatCap/_MatCap2ndBlendMask) and _LILMASKRIM
(R _RimColorTex, G _RimShadeMask, B _BacklightColorTex, A _ShadowBlurMask); _LILMASK4 goes to LIL_MaskSurface. _Color
goes into BaseColor, AlphaTestRef 0.1; values the template fixes (LightLimit, the Main 2nd / 3rd, MatCap 2nd and
glitter ST, --normal-cos / --normal-view) are reported as not converted when they differ.
"""
import argparse
import json
import os

import numpy as np
try:
    from PIL import Image
except ImportError:   # a host without Pillow (Blender) sets an Image-compatible module here
    Image = None

MASTER = "MaterialShader/Variation/Wilds_lilToon2.mmtr"
MASTER_ONI = "MaterialShader/Dimcirui/Oni_LIL_Toon2.mmtr"
MASTER_RE4 = "_Chainsaw/MasterMaterial/Dimcirui/RE4_lilToon.mmtr"
MASTER_RE4V2 = "_Chainsaw/MasterMaterial/Dimcirui/RE4_lilToon2.mmtr"
MASTER_RE9 = "MaterialShader/Dimcirui/RE9_lilToon_Record.mmtr"
NULL_GRAY = "systems/rendering/NullGray.tex"
NULL_WHITE = "systems/rendering/NullWhite.tex"
NULL_NR = "systems/rendering/NullNormalRoughness.tex"   # RGB flat normal (128, 128, 255), A 0.5


# RE9_lilToon_Record (v2; build/re9/v2/spec_v2.py): the rows computed below, by lilToon group, go to v2's named parameters.
# (row, lane); lane None = the whole float4 row; a list = per component, None keeps the preset's value.
RE9_V2 = {
    "LIL_LightMin": ("LIL_Light", 0), "LIL_ShadowSideDim": ("LIL_MiscParam", 3),
    "LIL_ShadowColor": [("LIL_ShadowColor", 0), ("LIL_ShadowColor", 1), ("LIL_ShadowColor", 2), None],
    "LIL_Shadow2ndColor": ("LIL_Shadow2ndColor", None), "LIL_Shadow3rdColor": ("LIL_Shadow3rdColor", None),
    "LIL_ShadowBorderColor": ("LIL_ShadowBorderColor", None), "LIL_ShadowAOShift": ("LIL_ShadowAOShift", None),
    "LIL_Shadow1Border": ("LIL_ShadowParam", 0), "LIL_Shadow1Blur": ("LIL_ShadowParam", 1),
    "LIL_Shadow2Border": ("LIL_ShadowParam", 2), "LIL_Shadow2Blur": ("LIL_ShadowParam", 3),
    "LIL_Shadow3Border": ("LIL_ShadowParam4", 0), "LIL_Shadow3Blur": ("LIL_ShadowParam4", 1),
    "LIL_ShadowStrength": ("LIL_ShadowParam2", 0), "LIL_ShadowBorderRange": ("LIL_ShadowParam2", 1),
    "LIL_ShadowMainStrength": ("LIL_ShadowParam2", 2), "LIL_ShadowNormalStrength": ("LIL_ShadowParam2", 3),
    "LIL_ShadowPostAO": ("LIL_ShadowParam3", 0), "LIL_Shadow3AOScale": ("LIL_ShadowParam4", 2),
    "LIL_Shadow3AOOffset": ("LIL_ShadowParam4", 3), "LIL_UseShadow1Tex": ("LIL_ShadowParam3", 1),
    "LIL_UseShadow2Tex": ("LIL_ShadowParam3", 2), "LIL_UseShadow3Tex": ("LIL_ShadowParam3", 3),
    "LIL_Main2ndColor": ("LIL_Main2ndColor", None), "LIL_Main3rdColor": ("LIL_Main3rdColor", None),
    "LIL_Main2ndBlendMode": ("LIL_Main2ndParam", 0), "LIL_Main2ndEnableLighting": ("LIL_Main2ndParam", 1),
    "LIL_Main3rdBlendMode": ("LIL_Main3rdParam", 0), "LIL_Main3rdEnableLighting": ("LIL_Main3rdParam", 1),
    "LIL_MatCapColor": ("LIL_MatCapColor", None), "LIL_MatCapST": ("LIL_MatCapST", None),
    "LIL_MatCap2ndColor": ("LIL_MatCap2ndColor", None), "LIL_MatCapBlend": ("LIL_MatCapParam", 0),
    "LIL_MatCapBlendMode": ("LIL_MatCapParam", 1), "LIL_MatCapMainStrength": ("LIL_MatCapParam", 2),
    "LIL_MatCapZRotCancel": ("LIL_MatCapParam", 3), "LIL_MatCapNormalStrength": ("LIL_RimParam2", 3),
    "LIL_MatCap2ndBlend": ("LIL_MatCap2ndParam", 0), "LIL_MatCap2ndBlendMode": ("LIL_MatCap2ndParam", 1),
    "LIL_MatCap2ndMainStrength": ("LIL_MatCap2ndParam", 2), "LIL_MatCap2ndZRotCancel": ("LIL_MatCap2ndParam", 3),
    "LIL_MatCap2ndNormalStrength": ("LIL_MiscParam", 1), "LIL_RimColor": ("LIL_RimColor", None),
    "LIL_RimShadeColor": ("LIL_RimShadeColor", None), "LIL_RimBorder": ("LIL_RimParam", 0),
    "LIL_RimBlur": ("LIL_RimParam", 1), "LIL_RimFresnelPower": ("LIL_RimParam", 2),
    "LIL_RimMainStrength": ("LIL_RimParam", 3), "LIL_RimBlendMode": ("LIL_RimParam2", 0),
    "LIL_RimShadowMask": ("LIL_RimParam2", 1), "LIL_RimNormalStrength": ("LIL_RimParam2", 2),
    "LIL_RimBackfaceMask": ("LIL_MiscParam", 0), "LIL_RimShadeBorder": ("LIL_RimShadeParam", 0),
    "LIL_RimShadeBlur": ("LIL_RimShadeParam", 1), "LIL_RimShadeFresnelPower": ("LIL_RimShadeParam", 2),
    "LIL_RimShadeNormalStrength": ("LIL_RimShadeParam", 3), "LIL_BacklightColor": ("LIL_BacklightColor", None),
    "LIL_BacklightBorder": ("LIL_BacklightParam", 0), "LIL_BacklightBlur": ("LIL_BacklightParam", 1),
    "LIL_BacklightDirectivity": ("LIL_BacklightParam", 2), "LIL_BacklightViewStrength": ("LIL_BacklightParam", 3),
    "LIL_BacklightNormalStrength": ("LIL_ShadowColor", 3), "LIL_ReflectionColor": ("LIL_ReflectionColor", None),
    "LIL_Smoothness": ("LIL_ReflectionParam", 0), "LIL_Metallic": ("LIL_ReflectionParam", 1),
    "LIL_Reflectance": ("LIL_ReflectionParam", 2), "LIL_GSAAStrength": ("LIL_ReflectionParam", 3),
    "LIL_ApplySpecular": ("LIL_ReflectionParam2", 0), "LIL_SpecularToon": ("LIL_ReflectionParam2", 1),
    "LIL_SpecularBorder": ("LIL_ReflectionParam2", 2), "LIL_SpecularBlur": ("LIL_ReflectionParam2", 3),
    "LIL_ApplyReflection": ("LIL_ReflectionParam3", 0), "LIL_SpecularNormalStrength": ("LIL_ReflectionParam3", 1),
    "LIL_ReflectionBlendMode": ("LIL_ReflectionParam3", 3), "LIL_GlitterColor": ("LIL_GlitterColor", None),
    "LIL_GlitterTileX": ("LIL_GlitterParams1", 0), "LIL_GlitterTileY": ("LIL_GlitterParams1", 1),
    "LIL_GlitterSize": ("LIL_GlitterParams1", 2), "LIL_GlitterContrast": ("LIL_GlitterParams1", 3),
    "LIL_GlitterSpeed": ("LIL_GlitterParams2", 0), "LIL_GlitterAngleLimit": ("LIL_GlitterParams2", 1),
    "LIL_GlitterLightDirWeight": ("LIL_GlitterParams2", 2), "LIL_GlitterColorRandom": ("LIL_GlitterParams2", 3),
    "LIL_GlitterMainStrength": ("LIL_GlitterParam3", 0), "LIL_GlitterNormalStrength": ("LIL_GlitterParam3", 1),
    "LIL_GlitterPostContrast": ("LIL_GlitterParam3", 2), "LIL_GlitterSensitivity": ("LIL_GlitterParam3", 3),
    "LIL_GlitterEnableLighting": ("LIL_GlitterParam4", 0), "LIL_GlitterShadowMask": ("LIL_GlitterParam4", 1),
    "LIL_GlitterBackfaceMask": ("LIL_GlitterParam4", 2), "LIL_GlitterScaleRandomize": ("LIL_GlitterParam4", 3),
    "LIL_Bump2ndST": ("LIL_Bump2ndST", None), "LIL_Bump2ndScale": ("LIL_Bump2ndParam", 0),
    "LIL_Bump2ndUseMask": ("LIL_Bump2ndParam", 1), "LIL_EmissionColor": ("LIL_EmissionColor", None),
    "LIL_DebugView": ("LIL_Switch", 1), "LIL_Auto_LightDir": ("LIL_LightDir", None),
    "LIL_Auto_Time": ("LIL_Time", None)}
# rows v2 fixes in the shader: (row, lane or None) -> value; other values are reported as not converted
RE9_V2_FIXED = {("LIL_Switch", 0): 1, ("LIL_Switch", 2): 1, ("LIL_Switch", 3): 0, ("LIL_Light", 1): .8, ("LIL_Light", 2): 1,
                ("LIL_Light", 3): 1, ("LIL_MiscParam", 2): 0, ("LIL_LightLimit", 0): .9, ("LIL_LightLimit", 1): .318,
                ("LIL_LightLimit", 2): 1, ("LIL_Main2ndST", None): [1, 1, 0, 0], ("LIL_Main3rdST", None): [1, 1, 0, 0],
                ("LIL_MatCap2ndST", None): [1, 1, 0, 0], ("LIL_GlitterColorST", None): [1, 1, 0, 0]}
RE9_V2_SLOTS = {"LIL_Main2nd": "LIL_Main2ndTex", "LIL_Main3rd": "LIL_Main3rdTex", "LIL_Shadow1st": "LIL_Shadow1stTex",
                "LIL_Shadow2nd": "LIL_Shadow2ndTex", "LIL_Shadow3rd": "LIL_Shadow3rdTex", "LIL_MatCapMap": "LIL_MatCapTex",
                "LIL_MatCap2nd": "LIL_MatCap2ndTex", "LIL_ReflectionColorMap": "LIL_ReflectionColorTex",
                "LIL_GlitterColorMap": "LIL_GlitterColorTex", "LIL_Bump2ndMap": "LIL_Bump2ndTex",
                "LIL_EmissiveMap": "LIL_EmissionTex", "LIL_Mask4Map": "LIL_MaskSurface"}
# v2 masks: channel <- (mask array, channel) of the masks built below (mask = _LILMASK, mask2, mask3)
RE9_V2_MASKS = (("LIL_MaskShadow", "_LILMASKSHADOW", (("mask2", 1), ("mask2", 2), ("mask3", 3), ("mask2", 3))),
                ("LIL_MaskLayer", "_LILMASKLAYER", (("mask2", 0), ("mask3", 1), ("mask", 1), ("mask3", 0))),
                ("LIL_MaskRim", "_LILMASKRIM", (("mask", 0), ("mask3", 2), ("mask", 2), ("mask", 3))))


# the same v2 interface on each game: master, the native albedo multiplier and alpha-test reference, script-written time
# and the rows the game keeps as parameters (Wilds: the light script's two options)
V2_GAME = {"re9": dict(master=MASTER_RE9, color="BaseColor", alpha_ref="AlphaTestRef", time=True, extra={}),
           "re4v2": dict(master=MASTER_RE4V2, color="BaseColor", alpha_ref="AlphaTestRef", time=False, extra={}),
           "wilds": dict(master=MASTER, color="ColorParam", alpha_ref="AlphaTest_Ref", time=False,
                         extra={"LIL_LightLimit": ("LIL_LightLimit", 0), "LIL_NativeNormalBlend": ("LIL_MiscParam", 2)})}


def re9_v2(actions, idx, masks, out, prefix, name, unsupported, game="re9"):
    """Rewrite material idx's actions for the v2 interface (RE9_lilToon_Record, Wilds_lilToon2): row properties ->
    named parameters, slots -> v2 names, _LILMASK / 2 / 3 -> the regrouped v2 masks (written here)."""
    gv = V2_GAME[game]
    mine = [x for x in actions if x["material_index"] == idx]
    actions[:] = [x for x in actions if x["material_index"] != idx]
    rows = {x["name"]: x["values"] for x in mine if x["action"] == "set_property"}

    def prop(n, v):
        actions.append(dict(material_index=idx, action="set_property", name=n, values=[float(x) for x in v]))

    actions.append(dict(material_index=idx, action="set_master", path=gv["master"]))
    prop(gv["color"], rows[gv["color"]])
    prop(gv["alpha_ref"], [0.1])
    for n, src in {**RE9_V2, **gv["extra"]}.items():
        if n == "LIL_Auto_Time" and not gv["time"]:
            continue
        if isinstance(src, tuple):
            row, lane = src
            if row in rows:
                prop(n, rows[row] if lane is None else [rows[row][lane]])
        elif src[0][0] in rows:
            prop(n, [rows[r][c] for r, c in src[:3]] + [1.0])   # LIL_ShadowColor: .a unused in v2
    for (row, lane), want in RE9_V2_FIXED.items():
        if (row, lane) in gv["extra"].values():
            continue
        got = rows.get(row) if lane is None else rows.get(row, [None] * 4)[lane]
        if got is not None and np.any(np.abs(np.subtract(got, want)) > 1e-4):
            unsupported.append(f"{row}{'' if lane is None else '.' + 'xyzw'[lane]} = {got} (v2 fixes {want})")
    for x in mine:
        if x["action"] == "set_slot" and x["name"] in RE9_V2_SLOTS:
            actions.append(dict(x, name=RE9_V2_SLOTS[x["name"]]))
    for slot, suffix, chans in RE9_V2_MASKS:
        save_mask(np.stack([masks[m][..., c] for m, c in chans], -1), os.path.join(out, name + suffix + ".png"))
        actions.append(dict(material_index=idx, action="set_slot", name=slot, path=prefix + name + suffix + ".tex"))


def load(root, asset):
    return Image.open(os.path.join(root, asset.replace("/", os.sep)))


def lum(img, size):
    a = np.asarray(img.convert("RGB").resize(size, Image.BILINEAR)).astype(np.float32)
    return a.mean(-1)


def channels(img, size):
    return np.asarray(img.convert("RGBA").resize(size, Image.BILINEAR)).astype(np.float32)


# lilToon textures that feed the generated masks and the emission map (for --size 0)
MASK_SOURCES = ("_RimColorTex", "_MatCapBlendMask", "_BacklightColorTex", "_ShadowBlurMask", "_Main2ndBlendMask",
                "_Main3rdBlendMask", "_ShadowBorderMask", "_ShadowStrengthMask", "_MatCap2ndBlendMask", "_RimShadeMask",
                "_SmoothnessTex", "_MetallicGlossMap", "_Bump2ndScaleMask", "_EmissionMap", "_EmissionBlendMask",
                "_Emission2ndMap", "_Emission2ndBlendMask")


def save_mask(arr, path):
    """A uniform mask carries no detail: write it at 8 px (the smallest side the game accepts)."""
    if (arr == arr[:1, :1]).all():
        arr = np.broadcast_to(arr[:1, :1], (8, 8) + arr.shape[2:]).copy()
    Image.fromarray(arr).save(path)


def to_lin(c):
    c = c / 255.0
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.round(255 * np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)).astype(np.uint8)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("avatar")
    ap.add_argument("unity_root")
    ap.add_argument("out")
    ap.add_argument("--index", nargs="+", required=True, help="<material>=<mdf2 material index>")
    ap.add_argument("--tex-prefix", required=True)
    ap.add_argument("--size", type=int, default=0,
                    help="mask / emission map size; 0 = the largest source texture that feeds them")
    ap.add_argument("--normal-cos", type=float, default=0.8, help="N.L of the turned normal (engine light level)")
    ap.add_argument("--normal-view", type=float, default=0.0,
                    help="view weight of the turned normal (0 keeps Capcom's camera fill light independent of the view)")
    ap.add_argument("--light-limit", type=float, nargs=3, default=(0.9, 0.318, 1.0), metavar=("LIMIT", "PER_LUX", "STRENGTH"),
                    help="LIL_LightLimit (lilToon _LightMaxLimit approximation; LIMIT 0 turns it off)")
    ap.add_argument("--shadow-cut", type=float, default=0.75,
                    help="LIL_MiscParam.w: fraction of the turned N.L removed in the toon shadow")
    ap.add_argument("--game", choices=("wilds", "oni", "re4", "re4v2", "re9"), default="wilds")
    a = ap.parse_args(argv)
    v2 = a.game in V2_GAME   # Wilds_lilToon2, RE9_lilToon_Record: named parameters (re9_v2)
    d = json.load(open(a.avatar, encoding="utf-8"))
    mats = {m["name"]: m for m in d["materials"]}
    os.makedirs(a.out, exist_ok=True)
    actions, report = [], {}
    for spec in a.index:
        name, idx = spec.rsplit("=", 1)
        idx = int(idx)
        m = mats[name]
        f, c, tex = m["floats"], m["colors"], m["textures"]
        g = lambda k, dv=0.0: float(f.get(k, dv))
        col = lambda k, dv=(1, 1, 1, 1): [float(x) for x in c.get(k, dv)]
        asset = lambda k: (tex.get(k) or {}).get("asset")
        r = report[name] = dict(index=idx, asset=m["asset"], shader=m["shader"])
        # lilToon ignores the normal map without _UseBumpMap and scales it by _BumpScale; the NRRO is baked at full
        # strength, so every *NormalStrength is scaled instead.
        bump = min(g("_BumpScale", 1), 1) if g("_UseBumpMap") > 0 else 0
        ns = lambda k: g(k, 1) * bump
        if a.size:
            size = (a.size, a.size)
        else:
            dims = [load(a.unity_root, asset(k)).size for k in MASK_SOURCES if asset(k)]
            size = (max(d[0] for d in dims), max(d[1] for d in dims)) if dims else (8, 8)
        r["mask_size"] = list(size)

        def prop(n, v):
            actions.append(dict(material_index=idx, action="set_property", name=n, values=[float(x) for x in v]))

        def slot_path(n, path):
            actions.append(dict(material_index=idx, action="set_slot", name=n, path=path))

        off = NULL_GRAY
        own = {"LIL_MatCapMap": off, "LIL_Main2nd": off, "LIL_Shadow1st": off, "LIL_Shadow2nd": off,
               "LIL_MatCap2nd": off, "LIL_Main3rd": off, "LIL_GlitterColorMap": NULL_WHITE,
               "LIL_Shadow3rd": off, "LIL_Bump2ndMap": NULL_NR if v2 else NULL_WHITE,
               "LIL_ReflectionColorMap": NULL_WHITE, "LIL_Mask4Map": NULL_WHITE}
        unsupported = []

        master = dict(wilds=MASTER, oni=MASTER_ONI, re4=MASTER_RE4, re4v2=MASTER_RE4V2, re9=MASTER_RE9)[a.game]
        actions.append(dict(material_index=idx, action="set_master", path=master))
        color = col("_Color")
        if v2:
            # Wilds: ColorParam.a scales the alpha (ATOS.R) of the dither transparency, as lilToon's _Color.a
            prop(V2_GAME[a.game]["color"], color[:3] + [color[3] if a.game == "wilds" else 1])
        elif color[:3] != [1, 1, 1]:
            unsupported.append("_Color (the native albedo is used as it is)")
        prop("LIL_Switch", [1, 0, 1, a.normal_view])
        prop("LIL_Light", [g("_LightMinLimit", 0.05), a.normal_cos, 1, 1])
        if a.game == "re4v2":
            pass   # no light limit and no detail / wrinkle / Sheen parameters in RE4_lilToon2
        elif a.game != "re4":
            prop("LIL_LightLimit", list(a.light_limit) + [0])
        else:
            for n in ("ImperfectDetail_Enable", "WrinkleIntensity", "Sheen"):
                prop(n, [0])
        prop("LIL_Time", [0, 0, 0, 0])

        hw = (size[1], size[0])   # size is PIL's (width, height); arrays are (rows, columns)
        mask = np.full(hw + (4,), 255, np.uint8)
        mask2 = np.full(hw + (4,), 255, np.uint8)
        mask3 = np.full(hw + (4,), 255, np.uint8)
        mask4 = np.full(hw + (4,), 255, np.uint8)
        use_mask4 = False

        def st_of(k):
            st = tex.get(k, {})
            return list(st.get("scale", [1, 1])) + list(st.get("offset", [0, 0]))

        def save_tex(k, slot, suffix):
            if asset(k):
                img = load(a.unity_root, asset(k)).convert("RGBA")
                if suffix == "_BUMP2":
                    px = np.asarray(img).copy()
                    px[..., 1] = 255 - px[..., 1]
                    img = Image.fromarray(px)
                img.save(os.path.join(a.out, name + suffix + ".png"))
                own[slot] = a.tex_prefix + name + suffix + ".tex"
                return True
            return False

        # Main 2nd / 3rd: UV0 with their ST; decal, angle, other UV modes and dissolve are not converted.
        for nth, colour, mask_img, ch, suffix in (("2nd", "_Color2nd", mask2, 0, "_MAIN2ND"), ("3rd", "_Color3rd", mask3, 1, "_MAIN3RD")):
            key = "_Main" + nth
            use_main = g("_Use" + key[1:] + "Tex") > 0
            if use_main:
                prop("LIL" + key + "Color", col(colour))
                st = tex.get(key + "Tex", {})
                prop("LIL" + key + "ST", list(st.get("scale", [1, 1])) + list(st.get("offset", [0, 0])))
                prop("LIL" + key + "Param", [g(key + "TexBlendMode"), g(key + "EnableLighting", 1), 0, 0])
            if use_main:
                if asset(key + "Tex"):
                    load(a.unity_root, asset(key + "Tex")).convert("RGBA").save(os.path.join(a.out, name + suffix + ".png"))
                    own["LIL" + key] = a.tex_prefix + name + suffix + ".tex"
                if asset(key + "BlendMask"):
                    mask_img[..., ch] = np.round(channels(load(a.unity_root, asset(key + "BlendMask")), size)[..., 0])
                unsupported += [k for k in (key + "TexIsDecal", key + "Tex_UVMode", key + "TexAngle", key + "TexIsMSDF")
                                if g(k) != 0]
                if col(key + "DissolveParams", (0, 0, 0, 0))[0] != 0:
                    unsupported.append(key + "DissolveParams")
                r["main" + nth] = dict(color=col(colour), tex=asset(key + "Tex"), mask=asset(key + "BlendMask"))
            else:
                prop("LIL" + key + "Color", [0, 0, 0, 0])
                prop("LIL" + key + "ST", [1, 1, 0, 0])
                prop("LIL" + key + "Param", [0, 1, 0, 0])
        use_rim, use_cap = g("_UseRim") > 0, g("_UseMatCap") > 0
        if use_rim:
            rc = col("_RimColor")
            prop("LIL_RimColor", rc)
            prop("LIL_RimParam", [g("_RimBorder", .5), g("_RimBlur", .65), g("_RimFresnelPower", 3.5), g("_RimMainStrength")])
            prop("LIL_RimParam2", [g("_RimBlendMode", 1), g("_RimShadowMask", .5), ns("_RimNormalStrength"), ns("_MatCapNormalStrength")])
            if asset("_RimColorTex"):
                mask[..., 0] = np.round(lum(load(a.unity_root, asset("_RimColorTex")), size))
            r["rim"] = dict(color=rc, tex=asset("_RimColorTex"), shadow_mask_dropped=g("_RimShadowMask", .5))
        else:
            prop("LIL_RimColor", [0, 0, 0, 0])
            prop("LIL_RimParam2", [0, 0, ns("_RimNormalStrength"), ns("_MatCapNormalStrength")])
        if use_cap:
            cc = col("_MatCapColor")
            prop("LIL_MatCapColor", cc)
            prop("LIL_MatCapParam", [g("_MatCapBlend", 1), g("_MatCapBlendMode", 1), g("_MatCapMainStrength"), g("_MatCapZRotCancel", 1)])
            st = tex.get("_MatCapTex", {})
            prop("LIL_MatCapST", list(st.get("scale", [1, 1])) + list(st.get("offset", [0, 0])))
            if asset("_MatCapBlendMask"):
                mask[..., 1] = np.round(lum(load(a.unity_root, asset("_MatCapBlendMask")), size))
            cap = load(a.unity_root, asset("_MatCapTex")).convert("RGBA")
            cap.save(os.path.join(a.out, name + "_MATCAP.png"))
            own["LIL_MatCapMap"] = a.tex_prefix + name + "_MATCAP.tex"
            r["matcap"] = dict(color=cc, tex=asset("_MatCapTex"), mask=asset("_MatCapBlendMask"),
                               shadow_mask_dropped=g("_MatCapShadowMask"))
        else:
            prop("LIL_MatCapColor", [0, 0, 0, 0])
        if g("_UseMatCap2nd") > 0:
            prop("LIL_MatCap2ndColor", col("_MatCap2ndColor"))
            prop("LIL_MatCap2ndParam", [g("_MatCap2ndBlend", 1), g("_MatCap2ndBlendMode", 1), g("_MatCap2ndMainStrength"),
                                        g("_MatCap2ndZRotCancel", 1)])
            st = tex.get("_MatCap2ndTex", {})
            prop("LIL_MatCap2ndST", list(st.get("scale", [1, 1])) + list(st.get("offset", [0, 0])))
            if asset("_MatCap2ndBlendMask"):
                mask3[..., 0] = np.round(lum(load(a.unity_root, asset("_MatCap2ndBlendMask")), size))
            if asset("_MatCap2ndTex"):
                load(a.unity_root, asset("_MatCap2ndTex")).convert("RGBA").save(os.path.join(a.out, name + "_MATCAP2.png"))
                own["LIL_MatCap2nd"] = a.tex_prefix + name + "_MATCAP2.tex"
            r["matcap2nd"] = dict(color=col("_MatCap2ndColor"), tex=asset("_MatCap2ndTex"), mask=asset("_MatCap2ndBlendMask"))
        else:
            prop("LIL_MatCap2ndColor", [0, 0, 0, 0])
            prop("LIL_MatCap2ndParam", [0, 0, 0, 1])
            prop("LIL_MatCap2ndST", [1, 1, 0, 0])
        # Rim Shade (multiplies the shaded colour at the rim) and the rim backface mask.
        if g("_UseRimShade") > 0:
            prop("LIL_RimShadeColor", col("_RimShadeColor", (.5, .5, .5, 1)))
            prop("LIL_RimShadeParam", [g("_RimShadeBorder", .5), g("_RimShadeBlur", 1), g("_RimShadeFresnelPower", 1),
                                       ns("_RimShadeNormalStrength")])
            if asset("_RimShadeMask"):
                mask3[..., 2] = np.round(channels(load(a.unity_root, asset("_RimShadeMask")), size)[..., 0])
        else:
            prop("LIL_RimShadeColor", [1, 1, 1, 0])
            prop("LIL_RimShadeParam", [.5, 1, 1, 1])
        # z 0 keeps the turned GBuffer normal; w cuts its N.L in the toon shadow (engine self-shadow is dithered).
        prop("LIL_MiscParam", [g("_RimBackfaceMask", 1) if use_rim else 0, ns("_MatCap2ndNormalStrength"), 0, a.shadow_cut])

        # Shadow colours and backlight (light-direction features).
        prop("LIL_ShadowColor", col("_ShadowColor", (.82, .76, .85, 1))[:3] + [ns("_BacklightNormalStrength")])
        prop("LIL_Shadow2ndColor", col("_Shadow2ndColor", (.68, .66, .79, 1)))
        prop("LIL_ShadowBorderColor", col("_ShadowBorderColor", (1, .1, 0, 1)))
        prop("LIL_ShadowParam", [g("_ShadowBorder", .5), g("_ShadowBlur", .1), g("_Shadow2ndBorder", .15), g("_Shadow2ndBlur", .1)])
        prop("LIL_ShadowParam2", [g("_ShadowStrength", 1) * (g("_UseShadow") > 0), g("_ShadowBorderRange", .08),
                                  g("_ShadowMainStrength"), ns("_ShadowNormalStrength")])
        # Shadow colour maps and masks (lilToon samples .r of the strength mask, .r / .g of the border mask).
        use_shadow = g("_UseShadow") > 0
        maps = [0, 0]
        for k, (src, slot, suffix) in enumerate((("_ShadowColorTex", "LIL_Shadow1st", "_SHADOW1"),
                                                  ("_Shadow2ndColorTex", "LIL_Shadow2nd", "_SHADOW2"))):
            if use_shadow and asset(src):
                load(a.unity_root, asset(src)).convert("RGBA").save(os.path.join(a.out, name + suffix + ".png"))
                own[slot] = a.tex_prefix + name + suffix + ".tex"
                maps[k] = 1
        if use_shadow and asset("_ShadowBorderMask"):
            bm = channels(load(a.unity_root, asset("_ShadowBorderMask")), size)
            mask2[..., 1], mask2[..., 2] = np.round(bm[..., 0]), np.round(bm[..., 1])
            mask3[..., 3] = np.round(bm[..., 2])
        if use_shadow and asset("_ShadowStrengthMask"):
            mask2[..., 3] = np.round(channels(load(a.unity_root, asset("_ShadowStrengthMask")), size)[..., 0])
        prop("LIL_ShadowAOShift", col("_ShadowAOShift", (1, 0, 1, 0)))
        # 3rd shadow: lilToon has no switch, _Shadow3rdColor.a 0 is off; its normal strength follows the 1st shadow.
        use3 = use_shadow and save_tex("_Shadow3rdColorTex", "LIL_Shadow3rd", "_SHADOW3")
        prop("LIL_Shadow3rdColor", col("_Shadow3rdColor", (0, 0, 0, 0)) if use_shadow else [0, 0, 0, 0])
        ao2 = col("_ShadowAOShift2", (1, 0, 1, 0))
        prop("LIL_ShadowParam4", [g("_Shadow3rdBorder", .25), g("_Shadow3rdBlur", .1), ao2[0], ao2[1]])
        prop("LIL_ShadowParam3", [g("_ShadowPostAO"), maps[0], maps[1], 1 if use3 else 0])
        if use_shadow and asset("_ShadowBlurMask"):
            mask[..., 3] = np.round(channels(load(a.unity_root, asset("_ShadowBlurMask")), size)[..., 0])
        if not v2:   # v2 regroups the masks (re9_v2)
            save_mask(mask2, os.path.join(a.out, name + "_LILMASK2.png"))
            save_mask(mask3, os.path.join(a.out, name + "_LILMASK3.png"))
        own["LIL_Mask3Map"] = a.tex_prefix + name + "_LILMASK3.tex"
        own["LIL_Mask2Map"] = a.tex_prefix + name + "_LILMASK2.tex"
        prop("LIL_BacklightColor", col("_BacklightColor", (.85, .8, .7, 1)) if g("_UseBacklight") > 0 else [0, 0, 0, 0])
        if g("_UseBacklight") > 0 and asset("_BacklightColorTex"):
            mask[..., 2] = np.round(lum(load(a.unity_root, asset("_BacklightColorTex")), size))
        if not v2:
            save_mask(mask, os.path.join(a.out, name + "_LILMASK.png"))
        own["LIL_MaskMap"] = a.tex_prefix + name + "_LILMASK.tex"

        # Glitter (lilCalcGlitter without the shape texture, UV0).
        use_glitter = g("_UseGlitter") > 0
        if use_glitter:
            prop("LIL_GlitterColor", col("_GlitterColor"))
            prop("LIL_GlitterParams1", col("_GlitterParams1", (256, 256, .16, 50)))
            prop("LIL_GlitterParams2", col("_GlitterParams2", (.25, 0, 0, 0)))
            prop("LIL_GlitterParam3", [g("_GlitterMainStrength"), ns("_GlitterNormalStrength"), g("_GlitterPostContrast", 1),
                                       g("_GlitterSensitivity", .25)])
            prop("LIL_GlitterParam4", [g("_GlitterEnableLighting", 1), g("_GlitterShadowMask"), g("_GlitterBackfaceMask"),
                                       g("_GlitterScaleRandomize")])
            prop("LIL_GlitterColorST", st_of("_GlitterColorTex"))
        if use_glitter:
            save_tex("_GlitterColorTex", "LIL_GlitterColorMap", "_GLITTER")
            unsupported += [k for k in ("_GlitterUVMode", "_GlitterColorTex_UVMode", "_GlitterApplyShape") if g(k) != 0]
            r["glitter"] = dict(color=col("_GlitterColor"), tex=asset("_GlitterColorTex"))
        else:
            prop("LIL_GlitterColor", [0, 0, 0, 0])
            prop("LIL_GlitterParams1", [256, 256, .16, 50])
            prop("LIL_GlitterParams2", [0, 0, 0, 0])
            prop("LIL_GlitterParam3", [0, 0, 1, .25])
            prop("LIL_GlitterParam4", [1, 0, 0, 0])
            prop("LIL_GlitterColorST", [1, 1, 0, 0])
        # Reflection: specular in the fragment; the environment reflection is the engine's (roughness 1 - smoothness).
        if g("_UseReflection") > 0:
            prop("LIL_ReflectionColor", col("_ReflectionColor"))
            prop("LIL_ReflectionParam", [g("_Smoothness", 1), g("_Metallic"), g("_Reflectance", .04), g("_GSAAStrength")])
            prop("LIL_ReflectionParam2", [g("_ApplySpecular", 1), g("_SpecularToon", 1), g("_SpecularBorder", .5),
                                          g("_SpecularBlur")])
            prop("LIL_ReflectionParam3", [g("_ApplyReflection"), ns("_SpecularNormalStrength"), ns("_ReflectionNormalStrength"),
                                          g("_ReflectionBlendMode", 1)])
            save_tex("_ReflectionColorTex", "LIL_ReflectionColorMap", "_REFL")
            for k, ch in (("_SmoothnessTex", 0), ("_MetallicGlossMap", 1)):
                if asset(k):
                    mask4[..., ch] = np.round(channels(load(a.unity_root, asset(k)), size)[..., 0])
                    use_mask4 = True
            if g("_ApplyReflection") > 0 and (g("_ReflectionCubeOverride") > 0 or g("_Metallic") > 0):
                unsupported.append("reflection cubemap / metallic environment (engine reflection is dielectric)")
            r["reflection"] = dict(color=col("_ReflectionColor"), smoothness=g("_Smoothness", 1), metallic=g("_Metallic"))
        else:
            prop("LIL_ReflectionColor", [0, 0, 0, 0])
            prop("LIL_ReflectionParam", [0, 0, .04, 0])
            prop("LIL_ReflectionParam2", [0, 1, .5, 0])
            prop("LIL_ReflectionParam3", [0, 1, 1, 1])
        # Normal 2nd: tangent frame from screen derivatives on top of the native normal (UV0).
        if g("_UseBump2ndMap") > 0 and save_tex("_Bump2ndMap", "LIL_Bump2ndMap", "_BUMP2"):
            prop("LIL_Bump2ndST", st_of("_Bump2ndMap"))
            has_mask = bool(asset("_Bump2ndScaleMask"))
            if has_mask:
                mask4[..., 2] = np.round(channels(load(a.unity_root, asset("_Bump2ndScaleMask")), size)[..., 0])
                use_mask4 = True
            prop("LIL_Bump2ndParam", [g("_Bump2ndScale", 1), 1 if has_mask else 0, 0, 0])
            unsupported += [k for k in ("_Bump2ndMap_UVMode",) if g(k) != 0]
            r["bump2nd"] = dict(tex=asset("_Bump2ndMap"), scale=g("_Bump2ndScale", 1), mask=asset("_Bump2ndScaleMask"))
        else:
            prop("LIL_Bump2ndST", [1, 1, 0, 0])
            prop("LIL_Bump2ndParam", [0, 0, 0, 0])
        if use_mask4:
            save_mask(mask4, os.path.join(a.out, name + "_LILMASK4.png"))
            own["LIL_Mask4Map"] = a.tex_prefix + name + "_LILMASK4.tex"
        own.setdefault("LIL_EmissiveMap", "systems/rendering/NullBlack.tex")
        for n in ("LIL_MaskMap", "LIL_MatCapMap", "LIL_Main2nd", "LIL_Main3rd", "LIL_MatCap2nd", "LIL_Shadow1st",
                  "LIL_Shadow2nd", "LIL_Shadow3rd", "LIL_GlitterColorMap", "LIL_Bump2ndMap", "LIL_ReflectionColorMap",
                  "LIL_Mask2Map", "LIL_Mask3Map", "LIL_Mask4Map"):
            slot_path(n, own[n])
        prop("LIL_BacklightParam", [g("_BacklightBorder", .35), g("_BacklightBlur", .05), g("_BacklightDirectivity", 5),
                                    g("_BacklightViewStrength", 1)])

        # Oni_LIL_Toon2: Emission and Emission 2nd each as map + blend mask with ST, ScrollRotate and Blink in Unity's
        # values (the fragment works in Unity's UV frame), animated on LIL_Time.
        if a.game == "oni":
            for pre, n, emi, color_row in (("_Emission", "", "_EMI", "LIL_EmissionColor"),
                                           ("_Emission2nd", "2nd", "_EMI2", "LIL_Emission2ndColor")):
                on = g("_Use" + pre[1:]) > 0
                maps = (("Map", "LIL_EmissiveMap" if not n else "LIL_Emission2ndMap", emi, "LIL_Emission" + n + "ST",
                         "LIL_Emission" + n + "Scroll"),
                        ("BlendMask", "LIL_Emission" + n + "MaskMap", emi + "MASK", "LIL_Emission" + n + "MaskST",
                         "LIL_Emission" + n + "MaskScroll"))
                for k, slot, suffix, st_row, sr_row in maps:
                    if on and asset(pre + k):
                        img = load(a.unity_root, asset(pre + k)).convert("RGBA")
                        # BC7 wants sides in whole 4 px blocks, at least 8 px (the UV stays normalised)
                        wh = tuple(max(8, -(-s // 4) * 4) for s in img.size)
                        if wh != img.size:
                            img = img.resize(wh, Image.BILINEAR)
                        img.save(os.path.join(a.out, name + suffix + ".png"))
                        slot_path(slot, a.tex_prefix + name + suffix + ".tex")
                        prop(st_row, st_of(pre + k))
                        prop(sr_row, col(pre + k + "_ScrollRotate", (0, 0, 0, 0)))
                    else:
                        slot_path(slot, NULL_WHITE)
                        prop(st_row, [1, 1, 0, 0])
                        prop(sr_row, [0, 0, 0, 0])
                ec = col(pre + "Color")
                prop(color_row, ec[:3] + [ec[3] * g(pre + "Blend", 1)] if on else [0, 0, 0, 0])
                prop("LIL_Emission" + n + "Blink", col(pre + "Blink", (0, 0, 0, 0)) if on else [0, 0, 0, 0])
                if on:
                    unsupported += [pre + k for k, dv in (("Map_UVMode", 0), ("ParallaxDepth", 0), ("UseGrad", 0),
                                                         ("Fluorescence", 0), ("BlendMode", 1)) if g(pre + k, dv) != dv]
                    r["emission" + n] = dict(color=ec, map=asset(pre + "Map"), mask=asset(pre + "BlendMask"),
                                             blink=col(pre + "Blink", (0, 0, 0, 0)))
            prop("LIL_EmissionParam", [g("_EmissionMainStrength") if g("_UseEmission") > 0 else 0,
                                       g("_Emission2ndMainStrength") if g("_UseEmission2nd") > 0 else 0, 0, 0])
        # Emission: the native EmissiveMap path, constant on screen like lilToon's added emission. With Emission 2nd both
        # layers are summed in linear light and normalised; the peak goes into Emissive_Intensity.
        elif g("_UseEmission2nd") > 0:
            layers = []
            for pre in ("_Emission", "_Emission2nd"):
                if g("_Use" + pre[1:]) <= 0:
                    continue
                ec = col(pre + "Color")
                e = np.ones(hw + (3,), np.float32)
                if asset(pre + "Map"):
                    e *= to_lin(channels(load(a.unity_root, asset(pre + "Map")), size)[..., :3])
                if asset(pre + "BlendMask"):
                    e *= channels(load(a.unity_root, asset(pre + "BlendMask")), size)[..., :3] / 255.0
                layers.append(e * np.array(ec[:3], np.float32) * ec[3] * g(pre + "Blend", 1))
                st = tex.get(pre + "Map", {})
                if list(st.get("scale", [1, 1])) != [1, 1] or list(st.get("offset", [0, 0])) != [0, 0] \
                        or any(col(pre + "Map_ScrollRotate", (0, 0, 0, 0))) or col(pre + "Blink", (0, 0, 0, 0))[0] != 0:
                    unsupported.append(pre + " ST / scroll / blink")
            total = sum(layers)
            peak = float(max(total.max(), 1e-6))
            Image.fromarray(to_srgb(total / peak)).save(os.path.join(a.out, name + "_EMI.png"))
            slot_path("LIL_EmissiveMap", a.tex_prefix + name + "_EMI.tex")
            prop("LIL_EmissionColor", [1, 1, 1, peak])
            r["emission"] = dict(layers=len(layers), peak=peak)
        elif g("_UseEmission") > 0:
            ec = col("_EmissionColor")
            em = np.full(hw + (3,), 255.0, np.float32)
            if asset("_EmissionMap"):
                em *= np.asarray(load(a.unity_root, asset("_EmissionMap")).convert("RGB").resize(size, Image.BILINEAR)) / 255.0
            if asset("_EmissionBlendMask"):
                em *= np.asarray(load(a.unity_root, asset("_EmissionBlendMask")).convert("RGB").resize(size, Image.BILINEAR)) / 255.0
            Image.fromarray(np.round(em).astype(np.uint8)).save(os.path.join(a.out, name + "_EMI.png"))
            slot_path("LIL_EmissiveMap", a.tex_prefix + name + "_EMI.tex")
            prop("LIL_EmissionColor", ec[:3] + [ec[3] * g("_EmissionBlend", 1)])
            r["emission"] = dict(color=ec, map=asset("_EmissionMap"), mask=asset("_EmissionBlendMask"))
        if not any(x.get("name") == "LIL_EmissionColor" and x["material_index"] == idx for x in actions):
            prop("LIL_EmissionColor", [0, 0, 0, 0])
        if v2:
            re9_v2(actions, idx, dict(mask=mask, mask2=mask2, mask3=mask3), a.out, a.tex_prefix, name, unsupported, a.game)
        r["not_converted"] = unsupported
    json.dump(actions, open(os.path.join(a.out, "mdf_actions.json"), "w", encoding="utf-8"), indent=1)
    json.dump(report, open(os.path.join(a.out, "lil_mdf_params.json"), "w", encoding="utf-8"), indent=1)
    for k, v in report.items():
        print(k, v["index"], "rim" if "rim" in v else "-", "matcap" if "matcap" in v else "-",
              "emission" if "emission" in v else "-", "not converted:", v["not_converted"])


if __name__ == "__main__":
    main()
