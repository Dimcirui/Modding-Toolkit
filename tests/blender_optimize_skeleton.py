"""优化荒野骨架: Instep/Toe at a fixed 0.028, knee forward clamp.

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_optimize_skeleton.py

Cases
  ref       MHWilds_Female.fbx as imported (its own mesh must not change the height)
  ref_bare  same armature with the meshes deleted
  synth     reference armature with L knee/shin 27.6 mm ahead of the hip-ankle line,
            Toe 5 cm ahead of the ankle at 0.073, and a box per foot (L sole 0, R sole 12 mm)
Each case runs twice; the second run must move nothing (< 1e-6 m).
"""
import importlib
from pathlib import Path
import sys

import bpy
from mathutils import Vector

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo.parent))
addon = importlib.import_module(repo.name)
assert Path(addon.__file__).resolve().parent == repo
assert bpy.ops.preferences.addon_enable(module=repo.name) == {'FINISHED'}
ops = importlib.import_module(repo.name + ".games.mhws.operators")

FBX = repo / "assets" / "reference_skeletons" / "mhws" / "MHWilds_Female.fbx"
failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.preferences.addon_enable(module=repo.name) == {'FINISHED'}


def import_ref():
    bpy.ops.import_scene.fbx(filepath=str(FBX))
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    return arm


def activate(arm):
    for o in bpy.data.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)


def heads(arm):
    return {b.name: (b.head_local.copy(), b.tail_local.copy()) for b in arm.data.bones}


def forward_lateral(h, side, name):
    origin = h[f"{side}_Thigh"][0]
    line = h[f"{side}_Foot"][0] - origin
    lateral = line.cross(Vector((0, -1, 0))).normalized()
    fwd = lateral.cross(line).normalized()
    if fwd.y > 0:
        fwd = -fwd
    rel = h[f"{side}_{name}"][0] - origin
    return rel.dot(fwd), rel.dot(lateral)


def describe(h, tag):
    for side in "LR":
        inst = h[f"{side}_Instep"][0].z
        toe = h[f"{side}_Toe"][0].z
        kf, kl = forward_lateral(h, side, "Knee")
        sf, sl = forward_lateral(h, side, "Shin")
        print(f"  [{tag}] {side}: Instep z {inst:.4f}  Toe z {toe:.4f}  "
              f"Knee fwd {kf*1000:+.1f} mm lat {kl*1000:+.1f}  Shin fwd {sf*1000:+.1f} mm lat {sl*1000:+.1f}")


def run_op(arm):
    activate(arm)
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    assert bpy.ops.mhws.optimize_skeleton() == {'FINISHED'}


def max_diff(a, b):
    return max(max((a[n][0] - b[n][0]).length, (a[n][1] - b[n][1]).length) for n in a)


def run_twice(arm, tag):
    before = heads(arm)
    describe(before, tag + " before")
    run_op(arm)
    once = heads(arm)
    describe(once, tag + " after ")
    run_op(arm)
    twice = heads(arm)
    d = max_diff(once, twice)
    check(d < 1e-6, f"{tag}: second run moves {d:.2e} m")
    return before, once


def foot_box(name, arm, group, x, y, z0):
    import bmesh
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((x + v.co.x * 0.08, y + v.co.y * 0.24, z0 + 0.04 + v.co.z * 0.08))
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    vg = ob.vertex_groups.new(name=group)
    vg.add(list(range(len(me.vertices))), 1.0, 'REPLACE')
    hip = ob.vertex_groups.new(name="Hip")
    hip.add([0], 0.3, 'REPLACE')
    ob.parent = arm
    mod = ob.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm
    return ob


# ── ref ──
print("== ref (imported FBX with its mesh)")
clear()
arm = import_ref()
print("  armature matrix_world identity:",
      all(abs(a - b) < 1e-6 for ra, rb in zip(arm.matrix_world, ((1, 0, 0, 0), (0, 1, 0, 0), (0, 0, 1, 0), (0, 0, 0, 1))) for a, b in zip(ra, rb)))
meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.find_armature() == arm]
print("  bound meshes:", [o.name for o in meshes])
before, after = run_twice(arm, "ref")
for side in "LR":
    for n in ("Instep", "Toe"):
        check(abs(after[f"{side}_{n}"][0].z - 0.028) < 1e-6, f"ref {side}_{n} z = 0.028")
    for n in ("Knee", "Shin"):
        d = (after[f"{side}_{n}"][0] - before[f"{side}_{n}"][0]).length
        check(d < 1e-4, f"ref {side}_{n} unchanged ({d*1000:.3f} mm)")
d = (after["Spine_2"][0] - before["Spine_2"][0]).length
check(d < 1e-5, f"ref Spine_2 unchanged ({d*1000:.3f} mm; the midpoint rule moved it 39 mm)")
d = (after["Spine_2_HJ_00"][0] - after["Spine_2"][0]).length
check(d < 1e-6, f"ref Spine_2_HJ_00 on Spine_2 ({d*1000:.3f} mm; vanilla has it 1 mm off)")

# ── ref_bare ──
print("== ref_bare (meshes deleted)")
clear()
arm = import_ref()
for o in [o for o in bpy.data.objects if o.type == 'MESH']:
    bpy.data.objects.remove(o)
before, after = run_twice(arm, "ref_bare")
for side in "LR":
    for n in ("Instep", "Toe"):
        check(abs(after[f"{side}_{n}"][0].z - 0.028) < 1e-6, f"ref_bare {side}_{n} z = 0.028")
    for n in ("Knee", "Shin"):
        d = (after[f"{side}_{n}"][0] - before[f"{side}_{n}"][0]).length
        check(d < 1e-4, f"ref_bare {side}_{n} unchanged ({d*1000:.3f} mm)")

# ── synth ──
print("== synth (knee 27.6 mm forward, Toe near ankle, foot boxes)")
clear()
arm = import_ref()
for o in [o for o in bpy.data.objects if o.type == 'MESH']:
    bpy.data.objects.remove(o)
activate(arm)
bpy.ops.object.mode_set(mode='EDIT')
eb = arm.data.edit_bones
for side in "LR":
    shift = Vector((0, -0.0276, 0)) if side == "L" else Vector((0, 0.004, 0))
    for n in ("Knee", "Shin"):
        b = eb[f"{side}_{n}"]
        b.head = b.head + shift
    foot = eb[f"{side}_Foot"].head
    for b in [eb[f"{side}_Toe"]] + list(eb[f"{side}_Toe"].children_recursive):
        d = Vector((foot.x, foot.y - 0.05, 0.073)) - eb[f"{side}_Toe"].head
        b.head = b.head + d
        b.tail = b.tail + d
bpy.ops.object.mode_set(mode='OBJECT')
h = heads(arm)
foot_box("L_FootBox", arm, "L_Toe", h["L_Foot"][0].x, h["L_Foot"][0].y - 0.05, 0.0)
foot_box("R_FootBox", arm, "R_Foot", h["R_Foot"][0].x, h["R_Foot"][0].y - 0.05, 0.012)
before, after = run_twice(arm, "synth")
for side, sole in (("L", 0.0), ("R", 0.012)):
    for n in ("Instep", "Toe"):
        check(abs(after[f"{side}_{n}"][0].z - 0.028) < 1e-6,
              f"synth {side}_{n} z = 0.028 (mesh bottom {sole * 1000:.0f} mm ignored)")
    toe = after[f"{side}_Toe"][0] - after[f"{side}_Foot"][0]
    check(abs(toe.y + 0.135) < 1e-5, f"synth {side}_Toe 13.5 cm ahead of Foot")
for n in ("Knee", "Shin"):
    f, l = forward_lateral(after, "L", n)
    check(abs(f - 0.01) < 1e-5 and abs(l) < 1e-5, f"synth L_{n} fwd 10 mm, lat 0 ({f*1000:.2f}, {l*1000:.2f})")
    f0, _ = forward_lateral(before, "R", n)
    f, l = forward_lateral(after, "R", n)
    check(f < 0 and abs(l) < 1e-5, f"synth R_{n} behind the line kept ({f*1000:.2f} mm)")

print("\nFAILURES:" if failures else "\nALL PASS", *failures, sep="\n  ")
if failures:
    sys.exit(1)
