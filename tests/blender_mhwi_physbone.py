"""PhysBones -> CTC / CCL on a real VRChat avatar, read back from the exported files.

blender -b --factory-startup --python-exit-code 1 --python tests/blender_mhwi_physbone.py --
    <unitypackage or Assets folder> <part of the avatar prefab's name> [--unlocked] [--source-frames] [--keep-source-limits]
--unlocked: the mod requires the plugin that lifts the physics ID limit
--source-frames, --keep-source-limits: opt into the original Unity frame and mode separately.
MTK_ADDON names another copy of this addon on sys.path.
"""
import importlib
import os
import sys
import tempfile
import time

import addon_utils
import bpy
import numpy as np
from mathutils import Matrix, Vector

MTK, MHW = os.environ.get("MTK_ADDON", "Modding-Toolkit-dev"), "MHW_Model_Editor-main"
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print("PASS" if ok else "FAIL", name, "::", detail, flush=True)


def main(source, prefab, folder, unlocked=False, source_frames=False, keep_source_limits=False):
    ctx = bpy.context
    for n in (MTK, MHW):
        assert addon_utils.enable(n, default_set=True), n
    # the console toggle crashes a Blender without a window
    ctx.preferences.addons[MHW].preferences.showConsole = False
    qm = importlib.import_module(MTK + ".core.quick_make")
    q = importlib.import_module(MTK + ".games.mhwi.quick_make")
    phys = importlib.import_module(MTK + ".core.unity.physics")
    ctcmod = importlib.import_module(MTK + ".core.unity.physics_ctc")
    values = importlib.import_module(MTK + ".core.unity.physbone_ctc")
    imp = importlib.import_module(MTK + ".core.unity.import_ops")
    ops = importlib.import_module(MTK + ".games.mhwi.operators")
    ops.mhwi_unlock_prefs(ctx).mhwi_physics_unlocked = unlocked
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()

    ws = ctx.scene.mhwi_quick_ws
    check("new CTC defaults", ws.align_ctc_limits and not ws.keep_source_limits)
    ws.align_ctc_limits = not source_frames
    ws.keep_source_limits = keep_source_limits
    ws.source_kind = 'VRCHAT'
    ws.liltoon_sources.add().path = source
    found = [p for p in imp.avatar_prefabs(imp.sources_of(ws)) if prefab.lower() in os.path.basename(p).lower()]
    ws.liltoon_prefab = min(found, key=len)
    t = time.time()
    check("import", bpy.ops.mt.unity_import(ws_attr="mhwi_quick_ws", require_armature=True) == {'FINISHED'})
    check("T-pose", bpy.ops.mhwi.quick_tpose() == {'FINISHED'})
    check("convert", bpy.ops.mhwi.quick_convert() == {'FINISHED'})
    src, ref = qm.scene_pair(ctx)
    plan = phys.Plan.load(ref[phys.KEY_PLAN])
    check("plan kept", plan.paths and ctcmod.has_plan(ref), f"{len(plan.paths)} paths, {time.time() - t:.0f}s")
    rest = {b.name: ref.matrix_world @ b.head_local for b in ref.data.bones}
    planned = {b[ctcmod.KEY_BONE]: ref.matrix_world @ b.head_local for b in ref.data.bones}
    mesh_col = qm.mesh_collection_of(ref)
    if q.unnumbered_bones([ref]):
        try:
            refused = bpy.ops.mhwi.quick_physics() == {'CANCELLED'}
        except RuntimeError:
            refused = True
        check("refused before the split", refused)
        qm.select_only(ctx, (ref,), ref)
        check("split", bpy.ops.mhwi.split_physics_bones() == {'FINISHED'})
    parts = q.part_collections(mesh_col)
    t = time.time()
    check("chains", bpy.ops.mhwi.quick_physics() == {'FINISHED'}, f"{time.time() - t:.0f}s")
    cols = {part: q.ctc_collection(q._armature_in(c)) for part, c in parts.items()}
    print("INFO", {p: (c.name if c else None) for p, c in cols.items()})
    try:
        again = bpy.ops.mhwi.quick_physics() == {'CANCELLED'}
    except RuntimeError:
        again = True
    check("a second run adds nothing", again and cols == {
        part: q.ctc_collection(q._armature_in(c)) for part, c in parts.items()})

    fctc = ctcmod._editor("ctc.file_ctc")
    fccl = ctcmod._editor("ccl.file_ccl")
    orient = ctcmod._editor("common.blender_functions").orientVectorPair
    by_targets = {tuple(p.targets): p for p in plan.paths}
    seen, off_axis, bad_value, bad_angle, inside, frame_off = set(), [], [], [], [], []
    all_caps = []
    n_chain = n_node = n_col = 0
    for part, col in cols.items():
        if col is None:
            continue
        arm = q._armature_in(parts[part])
        path = os.path.join(folder, part + ".ctc")
        ctx.scene.mhw_ctc_toolpanel.exportCTCCollection = col
        check(f"{part}: export", bpy.ops.mhw_ctc.export_mhw_ctc(
            filepath=path, exportCCL=True) == {'FINISHED'} and os.path.getsize(path) > 0)
        bones = {b.name: True for b in arm.data.bones}
        data, hits = fctc.CTCFile(), fccl.CCLFile()
        with open(path, "rb") as f:
            data.read(f, os.path.getsize(path), bones)
        ccl = path[:-4] + ".ccl"
        with open(ccl, "rb") as f:
            hits.read(f, os.path.getsize(ccl), bones)
        check(f"{part}: every bone found", not data.misBoneSet and not hits.misBoneSet)
        n_col += len(hits.CollisionList)
        orig = {b.name: b[ctcmod.KEY_BONE] for b in arm.data.bones}
        mat = {b.name: arm.matrix_world @ b.matrix_local for b in arm.data.bones}
        caps = []
        for h in hits.CollisionList:
            a, b = (mat[h.StartName] @ (Vector(p) * 0.01) for p in (h.StartPos, h.EndPos))
            caps.append((a, b if h.ColShape else a, h.ColRadius * 0.01))
        all_caps += caps
        order = {}
        for k, chain in enumerate(data.ChainList):
            names = [n.BoneName for n in chain.NodeList]
            key = tuple(orig[n] for n in names)
            p = by_targets.get(key)
            if p is None or key in seen:
                bad_value.append(("unplanned", key))
                continue
            seen.add(key)
            order.update({n: k for n in names})
            parent = arm.data.bones[names[0]].parent
            while parent is not None:
                if parent.name in order or any(parent.name in [n.BoneName for n in c.NodeList] for c in data.ChainList):
                    if order.get(parent.name, 1 << 30) >= k:
                        bad_value.append(("before its parent chain", key[0]))
                    break
                parent = parent.parent
            n_chain += 1
            n_node += len(names)
            ch = plan.chains[p.component]
            want = values.chain_values(ch.fields)
            for f, scale in (("Damping", 1), ("SpringCoef", 1), ("TransForceCoef", 1), ("LimitForce", 100)):
                if abs(getattr(chain, f) - want[f] * scale) > 1e-4:
                    bad_value.append((key[0], f, getattr(chain, f), want[f] * scale))
            if abs(chain.Gravity[1] - want["Gravity"][1] * 100) > 1e-2:
                bad_value.append((key[0], "Gravity", tuple(chain.Gravity)))
            for i, n in enumerate(chain.NodeList):
                if (mat[n.BoneName].translation - planned[key[i]]).length > 1e-5:
                    off_axis.append(key[i])
                lim, d = None, None
                if i + 1 < len(names):
                    d = mat[names[i + 1]].translation - mat[n.BoneName].translation
                    if p.source(i):
                        # A repaired tip has a segment in the target, but no Unity endpoint.
                        repaired = p.source(i + 1) is None and not any(ch.fields.get("endpointPosition", ()))
                        lim = phys.limit_frame(src, ch, p.source(i), p.source(i + 1), p.sample(i),
                                               segment_world=d if repaired else None)
                expected_mode = 0
                if lim:
                    expected_mode = {"1": 1, "2": 2, "4": 3}[lim[0]] if keep_source_limits else 1
                if (n.AngleMode != expected_mode or (lim and abs(n.AngleLimitRadius - lim[1]) > 1e-4)
                        or (lim and lim[0] == "4" and abs(n.WidthRate - lim[2]) > 1e-4)):
                    bad_angle.append(key[i])
                # File matrices are row-major. Compare all axes, including the terminal frame.
                actual = np.asarray(n.NodeMatrix.matrix)[:3, :3].T
                if not source_frames:
                    target = Vector((d.x, d.z, -d.y)) if d is not None else Vector((0., 0., 0.))
                    expected = orient(Vector((1., 0., 0.)), target)
                elif lim:
                    expected = mat[n.BoneName].to_3x3().normalized().transposed() @ lim[3]
                elif d is not None and d.length > 1e-7:
                    rotation = Vector((1., 0., 0.)).rotation_difference(d).to_matrix()
                    expected = mat[n.BoneName].to_3x3().normalized().transposed() @ rotation
                else:
                    expected = Matrix.Identity(3)
                if not np.allclose(actual, expected, atol=1e-4, rtol=0):
                    frame_off.append((key[i], float(np.max(np.abs(actual - expected)))))
                if n.CollisionShape:
                    own = set()
                    c = mat[n.BoneName].translation
                    for a, b, r in caps:
                        ab = b - a
                        s = max(0.0, min(1.0, (c - a).dot(ab) / ab.length_squared)) if ab.length > 1e-6 else 0.0
                        if (c - a - ab * s).length < r + n.BoneColRadius * 0.01 - 1e-4:
                            inside.append(key[0])
    print("INFO", n_chain, "chains", n_node, "nodes", n_col, "colliders")
    check("every planned chain, once", seen == set(by_targets), f"{len(seen)}/{len(by_targets)}")
    check("chain values and order", not bad_value, bad_value[:4])
    check("nodes on the converted bones", not off_axis, off_axis[:5])
    check("angle limits", not bad_angle, bad_angle[:5])
    check("limit frames", not frame_off, frame_off[:5])
    where = []
    for collider in plan.colliders:
        if collider.fields["shapeType"] == 2:
            continue
        center, axis, radius, half = phys.collider_world(src, collider, plan.scale)
        bone = src.data.bones.get(collider.bone or "")
        correction = bone.get("mt_mhwi_ccl_linear") if bone else None
        if correction is not None:
            # Rest-space arm fitting changes the center and length of the capsule.
            rest = src.matrix_world @ bone.matrix_local
            rot = rest.to_3x3().normalized()
            linear = rot @ Matrix(np.array(correction).reshape(3, 3)) @ rot.inverted()
            center = rest.translation + linear @ (center - rest.translation)
            half = (linear @ (axis * half)).length
        where.append((center, axis, radius, half))
    lost = [k for k, (a, b, r) in enumerate(all_caps)
            if not any(((a + b) / 2 - c).length < 1e-4 and abs(r - rad) < 1e-5
                       and abs((b - a).length / 2 - half) < 1e-4 for c, _ax, rad, half in where)]
    check("colliders where the avatar has them", all_caps and not lost, f"{len(all_caps)} checked, off: {lost[:5]}")
    print("INFO chains touching at rest", sorted(set(inside))[:12])

    settings = ctx.scene.mhw_suite_settings
    ws.mods_dir, ws.mod_name = folder, "PhysBoneTest"
    settings.mhwi_selected_hr_armor = "pl001_0000"
    qm.select_only(ctx, (ref,), ref)
    check("materials", bpy.ops.mhwi.quick_materials('EXEC_DEFAULT') == {'FINISHED'})
    qm.select_only(ctx, (ref,), ref)
    check("quick export", bpy.ops.mhwi.quick_export() == {'FINISHED'})
    files = [os.path.join(r, f) for r, _d, fs in os.walk(os.path.join(folder, "PhysBoneTest")) for f in fs]
    check("ctc and ccl for every part with chains", all(
        sum(f.endswith(ext) for f in files) == sum(c is not None for c in cols.values()) for ext in (".ctc", ".ccl")),
        [os.path.basename(f) for f in files if f.endswith((".ctc", ".ccl", ".mod3"))])


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:]
    with tempfile.TemporaryDirectory(prefix="mtk_mhwi_pb_") as folder:
        try:
            main(argv[0], argv[1], folder, "--unlocked" in argv, "--source-frames" in argv,
                 "--keep-source-limits" in argv)
        finally:
            print(f"{sum(results)}/{len(results)} passed", flush=True)
    sys.exit(not all(results))
