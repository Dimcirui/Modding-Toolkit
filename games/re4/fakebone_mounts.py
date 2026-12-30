"""Fixed equipment helpers omitted from RE4's animation skeletons."""
import os

import bpy
from mathutils import Matrix, Vector

from ...core import ref_skeleton
from ...core.i18n import T


# Parent before child. Never copy a donor's descendants: the holster and
# sheath also have Chain-driven bones, which must stay out of the skeleton.
LEON = ("Wep_Hip_s", "HolsterBack_s") + tuple(
    side + "_" + part for side in "LR"
    for part in ("Thigh_Twist_s", "Holster_Belt", "Holster_s", "HolsterUp_s", "HolsterBase_s")
) + ("KnifeSheath_s", "KnifeSheath_offset")
ASHLEY = ("L_Thigh_Twist_s1", "R_Thigh_Twist_s1")
ADA = ASHLEY + ("HolsterRing_s", "HolsterRing_End")
LUIS = ("L_Thigh_Twist_s", "R_Thigh_Twist_s")
MOUNTS = {"leon.skeleton.5": LEON, "ada.fbxskel.5": ADA, "ashley.fbxskel.5": ASHLEY,
          "luis.fbxskel.5": LUIS}


def _rest_matrix(row):
    """Rest table head/tail/roll in Blender armature space."""
    axis = Vector(row["tail"]) - Vector(row["head"])
    mat = bpy.types.Bone.MatrixFromAxisRoll(axis.normalized(), row["roll"]).to_4x4()
    mat.translation = row["head"]
    return mat


def mount_plan(target, native_path, body=None, slot=""):
    """Resolve missing helpers before changing the user's rig. Use local rest
    transforms so a rotated or repositioned parent carries its mount along.
    """
    filename = os.path.basename(native_path).lower()
    names = MOUNTS.get(filename, ())
    source = body if body is not None else target
    donor = source.data.bones
    if filename == "ada.fbxskel.5":
        # Shared Leon bodies (e.g. Kaguya) retain their actual equipment rig.
        if "R_Thigh_Twist_s" in donor and "Wep_Hip_s" in donor and "HolsterRing_s" not in donor:
            filename, names = "leon.skeleton.5", LEON
        elif os.path.basename(slot).lower() == "cha800.fbxskel.5":
            names += ("Wep_Hip_s",)

    elif filename == "luis.fbxskel.5":
        # Luis' helpers sit where Leon's do, so Leon's rest table serves both.
        filename = "leon.skeleton.5"
        if "Wep_Hip_s" in donor:
            names = LEON

    available = set(target.data.bones.keys())
    if available.issuperset(names):
        return []
    role = filename.split(".")[0]
    rest = ref_skeleton.load_rest("re4", role + ".fbx")
    if rest is None:
        raise RuntimeError(T("re4.operators.mount_missing_rest").format(role=role))
    rows = {row["name"]: row for row in rest["bones"]}
    plan = []
    for name in names:
        if name in available:
            continue
        src = donor.get(name)
        segment = None
        if src and src.parent and src.parent.name in available:
            parent = src.parent.name
            local = src.parent.matrix_local.inverted() @ src.matrix_local
            length = src.length
            segment = source.pose.bones[name].get("useSegmentScaling")
        elif name == "Wep_Hip_s" and role == "ada":
            # cha800_00.mesh only. The packaged Ada reference is cha200_00.
            parent, local, length = "Hip", Matrix.Translation((0, -0.0005, 0)), 0.01
        else:
            row = rows[name]
            parent = row["parent"]
            local = _rest_matrix(rows[parent]).inverted() @ _rest_matrix(row)
            length = (Vector(row["tail"]) - Vector(row["head"])).length
        if parent not in available:
            raise RuntimeError(T("re4.operators.mount_missing_parent").format(bone=name, parent=parent))
        plan.append((name, parent, local, length, segment))
        available.add(name)
    return plan


def add_mounts(context, target, plan):
    if not plan:
        return
    context.view_layer.objects.active = target
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        bones = target.data.edit_bones
        for name, parent, local, length, _ in plan:
            bone = bones.new(name)
            bone.parent = bones[parent]
            bone.tail = (0, length, 0)
            bone.matrix = bone.parent.matrix @ local
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    for name, _, _, _, segment in plan:
        if segment is not None:
            target.pose.bones[name]["useSegmentScaling"] = segment
