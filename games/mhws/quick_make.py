"""快速制作（荒野）：MMD / VRChat 模型转荒野猎人网格并导出的分步流程。

人要做的检查只有一处：「转为 T-pose」之后看手臂是否水平。「一键转换荒野模型」
先导入参考骨架、落地、缩放、对齐，再接上后半段，对应 REE-Modding-Skill
``mesh-skill/01-skeleton-port.md`` 第一节的第 8–13 步：刷新骨骼颜色、合并辅助骨与
表情骨（表情走形态键 / SKS，不加表情骨）、移植物理骨、重命名顶点组、改绑到荒野骨架、
根级骨检查、游戏站姿检查。每一步都是转换弹窗里的一个勾选项，默认值照 skill。
「生成材质」用 Toolkit 自带的预制材质给每个网格材质生成 mdf2 与贴图（最费时，
单独一步）；「导出」把模型绑定到所选部位，再走批量导出（未选部位用空模、骨骼方案用 CBS，照 release
skill）。选材质模板这种本该由人决定的事，在这里一律取最通用的那个。

各游戏共用的步骤在 ``core/quick_make.py``；这里是荒野的 profile、操作符、工作区里
装备 / 部位那一块和导出适配。
"""

import bpy

from ...core.i18n import T
from ...core.stable_enum import stable_enum
from ...core import quick_make as qm
from ...core.liltoon.ops import LilToonSource, source_paths
from ...core.unity.import_ops import UnityMeshToggle
from ...core.quick_make import (   # noqa: F401  (re-exported: operators.py, scripts)
    link_pair, find_pair, source_of, prepare_source, level_to_tpose, drop_to_ground,
    tilted_segments, unmatched_groups, extra_roots, mesh_collection_of, ascii_slug,
    SOURCE_PROFILES, source_profile)

# 旧名，外部脚本还在用
_KEY_REF = qm.KEY_REF
_KEY_SRC = qm.KEY_SRC
_KEY_TWIST = qm.KEY_TWIST
_KEY_DONE = qm.KEY_DONE
_KEY_DONE_SRC = qm.KEY_DONE_SRC
_KEY_TPOSED = qm.KEY_TPOSED
_KEY_ALIGNED = qm.KEY_ALIGNED
_armature = qm.armature
_obj_prop = qm.obj_prop
_select_only = qm.select_only


# ── 荒野的 profile ────────────────────────────────────────────────────────────

#: 来源预设 -> 跨游戏移植的源游戏代码。RE Engine 的几款与猎人世界的网格本身就是对的，
#: 只是骨骼约定不同，走重建流程反而有损，改用各自的移植。
_PORT_SOURCES = {"re4.json": "RE4", "re9.json": "RE9", "oni.json": "ONI",
                 "dmc5.json": "DMC5", "mhwr.json": "MHRS"}
_MHWI_SOURCE = "mhwi_world.json"
_WILDS_SOURCE = "mhws.json"


def routed_message(preset):
    """这个来源该走别的移植时，给用户的说明；否则 None。"""
    if preset in _PORT_SOURCES:
        return T("mhws.quick.route_port").format(
            game=_PORT_SOURCES[preset], button=T("ui.main_panel.btn_port_mesh_cross_game"))
    if preset == _MHWI_SOURCE:
        return T("mhws.quick.route_mhwi").format(button=T("ui.main_panel.btn_port_mhwi_to_mhws"))
    if preset == _WILDS_SOURCE:
        return T("mhws.quick.route_wilds")
    return None


def _ref_skeleton(context):
    from .operators import _MHWS_REF_SKELETON_FILE
    return 'mhws', _MHWS_REF_SKELETON_FILE


def _strip_ref(arm):
    from .operators import _merge_facial_bones_on_reference
    return _merge_facial_bones_on_reference(arm)


def _target_preset(ref):
    from .operators import _detect_mhws_y_preset
    return _detect_mhws_y_preset(ref)


def _optimize_skeleton(context, ref):
    bpy.ops.mhws.optimize_skeleton()


def _optimize_aux(context, ref):
    bpy.ops.mhws.optimize_aux_bones()


def _clavicle_raise(preset, context, src, ref):
    prof = source_profile(preset)
    return prof.get("clavicle_raise") if prof else None


