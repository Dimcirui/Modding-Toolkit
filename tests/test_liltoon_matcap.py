"""lilToon -> dual MatCap maps and parameters (core/liltoon/matcap.py).

    python tests/test_liltoon_matcap.py
"""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("matcap", ROOT / "core" / "liltoon" / "matcap.py")
mc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mc)
fails = []


def check(name, ok, detail=""):
    print("PASS" if ok else "FAIL", name, detail)
    if not ok:
        fails.append(name)


def flat(*rgba, side=16):
    return np.full((side, side, 4), rgba, np.uint8)


def ref(key, st=(1, 1, 0, 0)):
    return dict(asset=key, scale=list(st[:2]), offset=list(st[2:]))


def run(images, floats=None, colors=None, st=None, shader="lilToon", queue=2000, kind="Cloth"):
    mat = dict(floats=floats or {}, colors=colors or {}, shader=shader, renderQueue=queue,
               textures={k: ref(k, (st or {}).get(k, (1, 1, 0, 0))) for k in images})
    return mc.convert(mat, images.__getitem__, kind)


px = lambda c, slot: tuple(int(v) for v in c.maps[slot][0][3, 3])
srgb = lambda v: v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
enc = lambda v: round(255 * (v * 12.92 if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055))

ramp = np.dstack([np.tile(np.arange(256, dtype=np.uint8), (256, 1))] * 3 + [np.full((256, 256), 255, np.uint8)])
check("an untouched base map keeps its bytes", (run({"_MainTex": ramp}).maps["AlbedoMap"][0] == ramp).all())
c = run({"_MainTex": flat(200, 100, 50, 80)}, colors={"_Color": [0.5, 1, 1, 1]})
check("tint is a parameter, as stored", px(c, "AlbedoMap") == (200, 100, 50, 255) and c.base_factor == [0.5, 1, 1])
check("opaque material ignores alpha", c.codes == mc.SOLID_CODES)
c = run({"_MainTex": flat(200, 100, 50, 80)}, colors={"_MainTexHSVG": [0, 0, 1, 1]})
check("saturation 0 is grey", len(set(px(c, "AlbedoMap")[:3])) == 1)
c = run({"_MainTex": flat(200, 100, 50, 255)}, colors={"_MainTexHSVG": [1 / 3, 1, 1, 1]})
check("hue shift by a third rotates the channels", px(c, "AlbedoMap")[:3] == (50, 200, 100), px(c, "AlbedoMap"))

half = {"_MainTex": flat(9, 9, 9, 128)}
trans = dict(shader="Hidden/lilToonTransparent", queue=2460, floats={"_Cutoff": 0.001})
c = run(half, **trans)
check("transparent blends", c.codes == mc.BLEND_CODES and px(c, "AlbedoMap")[3] == 128)
c = run(half, kind="Hair", **trans)
check("transparent hair is opaque", c.codes == mc.SOLID_CODES and px(c, "AlbedoMap")[3] == 255)
c = run({"_MainTex": flat(9, 9, 9, 0)}, kind="Hair", **trans)
check("even where it was invisible", px(c, "AlbedoMap")[3] == 255)
c = run(half, kind="Hair", shader="Hidden/lilToonCutout", queue=2450, floats={"_Cutoff": 0.6})
check("cutout hair keeps its clip", px(c, "AlbedoMap")[3] == 0)
c = run(half, shader="Hidden/lilToonCutout", queue=2450, floats={"_Cutoff": 0.6})
check("cutout uses its own threshold", c.codes == mc.SOLID_CODES and px(c, "AlbedoMap")[3] == 0)
c = run({"_MainTex": flat(9, 9, 9, 255), "_AlphaMask": flat(51, 0, 0, 255)}, shader="Hidden/lilToonTransparent",
        queue=2460, floats={"_Cutoff": 0.001, "_AlphaMaskMode": 1, "_AlphaMaskScale": 1, "_AlphaMaskValue": 0.2})
check("alpha mask replaces alpha", abs(px(c, "AlbedoMap")[3] - round((srgb(0.2) + 0.2) * 255)) <= 1, px(c, "AlbedoMap"))

cap = {"_MatCapTex": flat(128, 128, 128, 255), "_MatCapBlendMask": flat(188, 188, 188, 255), "_MainTex": flat(9, 9, 9, 255)}
c = run(cap, {"_UseMatCap": 1, "_MatCapBlend": 0.7, "_MatCapBlendMode": 2, "_MatCapMainStrength": 0.25},
        {"_MatCapColor": [2, 1, 1, 0.5]}, {"_MatCapTex": (2, 1, 0, 0), "_MatCapBlendMask": (2, 3, 0.1, 0.2),
                                          "_MainTex": (1, 1, 0.5, 0.25)})
