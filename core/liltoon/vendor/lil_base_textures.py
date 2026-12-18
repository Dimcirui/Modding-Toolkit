"""First-pass MHWilds textures for lilToon materials on a vanilla GBuffer template
(Base_ATOS_Emit_FX_Detail_DetailColLayer): only _MainTex and _BumpMap are used.

    python -I converter/lil_base_textures.py <avatar.json> <unity project root> <out dir> [--flip-green]

Per material (name = Unity material name):
  <name>_ALBD.png   RGB = _MainTex, A = 1 (non-metal: metalness = MetalParam x (1 - A))
  <name>_NRRO.png   R = roughness 1, B = AO 1, G / A = _BumpMap normal in the octahedral encoding of
                    mmtr-skill/01 (flat when the material has no _BumpMap); --flip-green inverts the
                    tangent-space Y of the Unity (OpenGL, +Y) normal map
  <name>_ATOS.png   R = alpha input (1, or _MainTex.a x _AlphaMask.r for transparent lilToon shaders),
                    G = 0, B = AO 1, A = 0
--game re4 writes the base maps of Character_Detail_Expensive_8weight (LIL_Toon_RE4) instead of NRRO / ATOS:
  <name>_NRMR.png   RGB = _BumpMap tangent-space normal in DirectX encoding (Unity's OpenGL green inverted, B = Z),
                    A = roughness 1; flat (128, 128, 255, 255) without _BumpMap
  <name>_ATOC.png   R = alpha input as above, G = translucency 0, B = AO 1, A = cavity 1
--game re9 (RE9_lilToon_Record): _NRMR as re4; the third map follows the slot AlphaCavityOcclusionTranslucentMap:
  <name>_ACOT.png   R = alpha input as above, G = cavity 1, B = AO 1, A = translucency 1 (as the slot's default
                    NullWhite; the template's Translucency scales it)
Constant maps are written at 64 x 64. A JSON report lists sources and sizes per material.
"""
import argparse
import json
import os

import numpy as np
try:
    from PIL import Image
except ImportError:   # a host without Pillow (Blender) sets an Image-compatible module here
    Image = None


def load(root, asset):
    return Image.open(os.path.join(root, asset.replace("/", os.sep)))


def octa(n):
    n = n / np.maximum(np.abs(n).sum(-1, keepdims=True), 1e-8)
    x, y = n[..., 0], n[..., 1]
    p, q = x + y, x - y
    u, v = np.sign(p) * np.sqrt(np.abs(p)), np.sign(q) * np.sqrt(np.abs(q))
    return (u + 1) / 2, (v + 1) / 2


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("avatar")
    ap.add_argument("unity_root")
    ap.add_argument("out")
    ap.add_argument("--flip-green", action="store_true")
    ap.add_argument("--game", choices=("wilds", "re4", "re9"), default="wilds")
    ap.add_argument("--only", nargs="*", help="material names (default: every renderer material)")
    a = ap.parse_args(argv)
    d = json.load(open(a.avatar, encoding="utf-8"))
    used = {m for r in d["renderers"] if r["enabled"] and r["activeInHierarchy"] for m in r["materials"] if m}
    os.makedirs(a.out, exist_ok=True)
    rep = {}
    re4 = a.game in ("re4", "re9")      # DirectX tangent-space NRMR
    nrm, ato = ("NRMR", "ACOT" if a.game == "re9" else "ATOC") if re4 else ("NRRO", "ATOS")
    acot = a.game == "re9"
    for m in d["materials"]:
        name = m["name"]
        if (a.only and name not in a.only) or (not a.only and name not in used):
            continue
        tex = m["textures"]
        r = rep[name] = dict(asset=m["asset"], shader=m["shader"])
        main_src = tex.get("_MainTex", {}).get("asset")
        if main_src:
            main = load(a.unity_root, main_src).convert("RGBA")
        else:   # colour-only material (_Color alone): white, at the alpha mask's size when it has one
            mask_src = tex.get("_AlphaMask", {}).get("asset")
            main = Image.new("RGBA", load(a.unity_root, mask_src).size if mask_src else (64, 64), (255, 255, 255, 255))
        rgba = np.asarray(main).copy()
        alb = rgba.copy()
        alb[..., 3] = 255
        Image.fromarray(alb).save(os.path.join(a.out, name + "_ALBD.png"))
        r["ALBD"] = dict(src=main_src, size=main.size)

        bump = tex.get("_BumpMap", {}).get("asset")
        if bump:
            nm = np.asarray(load(a.unity_root, bump).convert("RGB")).astype(np.float32) / 255.0
            n = nm * 2 - 1
            if a.flip_green:
                n[..., 1] = -n[..., 1]
            n[..., 2] = np.sqrt(np.clip(1 - n[..., 0] ** 2 - n[..., 1] ** 2, 0, 1))
            out = np.zeros(nm.shape[:2] + (4,), np.uint8)
            if re4:
                n[..., 1] = -n[..., 1]
                out[..., :3] = np.round((n + 1) * 127.5)
                out[..., 3] = 255
            else:
                g, al = octa(n)
                out[..., 0] = 255
                out[..., 1] = np.round(g * 255)
                out[..., 2] = 255
                out[..., 3] = np.round(al * 255)
            r[nrm] = dict(src=bump, size=nm.shape[1::-1], flip_green=a.flip_green)
        else:
            out = np.zeros((64, 64, 4), np.uint8)
            out[...] = (128, 128, 255, 255) if re4 else (255, 128, 255, 128)
            r[nrm] = dict(src=None, size=(64, 64))
        Image.fromarray(out).save(os.path.join(a.out, name + "_" + nrm + ".png"))

        transparent = "Transparent" in (m["shader"] or "") or m["renderQueue"] > 2450
        if transparent:
            alpha = rgba[..., 3].astype(np.float32)
            mask = tex.get("_AlphaMask", {}).get("asset")
            if mask and m["floats"].get("_AlphaMaskMode", 0):
                mk = np.asarray(load(a.unity_root, mask).convert("L").resize(main.size)).astype(np.float32)
                alpha = alpha * mk / 255.0
                r["alpha_mask"] = mask
            at = np.zeros(rgba.shape, np.uint8)
            at[..., 0] = np.round(alpha)
            at[..., 1] = 255 if acot else 0
            at[..., 2] = 255
            at[..., 3] = 255 if re4 else 0
            r[ato] = dict(src="_MainTex.a" + (" x _AlphaMask" if "alpha_mask" in r else ""), size=main.size)
        else:
            at = np.zeros((64, 64, 4), np.uint8)
            at[...] = (255, 255, 255, 255) if acot else (255, 0, 255, 255) if re4 else (255, 0, 255, 0)
            r[ato] = dict(src=None, size=(64, 64))
        Image.fromarray(at).save(os.path.join(a.out, name + "_" + ato + ".png"))
        r["transparent"] = transparent
    json.dump(rep, open(os.path.join(a.out, "lil_base_textures.json"), "w", encoding="utf-8"), indent=1)
    for k, v in rep.items():
        print(k, v["ALBD"]["size"], "bump" if v[nrm]["src"] else "flat", "transparent" if v["transparent"] else "opaque")


if __name__ == "__main__":
    main()
