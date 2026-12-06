"""
Dev-only (scripts/ is not in release zips): turn layer3_samples.py's extracted textures
into PNGs for reading by eye, one folder per slot:

  NN_<name>_RGBA.png      the texture as stored
  NN_<name>_channels.png  R | G | B | A side by side, each as greyscale
  NN_<name>_ALBD.png      the same material's ALBD, for context
  README.md               uses, who binds each sample, per-channel statistics

Usage:
    python scripts/layer3_render.py <plan.json> <extract root> <out dir>
"""
import importlib.util
import json
import os
import sys
import types

import numpy as np
from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pkg = types.ModuleType("tk")
pkg.__path__ = [os.path.join(REPO, "core")]
sys.modules["tk"] = pkg


def _load(n):
    spec = importlib.util.spec_from_file_location("tk." + n, os.path.join(REPO, "core", n + ".py"))
    m = importlib.util.module_from_spec(spec)
    sys.modules["tk." + n] = m
    spec.loader.exec_module(m)
    return m


for _n in ("dxgi_format", "gdeflate_native", "dds_file"):
    _load(_n)
tf = _load("tex_file")
ddsm = sys.modules["tk.dds_file"]
SRGB2LIN = {72: 71, 99: 98, 29: 28, 78: 77}
FMT = {71: "BC1", 72: "BC1 sRGB", 80: "BC4", 83: "BC5", 95: "BC6H", 98: "BC7", 99: "BC7 sRGB",
       28: "RGBA8", 29: "RGBA8 sRGB", 61: "R8", 49: "RG8", 10: "RGBA16F"}
MAX_SIDE = 1024


def decode(path, tmp):
    d = tf.read_tex_to_dds(path)
    fmt = d.dxgi_format
    d.dxgi_format = SRGB2LIN.get(fmt, fmt)
    ddsm.write_dds(d, tmp)
    img = Image.open(tmp).convert("RGBA")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    return np.asarray(img, dtype=np.uint8), fmt, (d.width, d.height)


def find(root, rel):
    """The streaming (full-resolution) copy when there is one: the non-streaming
    file is only the small mips loaded first, often 16x32."""
    for sub in (("natives", "stm", "streaming"), ("natives", "stm")):
        base = os.path.join(root, *sub, rel.lower())
        d, name = os.path.dirname(base), os.path.basename(base)
        if os.path.isdir(d):
            for f in os.listdir(d):
                if f.lower().startswith(name + "."):
                    return os.path.join(d, f)
    return None


def stats(a):
    f = a.astype(np.float32) / 255
    rows = []
    for i, c in enumerate("RGBA"):
        ch = f[..., i]
        lo, hi = (ch < 0.05).mean(), (ch > 0.95).mean()
        flat = ch.std() < 0.01
        rows.append(f"{c}: mean {ch.mean():.2f}, min {ch.min():.2f}, max {ch.max():.2f}"
                    + (" — flat" if flat else f", near 0 {lo:.0%} / near 1 {hi:.0%}"))
    return rows


def main(plan_path, root, out):
    plan = json.load(open(plan_path, encoding="utf-8"))["plan"]
    tmp = os.path.join(out, "_tmp.dds")
    os.makedirs(out, exist_ok=True)
    index = ["# Layer-3 samples (MHWS vanilla, character/equipment)", "",
             "One folder per slot. `*_channels.png` is R | G | B | A as greyscale.", ""]
    for slot, e in plan.items():
        d = os.path.join(out, slot)
        os.makedirs(d, exist_ok=True)
        md = [f"# {slot}", "", f"{e['uses']} vanilla character/equipment bindings, "
              f"{e['distinct']} distinct textures.", ""]
        for i, s in enumerate(e["samples"], 1):
            src = find(root, s["tex"])
            stem = os.path.basename(s["tex"]).rsplit(".", 1)[0]
            md += [f"## {i:02d} `{stem}`", "", f"- texture: `{s['tex']}`",
                   f"- material: `{s['material']}` in `{s['mdf']}`", f"- mmtr: `{s['mmtr']}`"]
            if src is None:
                md += ["- **not extracted**", ""]
                continue
            try:
                a, fmt, wh = decode(src, tmp)
            except Exception as err:          # noqa: BLE001 -- note it and go on
                md += [f"- could not decode: {err}", ""]
                continue
            Image.fromarray(a, "RGBA").save(os.path.join(d, f"{i:02d}_{stem}_RGBA.png"), optimize=True)
            small = np.asarray(Image.fromarray(a, "RGBA").resize(
                (min(512, a.shape[1]), min(512, a.shape[1]) * a.shape[0] // a.shape[1])))
            strip = np.concatenate([small[..., c] for c in range(4)], axis=1)
            Image.fromarray(strip, "L").save(os.path.join(d, f"{i:02d}_{stem}_channels.png"), optimize=True)
            md += [f"- format {FMT.get(fmt, fmt)}, {wh[0]}x{wh[1]} (source resolution)"]
            md += [f"- {r}" for r in stats(a)]
            if s["albd"]:
                asrc = find(root, s["albd"])
                if asrc:
                    try:
                        b, _, _ = decode(asrc, tmp)
                        Image.fromarray(b, "RGBA").convert("RGB").save(
                            os.path.join(d, f"{i:02d}_{stem}_ALBD.png"), optimize=True)
                        md += [f"- context ALBD: `{s['albd']}`"]
                    except Exception:          # noqa: BLE001
                        pass
            md.append("")
        open(os.path.join(d, "README.md"), "w", encoding="utf-8").write("\n".join(md))
        index.append(f"- [{slot}]({slot}/README.md) — {len(e['samples'])} samples, {e['uses']} uses")
    open(os.path.join(out, "README.md"), "w", encoding="utf-8").write("\n".join(index) + "\n")
    if os.path.exists(tmp):
        os.remove(tmp)
    print("done ->", out)


if __name__ == "__main__":
    main(*sys.argv[1:4])
