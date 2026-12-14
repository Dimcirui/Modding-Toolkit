import os
import sys
import time
import bpy
from mathutils import Vector
from ...core.i18n import T
from ...core import mesh_utils
from ...core import poll_msg
from ...core import weight_utils, facial_maps
from ...core import bone_utils
from ...core import ref_skeleton, ref_model_ops
from ...core import facial_bones
from ...core.bone_mapper import BoneMapManager, STANDARD_BONE_NAMES
from ...core.re_chain_utils import (
    REChainConfig,
    _decompose_chains,
    _is_valid_chain_collection,
    _patch_chain_cleanup,
    _build_physics_bones_set,
    auto_create_re_chains,
)
from ...core.standard_ops import _run_bone_color_refresh
from ...core.chain_convert import chain2_header

# ============================================================
# Endfield 面部顶点组改名 (Endfield → MHWilds)
# ============================================================

# 表在 assets/facial_maps/endfield_to_mhws.json —— 见 core/facial_maps.py 的说明：
# 面部对应是人标的数据，不是逻辑，同一份东西不该在代码和 assets 下各存一份。
# 顺序有意义（先到的拿名字，后到的并进去），别对那个 JSON 做键排序。
def _endfield_to_mhws():
    return facial_maps.load("endfield_to_mhws")




class MHWS_OT_EndfieldFaceRename(bpy.types.Operator):
    bl_idname = "mhws.endfield_face_rename"
    bl_label = "Endfield Face Rename"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.operators.endfield_face_rename_desc")

    @classmethod
    def poll(cls, context):
        return poll_msg.selected_mesh(cls, context)

    def execute(self, context):
        with mesh_utils.object_mode(context):
            return self._execute(context)

    def _execute(self, context):
        total = 0
        for obj in context.selected_objects:
            if obj.type != 'MESH':
                continue
            for old_name, new_name in _endfield_to_mhws():
                if weight_utils.rename_or_merge_vgroup(obj, old_name, new_name):
                    total += 1
        self.report({'INFO'}, T("mhws.operators.endfield_processed").format(n=total))
        return {'FINISHED'}


# ============================================================
# 面部权重简化 (通用)
# ============================================================



def _transfer_partial(obj, source_names, targets_with_ratios):
    """从源顶点组按比例分配权重到多个目标，源保留剩余"""
    total_ratio = sum(r for __, r in targets_with_ratios)
    remain_ratio = 1.0 - total_ratio

    target_vgs = []
    for tgt_name, ratio in targets_with_ratios:
        tgt_vg = obj.vertex_groups.get(tgt_name)
        if tgt_vg is None:
            tgt_vg = obj.vertex_groups.new(name=tgt_name)
        target_vgs.append((tgt_vg, ratio))

    src_vgs = [vg for vg in (obj.vertex_groups.get(n) for n in source_names) if vg is not None]
    if not src_vgs:
        return
    by_index = {vg.index: vg for vg in obj.vertex_groups}
    # One read of each vertex's own groups instead of vg.weight() per (source,
    # vertex) -- which raises RuntimeError for every vertex outside the group:
    # ~30 sources x every face vertex, about a million exceptions.  Same result:
    # vertices are independent, and within one the sources run in the same order.
    for vert in obj.data.vertices:
        w = {g.group: g.weight for g in vert.groups}
        touched = set()
        for src_vg in src_vgs:
            src_w = w.get(src_vg.index, 0.0)
            if src_w <= 0.0:
                continue
            for tgt_vg, ratio in target_vgs:
                w[tgt_vg.index] = min(w.get(tgt_vg.index, 0.0) + src_w * ratio, 1.0)
                touched.add(tgt_vg.index)
            w[src_vg.index] = src_w * remain_ratio
            touched.add(src_vg.index)
        for idx in touched:
            by_index[idx].add([vert.index], w[idx], 'REPLACE')


class MHWS_OT_FaceWeightSimplify(bpy.types.Operator):
    bl_idname = "mhws.face_weight_simplify"
    bl_label = "Face Weight Simplify"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.operators.face_weight_simplify_desc")

    @classmethod
    def poll(cls, context):
        return poll_msg.active_mesh(cls, context)
    
    def execute(self, context):
        with mesh_utils.object_mode(context):
            return self._execute(context)

    def _execute(self, context):
        obj = context.active_object
        
        # 1. 合并到 Head
        weight_utils.merge_vgroups_multi(obj, [
            "L_malarFat_B_LOD01", "R_malarFat_B_LOD01",
            "L_CheekBone_LOD02", "R_CheekBone_LOD02",
            "C_Nose_LOD01", "C_TongueA_LOD01",
            "UpperTeeth", "HeadAll_SCL",
        ], "Head")
        
        # 2. 合并到 C_Chin_LOD01
        weight_utils.merge_vgroups_multi(obj, [
            "L_JawLine_LOD01", "R_JawLine_LOD01",
            "L_Cheek_LOD02", "R_Cheek_LOD02",
            "C_TongueB_LOD01", "C_TongueC_LOD01",
            "LowerTeeth",
        ], "C_Chin_LOD01")
        
        # 3. 下眼睑 60% -> 主骨骼
        _transfer_partial(obj, ["L_LoEyeLid_B_LOD00", "L_LoEyeLid_A_LOD00"],
                          [("L_LoEyeLid_LOD01", 0.6)])
        _transfer_partial(obj, ["R_LoEyeLid_B_LOD00", "R_LoEyeLid_A_LOD00"],
                          [("R_LoEyeLid_LOD01", 0.6)])
        
        # 4. 上眼睑 60% -> 主骨骼
        _transfer_partial(obj, ["R_UpEyeLid_B_LOD00", "R_UpEyeLid_A_LOD00"],
                          [("R_UpEyeLid_LOD01", 0.6)])
        _transfer_partial(obj, ["L_UpEyeLid_B_LOD00", "L_UpEyeLid_A_LOD00"],
                          [("L_UpEyeLid_LOD01", 0.6)])
        
        # 5. 眉毛 60% -> 主骨骼
        _transfer_partial(obj, ["R_EyeBrow_A_LOD01", "R_EyeBrow_C_LOD01"],
                          [("R_EyeBrow_B_LOD01", 0.6)])
        _transfer_partial(obj, ["L_EyeBrow_A_LOD01", "L_EyeBrow_C_LOD01"],
                          [("L_EyeBrow_B_LOD01", 0.6)])
        
        # 6. 双眼皮 60% -> 主骨骼
        _transfer_partial(obj, ["L_DoubleEyeLid_A_LOD00", "L_DoubleEyeLid_LOD01"],
                          [("L_DoubleEyeLid_B_LOD00", 0.6)])
        _transfer_partial(obj, ["R_DoubleEyeLid_A_LOD00", "R_DoubleEyeLid_LOD01"],
                          [("R_DoubleEyeLid_B_LOD00", 0.6)])
        
        # 7. 下嘴唇
        _transfer_partial(obj, ["L_loLip_AT_LOD00"], [("L_loLip_T_LOD01", 0.6)])
        _transfer_partial(obj, ["L_loLip_BT_LOD00"],
                          [("L_loLip_T_LOD01", 0.3), ("L_cornerLip_B_LOD01", 0.3)])
        _transfer_partial(obj, ["R_loLip_AT_LOD00"], [("R_loLip_T_LOD01", 0.6)])
        _transfer_partial(obj, ["R_loLip_BT_LOD00"],
                          [("R_loLip_T_LOD01", 0.3), ("R_cornerLip_B_LOD01", 0.3)])
        
        # 8. 上嘴唇
        _transfer_partial(obj, ["L_upLip_AT_LOD00"], [("L_upLip_T_LOD01", 0.6)])
        _transfer_partial(obj, ["L_upLip_BT_LOD00"],
                          [("L_upLip_T_LOD01", 0.3), ("L_cornerLip_B_LOD01", 0.3)])
        _transfer_partial(obj, ["R_upLip_AT_LOD00"], [("R_upLip_T_LOD01", 0.6)])
        _transfer_partial(obj, ["R_upLip_BT_LOD00"],
                          [("R_upLip_T_LOD01", 0.3), ("R_cornerLip_B_LOD01", 0.3)])
        
        # 9. 左右唇 60% -> 中央唇
        _transfer_partial(obj, ["R_loLip_T_LOD01", "L_loLip_T_LOD01"],
                          [("C_loLip_T_LOD01", 0.6)])
        _transfer_partial(obj, ["R_upLip_T_LOD01", "L_upLip_T_LOD01"],
                          [("C_upLip_T_LOD01", 0.6)])
        
        self.report({'INFO'}, T("mhws.operators.face_weight_simplify_done"))
        return {'FINISHED'}


