"""core.liltoon.pil_shim against Pillow, and the vendored converter run on both.

Blender has no Pillow, so the vendored lilToon converter draws through the shim
there. Two checks, both exact (difference 0):

1. the shim's convert / resize / fromarray / new / save against Pillow on random
   images (RGBA with transparent and opaque pixels, up- and downscaling, every
   filter the converter uses);
2. lil_base_textures and lil_mdf_params run on tests/data/liltoon_materials.json
   (four real lilToon materials, generated stand-in textures) once with Pillow and
   once with the shim: every PNG and every JSON they write must be the same.

Skipped when Pillow is not installed.
"""

import json
import os
import sys
import tempfile

import _harness


def run():
    try:
        from PIL import Image as P
    except ImportError:
        print("  Pillow not installed: skipped")
        return
    import numpy as np

    shim = _harness.load_standalone("pil_shim", "core/liltoon/pil_shim.py")
    S = shim.Image
    rng = np.random.default_rng(7)

    def same(a, b):
        return np.array_equal(np.asarray(a), np.asarray(b))

    # ── 1. primitives ──────────────────────────────────────────────────────
    n = 0
    for _ in range(10):
        h, w = (int(x) for x in rng.integers(5, 70, 2))
        rgba = rng.integers(0, 256, (h, w, 4), dtype=np.uint8)
        rgba[..., 3][rng.random((h, w)) < .2] = 0
        rgba[..., 3][rng.random((h, w)) < .3] = 255
        p, s = P.fromarray(rgba), S.fromarray(rgba)
        for mode in ("L", "RGB", "RGBA"):
            assert same(p.convert(mode), s.convert(mode)), mode
        for res in (P.BILINEAR, P.BICUBIC, P.LANCZOS):
            for size in ((int(rng.integers(3, 120)), int(rng.integers(3, 120))), (w * 2, h), (max(1, w // 3), h)):
                for mode in ("L", "RGB", "RGBA"):
                    assert same(p.convert(mode).resize(size, res), s.convert(mode).resize(size, res)), (mode, res, size)
                    n += 1
        assert same(p.convert("L").resize((w + 5, h + 3)), s.convert("L").resize((w + 5, h + 3)))   # default filter
        assert same(P.new("RGBA", (w, h), (255, 255, 255, 255)), S.new("RGBA", (w, h), (255, 255, 255, 255)))
    with tempfile.TemporaryDirectory() as tmp:
        for mode in ("L", "RGB", "RGBA"):
            s = S.fromarray(rgba).convert(mode)
            path = os.path.join(tmp, mode + ".png")
            s.save(path)
            assert same(P.open(path), s), mode
    print(f"  convert / resize / new / save   OK -> {n} resizes, all equal to Pillow")

    # ── 2. the vendored converter on both ──────────────────────────────────
    sys.path.insert(0, os.path.join(_harness.ROOT, "core", "liltoon", "vendor"))
    import lil_base_textures
    import lil_mdf_params

    def pil_loader(path):
        im = P.open(path)
        mode = "RGBA" if "A" in im.getbands() or "transparency" in im.info else "RGB"
        return np.asarray(im.convert(mode)).copy(), mode

    shim.set_loader(pil_loader)
    with open(os.path.join(_harness.ROOT, "tests", "data", "liltoon_materials.json"), encoding="utf-8") as f:
        avatar = json.load(f)
    names = [m["name"] for m in avatar["materials"]]

    with tempfile.TemporaryDirectory() as tmp:
        # stand-in textures: odd sizes so masks and colour maps get resized
        os.makedirs(os.path.join(tmp, "tex"))
        assets = sorted({t["asset"] for m in avatar["materials"] for t in m["textures"].values() if t["asset"]})
        for i, a in enumerate(assets):
            h, w = (48, 64) if i % 3 else (40, 72)
            arr = rng.integers(0, 256, (h, w, 4 if i % 2 else 3), dtype=np.uint8)
            P.fromarray(arr).save(os.path.join(tmp, a))
        av = os.path.join(tmp, "avatar.json")
        with open(av, "w", encoding="utf-8") as f:
            json.dump(avatar, f)

        outs = {}
        for tag, image in (("pil", P), ("shim", S)):
            out = os.path.join(tmp, tag)
            lil_base_textures.Image = lil_mdf_params.Image = image
            for game in ("wilds", "re4v2"):
                g_out = os.path.join(out, game)
                lil_base_textures.main([av, tmp, g_out, "--game", "re4" if game == "re4v2" else game])
                lil_mdf_params.main([av, tmp, g_out, "--tex-prefix", "Art/Test/", "--game", game,
                                     "--index", *[f"{nm}={i}" for i, nm in enumerate(names)]])
            outs[tag] = out

        files = 0
        for game in ("wilds", "re4v2"):
            a_dir, b_dir = os.path.join(outs["pil"], game), os.path.join(outs["shim"], game)
            assert sorted(os.listdir(a_dir)) == sorted(os.listdir(b_dir)), game
            for fn in sorted(os.listdir(a_dir)):
                a, b = os.path.join(a_dir, fn), os.path.join(b_dir, fn)
                if fn.endswith(".png"):
                    assert same(P.open(a), P.open(b)), (game, fn)
                else:
                    with open(a, encoding="utf-8") as fa, open(b, encoding="utf-8") as fb:
                        assert json.load(fa) == json.load(fb), (game, fn)
                files += 1
    print(f"  converter under shim vs Pillow   OK -> {files} files (wilds + re4v2) identical")


if __name__ == "__main__":
    run()
