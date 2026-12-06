import bpy

from .profile import PROFILE
from ...core.i18n import T
from ...core import mod_root, poll_msg, ref_skeleton, facial_bones, bone_utils
from ...core.re_chain_auto_ops import make_auto_create_chains


class ONI_OT_SetNativesRoot(bpy.types.Operator):
    """The Onimusha mod root, read by the cross-game material port as the
    destination its textures are written under."""
    bl_idname = "oni.set_natives_root"
    bl_label = "Set Natives Root"
    bl_options = {'REGISTER'}

    @classmethod
    def description(cls, context, properties):
        return T("oni.operators.set_natives_root_desc")

    directory: bpy.props.StringProperty(subtype='DIR_PATH')

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        # Same normalisation every other game's root picker applies; see
        # core/mod_root.py for the rules.
        mod_root.clear_cache()
        path, status = mod_root.normalize(self.directory.rstrip("/\\"))
        context.scene[PROFILE.natives.root_key] = path
        if status == mod_root.AMBIGUOUS:
            self.report({'WARNING'}, T("core.mod_root.ambiguous"))
        else:
            self.report({'INFO'}, f"ONI Mod root: {path}")
        return {'FINISHED'}


# ==========================================
# 一键添加表情骨
# ==========================================
# 跟 MHWI 一样没有统一的面部根：原版头部 mesh（ch001_00_10）的 Head 下直接并列挂着
# 两百多根 face_jointN、一根 Face 和两只眼睛，所以 Head 的每个子级各算一个移植根。
# 参考骨架是那个 mesh 的骨架（assets/reference_skeletons/oni_face/，单独一个目录：
# oni/ 里的文件会出现在跨游戏移植的目标参考骨架列表里）。
# 它的 Head 和身体参考骨架的 Head 不在同一处（差约 6 cm），而按名字对齐只移动同名
# 骨骼、不带子级，所以整副参考骨架先平移到目标 Head 上，表情骨相对头的位置原样保留。
# 没有假头法：骨名是纯编号，没有哪根是"上眼睑"的名字信号。
_ONI_HEAD_BONE = "Head"
_ONI_FACE_REF_DIR = "oni_face"


class ONI_OT_AddFacialBones(bpy.types.Operator):
    bl_idname = "oni.add_facial_bones"
    bl_label = "Add Facial Bones"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("oni.operators.add_facial_bones_desc")

    target_armature: bpy.props.EnumProperty(
        name="Armature",
        items=bone_utils.get_armature_enum_items,
    )
    reference_character: bpy.props.EnumProperty(
        name="Reference Character",
        items=lambda self, ctx: ref_skeleton.get_reference_skeleton_items(_ONI_FACE_REF_DIR),
    )

    @classmethod
    def poll(cls, context):
        return poll_msg.armature_in_scene(cls, context)

    def invoke(self, context, event):
        active = context.active_object
        if active and active.type == 'ARMATURE':
            self.target_armature = active.name
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        layout = self.layout
        note = layout.row()
        note.active = False
        note.label(text=T("oni.operators.facial_bones_warning"))
        layout.separator()
        layout.prop(self, "target_armature", text=T("oni.operators.facial_target_armature"))
        layout.prop(self, "reference_character", text=T("core.re_chain_utils.reference_character"))

    def execute(self, context):
        target_arm = bpy.data.objects.get(self.target_armature)
        if target_arm is None or target_arm.type != 'ARMATURE':
            self.report({'WARNING'}, T("core.re_chain_utils.select_valid_armature"))
            return {'CANCELLED'}
        if not self.reference_character or self.reference_character == 'NONE':
            self.report({'ERROR'}, T("oni.operators.facial_no_reference"))
            return {'CANCELLED'}
        target_head = target_arm.data.bones.get(_ONI_HEAD_BONE)
        if target_head is None:
            self.report({'ERROR'}, T("oni.operators.facial_no_head_bone").format(bone=_ONI_HEAD_BONE))
            return {'CANCELLED'}

        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        ref_arm_obj = ref_skeleton.import_reference_armature(_ONI_FACE_REF_DIR, self.reference_character)
        if ref_arm_obj is None:
            self.report({'ERROR'}, T("oni.operators.facial_ref_import_failed").format(
                name=self.reference_character))
            return {'CANCELLED'}

        try:
            ref_head = ref_arm_obj.data.bones.get(_ONI_HEAD_BONE)
            roots = [] if ref_head is None else [
                c.name for c in ref_head.children if not c.name.lower().endswith("_end")]
            if not roots:
                self.report({'WARNING'}, T("oni.operators.facial_ref_empty").format(bone=_ONI_HEAD_BONE))
                return {'CANCELLED'}
            # Head 对 Head 的整体平移（见上方说明）
            delta = ((target_arm.matrix_world @ target_head.head_local)
                     - (ref_arm_obj.matrix_world @ ref_head.head_local))
            ref_arm_obj.location += delta
            context.view_layer.update()
            created = facial_bones.graft_facial_bones(ref_arm_obj, target_arm, roots)
        finally:
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            ref_data = ref_arm_obj.data
            if ref_arm_obj.name in bpy.data.objects:
                bpy.data.objects.remove(ref_arm_obj, do_unlink=True)
            if ref_data.users == 0:
                bpy.data.armatures.remove(ref_data)

        context.view_layer.objects.active = target_arm
        bpy.ops.object.select_all(action='DESELECT')
        target_arm.select_set(True)
        self.report({'INFO'}, T("core.facial_bones.facial_bones_added").format(n=created))
        return {'FINISHED'}


#: .chain2, header and collider filter from the profile (core/re_chain_auto_ops.py).
ONI_OT_AutoCreateChains = make_auto_create_chains("ONI")


classes = [ONI_OT_SetNativesRoot, ONI_OT_AddFacialBones, ONI_OT_AutoCreateChains]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