# ============================================================
# 一键创建 RE Chain（实验性）
# ============================================================

# invoke 时动态填充，供 EnumProperty 回调使用
_chain_col_items = []


def _get_chain_col_items(self, context):
    return _chain_col_items


def _get_settings_mode_items(self, context):
    return [
        ('SHARED',   T("core.re_chain_utils.settings_mode_shared"),   T("core.re_chain_utils.settings_mode_shared_desc")),
        ('SEPARATE', T("core.re_chain_utils.settings_mode_separate"), T("mhws.operators.settings_mode_separate_desc")),
        ('GUESS',    T("mhws.operators.settings_mode_guess"),    T("mhws.operators.settings_mode_guess_desc")),
    ]


def _get_chain_format_items(self, context):
    return [
        ('.chain2', "Chain2", T("core.re_chain_utils.chain_format_chain2_desc")),
        ('.chain',  "Chain",  T("mhws.operators.chain_format_chain_desc")),
    ]




class MHWS_OT_AutoCreateChains(bpy.types.Operator):
    bl_idname = "mhws.auto_create_chains"
    bl_label = "One-Click Create RE Chain"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.operators.auto_create_chains_desc")

    chain_collection: bpy.props.EnumProperty(
        name="Chain Collection",
        description="Select the Chain Collection to write to",
        items=_get_chain_col_items,
    )
    settings_mode: bpy.props.EnumProperty(
        name="Settings Mode",
        items=_get_settings_mode_items,
    )
    auto_create_collection: bpy.props.BoolProperty(
        name="Auto-create Collection",
        description="When checked, automatically create the Chain Collection and Header, no manual prep needed",
        default=False,
    )
    collection_name: bpy.props.StringProperty(
        name="Collection Name",
        description="Name of the newly created Chain Collection (without extension)",
        default="",
    )
    chain_format: bpy.props.EnumProperty(
        name="Chain Format",
        items=_get_chain_format_items,
    )
    apply_mhwilds_tuning: bpy.props.BoolProperty(
        name="Use Wilds-Tuned Header",
        description="Override Header parameters with MHWilds calibration values (calculateMode=Quality, etc.)",
        default=False,
    )
    straighten_orientation: bpy.props.BoolProperty(
        name="Bone Orientation Preprocessing",
        description="Before creation, reset all physics bones to point straight up with zero twist",
        default=False,
    )
    has_no_markers: bpy.props.BoolProperty(default=False, options={'HIDDEN'})
    auto_refresh: bpy.props.BoolProperty(
        name="Create Directly (auto-refresh bone colors)",
        description="Automatically run bone color refresh first, then attempt to create",
        default=False,
    )
    fix_rest_clearance: bpy.props.BoolProperty(
        name="Fix Rest Contact",
        description="After creation, shrink the radius of new nodes that already touch a collider at rest",
        default=True,
    )
    apply_angle_ramp: bpy.props.BoolProperty(
        name="Auto-apply Angle Ramp",
        description="After chain creation, automatically call apply_angle_limit_ramp (max 60°, 4-step ramp)",
        default=False,
    )

    @classmethod
    def poll(cls, context):
        return (poll_msg.pose_mode_armature(cls, context)
                and poll_msg.addon(cls, 're_chain', 'create_chain_settings', "RE Chain Editor"))

    def invoke(self, context, event):
        arm = context.active_object
        self.has_no_markers = not any(
            pb.get("chain_role") in ("head", "branch_head")
            for pb in (arm.pose.bones if arm and arm.type == 'ARMATURE' else [])
        )

        global _chain_col_items
        _chain_col_items = [
            (col.name, col.name, "")
            for col in bpy.data.collections
            if _is_valid_chain_collection(col)
        ]

        # 预填集合名称：取骨架所属 mod3 集合名
        if not self.collection_name:
            col_name = context.scene.get("REMeshLastImportedCollection", "")
            if col_name and ".mesh" in col_name:
                self.collection_name = col_name.split(".mesh")[0]

        # 预选当前 RE Chain 面板已设置的集合
        toolpanel = getattr(context.scene, 're_chain_toolpanel', None)
        if toolpanel and toolpanel.chainCollection:
            cur = toolpanel.chainCollection.name
            if any(i[0] == cur for i in _chain_col_items):
                self.chain_collection = cur

        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        layout = self.layout
        if self.has_no_markers:
            box = layout.box()
            box.alert = True
            col = box.column(align=True)
            col.label(text=T("mhws.operators.no_markers_warning1"), icon='ERROR')
            col.label(text=T("mhws.operators.no_markers_warning2"))
            layout.prop(self, "auto_refresh", text=T("mhws.operators.auto_refresh_name"))
            if not self.auto_refresh:
                return
            layout.separator()
        row = layout.row()
        row.prop(self, "auto_create_collection", text=T("mhws.operators.auto_create_collection_name"))
        if self.auto_create_collection:
            layout.prop(self, "collection_name", text=T("core.re_chain_utils.collection"))
            layout.prop(self, "chain_format", expand=True, text=T("core.re_chain_utils.chain_format"))
        else:
            layout.prop(self, "chain_collection")
        if not self.auto_create_collection or self.chain_format == '.chain2':
            layout.prop(self, "apply_mhwilds_tuning", text=T("mhws.operators.apply_mhwilds_tuning_name"))
        layout.prop(self, "settings_mode", expand=True, text=T("core.re_chain_utils.settings_mode"))
        layout.prop(self, "straighten_orientation", text=T("mhws.operators.straighten_orientation_name"))
        layout.prop(self, "apply_angle_ramp", text=T("mhws.operators.apply_angle_ramp_name"))
        layout.prop(self, "fix_rest_clearance", text=T("core.re_chain_utils.fix_rest_clearance"))

    def execute(self, context):
        armature = context.active_object
        if self.has_no_markers:
            if not self.auto_refresh:
                return {'CANCELLED'}
            ok, msg = _run_bone_color_refresh(context, armature)
            if not ok:
                self.report({'ERROR'}, msg)
                return {'CANCELLED'}

        config = REChainConfig(
            chain_format=self.chain_format,
            chain_file_type="chain2",
            auto_create_collection=self.auto_create_collection,
            collection_name=self.collection_name,
            # The MHWS profile's chain2_header is the one header table; written to an
            # existing collection too, and only to a chain2 one (see _apply_header_tuning).
            tuning=chain2_header("MHWS") if self.apply_mhwilds_tuning else None,
            game="MHWS",
            settings_mode=self.settings_mode,
            selected_collection=self.chain_collection,
            straighten_orientation=self.straighten_orientation,
            collider_filter_path="System/Collision/Filter/Character/Character_Chain.cfil",
            apply_angle_ramp=self.apply_angle_ramp,
            fix_rest_clearance=self.fix_rest_clearance,
        )

        armature = context.active_object
        status = auto_create_re_chains(context, armature, config, report=self.report)

        if status == {'CANCELLED'}:
            self.report({'ERROR'}, T("mhws.operators.chain_create_failed"))
            return {'CANCELLED'}

        self.report({'INFO'}, T("mhws.operators.chain_create_done"))
        return {'FINISHED'}


