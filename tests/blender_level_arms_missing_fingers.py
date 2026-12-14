"""A to T-Pose (modder.mmd_a_to_tpose / pose_ops.level_arms) on MMD rigs missing finger
bones: index + ring only, index only, no fingers.  Each arm is built at 40 deg below
level; every segment that has an end point must come out level.

    blender.exe -b --factory-startup --python-exit-code 1 --python tests/blender_level_arms_missing_fingers.py

Before the fix, a rig with no middle finger raised TypeError (None tested against
pose.bones) and the operator failed.
"""
import math

import addon_utils
import bpy
from mathutils import Vector

addon_utils.enable("Modding-Toolkit-dev", default_set=True)


def build(fingers):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    arm = bpy.data.armatures.new("A")
    ob = bpy.data.objects.new("A", arm)
    bpy.context.scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    s, c = math.sin(math.radians(40)), math.cos(math.radians(40))
    for side, sx in (("L", 1), ("R", -1)):
        pts = [Vector((0.2 * sx, 0, 1.4)) + Vector((sx * c, 0, -s)) * d for d in (0, .3, .55, .62)]
        prev = None
        for n, (h, t) in zip(("腕", "ひじ", "手首"), zip(pts, pts[1:])):
            b = arm.edit_bones.new(f"{n}.{side}")
            b.head, b.tail, b.parent = h, t, prev
            prev = b
        for fn, dy in (("人指１", .02), ("中指１", 0), ("薬指１", -.02)):
            if fn in fingers:
                b = arm.edit_bones.new(f"{fn}.{side}")
                b.head = pts[3] + Vector((0, dy, -0.01))
                b.tail = b.head + Vector((sx * c, 0, -s)) * .05
                b.parent = prev
    bpy.ops.object.mode_set(mode='OBJECT')
    return ob


def tilt(ob, a, b):
    d = ob.pose.bones[b].head - ob.pose.bones[a].head
    return math.degrees(math.asin(abs(d.z) / d.length))


bpy.context.scene.mhw_suite_settings.import_preset_enum = "MMD.json"
for case in (("人指１", "薬指１"), ("人指１",), ()):
    ob = build(case)
    assert bpy.ops.modder.mmd_a_to_tpose() == {'FINISHED'}, case
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    for side in ("L", "R"):
        segs = [(f"腕.{side}", f"ひじ.{side}"), (f"ひじ.{side}", f"手首.{side}")]
        if case:
            # 无中指时以食指/无名指根的中点为终点；它们在中指两侧对称，各自也应水平。
            segs += [(f"手首.{side}", f"{f}.{side}") for f in case]
        for a, b in segs:
            assert tilt(ob, a, b) < 0.01, (case, a, b, tilt(ob, a, b))
    print("PASS", case or "no fingers")
print("ALL PASS")
