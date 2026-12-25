"""lilToon -> dual MatCap mrl3 on a real VRChat avatar, read back from the exported file.

blender -b --factory-startup --python-exit-code 1 --python tests/blender_mhwi_matcap.py --
    <unitypackage or Assets folder> <part of the avatar prefab's name> [<folder to keep the mod in>]
"""
import importlib
import os
import struct
import sys
import tempfile
import time
import zlib

import addon_utils
import bpy

MTK, MHW = os.environ.get("MTK_ADDON", "Modding-Toolkit-dev"), "MHW_Model_Editor-main"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "::", detail, flush=True)


def main(source, prefab, folder):
    ctx = bpy.context
    for n in (MTK, MHW):
        assert addon_utils.enable(n, default_set=True), n
    ctx.preferences.addons[MHW].preferences.showConsole = False
    qm = importlib.import_module(MTK + ".core.quick_make")
    q = importlib.import_module(MTK + ".games.mhwi.quick_make")
    mm = importlib.import_module(MTK + ".games.mhwi.matcap_materials")
    editor = importlib.import_module(MTK + ".games.mhwi.matcap_editor")
    imp = importlib.import_module(MTK + ".core.unity.import_ops")
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    ws = ctx.scene.mhwi_quick_ws
    ws.source_kind = 'VRCHAT'
    ws.liltoon_sources.add().path = source
    found = [p for p in imp.avatar_prefabs(imp.sources_of(ws)) if prefab.lower() in os.path.basename(p).lower()]
    ws.liltoon_prefab = min(found, key=len)
    ws.mods_dir, ws.mod_name = folder, "MatCapTest"
    ctx.scene.mhw_suite_settings.mhwi_selected_hr_armor = "pl001_0000"
    bpy.ops.mt.unity_import(ws_attr="mhwi_quick_ws", require_armature=True)
    bpy.ops.mhwi.quick_tpose()
    check("convert", bpy.ops.mhwi.quick_convert() == {'FINISHED'})
    _src, ref = qm.scene_pair(ctx)
    mesh_col = qm.mesh_collection_of(ref)
    pairs, names, _rep, _s = mm.paired([mesh_col], [source], [ws.liltoon_prefab])
    t = time.time()
    check("materials", bpy.ops.mhwi.quick_materials('EXEC_DEFAULT') == {'FINISHED'}, f"{time.time() - t:.0f}s")
    col = q.mrl3_collection(mesh_col)
    mats = lambda: {o.mhw_mrl3_material.materialName: o.mhw_mrl3_material for o in col.all_objects
                    if o.get("~TYPE") == "MHW_MRL3_MATERIAL"}
    made = mats()
    check("one material per lilToon material", set(made) == {names[b] for b in pairs}, sorted(made))
    used = {o.name.split("__", 1)[-1] for o in mesh_col.all_objects if o.type == 'MESH'}
    print("INFO mesh names without a material", sorted(used - set(made)))
    if q.unnumbered_bones([ref]):
        qm.select_only(ctx, (ref,), ref)
        check("split", bpy.ops.mhwi.split_physics_bones() == {'FINISHED'})
    again = mm.paired(q.part_collections(mesh_col).values(), [source], [ws.liltoon_prefab])
    check("the same names after the split", {b: again[1][b] for b in pairs} == {b: names[b] for b in pairs})
    before = {n: [list(v.float4_value) for b in m.propertyBlock_items if b.blockName == "MatCapDual"
                  for v in b.propertyList_items] for n, m in made.items()}
    want = {n: (m.mmtrHash, list(m.surfaceCoef), list(m.alphaCoef),
                {i.name: i.value.lower() for i in m.mapList_items}) for n, m in made.items()}
    check("quick export", bpy.ops.mhwi.quick_export() == {'FINISHED'})
    root = os.path.join(folder, "MatCapTest")
    files = [os.path.join(r, f) for r, _d, fs in os.walk(root) for f in fs]
    mrl3 = [f for f in files if f.endswith(".mrl3") and "body" in os.path.basename(f)]
    check("mrl3 exported", len(mrl3) == 1, [os.path.basename(f) for f in files if f.endswith(".mrl3")])

    blob = open(mrl3[0], "rb").read()
    n, _nt, _tx, at = struct.unpack_from("<IIQQ", blob, 16)
    heads = {struct.unpack_from("<I", blob, at + i * 56 + 4)[0]: struct.unpack_from("<I", blob, at + i * 56 + 8)[0]
             for i in range(n)}
    check("no material was dropped", heads == {zlib.crc32(k.encode()) ^ 0xffffffff: int(v[0]) for k, v in want.items()}, n)

    io = editor._find("blender_mrl3")
    ok = io.importMHWMrl3File(mrl3[0], {"parentCollection": None, "mrl3File": None, "mod3MatHashDict": {
        zlib.crc32(k.encode()) ^ 0xffffffff: k for k in want}})
    col = ctx.scene.mhw_mrl3_toolpanel.mrl3Collection
    back = mats()
    check("reads back", ok and set(back) == set(want))
    bad = [k for k, m in back.items() if (m.mmtrHash, list(m.surfaceCoef), list(m.alphaCoef), {
        i.name: i.value.lower() for i in m.mapList_items}) != want[k]]
    check("maps and coefficients survive", not bad, bad)
    after = {k: [list(v.float4_value) for b in m.propertyBlock_items if b.blockName == "MatCapDual"
                 for v in b.propertyList_items] for k, m in back.items()}
    check("matcap parameters survive", after == before)
    check("every property block is read", all(len(m.propertyBlock_items) == 3 for m in back.values()))
    refs = {v for w in want.values() for v in w[3].values() if v and not v.startswith("assets\\")}
    lost = [r for r in refs if not os.path.isfile(os.path.join(root, "nativePC", *r.split("\\")) + ".tex")]
    check("every texture is on disk", refs and not lost, f"{len(refs)} textures, missing {lost[:4]}")
    for k, m in sorted(made.items()):
        print("INFO", k, m.mmtrName, list(m.surfaceCoef), list(m.alphaCoef), [round(x, 2) for x in before[k][0] + before[k][2]])
    bpy.ops.preferences.addon_disable(module=MTK)
    check("the editor is left as it was", not getattr(editor._find("mrl3_dicts").load_json_data, "_mtk_matcap", False))


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:]
    with tempfile.TemporaryDirectory(prefix="mtk_matcap_") as temp:
        try:
            main(argv[0], argv[1], argv[2] if len(argv) > 2 else temp)
        finally:
            print(f"{sum(results)}/{len(results)} passed", flush=True)
    sys.exit(not all(results))