# ============================================================
# 一键导入并对齐荒野模型 (MHWs)
# ============================================================

_PREPROCESS_X_CANDIDATES = ("MMD.json", "VRChat.json")
_PREPROCESS_MIN_RATIO = 0.30
_MHWS_REF_SKELETON_FILE = "MHWilds_Female.fbx"
_PREPROCESS_REF_ARM_BONES = (
    "L_UpperArm", "R_UpperArm",
    "L_Forearm",  "R_Forearm",
    "L_Hand",     "R_Hand",
)
_PREPROCESS_ARM_SLOTS = (
    "upperarm_L", "upperarm_R",
    "forearm_L",  "forearm_R",
    "hand_L",     "hand_R",
)

# 参考骨架(荒野原生模型)自带的表情骨照搬 MBT importMHWildsfmesh 的 merge_bone_list：
# 导入后先把这些表情骨合并/删除掉，再转 T-Pose——参考骨架本身没有网格，这一步纯粹是为了
# 让残留在场景里的参考骨架不至于带着两百多根表情骨，跟 MBT 的行为保持一致。
# fcParam_000~200 是表情捕捉用的驱动骨，数量固定，用生成式写更不容易抄错。
_MHWS_FACIAL_MERGE_BONES = (
    'HeadAll_SCL', 'Ear_SCL', 'Head_SCL', 'C_ForeHead_LOD02', 'L_ForeHead_LOD01',
    'R_ForeHead_LOD01', 'C_EyeBrow_LOD02', 'L_BetweenEyeBrow_LOD01', 'R_BetweenEyeBrow_LOD01',
    'L_EyeBrow_LOD02', 'L_EyeBrow_A_LOD01', 'L_EyeBrow_B_LOD01', 'L_EyeBrow_C_LOD01',
    'R_EyeBrow_LOD02', 'R_EyeBrow_A_LOD01', 'R_EyeBrow_B_LOD01', 'R_EyeBrow_C_LOD01',
    'L_Eye_Master', 'L_EyeJ_LOD02', 'L_DoubleEyeLidJ_LOD02', 'L_DoubleEyeLid_LOD01',
    'L_DoubleEyeLid_A_LOD00', 'L_DoubleEyeLid_B_LOD00', 'L_UpEyeLidJ_LOD02', 'L_UpEyeLid_LOD01',
    'L_UpEyeLid_A_LOD00', 'L_UpEyeLid_B_LOD00', 'L_LoEyeLidJ_LOD02', 'L_LoEyeLid_LOD01',
    'L_LoEyeLid_A_LOD00', 'L_LoEyeLid_B_LOD00', 'L_EyeBagJ_LOD02', 'L_EyeBagJ_LOD01',
    'L_EyeBagJ_A_LOD00', 'L_EyeBagJ_B_LOD00', 'L_OuterEyeJ_LOD02', 'L_UpOuterEyeJ_LOD01',
    'L_LoOuterEyeJ_LOD01', 'L_InnerEyeJ_LOD02', 'L_LoInnerEyeJ_LOD01', 'L_UpInnerEyeJ_LOD01',
    'R_Eye_Master', 'R_EyeJ_LOD02', 'R_DoubleEyeLidJ_LOD02', 'R_DoubleEyeLid_LOD01',
    'R_DoubleEyeLid_A_LOD00', 'R_DoubleEyeLid_B_LOD00', 'R_UpEyeLidJ_LOD02', 'R_UpEyeLid_LOD01',
    'R_UpEyeLid_A_LOD00', 'R_UpEyeLid_B_LOD00', 'R_LoEyeLidJ_LOD02', 'R_LoEyeLid_LOD01',
    'R_LoEyeLid_A_LOD00', 'R_LoEyeLid_B_LOD00', 'R_EyeBagJ_LOD02', 'R_EyeBagJ_LOD01',
    'R_EyeBagJ_A_LOD00', 'R_EyeBagJ_B_LOD00', 'R_InnerEyeJ_LOD02', 'R_UpInnerEyeJ_LOD01',
    'R_LoInnerEyeJ_LOD01', 'R_OuterEyeJ_LOD02', 'R_UpOuterEyeJ_LOD01', 'R_LoOuterEyeJ_LOD01',
    'C_Nose_Master', 'C_Nose_LOD02', 'L_NoseNaso_LOD02', 'R_NoseNaso_LOD02',
    'C_Nose_Master_LOD02', 'C_Nose_LOD01', 'L_Nose_LOD01', 'L_NoseUnder_LOD00', 'R_Nose_LOD01',
    'R_NoseUnder_LOD00', 'L_Naso_LOD02', 'R_Naso_LOD02', 'L_CheekBone_LOD02',
    'L_malarFat_A_LOD01', 'L_malarFat_B_LOD01', 'R_CheekBone_LOD02', 'R_malarFat_A_LOD01',
    'R_malarFat_B_LOD01', 'L_NasoB_LOD02', 'R_NasoB_LOD02', 'L_Cheek_LOD02', 'L_Cheek_LOD01',
    'C_Mouth_Master', 'C_upLip_LOD02', 'C_upLip_LOD01', 'C_upLip_T_LOD01', 'L_upLip_LOD02',
    'L_upLip_LOD01', 'L_upLip_A_LOD01', 'L_upLip_A_LOD00', 'L_upLip_AT_LOD00', 'L_upLip_B_LOD01',
    'L_upLip_B_LOD00', 'L_upLip_BT_LOD00', 'L_upLip_T_LOD01', 'R_upLip_LOD02', 'R_upLip_LOD01',
    'R_upLip_A_LOD01', 'R_upLip_A_LOD00', 'R_upLip_AT_LOD00', 'R_upLip_B_LOD01',
    'R_upLip_B_LOD00', 'R_upLip_BT_LOD00', 'R_upLip_T_LOD01', 'L_cornerLip_LOD02',
    'L_cornerLip_A_LOD01', 'L_cornerLip_B_LOD01', 'L_cornerLipInner_LOD01', 'R_cornerLip_LOD02',
    'R_cornerLip_A_LOD01', 'R_cornerLip_B_LOD01', 'R_cornerLipInner_LOD01', 'C_loLip_LOD02',
    'C_loLip_LOD01', 'C_loLip_T_LOD01', 'L_loLip_LOD02', 'L_loLip_LOD01', 'L_loLip_A_LOD01',
    'L_loLip_A_LOD00', 'L_loLip_AT_LOD00', 'L_loLip_B_LOD01', 'L_loLip_B_LOD00',
    'L_loLip_BT_LOD00', 'L_loLip_T_LOD01', 'R_loLip_LOD02', 'R_loLip_LOD01', 'R_loLip_A_LOD01',
    'R_loLip_A_LOD00', 'R_loLip_AT_LOD00', 'R_loLip_B_LOD01', 'R_loLip_B_LOD00',
    'R_loLip_BT_LOD00', 'R_loLip_T_LOD01', 'C_Jaw_LOD02', 'C_Chin_LOD01', 'C_Chin_LOD00',
    'L_JawLine_LOD01', 'L_JawLine_LOD00', 'R_JawLine_LOD01', 'R_JawLine_LOD00',
    'C_TongueA_LOD01', 'C_TongueB_LOD01', 'R_TongueB_LOD00', 'C_TongueC_LOD01',
    'L_TongueC_LOD00', 'R_TongueC_LOD00', 'L_TongueB_LOD00', 'LowerTeeth', 'C_UnderJaw_LOD02',
    'L_UnderJaw_LOD02', 'R_UnderJaw_LOD02', 'L_Temporal_LOD01', 'R_Temporal_LOD01',
    'L_Masseter_LOD01', 'R_Masseter_LOD01', 'R_Cheek_LOD02', 'R_Cheek_LOD01', 'HelmJoint_L_Hoho',
    'HelmJoint_L_Era', 'HelmJoint_Mayu', 'HelmJoint_Ago', 'HelmJoint_R_Era', 'HelmJoint_R_Hoho',
    'UpperTeeth',
) + tuple(f"fcParam_{i:03d}" for i in range(201))