PROFILE = qm.QuickProfile(
    game_code='MHWS',
    ws_attr="mhws_quick_ws",
    ref_skeleton=_ref_skeleton,
    ref_arm_bones=("L_UpperArm", "R_UpperArm", "L_Forearm", "R_Forearm", "L_Hand", "R_Hand"),
    strip_ref=_strip_ref,
    target_preset=_target_preset,
    route=routed_message,
    post_align=_optimize_skeleton,
    aux=_optimize_aux,
    clavicle_raise=_clavicle_raise,
    material_dir="mhws",
    generic_preset="standard",
    material_keywords=(
        ("hair", ("hair", "髪", "髮", "头发", "頭髪", "bang", "ahoge", "ponytail")),
        ("skin", ("skin", "body", "肌", "皮肤", "face", "顔", "脸")),
    ),
    gen_settings_attr="mhws_mdf_generator",
    zip_prefix="MHWilds",
)


# 旧接口（operators.py 的 mhws.preprocess_model 与外部脚本）
def resolve_source_preset(context, src):
    return qm.resolve_source_preset(context, src, PROFILE)


def check_source(op, context, src):
    return qm.check_source(op, context, src, PROFILE)


def set_presets(context, src, ref):
    return qm.set_presets(context, src, ref, PROFILE)


def align_pair(context, src, ref, *, optimize=True):
    qm.align_pair(context, src, ref, PROFILE, optimize=optimize)


# ── 操作符 ────────────────────────────────────────────────────────────────────

class MHWS_OT_QuickTpose(bpy.types.Operator):
    bl_idname = "mhws.quick_tpose"
    bl_label = "Convert to T-Pose"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.quick.tpose_desc")

    @classmethod
    def poll(cls, context):
        return qm.tpose_poll(cls, context)

    def execute(self, context):
        return qm.run_tpose(self, context, PROFILE)


class MHWS_OT_QuickConvert(bpy.types.Operator):
    bl_idname = "mhws.quick_convert"
    bl_label = "One-Click Convert Wilds Model"
    bl_options = {'REGISTER', 'UNDO'}

    # 导入参考骨架与对齐（原「一键导入并对齐」）
    ground_to_mesh: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    keep_twist: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    optimize_skeleton: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    # 转换
    merge_selected: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    graft: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    drop_helpers: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    add_end: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    resolve_forks: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    decimate: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    merge_orphans: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    rebind: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    fix_roots: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    optimize_aux: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    hide_source: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    pose_check: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("mhws.quick.convert_desc")

    @classmethod
    def poll(cls, context):
        return qm.tpose_poll(cls, context)

    def invoke(self, context, event):
        return qm.invoke_convert(self, context, PROFILE, "mhws.quick.convert_title")

    def draw(self, context):
        qm.draw_convert(self, context, PROFILE)

    def execute(self, context):
        return qm.run_convert(self, context, PROFILE)


# ── Mod 工作区 ────────────────────────────────────────────────────────────────
# 一次填好，存在场景里：mod 文件夹、名字与 modinfo、装备与部位、材质与骨骼方案的
# 选择。设定时同时写进批量导出 / 生成器各自的设置（Mod Root、贴图路径、fbxskel
# 名…），所以那些面板单独打开时也已经填好。

_PART_ITEMS = (
    ("2", "Body", ""), ("1", "Arm", ""), ("3", "Helmet", ""),
    ("4", "Leg", ""), ("5", "Waist", ""),
)


class MhwsQuickWorkspace(bpy.types.PropertyGroup):
    source_kind: bpy.props.EnumProperty(items=qm.SOURCE_KINDS, default='MMD', update=qm.source_kind_changed)
    source_preset: stable_enum("source_preset", qm.source_items)
    mods_dir: bpy.props.StringProperty(subtype='DIR_PATH', update=qm.mods_dir_changed)
    mod_name: bpy.props.StringProperty()
    author: bpy.props.StringProperty()
    version: bpy.props.StringProperty(default="v1.0.0")
    description: bpy.props.StringProperty()
    part: bpy.props.EnumProperty(items=_PART_ITEMS, default="2")
    material_mode: bpy.props.EnumProperty(
        items=(('STANDARD', "Generic", ""), ('AUTO', "By Name", ""), ('LILTOON', "lilToon", "")),
        default='STANDARD')
    liltoon_sources: bpy.props.CollectionProperty(type=LilToonSource)
    liltoon_prefab: bpy.props.StringProperty(subtype='FILE_PATH')
    mmd_pmx: bpy.props.StringProperty(subtype='FILE_PATH')
    unity_outfits: bpy.props.CollectionProperty(type=LilToonSource)
    unity_meshes: bpy.props.CollectionProperty(type=UnityMeshToggle)
    unity_cull_chains: bpy.props.BoolProperty(default=True)
    toon: bpy.props.BoolProperty(default=False)
    bind_physics: bpy.props.BoolProperty(default=True)
    use_blank: bpy.props.BoolProperty(default=True)
    use_bonesystem: bpy.props.BoolProperty(default=True)
    write_modinfo: bpy.props.BoolProperty(default=True)
    make_zip: bpy.props.BoolProperty(default=False)


