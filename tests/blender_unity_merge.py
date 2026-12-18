"""In-Blender check of core/unity/armature_merge.

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_unity_merge.py

Needs this addon (Modding-Toolkit-dev) in the 5.1 user addons.  A synthetic body
rig (Hips > Spine > Chest, Hips > Skirt) and an outfit rig, each with a weighted
mesh, the outfit's object scaled and rotated as FBX imports leave it:

* ``ma`` with a suffix: outfit ``Hips_o > Spine_o`` merge by name below the target,
  ``Skirt_o`` sits under ``Spine_o`` (the body's Skirt is under Hips) so it is
  copied in, ``Frill_o`` copied under the merged Spine;
* ``near``: same names, one bone 5 cm off -> copied, not merged.
In both, the meshes do not move at rest.
"""
import importlib
import math

import bpy
from mathutils import Matrix, Vector

MOD = "Modding-Toolkit-dev"
import addon_utils  # noqa: E402
addon_utils.enable(MOD, default_set=True)
am = importlib.import_module(MOD + ".core.unity.armature_merge")

ok = True


def check(label, cond, extra=""):
    global ok
    ok &= bool(cond)
    print("[MERGE]", "OK " if cond else "BAD", label, extra)


def rig(name, bones, matrix=Matrix()):
    """bones: (name, parent, head) in world metres before *matrix*."""
    arm = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    bpy.context.scene.collection.objects.link(arm)
    arm.matrix_world = matrix
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    inv = matrix.inverted()
    for n, parent, head in bones:
        e = arm.data.edit_bones.new(n)
        e.head = inv @ Vector(head)
        e.tail = inv @ (Vector(head) + Vector((0, 0, 0.1)))
        if parent:
            e.parent = arm.data.edit_bones[parent]
    bpy.ops.object.mode_set(mode='OBJECT')
    me = bpy.data.meshes.new(name + "_mesh")
    pts = [Vector(h) + Vector((0.02, 0, 0.05)) for _n, _p, h in bones]
    me.from_pydata([inv @ p for p in pts], [], [])
    ob = bpy.data.objects.new(name + "_mesh", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.parent = arm
    ob.matrix_world = matrix
    ob.modifiers.new("Armature", 'ARMATURE').object = arm
    for i, (n, _p, _h) in enumerate(bones):
        ob.vertex_groups.new(name=n).add([i], 1.0, 'REPLACE')
    return arm, ob


def world(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    out = [ev.matrix_world @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return out


def reset():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)


BODY = [("Hips", None, (0, 0, 1.0)), ("Spine", "Hips", (0, 0, 1.1)), ("Chest", "Spine", (0, 0, 1.25)),
        ("Skirt", "Hips", (0, 0.05, 0.95))]
FBXISH = Matrix.Rotation(math.radians(90), 4, 'X') @ Matrix.Scale(0.01, 4)

# ── ma ──
reset()
body, body_mesh = rig("Body", BODY)
outfit, outfit_mesh = rig("Outfit", [("Hips_o", None, (0, 0, 1.0)), ("Spine_o", "Hips_o", (0, 0, 1.1)),
                                      ("Skirt_o", "Spine_o", (0, 0.05, 0.95)), ("Frill_o", "Spine_o", (0.1, 0, 1.12))],
                          FBXISH)
before = world(outfit_mesh)
rep = am.merge(bpy.context, body, outfit, mode="ma", target="Armature", suffix="_o", tag="Maid")
bones = body.data.bones
check("ma: merged by name", rep["merged"] == 2, rep)
check("ma: Skirt under another parent is copied, not merged into the body's", "Skirt_o" in bones and
      bones["Skirt_o"].parent.name == "Spine" and bones["Skirt"].parent.name == "Hips", [b.name for b in bones])
check("ma: Frill under merged Spine", "Frill" not in bones and bones.get("Frill_o") and
      bones["Frill_o"].parent.name == "Spine")
check("ma: outfit armature gone", "Outfit" not in bpy.data.objects)
check("ma: vertex groups point at body bones",
      all(vg.name in bones for vg in outfit_mesh.vertex_groups), [vg.name for vg in outfit_mesh.vertex_groups])
after = world(outfit_mesh)
d = max((a - b).length for a, b in zip(before, after))
check("ma: mesh unmoved at rest", d < 1e-5, "%.2e m" % d)
check("ma: copied bone keeps world head",
      ((body.matrix_world @ bones["Frill_o"].head_local) - Vector((0.1, 0, 1.12))).length < 1e-5)

# ── near ──
reset()
body, body_mesh = rig("Body", BODY)
outfit, outfit_mesh = rig("Outfit", [("Hips", None, (0, 0, 1.0)), ("Spine", "Hips", (0, 0, 1.15)),
                                      ("Bow", "Spine", (0, -0.1, 1.2))], FBXISH)
before = world(outfit_mesh)
rep = am.merge(bpy.context, body, outfit, mode="near")
bones = body.data.bones
check("near: Hips merged, Spine 5 cm off copied", rep["merged"] == 1 and "Spine_Outfit" in bones, rep)
check("near: Bow under the copied Spine", bones["Bow"].parent.name == "Spine_Outfit")
after = world(outfit_mesh)
d = max((a - b).length for a, b in zip(before, after))
check("near: mesh unmoved at rest", d < 1e-5, "%.2e m" % d)

print("[MERGE]", "ALL OK" if ok else "FAILED")
if not ok:
    raise SystemExit(1)