def _merge_facial_bones_on_reference(armature_obj):
    """照搬 MBT 的合并算法：对 _MHWS_FACIAL_MERGE_BONES 里的每根骨骼，沿父链向上找到
    第一个不在这份名单里的祖先，合并权重并删除该骨骼。参考骨架没有网格，这里实际只做
    删骨骼；权重合并对将来有网格的调用方同样正确。返回实际删除的骨骼数。"""
    facial_set = set(_MHWS_FACIAL_MERGE_BONES)
    bones = armature_obj.data.bones
    pairs = []
    for name in _MHWS_FACIAL_MERGE_BONES:
        bone = bones.get(name)
        if bone is None:
            continue
        parent = bone.parent
        while parent is not None and parent.parent is not None and parent.name in facial_set:
            parent = parent.parent
        if parent is None:
            continue
        pairs.append((parent.name, name))

    if not pairs:
        return 0
    weight_utils.merge_weights_and_delete_bones(armature_obj, pairs)
    return len(pairs)


def _detect_mhws_y_preset(ref_arm_obj=None):
    """Detect the MHWS bone (Y) preset filename.

    Primary:  scan presets/bone/ for the first JSON whose preset_info.game_code
              equals 'MHWS' (filename-agnostic, survives renames/translations).
    Fallback: coverage-based auto-detection against *ref_arm_obj* — the MHWS
              reference armature imported in Step 3 — requires ≥ 95 % coverage.
    Returns the filename string (e.g. "怪猎荒野.json"), or None on failure.
    """
    import json as _json
    from ...core.bone_mapper import auto_detect_preset

    root_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    bone_dir = os.path.join(root_dir, "assets", "presets", "bone")
    if os.path.isdir(bone_dir):
        for fname in sorted(os.listdir(bone_dir)):
            if not fname.endswith('.json'):
                continue
            try:
                with open(os.path.join(bone_dir, fname), encoding='utf-8') as fh:
                    data = _json.load(fh)
                if data.get('preset_info', {}).get('game_code') == 'MHWS':
                    return fname
            except Exception:
                continue

    # Fallback: coverage detection against the imported MHWS reference armature
    if ref_arm_obj is not None:
        return auto_detect_preset(ref_arm_obj, is_import_x=False)
    return None


def _detect_source_preset(source_arm_obj):
    """Check MMD.json / VRChat.json coverage; return filename or None."""
    from ...core.ui_config import OPTIONAL_BONES
    best_preset = None
    best_ratio = 0.0
    for filename in _PREPROCESS_X_CANDIDATES:
        mapper = BoneMapManager()
        if not mapper.load_preset(filename, is_import_x=True):
            continue
        total = matched = 0
        for std_key in STANDARD_BONE_NAMES:
            if std_key in OPTIONAL_BONES:
                continue
            total += 1
            main, _ = mapper.get_matches_for_standard(source_arm_obj, std_key)
            if main:
                matched += 1
        if total == 0:
            continue
        ratio = matched / total
        if ratio > best_ratio:
            best_ratio = ratio
            best_preset = filename
    return best_preset if best_ratio >= _PREPROCESS_MIN_RATIO else None


def _calc_arm_scale(source_arm_obj, ref_arm_obj, detected_preset):
    """Return source/reference arm-bone average world-Z ratio."""
    mw_ref = ref_arm_obj.matrix_world
    ref_z = [
        (mw_ref @ ref_arm_obj.pose.bones[n].head).z
        for n in _PREPROCESS_REF_ARM_BONES
        if ref_arm_obj.pose.bones.get(n)
    ]

    mapper = BoneMapManager()
    mapper.load_preset(detected_preset, is_import_x=True)
    mw_src = source_arm_obj.matrix_world
    src_z = []
    for slot in _PREPROCESS_ARM_SLOTS:
        main_name, _ = mapper.get_matches_for_standard(source_arm_obj, slot)
        if main_name and source_arm_obj.pose.bones.get(main_name):
            src_z.append((mw_src @ source_arm_obj.pose.bones[main_name].head).z)

    if not ref_z or not src_z:
        return 1.0
    return (sum(ref_z) / len(ref_z)) / (sum(src_z) / len(src_z))


def _calc_y_offset(source_arm_obj, ref_arm_obj, detected_preset):
    """Return mean(ref_y) - mean(src_y) using arm-bone world-Y positions."""
    mw_ref = ref_arm_obj.matrix_world
    ref_y = [
        (mw_ref @ ref_arm_obj.pose.bones[n].head).y
        for n in _PREPROCESS_REF_ARM_BONES
        if ref_arm_obj.pose.bones.get(n)
    ]

    mapper = BoneMapManager()
    mapper.load_preset(detected_preset, is_import_x=True)
    mw_src = source_arm_obj.matrix_world
    src_y = []
    for slot in _PREPROCESS_ARM_SLOTS:
        main_name, _ = mapper.get_matches_for_standard(source_arm_obj, slot)
        if main_name and source_arm_obj.pose.bones.get(main_name):
            src_y.append((mw_src @ source_arm_obj.pose.bones[main_name].head).y)

    if not ref_y or not src_y:
        return 0.0
    return (sum(ref_y) / len(ref_y)) - (sum(src_y) / len(src_y))


