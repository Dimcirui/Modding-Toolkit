"""The Game Pose Check button: pose the rig as the game's standing animation would.

Every selected armature (an armature as it is, a mesh by the armature deforming
it; RE4 parts often come on separate rigs) is posed with
the game's validation frame (core/pose_check.py); the weights and bone orientations
can then be judged by eye, and the report lists the bones the animation pulls
back to vanilla spacing (no fakebones, RE4 / RE9 / Onimusha cutscenes).

Only the pose changes, never the rest pose or the meshes.  The pose it replaced
is kept on the armature (``mtk_pose_check_saved``); pressing either button again
puts it back.  Games with the cutscene rule get two buttons: the rig's own
spacing (with fakebones, or a deliberate no-fakebone release: the pose to judge
weights by) and the cutscene's vanilla spacing (what no fakebones look like
there).  An armature with an action shows the action again on the next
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


def _armature_of(obj):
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


def _armatures(context):
    """The armatures of the active and every selected object (armatures as they
    are, meshes by their deforming armature), deduplicated, active first: parts
    split across several rigs are checked together."""
    out = []
    objs = [context.active_object] + list(getattr(context, "selected_objects", None) or ())
    for obj in objs:
        arm = _armature_of(obj)
        if arm is not None and arm not in out:
            out.append(arm)
    return out


SKELETON_EXTS = (".fbxskel", ".skeleton", ".refskel")


def is_skeleton_file(arm):
    """An armature imported from the game's animation skeleton (REME names it
    after the file, ``cha000.skeleton``, and keeps the natives path)."""
    for text in (arm.name, arm.data.name, arm.get("~ASSETPATH") or ""):
        if any(ext in str(text).lower() for ext in SKELETON_EXTS):
            return True
    return False


_KIND_KEYS = {"stand": _K + "kind_stand", "arms": _K + "kind_arms",
              "crouch": _K + "kind_crouch", "stride": _K + "kind_stride"}


def _kind_items(self, context):
    return [(k, T(_KIND_KEYS[k]), "") for k in (pc.available_kinds(self.game) or ["stand"])]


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
    cutscene: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    pose: bpy.props.EnumProperty(name="Pose", items=_kind_items)

    @classmethod
    def description(cls, context, properties):
        return T(_K + ("desc_cutscene" if properties.cutscene else "desc"))

    @classmethod
    def poll(cls, context):
        if not _armatures(context):
            cls.poll_message_set(T(_K + "poll_armature"))
            return False
        return True

    def invoke(self, context, event):
        # A press on a posed rig puts it back; otherwise pick the pose first
        # when the game has more than the standing frame.
        if any(SAVED in a for a in _armatures(context)) or len(pc.available_kinds(self.game)) < 2:
            return self.execute(context)
        return context.window_manager.invoke_props_dialog(self, width=260)

    def draw(self, context):
        self.layout.prop(self, "pose", expand=True, text=T(_K + "pose_label"))

    def execute(self, context):
        arms = _armatures(context)
        # One press is one toggle for the whole selection: if any of them is
        # posed by this check, put those back; otherwise pose them all.
        saved = [a for a in arms if SAVED in a]
        if saved:
            for arm in saved:
                _restore(arm)
            self.report({'INFO'}, T(_K + "restored").format(n=len(saved)))
            return {'FINISHED'}
        prefix = len(arms) > 1
        picked = []
        for arm in arms:
            pose = self._frame(arm, f"{arm.name}: " if prefix else "")
            if pose is not None:
                picked.append((arm, pose))
        if not picked:
            return {'CANCELLED'}
        # Parts of one character share the game's joints.  They come from the
        # animation skeleton file (fbxskel / skeleton / refskel) when one is
        # selected -- the mod's own, aligned to its meshes; otherwise the rig
        # with the most bones of the frame (the body) stands in for it.  The
        # other rigs take those joints and pose only the bones of their own.
        picked.sort(key=lambda ap: (not is_skeleton_file(ap[0]),
                                    -len(set(ap[1]["bones"]) & set(ap[0].data.bones.keys()))))
        if prefix and len(picked) > 1:
            self.report({'INFO'}, T(_K + ("joints_skeleton" if is_skeleton_file(picked[0][0])
                                          else "joints_rig")).format(name=picked[0][0].name))
        shared = {}
        for arm, pose in picked:
            joints = shared.get(pose["motion"])
            posed = self._pose(arm, pose, joints, f"{arm.name}: " if prefix else "")
            shared.setdefault(pose["motion"], {}).update(
                {k: v for k, v in posed.items() if joints is None or k not in joints})
        return {'FINISHED'}

    def _frame(self, arm, tag):
        bones = arm.data.bones
        hint = " ".join([arm.name] + [o.name for o in arm.children])
        pose = pc.pick_pose(self.game, [b.name for b in bones], hint, self.pose or "stand")
        if pose is None:
            self.report({'ERROR'}, tag + T(_K + "no_frame").format(game=self.game))
            return None
        if not set(pose["bones"]) & {b.name for b in bones}:
            self.report({'ERROR'}, tag + T(_K + "no_match").format(motion=pose["motion"]))
            return None
        return pose

    def _pose(self, arm, pose, joints, tag):
        bones = arm.data.bones
        corr = _axis_corrections(arm)
        result = pc.evaluate({b.name: b.parent.name if b.parent else None for b in bones},
                             _game_rest(arm, corr), pose, pc.vanilla_locals(pose),
                             cutscene=self.cutscene, joints=joints)
        _save(arm)
        apply_pose(arm, result["posed"], corr)
        arm.data.pose_position = 'POSE'

        cut = self.cutscene and pose.get("no_fakebone") == "skeleton"
        self.report({'INFO'}, tag + T(_K + ("posed_cutscene" if cut else "posed")).format(
            motion=pose["motion"], frame=int(pose["frame"])))
        if result["pulled"]:
            self.report({'WARNING'}, tag + T(_K + ("pulled" if cut else "would_pull")).format(
                n=len(result["pulled"]), bones=_names(result["pulled"])))
        elif pose.get("no_fakebone") and joints is None:
            self.report({'INFO'}, tag + T(_K + "clean"))
        if arm.animation_data is not None and arm.animation_data.action is not None:
            self.report({'WARNING'}, tag + T(_K + "has_action"))
        return result["posed"]


classes = (MODDER_OT_PoseCheck,)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
