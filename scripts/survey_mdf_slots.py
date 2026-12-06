"""
Dev-only (scripts/ is not in release zips): read every vanilla .mdf2 under an extract
root and dump one record per material -- (mdf path, material name, mmtr path,
[(slot type, texture path)]) -- to JSON, so the slot/null/suffix analyses all
run from one pass over the files.

Uses RE Mesh Editor's bpy-free MDF reader (modules/mdf/file_re_mdf.py).

Usage:
    python scripts/survey_mdf_slots.py <extract root> <out records.json>
"""
import contextlib
import io
import json
import os
import sys

# default: the RE-Mesh-Editor checkout next to this repo
REME = os.environ.get("RE_MESH_EDITOR", os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "RE-Mesh-Editor"))
sys.path.insert(0, REME)

from modules.mdf.file_re_mdf import readMDF   # noqa: E402


def main(root, out_path):
    records, failed = [], []
    files = [os.path.join(d, f) for d, _, fs in os.walk(root) for f in fs if ".mdf2." in f]
    for i, path in enumerate(files):
        rel = os.path.relpath(path, root).replace("\\", "/")
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                mdf = readMDF(path)
        except Exception as e:                       # noqa: BLE001 -- survey keeps going
            failed.append((rel, repr(e)[:200]))
            continue
        for m in mdf.materialList:
            records.append({
                "mdf": rel,
                "mat": m.materialName,
                "mmtr": m.mmtrPath,
                "tex": [[t.textureType, t.texturePath] for t in m.textureList],
            })
        if i % 2000 == 0:
            print(f"  {i}/{len(files)}", flush=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"records": records, "failed": failed}, f, ensure_ascii=False)
    print(f"{len(files)} files, {len(records)} materials, {len(failed)} failed -> {out_path}")
    for rel, err in failed[:10]:
        print("  FAIL", rel, err)


if __name__ == "__main__":
    main(*sys.argv[1:3])