class MHWS_OT_PreprocessModel(bpy.types.Operator):
    bl_idname = "mhws.preprocess_model"
    bl_label = "One-Click Import & Align Wilds Model"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.operators.preprocess_model_desc")

    # 各步的开关（快速制作分区的弹窗）。默认全开 = 拆步之前的一键行为，外加地面对齐。
    # 关掉「对齐骨骼」时停在缩放之后，检查 T-pose 与缩放，再用「重新对齐骨骼」继续。
    tpose: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    ground_to_mesh: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    keep_twist: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    align_bones: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    optimize: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return poll_msg.active_armature(cls, context)

    def invoke(self, context, event):
        self.keep_twist = not context.scene.mhw_suite_settings.ignore_aux_bones
        return context.window_manager.invoke_props_dialog(
            self, width=400, title=T("mhws.operators.preprocess_model_label"))

    def draw(self, context):
        col = self.layout.column(align=True)
        col.prop(self, "tpose", text=T("mhws.quick.opt_tpose"))
        col.prop(self, "ground_to_mesh", text=T("mhws.quick.opt_ground"))
        col.prop(self, "keep_twist", text=T("mhws.quick.opt_keep_twist"))
        col.prop(self, "align_bones", text=T("mhws.quick.opt_align"))
        sub = col.row()
        sub.enabled = self.align_bones
        sub.prop(self, "optimize", text=T("mhws.quick.opt_optimize"))
        if not self.align_bones:
            note = self.layout.row()
            note.active = False
            note.label(text=T("mhws.quick.align_later_note"), icon='INFO')

    def execute(self, context):
        from . import quick_make
        settings = context.scene.mhw_suite_settings

        source_arm_obj = context.active_object
        if not source_arm_obj or source_arm_obj.type != 'ARMATURE':
            self.report({'WARNING'}, T("core.standard_ops.select_armature_first"))
            return {'CANCELLED'}

        # Step 1: auto-detect X preset (MMD / VRChat only)
        detected = _detect_source_preset(source_arm_obj)
        if detected is None:
            self.report({'WARNING'}, T("mhws.operators.mmd_vrchat_only"))
            return {'CANCELLED'}

        settings.import_preset_enum = detected
        settings.pose_import_preset_enum = detected
        # 扭转骨槽位同时决定对齐与改名，所以记在配对上，后面两步照它来
        settings.ignore_aux_bones = not self.keep_twist

        # Step 2: MMD only — 方向计算
        # 快速制作的「转为 T-pose」做过就不再转（A 转 T 不能做两次）
        if detected == "MMD.json" and self.tpose and not source_arm_obj.get(quick_make._KEY_TPOSED):
            bpy.ops.object.select_all(action='DESELECT')
            source_arm_obj.select_set(True)
            context.view_layer.objects.active = source_arm_obj
            bpy.ops.modder.mmd_a_to_tpose()
            source_arm_obj[quick_make._KEY_TPOSED] = True

        # Step 3: import reference skeleton (bundled, default A-Pose) + merge its facial
        # bones + convert to T-Pose (照搬 MBT importMHWildsfmesh 的两个选项，都默认开启)
        # + arm-scale calibration. T-Pose 转换必须先做——后面的缩放/偏移/对齐计算全都假定
        # 参考骨架是 T-Pose。
        ref_arm_obj = ref_skeleton.import_reference_armature('mhws', _MHWS_REF_SKELETON_FILE)
        if ref_arm_obj is None:
            self.report({'ERROR'}, T("mhws.operators.ref_skeleton_import_failed").format(name=_MHWS_REF_SKELETON_FILE))
            return {'CANCELLED'}

        _merge_facial_bones_on_reference(ref_arm_obj)

        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        ref_arm_obj.select_set(True)
        context.view_layer.objects.active = ref_arm_obj
        bpy.ops.modder.ree_to_tpose()

        # Detect Y (bone) preset: game_code first, then coverage fallback
        y_preset = _detect_mhws_y_preset(ref_arm_obj)
        if y_preset is None:
            self.report({'WARNING'}, T("mhws.operators.no_wilds_preset_detected"))
            return {'CANCELLED'}
        settings.target_preset_enum = y_preset

        # 地面：非 RE Engine 来源以网格最低点为地面（高跟鞋的鞋底，而不是脚骨），
        # 缩放比较的是手臂的世界高度，所以必须先落地再算比例，并以地面为缩放中心。
        bpy.ops.object.mode_set(mode='OBJECT')
        if self.ground_to_mesh:
            quick_make.drop_to_ground(context, source_arm_obj)

        scale = _calc_arm_scale(source_arm_obj, ref_arm_obj, detected)
        bpy.ops.object.select_all(action='DESELECT')
        source_arm_obj.select_set(True)
        context.view_layer.objects.active = source_arm_obj
        loc = source_arm_obj.matrix_world.translation
        bpy.ops.transform.resize(value=(scale, scale, scale),
                                 center_override=(loc.x, loc.y, 0.0))
        bpy.ops.object.transform_apply(scale=True)

        # Step 4: Y-axis offset alignment
        context.view_layer.update()
        dy = _calc_y_offset(source_arm_obj, ref_arm_obj, detected)
        # 落地挪过骨架时也要应用位置，不然那段位移留在物体变换里
        if abs(dy) > 1e-4 or self.ground_to_mesh:
            source_arm_obj.location.y += dy
            bpy.ops.object.select_all(action='DESELECT')
            source_arm_obj.select_set(True)
            for child in source_arm_obj.children:
                if child.type == 'MESH':
                    child.select_set(True)
            context.view_layer.objects.active = source_arm_obj
            # transform_apply refuses data with more than one user, and an mmd_tools
            # import leaves the body mesh with several -- not other objects, but
            # references from mmd_tools' own data (Anon.pmx: one object, 7 users).
            # Its isolate_users option only splits data shared between objects, so it
            # refuses these too; preprocess stopped here until the mesh was made
            # single-user by hand.  The object gets its own copy, as that did.
            for child in context.selected_objects:
                if child.type == 'MESH' and child.data.users > 1:
                    child.data = child.data.copy()
            bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)

        # The bundled FBX lands the reference loose in the scene root; the MBT .mesh
        # import this step used to run left it in a .mesh collection, which is what the
        # exporter and the MDF panel look for.  Same collection Import Reference Model
        # makes for the same file.
        col = ref_model_ops.move_into_mesh_collection(
            [ref_arm_obj], os.path.splitext(_MHWS_REF_SKELETON_FILE)[0])

        # 记下这一对，「重新对齐骨骼」「转为荒野模型」不用再选两具骨架
        quick_make.link_pair(source_arm_obj, ref_arm_obj, keep_twist=self.keep_twist)

        # Step 5 + 6: skeleton alignment, then the empirical fixups on the aligned rig.
        # 优化辅助骨骼及权重要等网格改绑到荒野骨架后才有意义，放在「转为荒野模型」里。
        if self.align_bones:
            quick_make.align_pair(context, source_arm_obj, ref_arm_obj,
                                  optimize=self.optimize)
            self.report({'INFO'}, T("mhws.operators.preprocess_done"))
        else:
            self.report({'INFO'}, T("mhws.quick.prepared_not_aligned"))
        if col is None:
            self.report({'WARNING'}, T("core.ref_model_ops.mesh_collection_skipped"))
        return {'FINISHED'}


# ============================================================
# 一键添加表情骨 (从原版荒野骨架移植表情骨到目标骨架)
# ============================================================

_FACIAL_ROOT_BONE = "HeadAll_SCL"
_BLINK_TARGET_BONES = ("L_UpEyeLidJ_LOD02", "R_UpEyeLidJ_LOD02")


