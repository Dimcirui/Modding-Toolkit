"""The Game Pose Check button: pose the rig as the game's standing animation would.

The armature (the active one, or the one deforming the active mesh) is posed with
the game's validation frame (core/pose_check.py); the weights and bone orientations
can then be judged by eye, and the report lists the bones the animation pulls
back to vanilla spacing (no fakebones, RE4 / RE9 / Onimusha cutscenes).

Only the pose changes, never the rest pose or the meshes.  The pose it replaced
is kept on the armature (``mtk_pose_check_saved``); pressing the button again
puts it back.  An armature with an action shows the action again on the next
frame change.
"""

import json
import math

import bpy
import numpy as np
from mathutils import Matrix

from . import pose_check as pc
from .i18n import T

_K = "core.pose_check_ops."
SAVED = "mtk_pose_check_saved"
LISTED = 6

_TO_GAME = np.array(Matrix.Rotation(math.radians(-90.0), 4, 'X'))
_FROM_GAME = np.array(Matrix.Rotation(math.radians(90.0), 4, 'X'))


def _armature(context):
    obj = context.active_object
    if obj is None:
        return None
    if obj.type == 'ARMATURE':
        return obj
    if obj.type == 'MESH':
        for mod in obj.modifiers:
            if mod.type == 'ARMATURE' and mod.object is not None:
                return mod.object
        if obj.parent is not None and obj.parent.type == 'ARMATURE':
            return obj.parent
    return None


def _axis_corrections(arm):
    """{bone: 4x4} REME's per-bone axis correction on a converted RE9 rig (file
    frame = Blender frame @ C), empty for any other rig."""
    if arm.data.get("REMeshBoneAxes") != "RE9":
        return {}
    out = {}
    for b in arm.data.bones:
        v = b.get("reAxisCorrection")
        if v is not None and len(v) == 9:
            out[b.name] = np.array(Matrix((v[0:3], v[3:6], v[6:9])).to_4x4())
    return out


def _game_rest(arm, corr):
    """{bone: rest matrix in game model space}, as the skeleton exporters write it."""
    world = np.array(arm.matrix_world)
    eye = np.eye(4)
    return {b.name: _TO_GAME @ world @ np.array(b.matrix_local) @ corr.get(b.name, eye)
            for b in arm.data.bones}


def apply_pose(arm, posed, corr):
    """Set every pose bone so the bone sits at *posed* (game model space)."""
    world_inv = np.linalg.inv(np.array(arm.matrix_world))
    eye = np.eye(4)
    pose_mat = {}
    for name, m in posed.items():
        pose_mat[name] = world_inv @ _FROM_GAME @ m @ np.linalg.inv(corr.get(name, eye))
    for pb in arm.pose.bones:
        b = pb.bone
        if b.name not in pose_mat:
            continue
        rest = np.array(b.matrix_local)
        if b.parent is None:
            basis = np.linalg.inv(rest) @ pose_mat[b.name]
        else:
            basis = (np.linalg.inv(rest) @ np.array(b.parent.matrix_local)
                     @ np.linalg.inv(pose_mat[b.parent.name]) @ pose_mat[b.name])
        pb.matrix_basis = Matrix(basis.tolist())


def _save(arm):
    arm[SAVED] = json.dumps({pb.name: [v for row in pb.matrix_basis for v in row]
                             for pb in arm.pose.bones})


def _restore(arm):
    saved = json.loads(arm[SAVED])
    for pb in arm.pose.bones:
        v = saved.get(pb.name)
        if v is not None:
            pb.matrix_basis = Matrix((v[0:4], v[4:8], v[8:12], v[12:16]))
    del arm[SAVED]


def _names(items):
    shown = ", ".join(f"{n} {v:.0f}" for n, v in items[:LISTED])
    return shown + (" …" if len(items) > LISTED else "")


class MODDER_OT_PoseCheck(bpy.types.Operator):
    bl_idname = "modder.pose_check"
    bl_label = "Game Pose Check"
    bl_options = {'REGISTER', 'UNDO'}

    game: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T(_K + "desc")

    @classmethod
    def poll(cls, context):
        if _armature(context) is None:
            cls.poll_message_set(T(_K + "poll_armature"))
            return False
        return True

    def execute(self, context):
        arm = _armature(context)
        if SAVED in arm:
            _restore(arm)
            self.report({'INFO'}, T(_K + "restored"))
            return {'FINISHED'}
        bones = arm.data.bones
        hint = " ".join([arm.name] + [o.name for o in arm.children])
        pose = pc.pick_pose(self.game, [b.name for b in bones], hint)
        if pose is None:
            self.report({'ERROR'}, T(_K + "no_frame").format(game=self.game))
            return {'CANCELLED'}
        if not set(pose["bones"]) & {b.name for b in bones}:
            self.report({'ERROR'}, T(_K + "no_match").format(motion=pose["motion"]))
            return {'CANCELLED'}
        corr = _axis_corrections(arm)
        result = pc.evaluate({b.name: b.parent.name if b.parent else None for b in bones},
                             _game_rest(arm, corr), pose, pc.vanilla_locals(pose))
        _save(arm)
        apply_pose(arm, result["posed"], corr)
        arm.data.pose_position = 'POSE'

        self.report({'INFO'}, T(_K + "posed").format(motion=pose["motion"],
                                                     frame=int(pose["frame"])))
        if result["pulled"]:
            self.report({'WARNING'}, T(_K + "pulled").format(
                n=len(result["pulled"]), bones=_names(result["pulled"])))
        elif pose.get("no_fakebone"):
            self.report({'INFO'}, T(_K + "clean"))
        if arm.animation_data is not None and arm.animation_data.action is not None:
            self.report({'WARNING'}, T(_K + "has_action"))
        return {'FINISHED'}


classes = (MODDER_OT_PoseCheck,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
