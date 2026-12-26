"""MHWI Make Mod on a real VRChat avatar: one run from the package to the mod, then again.

blender -b --factory-startup --python-exit-code 1 --python tests/blender_mhwi_make.py --
    <unitypackage or Assets folder> <part of the avatar prefab's name>
"""
import importlib
import os
import sys
import tempfile
import time
from unittest.mock import patch

import addon_utils
import bpy

MTK, MHW = os.environ.get("MTK_ADDON", "Modding-Toolkit-dev"), "MHW_Model_Editor-main"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "::", detail, flush=True)


def make():
    """(finished, error text) of one run."""
    try:
        return bpy.ops.mhwi.make_mod('EXEC_DEFAULT', game='MHWI') == {'FINISHED'}, ""
    except RuntimeError as e:
        return False, str(e).strip()


def files(root):
    return {os.path.relpath(os.path.join(r, f), root): os.path.getmtime(os.path.join(r, f))
            for r, _d, fs in os.walk(root) for f in fs}


def main(source, prefab, folder):
    ctx = bpy.context
    for n in (MTK, MHW):
        assert addon_utils.enable(n, default_set=True), n
    ctx.preferences.addons[MHW].preferences.showConsole = False
    qm = importlib.import_module(MTK + ".core.quick_make")
    q = importlib.import_module(MTK + ".games.mhwi.quick_make")
    be = importlib.import_module(MTK + ".games.mhwi.batch_export")
    imp = importlib.import_module(MTK + ".core.unity.import_ops")
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    ws = ctx.scene.mhwi_quick_ws
    ws.source_kind = 'VRCHAT'
    ws.liltoon_sources.add().path = source
    found = [p for p in imp.avatar_prefabs(imp.sources_of(ws)) if prefab.lower() in os.path.basename(p).lower()]
    ws.liltoon_prefab = min(found, key=len)
    ws.mods_dir = folder
    check("needs the workspace", not make()[0] and not any(o.type == 'ARMATURE' for o in ctx.scene.objects))
    ws.mod_name = "MakeTest"
    ctx.scene.mhw_suite_settings.mhwi_selected_hr_armor = "pl001_0000"

    t = time.time()
    ok, err = make()
    check("make", ok, f"{time.time() - t:.0f}s {err}")
    _src, ref = qm.scene_pair(ctx)
    parts = q.part_collections(qm.mesh_collection_of(ref))
    root = os.path.join(folder, "MakeTest")
    first = files(root)
    count = lambda ext: sum(f.endswith(ext) for f in first)
    check("mod3, mrl3, textures and modinfo", count(".mod3") and count(".mrl3") and count(".tex")
          and "modinfo.ini" in first, {e: count(e) for e in (".mod3", ".mrl3", ".tex", ".ctc", ".ccl")})
    bound = [p for p, c in parts.items() if q.ctc_bound(q._armature_in(c))]
    check("physics built and exported", bound and count(".ctc") >= len(bound) and count(".ccl") >= len(bound), bound)
    check("nothing left without a game number", not q.unnumbered_bones(q._armature_in(c) for c in parts.values()))

    before = set(bpy.data.objects.keys())
    t = time.time()
    ok, err = make()
    again = files(root)
    check("a second run only exports", ok and set(bpy.data.objects.keys()) == before and set(again) == set(first)
          and all(again[f] == first[f] for f in first if "MakeTest" in f and f.endswith(".tex")),
          f"{time.time() - t:.0f}s {err}")

    rb = importlib.import_module(MTK + ".games.mhwi.readback")
    home, seen = ctx.scene, []
    real, rb.facts = rb.facts, (lambda objs: (lambda f: seen.append(f) or f)(real(objs)))
    t = time.time()
    check("read back", bpy.ops.mhwi.readback() == {'FINISHED'} and ctx.window.scene != home, f"{time.time() - t:.0f}s")
    n = len(seen) // 2
    check("read-back counts match the project", n and seen[:n] == seen[n:], seen)
    rb.facts = real
    bpy.ops.mhwi.readback()
    check("back in the project, nothing changed there",
          ctx.window.scene == home and {o.name for o in home.collection.all_objects} == before)
    ctc = q.ctc_collection(q._armature_in(parts["body"]))
    node = next(o for o in ctc.all_objects if o.get("~TYPE") == "MHW_CTC_NODE")
    objs = rb.source_objects(parts["body"], True)
    body = next(os.path.join(root, f) for f in again if os.path.basename(f).startswith("f_body") and f.endswith(".mod3"))
    check("a difference is reported",
          len(rb.MHWI_OT_Readback._compare("body", rb.facts(objs), objs - {node}, body)) >= 1)
    rb.clear()
    check("clearing removes only the preview", set(bpy.data.objects.keys()) == before and len(bpy.data.scenes) == 1,
          sorted(set(bpy.data.objects.keys()) ^ before)[:5])

    with patch.object(be, "_export_gender", return_value=(1, 2, 0)):
        ok, err = make()
    check("files that failed to export are an error", not ok, err)

    ws.unity_outfits.add().path = found[-1] if found[-1] != ws.liltoon_prefab else source
    ok, err = make()
    check("another outfit is refused, scene untouched", not ok and set(bpy.data.objects.keys()) == before, err)
    ws.unity_outfits.clear()
    ws.source_kind = 'OTHER'
    ok, err = make()
    check("other sources are refused", not ok and set(bpy.data.objects.keys()) == before, err)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:]
    with tempfile.TemporaryDirectory(prefix="mtk_make_") as temp:
        try:
            main(argv[0], argv[1], temp)
        finally:
            print(f"{sum(results)}/{len(results)} passed", flush=True)
    sys.exit(not all(results))
