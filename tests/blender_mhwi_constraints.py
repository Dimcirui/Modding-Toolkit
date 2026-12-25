"""Constrained helper bones of a real VRChat avatar: weight totals, and the pose error
against the constraint itself, with and without the sharing.

blender -b --factory-startup --python-exit-code 1 --python tests/blender_mhwi_constraints.py --
    <unitypackage or Assets folder> <part of the avatar prefab's name>
"""
import importlib
import math
import os
import sys

import addon_utils
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

MTK, MHW = os.environ.get("MTK_ADDON", "Modding-Toolkit-dev"), "MHW_Model_Editor-main"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "::", detail, flush=True)


def weights(meshes):
    out = {}
    for ob in meshes:
        names = {g.index: g.name for g in ob.vertex_groups}
        for v in ob.data.vertices:
            row = out[ob.name, v.index] = {}
            for g in v.groups:
                row[names[g.group]] = row.get(names[g.group], 0.0) + g.weight
    return out


def main(source, prefab):
    ctx = bpy.context
    for n in (MTK, MHW):
        assert addon_utils.enable(n, default_set=True), n
    # the console toggle crashes a Blender without a window
    ctx.preferences.addons[MHW].preferences.showConsole = False
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    qm = importlib.import_module(MTK + ".core.quick_make")
    imp = importlib.import_module(MTK + ".core.unity.import_ops")
    cw = importlib.import_module(MTK + ".core.unity.constraint_weights")
    C = cw.constraints
    phys = importlib.import_module(MTK + ".core.unity.physics")
    q = importlib.import_module(MTK + ".games.mhwi.quick_make")
    ws = ctx.scene.mhwi_quick_ws
    ws.source_kind = 'VRCHAT'
    ws.liltoon_sources.add().path = source
    found = [p for p in imp.avatar_prefabs(imp.sources_of(ws)) if prefab.lower() in os.path.basename(p).lower()]
    ws.liltoon_prefab = min(found, key=len)
    ctx.scene.mhw_suite_settings.mhwi_selected_hr_armor = "pl001_0000"
    bpy.ops.mt.unity_import(ws_attr="mhwi_quick_ws", require_armature=True)
    bpy.ops.mhwi.quick_tpose()
    src = qm.source_of(ctx)
    meshes = qm.pose_bake.attached_meshes(src)
    sources = imp.sources_of(ws)
    record = imp.read_source(src)
    cons, _cloth = cw._gather(sources, record, set(src.data.bones.keys()))
    plan = phys.prepare_graft(src, sources, True)
    ctx.scene.mhw_suite_settings.import_preset_enum = qm.resolve_source_preset(ctx, src, q.PROFILE)
    keep = qm._mapped_source_bones(ctx, src, aux=False) | {n for p in plan.paths for n in p.bones}
    qm.select_only(ctx, (src,), src)
    from_std = importlib.import_module(MTK + ".core.standard_ops")
    from_std._normalize_weights_for(src)
    before = weights(meshes)
    rep = cw.apply(src, meshes, sources, keep)
    after = weights(meshes)
    print("INFO", rep)
    print("INFO simulated, left alone", sorted(set(cons) & keep))
    worst = max((abs(sum(before[k].values()) - sum(after[k].values())) for k in before), default=0)
    check("every vertex keeps its total weight", worst < 1e-4, worst)
    touched = {k for k in before if before[k].keys() & set(rep["shared"])}
    same = all(abs(before[k].get(n, 0) - after[k].get(n, 0)) < 1e-6 for k in before if k not in touched
               for n in before[k].keys() | after[k].keys())
    check("other vertices are untouched", same)
    check("bones driven otherwise keep their weight", not set(rep["shared"]) & keep)

    # turn the sources of a bone together by 40 degrees about many axes: the constraint against both conversions
    head = {b.name: src.matrix_world @ b.head_local for b in src.data.bones}
    pos = {(ob.name, v.index): ob.matrix_world @ v.co for ob in meshes for v in ob.data.vertices}
    rng = np.random.default_rng(1)
    axes = [Vector(a).normalized() for a in rng.normal(size=(24, 3))]
    old = new = 0.0
    for bone in rep["shared"]:
        fields, names = cons[bone][0]
        share = C.shares(fields, names)
        verts = [k for k in touched if before[k].get(bone)]
        verts = verts[::max(len(verts) // 150, 1)]
        e0 = e1 = 0.0
        if any(s in cons and s not in keep for s in share):
            continue                                 # moved again by their own constraint
        for ax in axes:
            turn = Quaternion(ax, math.radians(40)).to_matrix()
            mine = Quaternion(ax, math.radians(40) * sum(share.values())).to_matrix()
            for k in verts:
                x, w = pos[k], before[k][bone]
                want = w * (mine @ (x - head[bone]) + head[bone] - x)
                got = Vector()
                for s in share:
                    got += (after[k].get(s, 0) - before[k].get(s, 0)) * (turn @ (x - head[s]) + head[s] - x)
                e0 += want.length_squared
                e1 += (want - got).length_squared
        old, new = old + e0, new + e1
        if e0:
            print("INFO", bone, "error against folding into the parent:", round(math.sqrt(e1 / e0), 2), flush=True)
    check("closer to the constraint than the parent alone", not rep["shared"] or new < old,
          round(math.sqrt(new / old), 3) if old else "")
    check("conversion still finishes", bpy.ops.mhwi.quick_convert() == {'FINISHED'})


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:]
    try:
        main(*argv[:2])
    finally:
        print(f"{sum(results)}/{len(results)} passed", flush=True)
    sys.exit(not all(results))
