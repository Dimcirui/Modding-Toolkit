"""In-Blender check of MHWI quick make (games/mhwi/quick_make.py) on a real model.

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_mhwi_quick_make.py -- model.fbx [--male] [--simplify]

Needs this addon (Modding-Toolkit-dev) and MHW Model Editor in the 5.1 user
addons; a .pmx also needs the mmd_tools extension.  The model is converted, split
when it has too many bones, exported into a temp mod folder, and the written mod3
files are read back with MHW Model Editor's own importer.
"""
import importlib
import os
import shutil
import sys
import tempfile
import time
import traceback

import addon_utils
import bpy
import numpy as np

MTK = "Modding-Toolkit-dev"
EDITOR = "MHW_Model_Editor-main"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + (f" :: {detail}" if detail != "" else ""), flush=True)


def points(objs):
    """World positions as exported: with the shape keys at their values."""
    out = []
    deps = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        me = o.evaluated_get(deps).data
        co = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", co)
        mw = np.array(o.matrix_world)
        out.append(co.reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3])
    return np.concatenate(out)


def load(path):
    if path.lower().endswith(".pmx"):
        addon_utils.enable("bl_ext.user_default.mmd_tools", default_set=True)
        bpy.ops.mmd_tools.import_model(filepath=path, types={'MESH', 'ARMATURE', 'MORPHS'}, scale=0.08)
    else:
        bpy.ops.import_scene.fbx(filepath=path)


def import_mod3(path):
    before = set(bpy.data.objects)
    bpy.ops.mhw_mod3.import_mhw_mod3(
        'EXEC_DEFAULT', directory=os.path.dirname(path) + os.sep, files=[{"name": os.path.basename(path)}],
        clearScene=False, loadMrl3Data=False, loadMaterials=False)
    new = [o for o in bpy.data.objects if o not in before]
    return next(o for o in new if o.type == 'ARMATURE'), [o for o in new if o.type == 'MESH']