class MHWS_OT_AddFacialBones(bpy.types.Operator):
    bl_idname = "mhws.add_facial_bones"
    bl_label = "One-Click Add Facial Bones"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.operators.add_facial_bones_desc")

    target_armature: bpy.props.EnumProperty(
        name="Armature",
        description="Select the armature to add facial bones to",
        items=bone_utils.get_armature_enum_items,
    )
    increase_blink_amplitude: bpy.props.BoolProperty(
        name="Increase Blink Amplitude (for anime-style models)",
        description="Apply the fake-head method to the upper eyelid bones, increasing the deformation amplitude "
                    "of the eye-closing motion",
        default=False,
    )
    blink_radius_mult: bpy.props.FloatProperty(
        name="Blink Amplitude",
        description="How many times further the eyelid sweeps. 1 leaves the amplitude as authored. Exact on RE4 and MHWS, where the eyelid already pivots on the eyeball centre; on RE9 the lid joints pivot on the lid margin itself, so the same value there means a sweep of that many eyeball radii and 1 is already an increase",
        # The pivot only slides along +/-Y, so it can never get closer to the lid than
        # the perpendicular distance to the rotation axis -- measured at 0.22-0.32 eyeball
        # radii across all five reference skeletons. 0.5 keeps the whole range live.
        default=4.0, min=0.5, max=10.0,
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
        note.label(text=T("mhws.operators.facial_bones_note"))
        layout.separator()
        layout.prop(self, "target_armature", text=T("mhws.operators.target_armature_name"))
        layout.prop(self, "increase_blink_amplitude", text=T("mhws.operators.increase_blink_amplitude_name"))
        if self.increase_blink_amplitude:
            row = layout.row()
            row.prop(self, "blink_radius_mult", text=T("core.facial_bones.blink_radius_mult"), slider=True)

    def execute(self, context):
        target_arm = bpy.data.objects.get(self.target_armature)
        if target_arm is None or target_arm.type != 'ARMATURE':
            self.report({'WARNING'}, T("core.re_chain_utils.select_valid_armature"))
            return {'CANCELLED'}

        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')

        # Step 1: 导入参考猎人骨架（内置资源，不依赖外部插件）
        ref_arm_obj = ref_skeleton.import_reference_armature('mhws', _MHWS_REF_SKELETON_FILE)
        if ref_arm_obj is None:
            self.report({'ERROR'}, T("mhws.operators.ref_skeleton_import_failed").format(name=_MHWS_REF_SKELETON_FILE))
            return {'CANCELLED'}

        try:
            # Step 2: 让参考骨架与选中骨架对齐（按同名骨骼对齐，仅位置）
            bone_utils.align_armatures_by_name(target_arm, ref_arm_obj, mode='POS_ONLY')

            # Step 3: 移植 HeadAll_SCL 及其所有子级
            created = facial_bones.graft_facial_bones(ref_arm_obj, target_arm, _FACIAL_ROOT_BONE)
            if created == 0:
                self.report({'WARNING'}, T("mhws.operators.no_facial_root_bone").format(name=_FACIAL_ROOT_BONE))
                return {'CANCELLED'}

            # Step 4: 假头法增加眨眼幅度
            fake_count = 0
            if self.increase_blink_amplitude:
                for bone_name in _BLINK_TARGET_BONES:
                    if facial_bones.apply_blink_fake_bone(target_arm, bone_name, self.blink_radius_mult):
                        fake_count += 1
        finally:
            # 参考骨架仅用于移植数据，用完即清除，避免残留在场景中
            if context.mode != 'OBJECT':
                bpy.ops.object.mode_set(mode='OBJECT')
            if ref_arm_obj.name in bpy.data.objects:
                bpy.data.objects.remove(ref_arm_obj, do_unlink=True)

        bpy.context.view_layer.objects.active = target_arm
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        target_arm.select_set(True)

        msg = T("core.facial_bones.facial_bones_added").format(n=created)
        if self.increase_blink_amplitude:
            msg += T("mhws.operators.blink_amplitude_added").format(n=fake_count)
        self.report({'INFO'}, msg)
        return {'FINISHED'}


# ============================================================
# 优化荒野骨架 (对齐后的经验修正，只操作目标骨架自身)
# ============================================================

# 需要移动到 Head/Neck_0 中点的骨骼
_OPT_NECK_BONES = ['Neck_1', 'HeadRX_HJ_01', 'Neck_1_HJ_00']
# 需要与 Hip 同点的骨骼
_OPT_SPINE0_BONES = ['Spine_0', 'Spine_0_HJ_00']
# Instep / Toe 的高度 (原版 0.028)。
# 腿部 IK 把 Toe 骨放在原版动画中的脚尖高度；脚部网格的最低点约定在 Z = 0 (root 平面)，
# 骨低于 0.028 时脚浮起，高于时脚陷入地面。
_OPT_INSTEP_Z = 0.028
# Instep / Toe 相对 Foot 头部的水平偏移，取左侧 (前 = -Y，向内 = -X)，右侧 X 取反。
# 数值取自原版骨架 (assets/reference_skeletons/mhws/MHWilds_Female.bones.json)。
# 腿部 IK 把 Toe 钉在原版动画的脚尖位置，没有沿脚方向的偏移参数，
# Toe 离脚踝近了，脚踝就会被推到前面。
_OPT_FOOT_OFFSETS = {
    'Instep': (-0.020, -0.080),
    'Toe': (-0.005, -0.135),
}
# 判断 Knee/Shin 是否已在髋踝连线所在竖直面内的容差 (米)
_OPT_KNEE_PLANE_TOL = 1e-4
# Knee/Shin 头部在髋踝连线前方的最大偏移 (米)。
# 腿完全伸直时关节被拉成直线，绑定中膝在连线前的部分会让网格的膝向后缩。
# 超出时截到此值而不是投影到连线上：网格的膝关节中心本身可能在连线前。
_OPT_KNEE_MAX_FORWARD = 0.01


def _opt_move_head_keep_direction(edit_bones, bone_name, new_head):
    """移动骨骼头部到 new_head，保持原有长度和方向。骨骼不存在时忽略。"""
    bone = edit_bones.get(bone_name)
    if bone is None:
        return
    original_length = (bone.tail - bone.head).length
    if original_length == 0:
        bone.head = new_head
        return
    direction = (bone.tail - bone.head).normalized()
    bone.head = new_head
    bone.tail = bone.head + direction * original_length


def _opt_move_with_descendants(edit_bones, bone_name, new_head):
    """平移骨骼使头部到 new_head，方向长度不变，全部子孙骨按同一位移平移。"""
    bone = edit_bones.get(bone_name)
    if bone is None:
        return
    delta = Vector(new_head) - bone.head
    for b in [bone] + list(bone.children_recursive):
        b.head = b.head + delta
        b.tail = b.tail + delta


def _opt_leg_lateral_axis(edit_bones, side):
    """髋踝连线的侧向单位轴：同时垂直于 Thigh→Foot 连线与前向 (-Y)。缺骨或退化时返回 None。"""
    thigh = edit_bones.get(f'{side}_Thigh')
    foot = edit_bones.get(f'{side}_Foot')
    if thigh is None or foot is None:
        return None, None
    axis = (foot.head - thigh.head).cross(Vector((0.0, -1.0, 0.0)))
    if axis.length < 1e-6:
        return None, None
    return thigh.head.copy(), axis.normalized()


def _opt_place_feet(edit_bones):
    """Instep、Toe 的水平位置 = Foot 头部 + 原版偏移，高度 0.028 (两者同高)。

    先放 Instep (Toe 是它的子骨，随之平移)，再按绝对位置放 Toe。
    """
    for side, sign in (('L', 1.0), ('R', -1.0)):
        foot_bone = edit_bones.get(f'{side}_Foot')
        if foot_bone is None:
            continue
        z = _OPT_INSTEP_Z
        for name in ('Instep', 'Toe'):
            dx, dy = _OPT_FOOT_OFFSETS[name]
            _opt_move_with_descendants(
                edit_bones, f'{side}_{name}',
                (foot_bone.head.x + sign * dx, foot_bone.head.y + dy, z)
            )


def _opt_place_knees(edit_bones):
    """把 Knee/Shin 放到髋踝连线所在的竖直面内，前向偏移截到 _OPT_KNEE_MAX_FORWARD。

    返回 {侧: [(骨名, 原前向偏移 米)]}，只含被截的骨。
    """
    clamped = {}
    # Knee 对齐到膝关节，Shin 在其正下方 0.01：
    # universal_snap 已把 Shin 头对齐到膝关节位置，先把 Knee 平移到该点（保持自身方向长度），
    # 再把 Shin 整体下移 0.01，使 Knee 恰在 Shin 正上方（仅 Z 相差），与 MBT 一致。
    # 随后去掉 Knee、Shin 相对 Thigh→Foot 连线的侧向分量（沿连线与前后的分量保留）：
    # 腿部 IK 伸直腿时把 Thigh/Knee/Shin/Foot 拉成直线，膝的侧向偏移在伸直时变成膝内曲，
    # 微屈时把弯曲平面带偏、膝向外撇。原版骨架的 Knee、Shin 都在连线上。
    # 下移 0.01 每次执行都会再移一次，所以先判断是否已就位，就位则跳过这一步：
    # 旧版本处理过的 (Knee 正好在 Shin 上方 0.01)，或 Knee、Shin 都已在连线竖直面内且 Knee 在上 (含原版骨架)。
    for side in ('L', 'R'):
        shin = edit_bones.get(f'{side}_Shin')
        if shin is None:
            continue
        origin, lateral = _opt_leg_lateral_axis(edit_bones, side)
        knee = edit_bones.get(f'{side}_Knee')
        if knee is not None:
            already_aligned = (
                abs(knee.head.x - shin.head.x) < 1e-4
                and abs(knee.head.y - shin.head.y) < 1e-4
                and abs((knee.head.z - shin.head.z) - 0.01) < 1e-4
            )
            if not already_aligned and lateral is not None:
                already_aligned = (
                    abs((knee.head - origin).dot(lateral)) < _OPT_KNEE_PLANE_TOL
                    and abs((shin.head - origin).dot(lateral)) < _OPT_KNEE_PLANE_TOL
                    and knee.head.z > shin.head.z
                )
            if not already_aligned:
                offset = shin.head - knee.head
                knee.tail = knee.tail + offset
                knee.head = shin.head.copy()
                shin.head.z -= 0.01
                shin.tail.z -= 0.01
        else:
            shin.head.z -= 0.01
            shin.tail.z -= 0.01
        if lateral is None:
            continue
        # 前向轴：在连线所在竖直面内、垂直于连线，指向 -Y 一侧
        line = edit_bones[f'{side}_Foot'].head - origin
        forward = lateral.cross(line).normalized()
        if forward.y > 0:
            forward = -forward
        for bone in (knee, shin):
            if bone is None:
                continue
            rel = bone.head - origin
            new_head = bone.head - lateral * rel.dot(lateral)
            fwd = rel.dot(forward)
            if fwd > _OPT_KNEE_MAX_FORWARD + 1e-6:
                new_head = new_head - forward * (fwd - _OPT_KNEE_MAX_FORWARD)
                clamped.setdefault(side, []).append((bone.name, fwd))
            _opt_move_head_keep_direction(edit_bones, bone.name, new_head)
    return clamped


class MHWS_OT_OptimizeSkeleton(bpy.types.Operator):
    bl_idname = "mhws.optimize_skeleton"
    bl_label = "Optimize Wilds Skeleton"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.operators.optimize_skeleton_desc")

    @classmethod
    def poll(cls, context):
        return poll_msg.active_armature(cls, context)

    def execute(self, context):
        arm_obj = context.active_object

        if context.mode != 'EDIT_ARMATURE':
            bpy.ops.object.mode_set(mode='EDIT')
        edit_bones = arm_obj.data.edit_bones

        # Neck_1 应位于 Head 与 Neck_0 的中点
        head_bone = edit_bones.get('Head')
        neck0_bone = edit_bones.get('Neck_0')
        if head_bone and neck0_bone:
            center = (head_bone.head + neck0_bone.head) / 2
            for name in _OPT_NECK_BONES:
                _opt_move_head_keep_direction(edit_bones, name, center)

        # Spine_1、Spine_2 不动：保持对齐后的位置，与模型自己的权重一致。

        _opt_place_feet(edit_bones)
        clamped = _opt_place_knees(edit_bones)

        # Spine_0 应与 Hip 同点，避免骑乘时臀部顶起
        hip_bone = edit_bones.get('Hip')
        if hip_bone:
            hip_head = hip_bone.head.copy()
            for name in _OPT_SPINE0_BONES:
                _opt_move_head_keep_direction(edit_bones, name, hip_head)

        bpy.ops.object.mode_set(mode='OBJECT')
        parts = [T("mhws.operators.optimize_skeleton_done")]
        for side in ('L', 'R'):
            if side in clamped:
                parts.append(T("mhws.operators.optimize_skeleton_knee_clamped").format(
                    side=side,
                    bones=", ".join(f"{name} {fwd * 1000.0:.1f} mm" for name, fwd in clamped[side])))
        level = 'WARNING' if clamped else 'INFO'
        self.report({level}, "; ".join(parts))
        return {'FINISHED'}


# ============================================================
# 优化辅助骨骼及权重 (HJ bones)
# ============================================================

# 将 HJ 辅助骨整体平移，使其头部与目标基础骨头部重合（保持 HJ 骨自身方向和长度）。
# 基础骨已由 universal_snap 对齐到位。映射参考 MBT MHWilds 的 HJ 吸附表，
# 转换为游戏骨架内部的基础骨目标。

# 中心骨（无侧别）：HJ 骨 -> 基础骨
_HJ_TO_BASE_CENTER = {
    "Neck_1_HJ_00":  "Neck_1",
    "Neck_0_HJ_00":  "Neck_0",
    "Spine_2_HJ_00": "Spine_2",
    "Spine_1_HJ_00": "Spine_1",
    "Spine_0_HJ_00": "Spine_0",
    "Hip_HJ_00":     "Hip",
}

# 侧别模板 {s} = L / R：HJ 骨 -> 基础骨（吸附到该基础骨头部）
_HJ_TO_BASE_SIDED = {
    # 肩部
    "{s}_Shoulder_HJ_00": "{s}_Shoulder",
    "{s}_Traps_HJ_00":    "{s}_Shoulder",
    "{s}_Traps_HJ_01":    "{s}_Shoulder",
    "{s}_Pec_HJ_00":      "{s}_Shoulder",
    "{s}_Pec_HJ_01":      "{s}_Shoulder",
    "{s}_Lats_HJ_00":     "{s}_Shoulder",
    "{s}_Lats_HJ_01":     "{s}_Shoulder",
    # 上臂
    "{s}_UpperArm_HJ_00":       "{s}_UpperArm",
    "{s}_UpperArmDouble_HJ_00": "{s}_UpperArm",
    "{s}_UpperArmTwist_HJ_00":  "{s}_UpperArm",
    "{s}_Deltoid_HJ_00":        "{s}_UpperArm",
    "{s}_Deltoid_HJ_01":        "{s}_UpperArm",
    "{s}_Deltoid_HJ_02":        "{s}_UpperArm",
    # 肘 / 前臂
    "{s}_Elbow_HJ_00":         "{s}_Forearm",
    "{s}_Forearm_HJ_00":       "{s}_Forearm",
    "{s}_ForearmDouble_HJ_00": "{s}_Forearm",
    "{s}_ForearmRY_HJ_00":     "{s}_Forearm",
    "{s}_ForearmRY_HJ_01":     "{s}_Forearm",
    "{s}_ForearmTwist_HJ_00":  "{s}_Forearm",
    # 手
    "{s}_Hand_HJ_00":   "{s}_Hand",
    "{s}_Hand_HJ_01":   "{s}_Hand",
    "{s}_HandRZ_HJ_00": "{s}_Hand",
    "{s}_Palm":         "{s}_Hand",
    # 大腿
    "{s}_Hip_HJ_00":       "{s}_Thigh",
    "{s}_Hip_HJ_01":       "{s}_Thigh",
    "{s}_ThighRZ_HJ_00":   "{s}_Thigh",
    "{s}_ThighRZ_HJ_01":   "{s}_Thigh",
    "{s}_ThighRX_HJ_00":   "{s}_Thigh",
    "{s}_ThighRX_HJ_01":   "{s}_Thigh",
    # 膝：KneeDouble 与 Bonesystem 吸附表（batch_export._BONESYSTEM_SNAP_LIST）一致，
    # 落在 Knee 头部。其余膝 / 小腿 / 大腿扭转骨见下面的 _HJ_TO_FRACTION_SIDED。
    "{s}_KneeDouble_HJ_00": "{s}_Knee",
    # 脚
    "{s}_Foot_HJ_00": "{s}_Foot",
}

# 扭转类 HJ 骨 -> 两关节头部中点。MBT 里这些吸附到 MMD 的中段扭转骨
# (zArmTwist / zHandTwist)，游戏骨架内无对应参考点，用肢段中点近似。
_HJ_TO_MIDPOINT_SIDED = {
    "{s}_UpperArmTwist_HJ_01": ("{s}_UpperArm", "{s}_Forearm"),
    "{s}_UpperArmTwist_HJ_02": ("{s}_UpperArm", "{s}_Forearm"),
    "{s}_Triceps_HJ_00":       ("{s}_UpperArm", "{s}_Forearm"),
    "{s}_Biceps_HJ_00":        ("{s}_UpperArm", "{s}_Forearm"),
    "{s}_Biceps_HJ_01":        ("{s}_UpperArm", "{s}_Forearm"),
    "{s}_ForearmTwist_HJ_01":  ("{s}_Forearm",  "{s}_Hand"),
    "{s}_ForearmTwist_HJ_02":  ("{s}_Forearm",  "{s}_Hand"),
}


# 腿部 HJ 骨 -> 关节连线上的固定比例处，加骨架空间里的固定偏移（+Y 向后）：
# (关节A, 关节B, t, (dx, dy, dz))，头部 = A + t*(B - A) + 偏移。
# 读自原版 MHWilds_Female 骨架，拟合残差为 0：比例随腿长缩放，偏移是原版的绝对值。
# 以前全部吸附到 Shin 头部，膝部几根堆在一点上（mesh-skill/05 第四节）。
_HJ_TO_FRACTION_SIDED = {
    "{s}_ThighTwist_HJ_00": ("{s}_Thigh", "{s}_Knee", 0.0488, (0.0, 0.0, 0.0)),
    "{s}_ThighTwist_HJ_01": ("{s}_Thigh", "{s}_Knee", 0.4390, (0.0, 0.0, 0.0)),
    "{s}_ThighTwist_HJ_02": ("{s}_Thigh", "{s}_Knee", 0.8049, (0.0, 0.0, 0.0)),
    "{s}_Knee_HJ_00":       ("{s}_Knee",  "{s}_Shin", 0.0,    (0.0, -0.001, 0.0)),
    "{s}_KneeRX_HJ_00":     ("{s}_Knee",  "{s}_Shin", 0.0,    (0.0, 0.030, 0.0)),
    "{s}_Shin_HJ_00":       ("{s}_Shin",  "{s}_Foot", 0.0,    (0.0, -0.001, 0.0)),
    "{s}_Shin_HJ_01":       ("{s}_Shin",  "{s}_Foot", 0.6410, (0.0, 0.0, 0.0)),
    "{s}_Calf_HJ_00":       ("{s}_Shin",  "{s}_Foot", 0.2821, (0.0, 0.090, 0.0)),
}


def _build_hj_move_tables():
    """展开侧别模板，返回 (direct, midpoint, fraction)。
    direct: {hj_name: base_name}；midpoint: {hj_name: (jointA, jointB)}；
    fraction: {hj_name: (jointA, jointB, t, offset)}"""
    direct = dict(_HJ_TO_BASE_CENTER)
    midpoint = {}
    fraction = {}
    for s in ("L", "R"):
        for hj_t, base_t in _HJ_TO_BASE_SIDED.items():
            direct[hj_t.format(s=s)] = base_t.format(s=s)
        for hj_t, (a_t, b_t) in _HJ_TO_MIDPOINT_SIDED.items():
            midpoint[hj_t.format(s=s)] = (a_t.format(s=s), b_t.format(s=s))
        for hj_t, (a_t, b_t, t, off) in _HJ_TO_FRACTION_SIDED.items():
            fraction[hj_t.format(s=s)] = (a_t.format(s=s), b_t.format(s=s), t, off)
    return direct, midpoint, fraction

_HJ_MOVE_DIRECT, _HJ_MOVE_MIDPOINT, _HJ_MOVE_FRACTION = _build_hj_move_tables()

# 权重转移仍只针对原本这几对 (base_bone, hj_bone)：把基础骨顶点组改名/合并到 HJ 骨
_HJ_WEIGHT_PAIRS = [
    ("Neck_1",     "Neck_1_HJ_00"),
    ("Neck_0",     "Neck_0_HJ_00"),
    ("L_Shoulder", "L_Shoulder_HJ_00"),
    ("R_Shoulder", "R_Shoulder_HJ_00"),
    ("Spine_2",    "Spine_2_HJ_00"),
    ("Spine_1",    "Spine_1_HJ_00"),
    ("Spine_0",    "Spine_0_HJ_00"),
    ("L_Knee",     "L_Knee_HJ_00"),
    ("R_Knee",     "R_Knee_HJ_00"),
    ("Hip",        "Hip_HJ_00"),
]


class MHWS_OT_OptimizeAuxBones(bpy.types.Operator):
    bl_idname = "mhws.optimize_aux_bones"
    bl_label = "Optimize Auxiliary Bones & Weights"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.operators.optimize_aux_bones_desc")

    @classmethod
    def poll(cls, context):
        return poll_msg.active_armature(cls, context)

    def execute(self, context):
        arm_obj = context.active_object

        # --- Step 1: 编辑模式下移动 HJ 骨 ---
        if context.mode != 'EDIT_ARMATURE':
            bpy.ops.object.mode_set(mode='EDIT')

        edit_bones = arm_obj.data.edit_bones
        moved = 0

        def rigid_move(bone, target_head):
            offset = target_head - bone.head
            bone.tail = bone.tail + offset
            bone.head = target_head.copy()

        # 直接吸附到基础骨头部
        for hj_name, base_name in _HJ_MOVE_DIRECT.items():
            hj_bone = edit_bones.get(hj_name)
            base_bone = edit_bones.get(base_name)
            if hj_bone is None or base_bone is None:
                continue
            rigid_move(hj_bone, base_bone.head)
            moved += 1

        # 扭转类吸附到两关节头部中点
        for hj_name, (a_name, b_name) in _HJ_MOVE_MIDPOINT.items():
            hj_bone = edit_bones.get(hj_name)
            a_bone = edit_bones.get(a_name)
            b_bone = edit_bones.get(b_name)
            if hj_bone is None or a_bone is None or b_bone is None:
                continue
            rigid_move(hj_bone, (a_bone.head + b_bone.head) / 2)
            moved += 1

        # 腿部：关节连线上的比例处加原版偏移
        for hj_name, (a_name, b_name, t, off) in _HJ_MOVE_FRACTION.items():
            hj_bone = edit_bones.get(hj_name)
            a_bone = edit_bones.get(a_name)
            b_bone = edit_bones.get(b_name)
            if hj_bone is None or a_bone is None or b_bone is None:
                continue
            rigid_move(hj_bone, a_bone.head + (b_bone.head - a_bone.head) * t + Vector(off))
            moved += 1

        bpy.ops.object.mode_set(mode='OBJECT')

        # --- Step 2: 权重转移（仅原本几对） ---
        bones = arm_obj.data.bones
        active_pairs = [
            (base, hj) for base, hj in _HJ_WEIGHT_PAIRS
            if bones.get(base) is not None and bones.get(hj) is not None
        ]

        # attached_meshes, not a modifier filter: a mesh whose Armature modifier has an
        # empty target (or none, parented by hand) still carries this rig's weights.
        from ...core import pose_bake
        mesh_objects = pose_bake.attached_meshes(arm_obj)

        renamed = 0
        for obj in mesh_objects:
            for base_name, hj_name in active_pairs:
                if weight_utils.rename_or_merge_vgroup(obj, base_name, hj_name):
                    renamed += 1

        self.report(
            {'INFO'},
            T("mhws.operators.optimize_aux_bones_done").format(moved=moved, renamed=renamed)
        )
        return {'FINISHED'}


classes = [
    MHWS_OT_EndfieldFaceRename,
    MHWS_OT_FaceWeightSimplify,
    MHWS_OT_AutoCreateChains,
    MHWS_OT_PreprocessModel,
    MHWS_OT_AddFacialBones,
    MHWS_OT_OptimizeSkeleton,
    MHWS_OT_OptimizeAuxBones,
]

def register():
    for cls in classes:
        bpy.utils.register_class(cls)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)