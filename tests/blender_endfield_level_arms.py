"""Endfield A->T: the shipped preset (终末地 A转Tpose.json) and pose_ops.level_arms
on one Endfield FBX.  Prints each arm segment's angle off world +-X.

    blender.exe -b --factory-startup --python tests/blender_endfield_level_arms.py -- <fbx>

2026-12-04, before the preset became a level_arms preset, the recorded rotations
left lizhiyan 2-7 deg off and mifu / karin / meurs 40-123 deg off; level_arms
gave 0.00 on all four (deepfin does not import with default FBX settings).
"""
import json
import math
import sys
import traceback

import addon_utils
import bpy
from mathutils import Vector

MTK = "Modding-Toolkit-dev"
fbx = sys.argv[sys.argv.index("--") + 1]
out = {"fbx": fbx.rsplit("/", 1)[-1]}
SEG = ("upperarm", "forearm", "hand", "middle_01")


def clear():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for a in list(bpy.data.armatures):
        bpy.data.armatures.remove(a)


def load():
    clear()
    bpy.ops.import_scene.fbx(filepath=fbx)
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    return arm


def measure(arm, mapper):
    """Degrees off +-X for each segment, rest pose, world space."""
    mw = arm.matrix_world
    res = {}
    for side, sign in (("L", 1.0), ("R", -1.0)):
        names = [mapper.get_matches_for_standard(arm, f"{k}_{side}")[0] for k in SEG]
        bones = arm.data.bones
        row = []
        for a, b in zip(names, names[1:]):
            if a not in bones or b not in bones:
                row.append(None)
                continue
            v = (mw @ bones[b].head_local) - (mw @ bones[a].head_local)
            row.append(round(math.degrees(v.angle(Vector((sign, 0, 0)))), 2))
        res[side] = row
    return res


try:
    addon_utils.enable(MTK, default_set=False)
    from importlib import import_module
    po = import_module(MTK + ".core.pose_ops")
    bm = import_module(MTK + ".core.bone_mapper")
    mapper = bm.BoneMapManager()
    assert mapper.load_preset("arknights.json", is_import_x=True)

    arm = load()
    out["before"] = measure(arm, mapper)

    class Op:
        msgs = []
        def report(self, kind, msg):
            self.msgs.append((sorted(kind), msg))

    settings = bpy.context.scene.mhw_suite_settings
    settings.pose_preset_enum = "终末地 A转Tpose.json"
    op = Op()
    r = po._apply_transform(op, bpy.context, inverse=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    out["preset_result"] = [list(r), op.msgs[-1:] if op.msgs else None]
    out["after_preset"] = measure(arm, mapper)

    arm = load()
    bpy.ops.object.mode_set(mode='POSE')
    n = po.level_arms(arm, mapper)
    po._apply_and_rebind(arm)
    bpy.ops.object.mode_set(mode='OBJECT')
    out["level_bones"] = n
    out["after_level"] = measure(arm, mapper)
except Exception:
    out["error"] = traceback.format_exc()
print("RESULT " + json.dumps(out, ensure_ascii=False), flush=True)
