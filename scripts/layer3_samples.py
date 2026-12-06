"""
Dev-only (scripts/ is not in release zips): pick layer-3 sample textures -- slots whose
channel meaning is unknown -- for the user to analyse by eye.

For each target slot, up to N vanilla character/equipment textures from as many
different asset folders as possible, each paired with the ALBD of the same
material for context. Writes a plan JSON (paths to extract + who uses them).

Then:  re_pak_extract.py with the plan's regex  ->  layer3_render.py.

Usage:
    python scripts/layer3_samples.py <records.json> <out plan.json> [N]
"""
import collections as C
import json
import re
import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import build_slot_survey as b   # noqa: E402

TARGETS = [
    "HairOverMap", "Hair_Height_SpecMask_Shift_Map", "HairFlowMap", "VectorEmitMap",
    "GpuWind_MaskMap", "SelfWind_MaskMap", "Top_MaskMap", "LocalNormalMap", "StampMap",
    "SkinMap", "BlendNormalMap", "Scene_HeightMap", "Wave_Mask", "Fade_AlphaMap",
    "FlowMap", "FakeSphere_ALBAMap", "Scroll_ColorAlpha_NoiseMap",
    "FxMap",            # its G channel is still unknown
]
SCOPE = ("art/model/character", "art/model/item")


def main(records, out, n=5):
    n = int(n)
    recs = json.load(open(records, encoding="utf-8"))["records"]
    pool = C.defaultdict(list)          # slot -> [(folder, tex, albd, record)]
    for r in recs:
        mdf = r["mdf"].lower().removeprefix("natives/stm/")
        if not mdf.startswith(SCOPE):
            continue
        tex = {t: p for t, p in r["tex"]}
        albd = tex.get("BaseDielectricMap", "") or tex.get("BaseAlphaMap", "")
        if b.is_engine(albd.lower()):
            albd = ""
        for t in TARGETS:
            q = tex.get(t, "").lower()
            if q and not b.is_engine(q) and "library" not in q:
                folder = "/".join(q.split("/")[:6])
                pool[t].append((folder, tex[t], albd, r))
    plan = {}
    for t in TARGETS:
        seen_tex, seen_folder, picks = set(), set(), []
        for pass_ in (0, 1):            # first one per folder, then fill up
            for folder, path, albd, r in pool[t]:
                if len(picks) >= n:
                    break
                if path.lower() in seen_tex or (pass_ == 0 and folder in seen_folder):
                    continue
                seen_tex.add(path.lower()); seen_folder.add(folder)
                picks.append({"tex": path, "albd": albd, "mdf": r["mdf"], "material": r["mat"],
                              "mmtr": r["mmtr"]})
        plan[t] = {"uses": len(pool[t]), "distinct": len({p[1].lower() for p in pool[t]}),
                   "samples": picks}
    paths = sorted({s[k] for e in plan.values() for s in e["samples"] for k in ("tex", "albd") if s[k]})
    rx = "^natives/stm/(" + "|".join(re.escape(p.lower()) for p in paths) + r")\.\d+$"
    json.dump({"plan": plan, "regex": rx, "count": len(paths)}, open(out, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    for t, e in plan.items():
        print(f"  {t:32s} {len(e['samples'])} samples  ({e['uses']} uses, {e['distinct']} textures)")
    print(f"{len(paths)} files to extract")


if __name__ == "__main__":
    main(*sys.argv[1:4])
