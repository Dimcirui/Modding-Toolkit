"""MHWS bone-system (CBS) fbxskel export: rest pose, pose independence, no selection needed.

    blender.exe --background --factory-startup --python-exit-code 1 --python tests/blender_bonesystem_export.py [-- --save F | --compare F]

Cases, on MHWilds_Female.fbx's armature
  rest      exported as imported
  posed     same armature with arms and spine posed -- the file must equal "rest":
            the fbxskel has to match the mesh's bind pose, not whatever pose is showing
  override  called under temp_override with nothing selected and no active object
            (a scripted / background export) -- must succeed and equal "rest"
--save / --compare write or check "rest"'s bytes, to compare a change with the code before it.
"""
import importlib
import math
from pathlib import Path
import sys
import tempfile

import bpy

repo = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo.parent))
addon = importlib.import_module(repo.name)
assert Path(addon.__file__).resolve().parent == repo
assert bpy.ops.preferences.addon_enable(module=repo.name) == {'FINISHED'}
be = importlib.import_module(repo.name + ".games.mhws.batch_export")

FBX = repo / "assets" / "reference_skeletons" / "mhws" / "MHWilds_Female.fbx"
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
failures = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        failures.append(msg)


def setup(out_dir):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    assert bpy.ops.preferences.addon_enable(module=repo.name) == {'FINISHED'}
    bpy.ops.import_scene.fbx(filepath=str(FBX))
    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    scene = bpy.context.scene
    scene["mhws_natives_root"] = out_dir
    s = scene.mhw_suite_settings
    s.mhws_fbxskel_name = "bs_test"
    s.mhws_bs_armature = arm
    return arm, s


def export(s, out_dir):
    ok, msg = be._do_bonesystem_export(bpy.context, s, "ch03_000_000")
    path = Path(out_dir) / "natives" / "stm" / "BoneSystem" / "bs_test.fbxskel.7"
    data = path.read_bytes() if ok and path.is_file() else b""
    if path.is_file():
        path.unlink()
    return ok, msg, data


with tempfile.TemporaryDirectory() as out:
    print("rest")
    arm, s = setup(out)
    ok, msg, rest = export(s, out)
    check(ok and rest, f"exported ({msg})")

    print("posed")
    for name, axis, deg in (("L_UpperArm", 0, 40), ("R_Forearm", 2, -30), ("Spine_1", 0, 15)):
        pb = arm.pose.bones.get(name)
        if pb is not None:
            pb.rotation_mode = 'XYZ'
            pb.rotation_euler[axis] = math.radians(deg)
    bpy.context.view_layer.update()
    ok, msg, posed = export(s, out)
    check(ok, f"exported ({msg})")
    check(posed == rest, "posed armature gives the rest-pose file")
    for pb in arm.pose.bones:
        pb.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()

    print("override")
    for o in bpy.data.objects:
        o.select_set(False)
    with bpy.context.temp_override(active_object=None, selected_objects=[],
                                   selected_editable_objects=[]):
        ok, msg, over = export(s, out)
    check(ok, f"exported with nothing selected ({msg})")
    check(over == rest, "same file as the normal export")

    if "--save" in argv:
        Path(argv[argv.index("--save") + 1]).write_bytes(rest)
        print(f"saved {len(rest)} bytes")
    if "--compare" in argv:
        # Per bone with a tolerance: an equivalent rewrite can round differently
        # in float32 (transform_apply -> baked matrices measured 2e-6 m).
        fx = importlib.import_module(repo.name + ".games.mhws.fbxskel")
        a = fx._parse_fbxskel(Path(argv[argv.index("--compare") + 1]).read_bytes())
        b = fx._parse_fbxskel(rest)
        worst = 0.0
        same_names = [x["name"] for x in a] == [y["name"] for y in b]
        if same_names:
            for x, y in zip(a, b):
                rot = min(max(abs(p - q) for p, q in zip(x["rot_quat"], y["rot_quat"])),
                          max(abs(p + q) for p, q in zip(x["rot_quat"], y["rot_quat"])))
                worst = max(worst, rot, *(abs(p - q) for p, q in zip(x["loc"], y["loc"])),
                            *(abs(p - q) for p, q in zip(x["scl"], y["scl"])))
        check(same_names and worst < 1e-5,
              f"rest file matches the saved baseline (max diff {worst:.2g})")

print(f"{len(failures)} failures")
sys.exit(1 if failures else 0)
