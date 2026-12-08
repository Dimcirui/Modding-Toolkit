"""Regenerate assets/reference_skeletons/<game>/<stem>.bones.json and <stem>.rest.json
from each .fbx.

    blender.exe -b --factory-startup -noaudio --python-exit-code 1 --python tests/blender_dump_reference_bones.py

The bone table (.bones.json) is what the port's preflight reads, so the dialog can
show the same bone mapping and loss list the run will produce without importing the
reference into the user's scene.  Imported the way
core.ref_skeleton.import_reference_armature does (plain bpy.ops.import_scene.fbx);
heads are world space, metres, in the frame the run sees.  The run checks the
imported reference against the table and refuses on a mismatch, so regenerate after
replacing an .fbx.

The rest table (.rest.json, phase 5 step 6b) is the whole imported armature --
object transform, every bone's edit head / tail / roll and flags, the pose where it
is not the default -- so core.ref_skeleton.build_from_rest can stand in for the FBX.
Each one is rebuilt here and compared with the import, value for value, and the run
fails on any difference.
"""
import importlib.util
import json
import os

import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.join(HERE, "assets", "reference_skeletons")

_spec = importlib.util.spec_from_file_location(
    "mtk_ref_skeleton", os.path.join(HERE, "core", "ref_skeleton.py"))
rs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rs)


def _vals(v):
    return [float(x) for x in v]


def _default_pose(pb):
    return (pb.rotation_mode == 'QUATERNION' and tuple(pb.location) == (0, 0, 0)
            and tuple(pb.rotation_quaternion) == (1, 0, 0, 0)
            and tuple(pb.rotation_euler) == (0, 0, 0)
            and tuple(pb.rotation_axis_angle) == (0, 0, 1, 0)
            and tuple(pb.scale) == (1, 1, 1))


def _pose_value(pb, k):
    v = getattr(pb, k)
    return v if isinstance(v, str) else _vals(v)


def rest_table(arm, fname):
    """The rest table of imported armature *arm*: parents before children."""
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        eb = arm.data.edit_bones
        order, seen = [], set()

        def visit(b):
            if b.name in seen:
                return
            if b.parent is not None:
                visit(b.parent)
            seen.add(b.name)
            order.append(b)
        for b in eb:
            visit(b)
        bones = [dict({"name": b.name, "parent": b.parent.name if b.parent else "",
                       "head": _vals(b.head), "tail": _vals(b.tail), "roll": float(b.roll)},
                      **{k: getattr(b, k) for k in rs.REST_BONE_FLAGS}) for b in order]
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    pose = {pb.name: {k: _pose_value(pb, k) for k in rs.REST_POSE_CHANNELS}
            for pb in arm.pose.bones if not _default_pose(pb)}
    return {"format": rs.REST_FORMAT, "version": 1, "source": fname,
            "frame": "armature as import_scene.fbx leaves it; edit bones in armature space",
            "object": {"name": arm.name, "data_name": arm.data.name,
                       "rotation_mode": arm.rotation_mode,
                       "location": _vals(arm.location),
                       "rotation_euler": _vals(arm.rotation_euler),
                       "rotation_quaternion": _vals(arm.rotation_quaternion),
                       "rotation_axis_angle": _vals(arm.rotation_axis_angle),
                       "scale": _vals(arm.scale)},
            "bones": bones, "pose": pose}


def compare(a, b):
    """Differences between armatures *a* (imported) and *b* (rebuilt), as strings."""
    out = []
    if [list(r) for r in a.matrix_world] != [list(r) for r in b.matrix_world]:
        out.append("object matrix_world")
    if len(a.data.bones) != len(b.data.bones):
        out.append(f"bone count {len(a.data.bones)} vs {len(b.data.bones)}")
    for ba in a.data.bones:
        bb = b.data.bones.get(ba.name)
        if bb is None:
            out.append(f"{ba.name}: missing")
            continue
        for k in ("head_local", "tail_local"):
            if tuple(getattr(ba, k)) != tuple(getattr(bb, k)):
                out.append(f"{ba.name}: {k}")
        if [list(r) for r in ba.matrix_local] != [list(r) for r in bb.matrix_local]:
            out.append(f"{ba.name}: matrix_local")
        if (ba.parent.name if ba.parent else "") != (bb.parent.name if bb.parent else ""):
            out.append(f"{ba.name}: parent")
        for k in rs.REST_BONE_FLAGS:
            if getattr(ba, k) != getattr(bb, k):
                out.append(f"{ba.name}: {k}")
        pa, pb = a.pose.bones[ba.name], b.pose.bones[ba.name]
        for k in rs.REST_POSE_CHANNELS:
            if _pose_value(pa, k) != _pose_value(pb, k):
                out.append(f"{ba.name}: pose {k}")
        if [list(r) for r in pa.matrix] != [list(r) for r in pb.matrix]:
            out.append(f"{ba.name}: pose matrix")
    return out


failed = []
for game in sorted(os.listdir(ROOT)):
    folder = os.path.join(ROOT, game)
    for fname in sorted(os.listdir(folder)):
        if not fname.lower().endswith(".fbx"):
            continue
        before = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=os.path.join(folder, fname))
        new = [o for o in bpy.data.objects if o not in before]
        arm = next(o for o in new if o.type == 'ARMATURE')
        bpy.context.view_layer.update()
        mw = arm.matrix_world
        bones = [[b.name, b.parent.name if b.parent else "",
                  [round(v, 6) for v in (mw @ b.head_local)]] for b in arm.data.bones]
        out = {"format": "mtk-reference-bones", "version": 1, "source": fname,
               "frame": "world space after import_scene.fbx, metres",
               "bones": bones}
        stem = os.path.splitext(fname)[0]
        path = os.path.join(folder, stem + ".bones.json")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")

        table = rest_table(arm, fname)
        rpath = os.path.join(folder, stem + ".rest.json")
        with open(rpath, "w", encoding="utf-8", newline="\n") as f:
            json.dump(table, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")
        with open(rpath, encoding="utf-8") as f:
            rebuilt = rs.build_from_rest(game, fname, json.load(f))
        bpy.context.view_layer.update()
        diff = compare(arm, rebuilt)
        if diff:
            failed.append((game, fname, diff[:8], len(diff)))
        bpy.data.objects.remove(rebuilt, do_unlink=True)
        for o in new:
            bpy.data.objects.remove(o, do_unlink=True)
        print("WROTE", path, len(bones), "| rest", "identical" if not diff
              else f"{len(diff)} differences: {diff[:4]}", "| posed", len(table["pose"]))

if failed:
    raise SystemExit(f"rest tables do not rebuild the import: {failed}")
print("ALL REST TABLES REBUILD THE IMPORT")