mod_folder = qm.mod_folder
texture_base = qm.texture_base


def fbxskel_name(ws):
    return ascii_slug(ws.mod_name, "QuickMake")


def workspace_missing(context):
    """没填的必填项的文案键；全齐时空列表。"""
    ws = context.scene.mhws_quick_ws
    settings = context.scene.mhw_suite_settings
    out = []
    if not ws.mods_dir.strip():
        out.append("mhws.quick.ws_need_mods_dir")
    if not ws.mod_name.strip():
        out.append("mhws.quick.ws_need_name")
    if not settings.mhws_selected_armor or settings.mhws_selected_armor == 'NONE':
        out.append("mhws.batch_export.select_armor_set_first")
    return out


def apply_workspace(context):
    """把工作区写进批量导出与生成器的设置；建好 mod 文件夹。返回 Mod Root。"""
    import os
    from .profile import PROFILE as GAME
    from ...core import mod_root
    scene = context.scene
    ws = scene.mhws_quick_ws
    root = mod_folder(ws)
    if not root:
        return ""
    os.makedirs(root, exist_ok=True)
    mod_root.clear_cache()
    scene[GAME.natives.root_key] = root
    scene.mhws_mdf_generator.texture_base_path = texture_base(ws)
    settings = scene.mhw_suite_settings
    settings.mhws_use_blank_export = ws.use_blank
    settings.mhws_use_bonesystem = ws.use_bonesystem
    if ws.use_bonesystem:
        settings.mhws_fbxskel_name = fbxskel_name(ws)
    return root


def draw_workspace(layout, context, make_mod=False):
    from .batch_export_ui import _get_armor_label
    from .batch_export import _PART_LABEL_KEYS
    ws = context.scene.mhws_quick_ws
    settings = context.scene.mhw_suite_settings

    qm.draw_source_box(layout, context, ws, PROFILE, make_mod)
    qm.draw_mod_box(layout, ws, PROFILE)

    box = layout.box()
    box.label(text=T("mhws.quick.section_export"), icon='EXPORT')
    box.prop(settings, "mhws_armor_scheme", text=T("core.export_prep.armor_pack"))
    row = box.row(align=True)
    row.prop(settings, "mhws_armor_variant", text="")
    label = _get_armor_label(context, settings.mhws_selected_armor)
    row.operator("mhws.pick_armor",
                 text=label if label else T("core.export_prep.pick_armor_placeholder"),
                 icon='DOWNARROW_HLT')
    row = box.row(align=True)
    row.label(text=T("mhws.quick.opt_part"))
    for pid, _n, _d in _PART_ITEMS:
        row.prop_enum(ws, "part", pid, text=T(_PART_LABEL_KEYS[pid]))
    col = box.column(align=True)
    col.prop(ws, "bind_physics", text=T("mhws.quick.opt_bind_physics"))
    col.prop(ws, "use_blank", text=T("ui.prop.use_blank_export"))
    col.prop(ws, "use_bonesystem", text=T("mhws.batch_export_ui.use_bonesystem_label"))
    col.prop(ws, "write_modinfo", text=T("mhws.quick.ws_write_modinfo"))
    col.prop(ws, "make_zip", text=T("mhws.quick.ws_make_zip"))

    box = qm.draw_material_box(layout, ws, PROFILE, "mhws_quick_ws")
    hint = box.row()
    hint.active = False
    hint.label(text=T("mhws.quick.ws_derived").format(
        tex=texture_base(ws), skel=fbxskel_name(ws)))