def main(model, male, simplify, tmp):
    addon_utils.enable(MTK, default_set=True)
    addon_utils.enable(EDITOR, default_set=True)
    # Its console window needs a real window: importing in background crashes otherwise.
    bpy.context.preferences.addons[EDITOR].preferences.showConsole = False
    q = importlib.import_module(MTK + ".games.mhwi.quick_make")
    ops = importlib.import_module(MTK + ".games.mhwi.operators")
    be = importlib.import_module(MTK + ".games.mhwi.batch_export")
    qm = importlib.import_module(MTK + ".core.quick_make")
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    load(model)

    ctx = bpy.context
    s = ctx.scene.mhw_suite_settings
    ws = ctx.scene.mhwi_quick_ws
    s.mhwi_gender = 'M' if male else 'F'
    s.mhwi_rank_tab = 'HR'
    data = be._load_armor_sets(s.mhwi_armor_sets_file)
    s.mhwi_selected_hr_armor = next(
        i[0] for i in be.get_mhwi_hr_armor_callback(s, ctx)
        if i[0] != 'NONE' and be.get_armor_entry(data, i[0]).get("mask", "11111") == "11111")
    ws.mods_dir, ws.mod_name = tmp, "Quick Test"
    s.mhwi_confuse_before_export = s.mhwi_watermark_before_export = False

    arms = [o for o in ctx.scene.objects if o.type == 'ARMATURE']
    src = max(arms, key=lambda o: len(o.data.bones))
    qm.select_only(ctx, (src,), src)
    check("a fresh import has no bones picked to merge", qm.selected_bone_names(src) == [])
    t = time.time()
    r = bpy.ops.mhwi.quick_convert(decimate=simplify)
    check("convert finished", r == {'FINISHED'}, f"{time.time() - t:.1f}s")
    ref = qm.armature(qm.obj_prop(src, qm.KEY_REF))
    col = qm.mesh_collection_of(ref)
    check("reference in a mod3 collection", col is not None and col["~TYPE"] == "MHW_MOD3_COLLECTION")
    check("reference back at its own origin", ref.matrix_world.translation.length < 1e-6)
    meshes = [o for o in col.all_objects if o.type == 'MESH']
    pts = points(meshes)
    check("soles at the hunter's sole height", abs(pts[:, 2].min() + q.SOLE_OFFSET_Z) < 0.01, pts[:, 2].min())
    # A tail bone sits past the tip of its chain, so it may leave the mesh a little.
    lo, hi = pts[:, 2].min(), pts[:, 2].max()
    out = [(b.name, round(b.head_local.z, 3)) for b in ref.data.bones
           if not lo - 0.02 < b.head_local.z < hi + (0.02 if b.children else 0.15)]
    bm = importlib.import_module(MTK + ".core.bone_mapper")
    x = bm.BoneMapManager()
    x.load_preset(s.import_preset_enum, is_import_x=True)
    y = bm.BoneMapManager()
    y.load_preset("mhwi_world.json", is_import_x=False)
    far = {}
    for key in ("pelvis", "head", *(f"{k}_{lr}" for k in ("thigh", "shin", "foot", "upperarm", "forearm", "hand")
                                    for lr in "LR")):
        name, _aux = x.get_matches_for_standard(src, key)
        d = ((src.matrix_world @ src.data.bones[name].head_local
              - ref.data.bones[y.mapping_data[key]["main"][0]].head_local).length if name else None)
        if d is None or d > 1e-3:
            far[key] = d
    check("main joints on the source's", not far, far)
    check("bones inside the body", not out, (out[:6], round(float(hi), 3)))
    names = [b.name for b in ref.data.bones]
    check("reference mesh gone, one material per mesh",
          meshes and all(len(o.data.materials) == 1 for o in meshes))
    check("mod3 object names", all(ops._MOD3_NAME_RE.match(o.name) for o in meshes),
          [o.name for o in meshes if not ops._MOD3_NAME_RE.match(o.name)][:4])
    bones = set(names)
    over = loose = foreign = 0
    for o in meshes:
        ok = {g.index for g in o.vertex_groups if g.name in bones}
        foreign += sum(g.name not in bones for g in o.vertex_groups)
        for v in o.data.vertices:
            w = [g.weight for g in v.groups if g.group in ok and g.weight > 0]
            over += len(w) > 8
            loose += not w
    check("at most 8 weights, none without", over == 0 and loose == 0, (over, loose))
    check("every group has its bone", foreign == 0, foreign)
    roots = {b.name for b in ref.data.bones if not b.parent}
    check("no stray roots", roots == {"MhBone_000", *q._NATIVE_ROOTS}, sorted(roots))

    named = all(n.startswith("MhBone_") for n in names)
    print(f"INFO {len(names)} bones, named={named}, {len(meshes)} meshes, {len(pts)} vertices", flush=True)
    check("numbered exactly when it fits", named == (len(names) <= 255), len(names))
    if not named:
        try:
            r = bpy.ops.mhwi.quick_export()
        except RuntimeError as e:       # an ERROR report raises from a script
            r = {'CANCELLED'}
            print("INFO", str(e).strip())
        check("export refuses before the split", r == {'CANCELLED'})
        qm.select_only(ctx, (ref,), ref)
        r = bpy.ops.mhwi.split_physics_bones('EXEC_DEFAULT', target='BODY')
        check("split", r == {'FINISHED'})
    parts = q.part_collections(col)
    print("INFO parts", {k: (c.name, len(q._armature_in(c).data.bones)) for k, c in parts.items()}, flush=True)
    check("parts within the limit", all(len(q._armature_in(c).data.bones) <= 255 for c in parts.values()))

    r = bpy.ops.mhwi.quick_materials('EXEC_DEFAULT')
    gen = ctx.scene.mhwi_mrl3_generator
    check("generator filled in", r == {'FINISHED'} and gen.mesh_collection == col and gen.texture_base_path
          and len(gen.material_list) > 0, len(gen.material_list))

    before = {k: (q._armature_in(c), points([o for o in c.all_objects if o.type == 'MESH'])) for k, c in parts.items()}
    t = time.time()
    r = bpy.ops.mhwi.quick_export()
    check("export finished", r == {'FINISHED'}, f"{time.time() - t:.1f}s")
    root = qm.mod_folder(ws)
    check("modinfo", os.path.isfile(os.path.join(root, "modinfo.ini")))
    entry = be.get_armor_entry(data, s.mhwi_selected_hr_armor)
    for part, _n, _i in be.MHWI_PARTS:
        path = be._make_filepath(root, entry["id"], "m" if male else "f", part, "mod3")
        if part not in parts:
            blank = os.path.getsize(be._get_blank_path("blank.mod3"))
            check(f"{part}: blank", os.path.isfile(path) and os.path.getsize(path) == blank)
            continue
        if not os.path.isfile(path):
            check(f"{part}: written", False)
            continue
        arm0, p0 = before[part]
        want = {b.name: tuple(b.head_local) for b in arm0.data.bones}
        arm, ms = import_mod3(path)
        got = {b.name: tuple(b.head_local) for b in arm.data.bones}
        check(f"{part}: same bones in the file", set(got) == set(want), sorted(set(got) ^ set(want))[:5])
        d = max(np.linalg.norm(np.subtract(got[n], want[n])) for n in set(got) & set(want))
        check(f"{part}: bone positions", d < 1e-3, d)
        p1 = points(ms)
        d = max(np.abs(p1.min(0) - p0.min(0)).max(), np.abs(p1.max(0) - p0.max(0)).max())
        check(f"{part}: mesh extents", d < 1e-3, d)


argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if not argv:
    print("SKIP: no model given")
    sys.exit(0)
folder = tempfile.mkdtemp(prefix="mtk_mhwi_quick_")
try:
    main(argv[0], "--male" in argv, "--simplify" in argv, folder)
except Exception:
    traceback.print_exc()
    results.append(False)
finally:
    shutil.rmtree(folder, ignore_errors=True)
print(f"{sum(results)}/{len(results)} passed")
sys.exit(0 if results and all(results) else 1)
