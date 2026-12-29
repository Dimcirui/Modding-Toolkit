"""Regression checks for MHWI angle limits using synthetic data only.

blender --background --factory-startup --python-exit-code 1 --python tests/blender_mhwi_ctc_limits.py
"""
import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

from mathutils import Matrix, Vector


def check_modes(ctc):
    """Keep source angles and oval widths, independent of the frame option."""
    world = Matrix.Rotation(0.42, 3, "Z")
    for keep in (False, True):
        counts = dict(limits=0, cone_from_hinge=0, cone_from_oval=0)
        opts = {"keep_source_limits": True} if keep else {}
        for source, expected in (("1", 1), ("2", 2), ("4", 3)):
            node = SimpleNamespace(AngleLimitRadius=0., WidthRate=1.)
            limit = source, 0.63, 0.37, world
            assert ctc._set_limit(node, limit, counts, **opts) == world
            assert node.AngleMode == (expected if keep else 1)
            assert node.AngleLimitRadius == 0.63
            assert node.WidthRate == (0.37 if source == "4" else 1.)
        tail = SimpleNamespace(AngleMode=1)
        assert ctc._set_limit(tail, None, counts, **opts) is None
        assert tail.AngleMode == 0
        assert counts["limits"] == 3
        assert counts["cone_from_hinge"] == counts["cone_from_oval"] == int(not keep)


def check_frames(ctc):
    # Blender rest coordinates, after any parent remapping or tail repair.
    heads = {"root": Vector((3, 5, 7)), "child": Vector((5, 8, 11)), "tip": Vector((5, 9, 11))}
    part = SimpleNamespace(head=heads.__getitem__, matrix=lambda n: Matrix.Identity(4))
    path = SimpleNamespace(targets=list(heads))
    orient = lambda a, b: a.rotation_difference(b).to_matrix()
    for i, direction in enumerate(((2, 4, -3), (0, 0, -1))):
        frame = ctc._aligned_frame(part, path, i, orient)
        assert (frame.to_3x3().col[0] - Vector(direction).normalized()).length < 1e-5
        assert abs(frame.determinant() - 1.) < 1e-5
    assert ctc._aligned_frame(part, path, 2, orient).is_identity
    heads["tip"] = heads["child"]
    assert ctc._aligned_frame(part, path, 1, orient).is_identity
    world = Matrix.Rotation(.61, 3, "Z")
    assert ctc._frame(part, path, 0, world).to_3x3() == world


def check_preserve(bpy, quick, ctc):
    """Do not regenerate CTC on an armature with hand-edited nodes."""
    physics = ctc.physics
    paths = [physics.physics_plan.Path("a", ["root"], [0.], True, ["root", "tip"])]
    plan = physics.Plan({"a": physics.Chain("root", (), {}, [], "a", {})}, [], paths, [], 0, 1.)
    arm_data = bpy.data.armatures.new("angle_fixture")
    arm = bpy.data.objects.new("angle_fixture", arm_data)
    header = bpy.data.objects.new("header", None)
    edited = bpy.data.objects.new("edited", None)
    coll = bpy.data.collections.new("angle_fixture.ctc")
    try:
        ctx = bpy.context
        ctx.scene.collection.objects.link(arm)
        ctx.view_layer.objects.active = arm
        arm.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        for i, name in enumerate(paths[0].targets):
            bone = arm_data.edit_bones.new(name)
            bone.head, bone.tail = (0, i, 0), (0, i + 1, 0)
        bpy.ops.object.mode_set(mode="OBJECT")
        header["~TYPE"] = "MHW_CTC_HEADER"
        edited["~TYPE"] = "MHW_CTC_NODE"
        edited["mhw_ctc_node"] = {"AngleMode": "2"}
        edited.constraints.new("COPY_LOCATION").target = arm
        coll.objects.link(header)
        coll.objects.link(edited)
        parts = [(arm, "BODY")]
        keep, pending = quick._ctc_tasks(plan, parts)
        assert keep == [arm] and not pending
        ref = {physics.KEY_PLAN: plan.dump(), ctc.KEY_BONES: "{}"}
        tool = SimpleNamespace(ctcCollection=coll)
        context = SimpleNamespace(mode="OBJECT", scene=SimpleNamespace(mhw_ctc_toolpanel=tool))
        report = ctc.build(context, None, ref, parts, 0., preserve=keep)
        assert report["nodes"] == 0 and edited["mhw_ctc_node"]["AngleMode"] == "2"
    finally:
        if arm.mode == "EDIT":
            bpy.ops.object.mode_set(mode="OBJECT")
        for obj in (edited, header, arm):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.collections.remove(coll)
        bpy.data.armatures.remove(arm_data)


def check(bpy, package):
    ctc = importlib.import_module(package + ".core.unity.physics_ctc")
    quick = importlib.import_module(package + ".games.mhwi.quick_make")
    check_modes(ctc)
    check_frames(ctc)
    check_preserve(bpy, quick, ctc)
    print("MHWI CTC mode, calibration, free tail and preservation passed")


if __name__ == "__main__":
    import bpy
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root.parent))
    check(bpy, root.name)