class MHWS_OT_QuickWorkspace(bpy.types.Operator):
    bl_idname = "mhws.quick_workspace"
    bl_label = "Set Up Mod Workspace"
    bl_options = {'REGISTER', 'UNDO'}

    #: 从「生成材质」「导出」跳过来时：填齐后接着做那一步
    then_export: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    then_materials: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("mhws.quick.ws_desc")

    def invoke(self, context, event):
        ws = context.scene.mhws_quick_ws
        if not ws.mod_name.strip():
            ws.mod_name = qm.guess_mod_name(context)
        return context.window_manager.invoke_props_dialog(
            self, width=480, title=T("mhws.quick.ws_title"))

    def draw(self, context):
        draw_workspace(self.layout, context)

    def execute(self, context):
        missing = workspace_missing(context)
        root = apply_workspace(context)
        if missing:
            for key in missing:
                self.report({'WARNING'}, T(key))
            return {'FINISHED'} if root else {'CANCELLED'}
        self.report({'INFO'}, T("mhws.quick.ws_done").format(path=root))
        if self.then_materials:
            return bpy.ops.mhws.quick_materials('EXEC_DEFAULT')
        if self.then_export:
            return bpy.ops.mhws.quick_export('EXEC_DEFAULT')
        return {'FINISHED'}


def _pair_poll(cls, context):
    src, _ref = find_pair(context)
    if src is None:
        cls.poll_message_set(T("mhws.quick.no_pair"))
        return False
    return True


class MHWS_OT_QuickMaterials(bpy.types.Operator):
    bl_idname = "mhws.quick_materials"
    bl_label = "Generate Materials"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.quick.materials_desc")

    @classmethod
    def poll(cls, context):
        return _pair_poll(cls, context)

    def invoke(self, context, event):
        # 贴图路径与 Mod Root 来自工作区：没填齐先打开它
        if workspace_missing(context):
            return bpy.ops.mhws.quick_workspace('INVOKE_DEFAULT', then_materials=True)
        # 材质都已生成：打开生成器弹窗调整细节，确定后按调整重新生成（同名材质替换）
        _src, ref = qm.find_pair(context)
        mesh_col = qm.mesh_collection_of(ref) if ref is not None and ref.get(qm.KEY_DONE) else None
        if (mesh_col is not None and getattr(context.scene, "mhws_quick_ws").material_mode != 'LILTOON'
                and not qm.missing_materials(context, PROFILE, mesh_col)):
            ws = context.scene.mhws_quick_ws
            apply_workspace(context)
            qm.restore_rest(ref)
            qm.seed_generator(context, PROFILE, mesh_col, ws.material_mode, ws.toon)
            return bpy.ops.mhws.mdf_generator_dialog('INVOKE_DEFAULT')
        return self.execute(context)

    def execute(self, context):
        from .profile import PROFILE as GAME
        from ...core import mod_root
        from ...core.re_mesh_compat import re_mesh_op_available

        scene = context.scene
        ws = scene.mhws_quick_ws
        if not re_mesh_op_available('exportfile'):
            self.report({'ERROR'}, T("ui.main_panel.label_need_re_mesh_editor"))
            return {'CANCELLED'}
        src, ref, mesh_col = qm.converted_pair(self, context, PROFILE)
        if src is None:
            return {'CANCELLED'}
        missing = workspace_missing(context)
        if missing:
            for key in missing:
                self.report({'WARNING'}, T(key))
            return {'CANCELLED'}
        apply_workspace(context)
        natives_root = mod_root.read(scene, GAME.natives.root_key)
        qm.restore_rest(ref)
        _mdf_col, ok, failed, unresolved = qm.generate_quick_materials(
            context, PROFILE, mesh_col, texture_base(ws), natives_root, ws.material_mode, ws.toon,
            liltoon_sources=source_paths(ws),
            liltoon_prefab=[ws.liltoon_prefab] + [o.path for o in ws.unity_outfits], op=self,
            unity_ref=ref if qm.is_vrchat(ws) and src.get("mtk_unity_source") else None)
        qm.report_materials(self, ok, failed, unresolved)
        self.report({'INFO'}, T("mhws.quick.materials_done").format(n=ok))
        return {'FINISHED'} if not failed else {'CANCELLED'}


