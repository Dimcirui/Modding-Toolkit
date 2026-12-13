"""优化辅助骨骼: leg helpers land on their vanilla spots (mesh-skill/05 section 4).

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_optimize_aux_bones.py

Cases
  vanilla   MHWilds_Female.fbx as imported: every leg helper in _HJ_MOVE_FRACTION
            must stay where the vanilla rig has it (< 0.1 mm)
  stacked   same rig with those helpers piled onto Shin first (what a port used to
            leave): the operator must put them back on the vanilla spots
  longer    the shin made 20 % longer: on-line helpers follow the fraction, the
            fixed offsets stay fixed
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


def load():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.preferences.addon_enable(module=repo.name) == {'FINISHED'}
    bpy.ops.import_scene.fbx(filepath=str(FBX))
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    for o in bpy.data.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    return arm


def heads(arm):
    return {b.name: b.head_local.copy() for b in arm.data.bones}


def edit(arm, fn):
    bpy.ops.object.mode_set(mode='EDIT')
    fn(arm.data.edit_bones)
    bpy.ops.object.mode_set(mode='OBJECT')


def run_op():
    assert bpy.ops.mhws.optimize_aux_bones() == {'FINISHED'}


def worst(arm, expect):
    got = heads(arm)
    return max(((got[n] - p).length, n) for n, p in expect.items())


print("vanilla")
arm = load()
before = heads(arm)
expect = {n: before[n] for n in ops._HJ_MOVE_FRACTION if n in before}
check(len(expect) == 16, f"16 leg helpers in the rig ({len(expect)})")
run_op()
d, name = worst(arm, expect)
check(d < 1e-4, f"nothing moved (worst {d * 1000:.3f} mm, {name})")

print("stacked")
arm = load()


def stack(eb):
    for n in expect:
        side = n[0]
        b, shin = eb[n], eb[f"{side}_Shin"]
        delta = shin.head - b.head
        b.head += delta
        b.tail += delta


edit(arm, stack)
run_op()
d, name = worst(arm, expect)
check(d < 1e-4, f"back on the vanilla spots (worst {d * 1000:.3f} mm, {name})")

print("longer")
arm = load()


def stretch(eb):
    for side in "LR":
        shin, foot = eb[f"{side}_Shin"], eb[f"{side}_Foot"]
        delta = (foot.head - shin.head) * 0.2
        moved = [foot] + list(foot.children_recursive)
        for b in moved:
            b.head += delta
            b.tail += delta


edit(arm, stretch)
h = heads(arm)
run_op()
got = heads(arm)
for side in "LR":
    shin, foot = h[f"{side}_Shin"], h[f"{side}_Foot"]
    want = shin + (foot - shin) * 0.6410
    check((got[f"{side}_Shin_HJ_01"] - want).length < 1e-4, f"{side}_Shin_HJ_01 follows the longer shin")
    want = shin + (foot - shin) * 0.2821 + Vector((0.0, 0.090, 0.0))
    check((got[f"{side}_Calf_HJ_00"] - want).length < 1e-4, f"{side}_Calf_HJ_00 keeps its 90 mm offset")

print(f"{len(failures)} failures")
sys.exit(1 if failures else 0)