check("matcap control", c.vectors[0] == [0.7, 2.0, 0.25, 1.0] and c.vectors[1][0] == 0)
check("matcap colour is written as stored", c.vectors[2] == [2, 1, 1, 0.5])
check("matcap map stays untinted", px(c, "MatCapMap") == (128, 128, 128, 255), px(c, "MatCapMap"))
check("masks are stored linear", abs(px(c, "MatCapMainMaskMap")[0] - round(srgb(188 / 255) * 255)) <= 1
      and not c.maps["MatCapMainMaskMap"][1])
check("mask tiling includes the main texture's", np.allclose(c.vectors[4], [2, 3, 1.1, 1 - 3 - 0.95]), c.vectors[4])
check("matcap tiling keeps the centre", np.allclose(c.vectors[6], [2, 1, -0.5, 0]))
check("a matcap without a map is off", run({}, {"_UseMatCap": 1}).vectors[0][0] == 0)

c = run({}, {"_UseReflection": 1, "_Smoothness": 0.75, "_Metallic": 0.4})
check("smoothness and metal", px(c, "RMTMap") == (64, 102, 0, 255) and c.reflection, px(c, "RMTMap"))
check("no reflection is matt", px(run({}, {"_Smoothness": 0.9}), "RMTMap") == (255, 0, 0, 255))
c = run({"_EmissionMap": flat(255, 128, 0, 255)}, {"_UseEmission": 1, "_EmissionBlend": 0.5}, {"_EmissionColor": [4, 4, 4, 1]})
check("emission peak goes to the factor", abs(c.emission - 2) < 1e-3 and px(c, "EmissiveMap") == (255, 128, 0, 255))
c = run({"_BumpMap": flat(192, 64, 230, 255)}, {"_UseBumpMap": 1, "_BumpScale": 0})
check("normal scale 0 is flat, blue stays 0", px(c, "NormalMap") == (128, 128, 0, 255))

check("a one-colour map is small", run({"_MainTex": flat(1, 2, 3, 255, side=256)}).maps["AlbedoMap"][0].shape == (8, 8, 4))

grid = np.zeros((64, 64, 4), np.uint8)
grid[:32, :32] = 255                                       # top left: U 0-.5, V .5-1
grid[..., 3] = 255
c = run({"_MainTex": grid}, st={"_MainTex": (0.5, 0.5, 0, 0.5)})
check("tiling runs up from the bottom", c.maps["AlbedoMap"][0][5:-5, 5:-5, 0].min() == 255)
layer = {"_MainTex": flat(255, 255, 255, 255), "_Main2ndTex": flat(255, 0, 0, 255)}
check("2nd layer multiplies", px(run(layer, {"_UseMain2ndTex": 1, "_Main2ndTexBlendMode": 3}), "AlbedoMap")[:3] == (255, 0, 0))
c = run(layer, {"_UseMain2ndTex": 1, "_Main2ndTexIsDecal": 1})
c = run(layer, {"_UseMain2ndTex": 1, "_Main2ndTexBlendMode": 3}, {"_Color": [0.5, 1, 1, 1]})
check("under a layer the tint is baked", px(c, "AlbedoMap")[0] == enc(0.5) and c.base_factor == [1, 1, 1], px(c, "AlbedoMap"))
c = run(layer, {"_UseMain2ndTex": 1, "_Main2ndTexIsDecal": 1})
check("a decal layer is reported, not guessed", px(c, "AlbedoMap")[:3] == (255,) * 3 and "Main 2nd" in c.lacking)

names = {"Shinano_hair_black": "Hair", "Shinano_face_alpha": "Skin", "Shinano_costume": "Cloth", "lilToon_Body all": "Skin",
         "FaceMat": "Skin", "bodysuit": "Cloth", "素体": "Skin", "前髪": "Hair", "Chair": "Cloth", "headphone": "Cloth"}
wrong = {n: mc.guess_kind(n) for n, k in names.items() if mc.guess_kind(n) != k}
check("material types by name", not wrong, wrong)

folder = ROOT / "assets" / "mhwi" / "matcap"
dicts = json.loads((folder / "dicts.json").read_text(encoding="utf-8"))
for kind in mc.KINDS:
    p = json.loads((folder / (kind + ".json")).read_text(encoding="utf-8"))
    head, res = p["Material Header"], dicts["master_material_dict"][p["Material Header"]["mmtrHash"]]
    codes = {x["code"] for k in ("Map List", "Sampler List", "Property List") for x in p[k]}
    check(f"{kind}: preset and field table agree", head["mmtrName"] == res["mmtrName"] and codes == set(res["resourceDict"]))

print("ALL PASS" if not fails else f"FAILED: {fails}")
sys.exit(bool(fails))