class MHWS_OT_QuickExport(bpy.types.Operator):
    bl_idname = "mhws.quick_export"
    bl_label = "Export"
    bl_options = {'REGISTER', 'UNDO'}
    # Which file types this export writes; the rest are left as they are.
    # Not remembered: each export starts as a full one.
    export_mesh: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    export_mdf2: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    export_chain: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    export_clsp: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})

    UNITS = qm.EXPORT_UNITS

    @classmethod
    def description(cls, context, properties):
        return T("mhws.quick.export_desc")

    @classmethod
    def poll(cls, context):
        return _pair_poll(cls, context)

    def invoke(self, context, event):
        # 工作区没填齐就先打开它；填齐了直接导出，不再问任何东西
        if workspace_missing(context):
            return bpy.ops.mhws.quick_workspace('INVOKE_DEFAULT', then_export=True)
        return context.window_manager.invoke_props_dialog(self, width=380)

    def draw(self, context):
        qm.draw_export_units(self, self.layout, PROFILE, self.UNITS)

    def execute(self, context):
        from .profile import PROFILE as GAME
        from .batch_export import set_binding
        from ...core import mod_root
        from ...core.re_mesh_compat import re_mesh_op_available

        scene = context.scene
        settings = scene.mhw_suite_settings
        ws = scene.mhws_quick_ws
        if not re_mesh_op_available('exportfile'):
            self.report({'ERROR'}, T("ui.main_panel.label_need_re_mesh_editor"))
            return {'CANCELLED'}
        src, ref, mesh_col = qm.converted_pair(self, context, PROFILE)
        if src is None:
            return {'CANCELLED'}
        missing = workspace_missing(context)
        if missing:
            for key in missing:
                self.report({'WARNING'}, T(key))
            return {'CANCELLED'}
        units = qm.picked_units(self, self.UNITS)
        if units == []:
            self.report({'ERROR'}, T("mhws.quick.export_units_none"))
            return {'CANCELLED'}
        # 材质由「生成材质」那一步做（最费时，单独一步）；还有没生成的就不导出
        # （只导出物理时不需要材质）
        if (units is None or {"mesh", "mdf2"} & set(units)) and qm.report_missing_materials(
                self, qm.missing_materials(context, PROFILE, mesh_col)):
            return {'CANCELLED'}
        mdf_col = qm.find_mdf_collection(context, PROFILE, mesh_col)
        apply_workspace(context)
        natives_root = mod_root.read(scene, GAME.natives.root_key)
        armor_id = settings.mhws_selected_armor
        qm.restore_rest(ref)

        # 1. 绑定到所选部位
        variant = settings.mhws_armor_variant
        physics = {}
        if ws.bind_physics:
            if src.get("mtk_unity_source"):
                from ...core.quick_chain_ops import _own_collection
                try:
                    physics = {kind: _own_collection(ref, kind, scene=scene) for kind in ("chain2", "clsp")}
                except ValueError as e:
                    self.report({'ERROR'}, str(e))
                    return {'CANCELLED'}
            else:
                for kind, tag in (("chain2", "RE_CHAIN_COLLECTION"), ("clsp", "RE_CLSP_COLLECTION")):
                    col = qm.single_collection(tag)
                    if col is not None:
                        physics[kind] = col
        set_binding(scene, armor_id, variant, ws.part, "mesh", mesh_col.name)
        set_binding(scene, armor_id, variant, ws.part, "mdf2", mdf_col.name)
        for kind, col in physics.items():
            set_binding(scene, armor_id, variant, ws.part, kind, col.name if col else "")
        if ws.use_bonesystem:
            settings.mhws_bs_armature = ref

        # 2. 导出、modinfo、zip
        _select_only(context, (ref,), ref)
        from ...core import export_filter
        from ...core.unity.workspace import preserve_mdf_labels
        with export_filter.only(units), preserve_mdf_labels(ref):
            result = bpy.ops.mhws.batch_export('EXEC_DEFAULT')
        if 'FINISHED' not in result:
            return result
        if ws.write_modinfo:
            qm.write_modinfo(ws, natives_root)
        self.report({'INFO'}, T("mhws.quick.export_done").format(root=natives_root))
        if ws.make_zip:
            self.report({'INFO'}, T("mhws.quick.zip_done").format(
                path=qm.make_zip(ws, natives_root, PROFILE.zip_prefix)))
        return result


classes = [MhwsQuickWorkspace, MHWS_OT_QuickWorkspace, MHWS_OT_QuickTpose,
           MHWS_OT_QuickConvert, MHWS_OT_QuickMaterials, MHWS_OT_QuickExport]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.mhws_quick_ws = bpy.props.PointerProperty(type=MhwsQuickWorkspace)


def unregister():
    del bpy.types.Scene.mhws_quick_ws
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
