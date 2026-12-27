"""快速制作（世界）：MMD / VRChat / 终末地等模型转 MHWI 猎人装备。

共用步骤在 ``core/quick_make.py``；这里是 MHWI 的 profile、工作区和导出适配。与 RE
Engine 的几款不同的地方：

- 参考骨架是自带的原版身体 mod3（86 根本体骨，静置就是 T-pose），由 MHW Model Editor
  导入，已经在 .mod3 集合里。原点在骨盆，脚底在下方 ``SOLE_OFFSET_Z``：比较手臂高度时
  临时抬到地面上。
- 转换的最后一步按材质拆分网格、改成 mod3 的对象名、把每顶点权重限制到 8，并把物理骨
  按各部位从 150 分配编号。放不下（总骨数超过 255）时不改，交给「拆分并重命名物理骨」。
- 整个模型放进身体部位；拆分出来的 arm / wst / leg 集合各进各的部位。
"""

import bpy

from ...core.i18n import STRINGS, T
from ...core.stable_enum import stable_enum
from ...core import poll_msg
from ...core import quick_make as qm
from ...core.liltoon.ops import LilToonSource
from ...core.mhwi_port import SOLE_OFFSET_Z
from ...core.unity import quick_flow
from ...core.unity.import_ops import UnityMeshToggle
from . import hand_fit

_WORLD_PRESET = "mhwi_world.json"

#: mod3 集合上：双 MatCap 材质生成时的设置，和写出的贴图
KEY_MATERIALS = "mt_mhwi_matcap_made"
KEY_TEXTURES = "mt_mhwi_matcap_files"

#: 参考骨架本来就在顶层的骨（MhBone_000 之外）
_NATIVE_ROOTS = tuple(f"MhBone_{i}" for i in range(249, 254))


def routed_message(preset):
    return T("mhwi.quick.route_mhwi") if preset == _WORLD_PRESET else None


def _rank_armor(settings):
    """当前位阶标签页选中的装备 ID；没选时为空串。"""
    armor = {'HR': settings.mhwi_selected_hr_armor, 'MR': settings.mhwi_selected_mr_armor,
             'SP': settings.mhwi_selected_sp_armor}[settings.mhwi_rank_tab]
    return "" if not armor or armor == 'NONE' else armor


def ref_model_name(settings):
    """对齐用哪副原版身体：只导出男性时用男性的，SP 装备看它自己的性别。"""
    if settings.mhwi_rank_tab == 'SP':
        return "male" if _rank_armor(settings).startswith("m") else "female"
    return "male" if settings.mhwi_gender == 'M' else "female"


def _import_ref(op, context):
    """原版身体 mod3 的骨架（网格删掉），已在自己的 .mod3 集合里；失败时报告并返回 None。"""
    from ...core import ref_model_ops
    model = ref_model_name(context.scene.mhw_suite_settings)
    ok, reason = ref_model_ops.model_available("MHWI", model)
    if not ok:
        op.report({'ERROR'}, T(reason))
        return None
    ref = ref_model_ops.import_model("MHWI", model)
    if ref is None:
        op.report({'ERROR'}, T("core.ref_model_ops.import_failed"))
        return None
    for obj in [o for o in ref.children_recursive if o.type == 'MESH']:
        bpy.data.objects.remove(obj, do_unlink=True)
    return ref


def _target_preset(ref=None):
    return _WORLD_PRESET


# ── 转换的最后一步 ────────────────────────────────────────────────────────────

def renumber_physics(op, context, ref):
    """把移植来的物理骨按各部位从 150 分配编号。放不下时不动，报告要先拆分。"""
    if context.scene.mhwi_quick_ws.prefer_body_arm and qm.is_vrchat(context.scene.mhwi_quick_ws):
        return  # Number the two parts independently, after materials are built.
    from . import physics_split
    if physics_split.has_large_plan(ref):
        return  # Split before renumbering, even when the part fits the MOD3 palette.
    from ...core.bone_mapper import BoneMapManager
    from ...core.standard_ops import _build_fuzzy_preset_bones
    from . import operators as ops
    mapper = BoneMapManager()
    if not mapper.load_preset(_WORLD_PRESET, is_import_x=True):
        op.report({'ERROR'}, T("mhwi.operators.cannot_load_world_preset"))
        return
    physics = ops._collect_physics_bones(ref, _build_fuzzy_preset_bones(mapper, ref))
    if not physics:
        return
    report = ops._renumber_report(ref, physics, 'BODY')
    if not report["fits"]:
        op.report({'WARNING'}, T("mhwi.quick.needs_split").format(
            total=report["total"], limit=report["cap_total"],
            button=T("ui.main_panel.btn_split_physics_bones")))
        return
    qm.select_only(context, (ref,), ref)
    done, kept, _fail = ops._rename_physics_bones(ref, ops._rename_batches(ref, physics, 'BODY'), fresh=True)
    op.report({'INFO'}, T("mhwi.quick.renumbered").format(n=done + kept))


def _finish(op, context, ref, meshes):
    from ...core import export_autofix, pose_bake
    from ...core.mdf_generator_base import _separate_mesh_by_material
    from ...core.unity import physics_ctc
    from . import unity_cloth
    unity_cloth.convert(op, context, ref, meshes)
    _separate_mesh_by_material(context, qm.mesh_collection_of(ref))
    meshes = pose_bake.attached_meshes(ref)
    limit = export_autofix.max_influences('MHWI')
    for obj in meshes:
        export_autofix._clean_weights(obj, limit)
    from . import ctc_tips
    checked, added = ctc_tips.repair(context, ref, meshes)
    if checked:
        op.report({'INFO'}, T("mhwi.quick.tail_result").format(n=checked, added=added))
    # Include the repaired tips in the durable identity map and in all budgets.
    physics_ctc.stamp(context, qm.armature(qm.obj_prop(ref, qm.KEY_SRC)), ref)
    renumber_physics(op, context, ref)
    return meshes


PROFILE = qm.QuickProfile(
    game_code='MHWI',
    ws_attr="mhwi_quick_ws",
    import_ref=_import_ref,
    pre_snap=hand_fit.fit,
    ref_lift=SOLE_OFFSET_Z,
    # upper arm, forearm, hand
    ref_arm_bones=("MhBone_006", "MhBone_010", "MhBone_007", "MhBone_011", "MhBone_008", "MhBone_012"),
    target_preset=_target_preset,
    route=routed_message,
    finish=_finish,
    share_constraints=True,
    root_bone="MhBone_000",
    native_roots=_NATIVE_ROOTS,
    gen_settings_attr="mhwi_mrl3_generator",
    zip_prefix="MHWI",
    keys={
        "mhws.quick.convert_done": "mhwi.quick.convert_done",
        "mhws.quick.convert_first": "mhwi.quick.convert_first",
        "mhws.quick.no_pair": "mhwi.quick.no_pair",
        "mhws.quick.opt_rebind": "mhwi.quick.opt_rebind",
        "mhws.quick.ref_pending": "mhwi.quick.ref_pending",
        "mhws.quick.unmatched_groups": "mhwi.quick.unmatched_groups",
        "mhws.quick.ws_root_unset": "re4.quick.ws_root_unset",
    },
)


# ── Mod 工作区 ────────────────────────────────────────────────────────────────
# 装备、位阶、性别直接用批量导出的设置，两边看到的是同一份。

class MatCapMaterial(bpy.types.PropertyGroup):
    """name = Blender 材质名；kind = 双 MatCap 的材质类别。"""
    kind: bpy.props.EnumProperty(items=[(k, k, "") for k in ("Cloth", "Skin", "Hair")])


def _workspace_tip(key):
    # Blender stores property tooltips at class registration, before live language changes.
    text = STRINGS[key]
    return text["EN"] + "\n" + text["ZH"]


class MhwiQuickWorkspace(bpy.types.PropertyGroup):
    LOCKED_KINDS = frozenset({'MMD'})
    source_kind: bpy.props.EnumProperty(items=qm.SOURCE_KINDS, default='OTHER', update=qm.source_kind_changed)
    source_preset: stable_enum("source_preset", qm.source_items)
    mods_dir: bpy.props.StringProperty(subtype='DIR_PATH', update=qm.mods_dir_changed)
    mod_name: bpy.props.StringProperty()
    author: bpy.props.StringProperty()
    version: bpy.props.StringProperty(default="v1.0.0")
    description: bpy.props.StringProperty()
    liltoon_sources: bpy.props.CollectionProperty(type=LilToonSource)
    liltoon_prefab: bpy.props.StringProperty(subtype='FILE_PATH')
    unity_outfits: bpy.props.CollectionProperty(type=LilToonSource)
    unity_meshes: bpy.props.CollectionProperty(type=UnityMeshToggle)
    unity_cull_chains: bpy.props.BoolProperty(default=True)
    matcap_materials: bpy.props.CollectionProperty(type=MatCapMaterial)
    bind_physics: bpy.props.BoolProperty(default=True)
    align_ctc_limits: bpy.props.BoolProperty(default=True, description=_workspace_tip("mhwi.quick.align_ctc_tip"))
    keep_source_limits: bpy.props.BoolProperty(default=False, description=_workspace_tip("mhwi.quick.keep_source_tip"))
    prefer_body_arm: bpy.props.BoolProperty(default=False)
    allow_extended: bpy.props.BoolProperty(default=False, description=_workspace_tip("mhwi.quick.ext_tip"))
    show_physics_help: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    use_blank: bpy.props.BoolProperty(default=True)
    write_modinfo: bpy.props.BoolProperty(default=True)
    make_zip: bpy.props.BoolProperty(default=True)
    last_zip: bpy.props.StringProperty(options={'HIDDEN'})


def _archive_identity(scene):
    """Tie the published ZIP to this scene's current project and target."""
    from pathlib import Path
    ws = scene.mhwi_quick_ws
    settings = scene.mhw_suite_settings
    return [str(Path(qm.mod_folder(ws)).resolve()), ws.mod_name.strip(), ws.version.strip(),
            ws.source_kind, ws.liltoon_prefab, settings.mhwi_rank_tab, _rank_armor(settings),
            settings.mhwi_gender]


def _remember_archive(scene, path):
    """Only called on a committed archive. Never infer the filename from the mod name."""
    import json
    try:
        info = path.stat()
        scene.mhwi_quick_ws.last_zip = json.dumps(
            [str(path), _archive_identity(scene), info.st_size, info.st_mtime_ns])
    except (OSError, RuntimeError, ValueError):
        # Losing access after publication must not turn a completed export into a failure.
        scene.mhwi_quick_ws.last_zip = ""


def _published_zip(scene):
    import json
    from pathlib import Path
    ws = getattr(scene, 'mhwi_quick_ws', None)
    if not ws or not ws.last_zip or not ws.make_zip:
        return None
    try:
        text, identity, size, modified = json.loads(ws.last_zip)
        path = Path(text)
        if (identity != _archive_identity(scene) or path.suffix.lower() != '.zip'
                or path.parent != Path(identity[0]).parent or not path.is_file()):
            return None
        info = path.stat()
        if (info.st_size, info.st_mtime_ns) == (size, modified):
            return path
    except (OSError, ValueError, TypeError, RuntimeError):
        pass
    return None


class MHWI_OT_OpenModFolder(bpy.types.Operator):
    bl_idname = "mhwi.open_mod_folder"
    bl_label = "Open Mod Folder"
    bl_options = {'INTERNAL'}

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.quick.folder_tip")

    @classmethod
    def poll(cls, context):
        return _published_zip(context.scene) is not None or poll_msg.deny(cls, "mhwi.quick.folder_pending")

    def execute(self, context):
        archive = _published_zip(context.scene)
        if not archive:
            self.report({'WARNING'}, T("mhwi.quick.folder_pending"))
            return {'CANCELLED'}
        try:
            return bpy.ops.wm.path_open(filepath=str(archive.parent))
        except (OSError, RuntimeError) as exc:
            self.report({'ERROR'}, T("mhwi.quick.folder_error").format(err=exc))
            return {'CANCELLED'}


class MHWI_OT_FilterAvatarMeshes(bpy.types.Operator):
    """One-shot selection edit. Subsequent manual ticks always win."""
    bl_idname = "mhwi.filter_avatar_meshes"
    bl_label = "Filter Avatar Meshes"
    bl_options = {'UNDO', 'INTERNAL'}

    group: bpy.props.EnumProperty(items=[('CLOTHES', "Clothes", ""), ('HAIR', "Hair", "")],
                                 options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.quick.remove_hair_tip" if properties.group == 'HAIR'
                 else "mhwi.quick.remove_clothes_tip")

    def execute(self, context):
        from ...core.unity import import_ops as imp, workspace, fbx_tree
        from ...core.liltoon.pipeline import LilToonError
        from .avatar_selection import category
        ws = context.scene.mhwi_quick_ws
        if not qm.is_vrchat(ws):
            return {'CANCELLED'}
        try:
            # Model conversion can reuse an imported avatar before stage_status is populated.
            if quick_flow.unity_armature(context, ws) is not None:
                self.report({'WARNING'}, T("mhwi.quick.filter_locked"))
                return {'CANCELLED'}
            sources = imp.sources_of(ws)
            avatar = imp.resolve_avatar(ws, sources)
            if not avatar:
                self.report({'WARNING'}, T("mhwi.quick.filter_select"))
                return {'CANCELLED'}
            shared = set()
            entries = imp.mesh_entries(sources, avatar, imp.outfit_paths(ws), shared_keys=shared)
            base = workspace.key(avatar)
            candidates = {key for key, name, _label, _live, prefab in entries
                          if workspace.key(prefab) == base and category(name) == self.group}
            imp.set_mesh_entries(ws, entries)
        except (LilToonError, OSError, ValueError, RuntimeError, fbx_tree.FbxError) as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        count = 0
        for row in ws.unity_meshes:
            if row.keep and row.key in candidates and row.key not in shared:
                row.keep = False
                count += 1
        text = T("mhwi.quick.filter_done").format(n=count)
        if shared & candidates:
            text += T("mhwi.quick.filter_shared").format(n=len(shared & candidates))
        self.report({'INFO'}, text)
        return {'FINISHED'}


def workspace_missing(context):
    """没填的必填项的文案键；全齐时空列表。"""
    ws = context.scene.mhwi_quick_ws
    out = []
    if not ws.mods_dir.strip():
        out.append("mhws.quick.ws_need_mods_dir")
    if not ws.mod_name.strip():
        out.append("mhws.quick.ws_need_name")
    if not _rank_armor(context.scene.mhw_suite_settings):
        out.append("core.export_prep.select_armor_first")
    return out


def apply_workspace(context):
    """把工作区写进批量导出与生成器的设置；建好 mod 文件夹。返回 Mod Root。"""
    import os
    from .profile import PROFILE as GAME
    scene = context.scene
    ws = scene.mhwi_quick_ws
    root = qm.mod_folder(ws)
    if not root:
        return ""
    os.makedirs(root, exist_ok=True)
    scene[GAME.natives.root_key] = root
    scene.mhwi_mrl3_generator.texture_base_path = qm.texture_base(ws)
    scene.mhw_suite_settings.mhwi_export_mode = 'ARMOR'
    return root


def draw_matcap_note(layout):
    """双 MatCap 方案的说明和着色器下载链接。"""
    from .matcap_materials import SHADER_URL
    box = layout.box()
    box.label(text=T("mhws.quick.section_material"), icon='MATERIAL')
    col = box.column(align=True)
    col.active = False
    col.label(text=T("mhwi.matcap.mode_hint"))
    col.label(text=T("mhwi.matcap.needs_shader"), icon='INFO')
    row = box.row()
    row.alignment = 'RIGHT'
    row.operator("wm.url_open", text=T("mhwi.matcap.get_shader"), icon='URL').url = SHADER_URL


def draw_workspace(layout, context, make_mod=False):
    from .batch_export_ui import _get_armor_label
    ws = context.scene.mhwi_quick_ws
    settings = context.scene.mhw_suite_settings
    qm.draw_source_box(layout, context, ws, PROFILE, make_mod)
    if qm.is_vrchat(ws):
        draw_matcap_note(layout)
    qm.draw_mod_box(layout, ws, PROFILE)

    box = layout.box()
    box.label(text=T("mhws.quick.section_export"), icon='EXPORT')
    box.prop(settings, "mhwi_armor_sets_file", text=T("mhwi.batch_export_ui.preset_group"))
    rank = settings.mhwi_rank_tab
    if rank != 'SP':
        box.row(align=True).prop(settings, "mhwi_gender", text=T("ui.prop.gender"), expand=True)
    box.row(align=True).prop(settings, "mhwi_rank_tab", text=T("ui.prop.rank"), expand=True)
    label = _get_armor_label(context, rank, _rank_armor(settings))
    box.operator("mhwi.pick_armor", text=label or T("core.export_prep.pick_armor_placeholder"),
                 icon='DOWNARROW_HLT').rank = rank
    col = box.column(align=True)
    col.prop(ws, "bind_physics", text=T("mhwi.quick.opt_bind_physics"))
    if qm.is_vrchat(ws):
        from ...core import mhwi_extended
        col.prop(ws, "prefer_body_arm", text=T("mhwi.quick.body_arm"))
        col.prop(ws, "align_ctc_limits", text=T("mhwi.quick.align_ctc_limits"))
        col.prop(ws, "keep_source_limits", text=T("mhwi.quick.keep_source_limits"))
        from ...core.standard_ops import mhwi_unlock_prefs
        prefs = mhwi_unlock_prefs(context)
        unlocked = bool(getattr(prefs, "mhwi_physics_unlocked", False))
        col.prop(prefs, "mhwi_physics_unlocked", text=T("mhwi.quick.part_label"))
        col.prop(ws, "allow_extended", text=T("mhwi.quick.ext_label"))
        col.prop(ws, "show_physics_help", text=T("mhwi.quick.choice_help"),
                 icon='TRIA_DOWN' if ws.show_physics_help else 'TRIA_RIGHT', emboss=False)
        if ws.show_physics_help:
            info = col.box().column(align=True)
            for key in ("choice_default", "choice_part", "choice_extended", "choice_both", "choice_mix", "choice_old"):
                info.label(text=T("mhwi.quick." + key))
        if unlocked:
            col.label(text=T("mhwi.quick.part_needed"), icon='INFO')
        if ws.allow_extended:
            row = col.row(align=True)
            row.label(text=T("mhwi.quick.ext_needed"), icon='INFO')
            row.operator("wm.url_open", text="", icon='URL').url = mhwi_extended.URL
            col.label(text=T("mhwi.quick.ground_hint"), icon='INFO')
            col.label(text=T("mhwi.quick.restart_hint"), icon='INFO')
        if unlocked or ws.allow_extended:
            col.label(text=T("mhwi.quick.manual_install"), icon='INFO')
    col.prop(ws, "use_blank", text=T("ui.prop.use_blank_export"))
    col.prop(ws, "write_modinfo", text=T("mhws.quick.ws_write_modinfo"))
    col.prop(ws, "make_zip", text=T("mhws.quick.ws_make_zip"))
    hint = box.row()
    hint.active = False
    hint.label(text=T("mhwi.quick.ws_derived").format(tex=qm.texture_base(ws)))


def _materials_signature(ws, mesh_col, pairs=None, previous=None):
    from . import matcap_materials
    return matcap_materials.signature(ws, part_collections(mesh_col).values(), qm.mod_folder(ws),
                                      qm.texture_base(ws), pairs, previous)


def materials_made(ws, mesh_col, repair=None):
    """材质和贴图都还在，且工作区没改过。"""
    import json
    import os
    from . import matcap_materials
    target = mesh_col.get("mt_mhwi_material_collection")
    col = bpy.data.collections.get(target or mesh_col.name.replace(".mod3", ".mrl3"))
    saved = mesh_col.get(KEY_MATERIALS)
    if col is None or not saved:
        return False
    try:
        previous = json.loads(saved)
        if not isinstance(previous, dict) or previous.get("schema") != 2:
            return False
        if saved != _materials_signature(ws, mesh_col, previous=previous):
            return False
        # A loose source directory can gain the missing texture without any
        # change to its .mat. Keep hand edits until an explicit regeneration.
        fallback = mesh_col.get("mt_mhwi_matcap_fallback", "")
        if fallback:
            from ...core.liltoon import pipeline
            from ...core.liltoon.ops import source_paths
            try:
                sources = pipeline.open_sources(source_paths(ws))
            except pipeline.LilToonError:
                return False
            if any(g in sources.guids or g in sources.guids.conflicts for g in fallback.split("|")):
                return False
    except (KeyError, TypeError, ValueError, OSError):
        return False
    required = set(previous["names"].values())
    have = matcap_materials.material_names(col)
    if not required or any(have.count(n) > 1 for n in required):
        return False
    paths = mesh_col.get(KEY_TEXTURES, "").split("|")
    if not paths[0] or not all(os.path.isfile(p) and os.path.getsize(p) > 0 for p in paths):
        return False
    missing = required.difference(have)
    if repair is not None:
        repair.update(missing)
    return not missing


# ── 导出绑定 ──────────────────────────────────────────────────────────────────

def _armature_in(col):
    return next((o for o in col.all_objects if o.type == 'ARMATURE'), None)


def part_collections(mesh_col):
    """{部位: mod3 集合}：本体进 body，拆分物理骨做出来的集合按名字后缀进各自的部位。"""
    from ...core.mhwi_physics_budget import SLOTS
    out = {"body": mesh_col}
    base = mesh_col.name[:-5] if mesh_col.name.endswith(".mod3") else mesh_col.name
    for slot in SLOTS:
        col = bpy.data.collections.get(f"{base}_{slot}.mod3")
        if slot != "body" and col is not None and _armature_in(col) is not None:
            out[slot] = col
    return out


def mrl3_collection(mesh_col):
    """生成器给这个模型建的 mrl3 集合，没有时取场景里唯一的一个。"""
    target = mesh_col.get("mt_mhwi_material_collection")
    col = bpy.data.collections.get(target or mesh_col.name.replace(".mod3", ".mrl3"))
    if col is not None and col != mesh_col:
        return col
    return qm.single_collection("MHW_MRL3_COLLECTION")


def ctc_bound(arm):
    """节点约束到 *arm* 的全部 ctc 集合。"""
    # 标题对象直接在 ctc 集合里；create_ctc_collection 还会在外面套一层同名父集合
    return [c for c in bpy.data.collections
            if any("MHW_CTC_HEADER" in (o.get("~TYPE"), o.get("TYPE")) for o in c.objects)
            and any(getattr(con, "target", None) == arm
                    for o in c.all_objects for con in o.constraints)]


def ctc_collection(arm):
    """节点约束到 *arm* 的 ctc 集合；没有或不止一个时 None。"""
    cols = ctc_bound(arm)
    return cols[0] if len(cols) == 1 else None


def unnumbered_bones(arms):
    """还没改成游戏编号的骨名。"""
    import re
    return [b.name for arm in arms for b in arm.data.bones
            if not re.fullmatch(r"MhBone_[0-9]{3}", b.name) or int(b.name[-3:]) > 511]


def _check_ctc_owner(arm, col):
    """Identical bone names on different slots must not cross-bind."""
    for ob in col.all_objects:
        kind = ob.get("~TYPE") or ob.get("TYPE")
        con = ob.constraints.get("BoneName")
        if kind == "MHW_CTC_NODE" or con is not None:
            if not con or con.target != arm or con.subtarget not in arm.data.bones:
                raise ValueError(T("mhwi.quick.wrong_ctc_target").format(
                    name=ob.name, arm=arm.name))


def delete_loose(meshes):
    """删掉不属于任何面的顶点；MHW Model Editor 遇到它们会拒绝导出整个部位。"""
    import bmesh
    for ob in meshes:
        used = {v for p in ob.data.polygons for v in p.vertices}
        if len(used) == len(ob.data.vertices):
            continue
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
        bm.to_mesh(ob.data)
        bm.free()


def bind_parts(context, armor_entry, mesh_col):
    """把各部位绑到批量导出；其余部位按工作区写空模。返回没有 mrl3 时为 False。"""
    from .batch_export import MHWI_PARTS, set_binding, set_blank
    scene = context.scene
    ws = scene.mhwi_quick_ws
    model_id = armor_entry["id"]
    parts = part_collections(mesh_col)
    mrl3 = mrl3_collection(mesh_col)
    for part, _name, _i in MHWI_PARTS:
        col = parts.get(part)
        if col is None:
            for ft in ("mod3", "mrl3", "ctc"):
                set_binding(scene, model_id, part, ft, "")
            set_blank(scene, model_id, part, ws.use_blank)
            continue
        ctc = ctc_collection(_armature_in(col)) if ws.bind_physics else None
        set_blank(scene, model_id, part, False)
        set_binding(scene, model_id, part, "mod3", col.name)
        set_binding(scene, model_id, part, "mrl3", mrl3.name if mrl3 else "")
        set_binding(scene, model_id, part, "ctc", ctc.name if ctc else "")
    return mrl3 is not None


# ── 操作符 ────────────────────────────────────────────────────────────────────

class MHWI_OT_QuickTpose(bpy.types.Operator):
    bl_idname = "mhwi.quick_tpose"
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


class MHWI_OT_QuickConvert(bpy.types.Operator):
    bl_idname = "mhwi.quick_convert"
    bl_label = "One-Click Convert World Model"
    bl_options = {'REGISTER', 'UNDO'}

    ground_to_mesh: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    keep_twist: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    optimize_skeleton: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})
    merge_selected: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    graft: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    drop_helpers: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    add_end: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    # ctc 的链不能分叉
    resolve_forks: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    decimate: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    merge_orphans: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    rebind: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    fix_roots: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    optimize_aux: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})
    hide_source: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
    pose_check: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.quick.convert_desc")

    @classmethod
    def poll(cls, context):
        return qm.tpose_poll(cls, context)

    def invoke(self, context, event):
        return qm.invoke_convert(self, context, PROFILE, "mhwi.quick.convert_title")

    def draw(self, context):
        qm.draw_convert(self, context, PROFILE)

    def execute(self, context):
        return qm.run_convert(self, context, PROFILE)


class MHWI_OT_QuickWorkspace(bpy.types.Operator):
    bl_idname = "mhwi.quick_workspace"
    bl_label = "Set Up Mod Workspace"
    bl_options = {'REGISTER', 'UNDO'}

    #: 从「生成材质」「导出」跳过来时：填齐后接着做那一步
    then_export: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    then_materials: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("re4.quick.ws_desc")

    def invoke(self, context, event):
        ws = context.scene.mhwi_quick_ws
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
            return bpy.ops.mhwi.quick_materials('INVOKE_DEFAULT')
        if self.then_export:
            return bpy.ops.mhwi.quick_export('EXEC_DEFAULT')
        return {'FINISHED'}


def _pair_poll(cls, context):
    src, _ref = qm.find_pair(context)
    if src is None:
        cls.poll_message_set(T("mhwi.quick.no_pair"))
        return False
    return True


class MHWI_OT_QuickMaterials(bpy.types.Operator):
    """打开 MRL3 生成器，集合与贴图路径已经填好。"""
    bl_idname = "mhwi.quick_materials"
    bl_label = "Generate Materials"
    bl_options = {'REGISTER', 'UNDO'}
    confirm_regeneration: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.quick.materials_desc")

    @classmethod
    def poll(cls, context):
        return _pair_poll(cls, context)

    def invoke(self, context, event):
        if workspace_missing(context):
            return bpy.ops.mhwi.quick_workspace('INVOKE_DEFAULT', then_materials=True)
        if qm.is_vrchat(context.scene.mhwi_quick_ws):
            return self._list(context)
        if 'FINISHED' not in self.execute(context):
            return {'CANCELLED'}
        return bpy.ops.mhwi.mrl3_generator_dialog('INVOKE_DEFAULT')

    def execute(self, context):
        _src, _ref, mesh_col = qm.converted_pair(self, context, PROFILE)
        if mesh_col is None or not apply_workspace(context):
            return {'CANCELLED'}
        context.scene.mhwi_mrl3_generator.mesh_collection = mesh_col
        if qm.is_vrchat(context.scene.mhwi_quick_ws):
            return self._matcap(context, mesh_col)
        return {'FINISHED'}

    def _pairs(self, context, mesh_col):
        """matcap_materials.paired 的结果；素材有问题时报告并返回 None。"""
        from ...core.liltoon.ops import source_paths
        from ...core.liltoon.pipeline import LilToonError
        from . import matcap_materials
        ws = context.scene.mhwi_quick_ws
        try:
            if not source_paths(ws):
                raise LilToonError(T("core.liltoon.no_sources"))
            return matcap_materials.paired(
                part_collections(mesh_col).values(), source_paths(ws),
                [ws.liltoon_prefab] + [o.path for o in ws.unity_outfits])
        except (LilToonError, OSError) as e:
            self.report({'ERROR'}, T("core.liltoon.failed").format(msg=e))
            return None

    def _list(self, context):
        """列出配到 lilToon 的材质，类别按名字预选；用户改过的保留。"""
        from . import matcap_materials
        _src, _ref, mesh_col = qm.converted_pair(self, context, PROFILE)
        found = self._pairs(context, mesh_col) if mesh_col is not None else None
        if found is None:
            return {'CANCELLED'}
        rows = context.scene.mhwi_quick_ws.matcap_materials
        kept = {r.name: r.kind for r in rows}
        _, roles = matcap_materials.bindings(part_collections(mesh_col).values())
        rows.clear()
        for name in sorted(found[0]):
            row = rows.add()
            row.name = name
            row.kind = kept.get(name) or roles[name]
        self.confirm_regeneration = True
        return context.window_manager.invoke_props_dialog(self, width=480, title=T("mhwi.matcap.title"))

    def draw(self, context):
        draw_matcap_note(self.layout)
        self.layout.label(text=T("mhwi.matcap.overwrite_note"), icon='INFO')
        box = self.layout.box()
        box.label(text=T("mhwi.matcap.kinds"), icon='PRESET')
        col = box.column(align=True)
        for item in context.scene.mhwi_quick_ws.matcap_materials:
            split = col.split(factor=0.5)
            split.label(text=item.name)
            row = split.row(align=True)
            for kind, key in (('Cloth', "mhwi.matcap.cloth"), ('Skin', "mhwi.matcap.skin"),
                              ('Hair', "mhwi.matcap.hair")):
                row.prop_enum(item, "kind", kind, text=T(key))

    def _matcap(self, context, mesh_col):
        import os
        from ...core.liltoon.pipeline import LilToonError
        from .mrl3_generator import MHWI_OT_Mrl3GenProcess
        from . import matcap_materials
        ws = context.scene.mhwi_quick_ws
        target = context.scene.mhwi_mrl3_generator.mrl3_collection_name.strip()
        current = bpy.data.collections.get(target or mesh_col.name.replace(".mod3", ".mrl3"))
        repair = set()
        if not self.confirm_regeneration and (mesh_col.get(KEY_MATERIALS) or
                (current is not None and matcap_materials.material_names(current))):
            if current and current.name == mesh_col.get("mt_mhwi_material_collection"):
                if materials_made(ws, mesh_col, repair):
                    return {'FINISHED'}
            if not repair:
                self.report({'ERROR'}, T("mhwi.matcap.refresh_required"))
                return {'CANCELLED'}
        found = self._pairs(context, mesh_col)
        if found is None:
            return {'CANCELLED'}
        pairs, names, rep, src = found

        def note(level, key, items):
            if items:
                shown = ", ".join(sorted(items)[:6]) + (" …" if len(items) > 6 else "")
                self.report({level}, T(key).format(n=len(items), names=shown))
        try:
            unresolved = [item for mat in pairs.values()
                          for item in src.missing_by_mat.get(os.path.normcase(mat["asset"]), ())]
            if not pairs:
                raise LilToonError(T("mhwi.matcap.no_pairs"))
            col = MHWI_OT_Mrl3GenProcess._get_or_create_mrl3_collection(
                None, context, mesh_col, context.scene.mhwi_mrl3_generator)
            _, roles = matcap_materials.bindings(part_collections(mesh_col).values())
            roles.update({r.name: r.kind for r in ws.matcap_materials})
            from . import quick_output
            generate = pairs
            retained, fallbacks = [], set()
            if repair:
                # Only restore missing records from exactly the same source and settings.
                if _materials_signature(ws, mesh_col, pairs=pairs) != mesh_col.get(KEY_MATERIALS):
                    raise LilToonError(T("mhwi.matcap.refresh_required"))
                generate = {key: value for key, value in pairs.items() if names[key] in repair}
                retained = mesh_col[KEY_TEXTURES].split("|")
                fallbacks.update(filter(None, mesh_col.get("mt_mhwi_matcap_fallback", "").split("|")))
            mesh_col[KEY_MATERIALS] = ""
            mesh_col[KEY_TEXTURES] = ""
            folder = quick_output.material_folder(qm.mod_folder(ws), (mesh_col, KEY_MATERIALS, KEY_TEXTURES))
            made = matcap_materials.generate(context, generate, names, roles, col, folder, qm.texture_base(ws), src)
            if repair:
                quick_output.retain_textures(retained)
        except (LilToonError, OSError) as e:
            self.report({'ERROR'}, T("core.liltoon.failed").format(msg=e))
            return {'CANCELLED'}
        have = matcap_materials.material_names(col)
        missing = [n for n in set(names.values()) if have.count(n) != 1]
        if made["materials"] and not made["failed"] and not missing and len(pairs) == len(names):
            mesh_col["mt_mhwi_material_collection"] = col.name
            mesh_col["mt_mhwi_matcap_fallback"] = "|".join(sorted(fallbacks | made["fallback"]))
            mesh_col[KEY_MATERIALS] = _materials_signature(ws, mesh_col, pairs=pairs)
            mesh_col[KEY_TEXTURES] = "|".join(dict.fromkeys(retained + quick_output.texture_paths(made["textures"])))
        if unresolved:
            self.report({'WARNING'}, T("core.liltoon.unresolved").format(n=len(unresolved)))
        note('WARNING', "mhwi.matcap.solid_fallback", made["solid"])
        note('WARNING', "mhwi.matcap.required", made["required"])
        note('WARNING', "core.liltoon.ambiguous", list(rep["ambiguous"]))
        note('WARNING', "mhwi.matcap.unpaired", rep["unmatched"] + rep["not_liltoon"])
        note('WARNING', "mhwi.matcap.failed", made["failed"])
        note('INFO', "core.liltoon.not_converted", made["lacking"])
        if not self.confirm_regeneration and (missing or made["failed"]):
            self.report({'ERROR'}, T("mhwi.matcap.incomplete"))
            return {'CANCELLED'}
        self.report({'INFO'}, T("mhwi.matcap.done").format(
            n=len(made["materials"]), tex=len(made["textures"]), col=col.name))
        return {'FINISHED'} if made["materials"] else {'CANCELLED'}


def _ctc_tasks(plan, parts):
    """Return existing armatures to keep and names of parts that still need CTC."""
    from ...core.unity import physics_ctc
    if any(arm is None for arm, _ in parts):
        raise ValueError(T("mhwi.quick.no_plan"))
    assigned, missing = physics_ctc.assign_paths(plan, parts)
    if missing:
        raise ValueError(T("mhwi.quick.physics_missing").format(
            n=len(missing), names=", ".join(missing[:8])))
    owners, keep, pending = {}, [], []
    for part in assigned:
        bound = ctc_bound(part.arm)
        if len(bound) > 1 or (bound and bound[0] in owners):
            raise ValueError(T("mhwi.quick.ctc_conflict").format(name=part.arm.name))
        if bound:
            owners[bound[0]] = part.arm
            keep.append(part.arm)
        elif part.chains:
            pending.append(part.stem)
    return keep, pending


class MHWI_OT_QuickPhysics(bpy.types.Operator):
    bl_idname = "mhwi.quick_physics"
    bl_label = "Create Chains from PhysBones"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.quick.physics_desc")

    @classmethod
    def poll(cls, context):
        return (poll_msg.addon(cls, 'mhw_ctc', 'create_ctc_collection', "MHW Model Editor")
                and _pair_poll(cls, context))

    def execute(self, context):
        from ...core.unity import physics_ctc
        src, ref, mesh_col = qm.converted_pair(self, context, PROFILE)
        if src is None:
            return {'CANCELLED'}
        if not physics_ctc.has_plan(ref):
            self.report({'ERROR'}, T("mhwi.quick.no_plan"))
            return {'CANCELLED'}
        parts = [(_armature_in(col), col.name[:-5] if col.name.endswith(".mod3") else col.name)
                 for col in part_collections(mesh_col).values()]
        try:
            from ...core.unity import physics
            plan = physics.Plan.load(ref[physics.KEY_PLAN])
            keep, pending = _ctc_tasks(plan, parts)
            from . import ctc_tips
            ctc_tips.validate(plan, parts)
            if not self._numbered(arm for arm, _stem in parts):
                return {'CANCELLED'}
            if keep and not pending:
                self.report({'WARNING'}, T("mhwi.quick.physics_exists").format(
                    names=", ".join(arm.name for arm in keep)))
                return {'CANCELLED'}
            qm.restore_rest(ref)
            ws = context.scene.mhwi_quick_ws
            rep = physics_ctc.build(context, src, ref, parts, SOLE_OFFSET_Z, preserve=keep,
                                    align_limits=ws.align_ctc_limits, keep_source_limits=ws.keep_source_limits)
        except (ValueError, KeyError, RuntimeError) as e:
            self.report({'ERROR'}, T("core.quick_chain_ops.unity_failed").format(err=e))
            return {'CANCELLED'}
        finally:
            qm.select_only(context, (ref,), ref)
        return self._report(rep)

    def _numbered(self, arms):
        bad = unnumbered_bones(arms)
        if bad:
            self.report({'ERROR'}, T("mhwi.quick.split_first").format(
                n=len(bad), button=T("ui.main_panel.btn_split_physics_bones")))
        return not bad

    def _report(self, rep):
        def warn(key, items, n=8):
            if items:
                self.report({'WARNING'}, T(key).format(n=len(items), names=", ".join(items[:n])))
        warn("core.quick_chain_ops.unity_plan_notes", rep["notes"], 4)
        warn("core.quick_chain_ops.unity_missing_roots", rep["missing_roots"])
        warn("mhwi.quick.physics_missing", rep["missing"])
        warn("core.quick_chain_ops.unity_collider_failed", rep["collider_failed"])
        warn("core.quick_chain_ops.unity_inside", rep["inside_skipped"])
        warn("mhwi.quick.physics_planes", rep["planes_skipped"])
        warn("core.quick_chain_ops.unity_contacts", rep["contacts"])
        if rep["shrunk"] or rep["freed"]:
            self.report({'INFO'}, T("mhwi.quick.physics_cleared").format(shrunk=rep["shrunk"], freed=rep["freed"]))
        if not rep["chains"]:
            self.report({'WARNING'}, T("core.quick_chain_ops.unity_none"))
            return {'CANCELLED'}
        self.report({'INFO'}, T("mhwi.quick.physics_done").format(
            chains=rep["chains"], nodes=rep["nodes"], colliders=rep["colliders"], limits=rep["limits"],
            cols=", ".join(rep["collections"])))
        return {'FINISHED'}


class MHWI_OT_QuickExport(bpy.types.Operator):
    bl_idname = "mhwi.quick_export"
    bl_label = "Export"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhwi.quick.export_desc")

    @classmethod
    def poll(cls, context):
        return _pair_poll(cls, context)

    def invoke(self, context, event):
        if workspace_missing(context):
            return bpy.ops.mhwi.quick_workspace('INVOKE_DEFAULT', then_export=True)
        return self.execute(context)

    def execute(self, context):
        from .batch_export import MHWI_PARTS, _load_armor_sets, get_armor_entry
        scene = context.scene
        settings = scene.mhw_suite_settings
        ws = scene.mhwi_quick_ws
        ws.last_zip = ""
        src, ref, mesh_col = qm.converted_pair(self, context, PROFILE)
        if src is None:
            return {'CANCELLED'}
        missing = workspace_missing(context)
        if missing:
            for key in missing:
                self.report({'WARNING'}, T(key))
            return {'CANCELLED'}
        entry = get_armor_entry(_load_armor_sets(settings.mhwi_armor_sets_file), _rank_armor(settings))
        if not entry:
            self.report({'ERROR'}, T("mhwi.batch_export.armor_not_found").format(id=_rank_armor(settings)))
            return {'CANCELLED'}
        parts = part_collections(mesh_col)
        # 还没改成游戏编号的物理骨导不出去（编辑器只认 MhBone_ 名字）
        bad = unnumbered_bones(_armature_in(col) for col in parts.values())
        if bad:
            self.report({'ERROR'}, T("mhwi.quick.split_first").format(
                n=len(bad), button=T("ui.main_panel.btn_split_physics_bones")))
            return {'CANCELLED'}
        # 这套装备没有的部位导不出去：不能悄悄丢掉那部分模型
        mask = entry.get("mask", "11111").ljust(5, '0')
        lacking = [T(name) for part, name, i in MHWI_PARTS if part in parts and mask[i] != '1']
        if lacking:
            self.report({'ERROR'}, T("mhwi.quick.armor_lacks_part").format(parts=", ".join(lacking)))
            return {'CANCELLED'}
        from ...core import export_filter
        from ...core.unity import physics
        from . import quick_output, extended_export
        try:
            if ws.bind_physics:
                owners = set()
                for col in parts.values():
                    bound = ctc_bound(_armature_in(col))
                    if len(bound) > 1 or (bound and bound[0].name in owners):
                        raise ValueError(T("mhwi.quick.ctc_conflict").format(name=col.name))
                    for c in bound:
                        _check_ctc_owner(_armature_in(col), c)
                    owners.update(c.name for c in bound)
                if physics.KEY_PLAN in ref:
                    plan = physics.Plan.load(ref[physics.KEY_PLAN])
                    if plan.paths:
                        from . import ctc_tips
                        rigs = [(_armature_in(c), c.name) for c in parts.values()]
                        _, missing = _ctc_tasks(plan, rigs)
                        ctc_tips.validate(plan, rigs)
                        if missing:
                            raise ValueError(T("mhwi.quick.ctc_missing").format(names=", ".join(missing)))
            wide = [slot for slot, c in parts.items() if extended_export.is_extended(c)]
            if wide and (not ws.allow_extended or not ws.bind_physics or
                         (settings.mhwi_rank_tab != 'SP' and settings.mhwi_gender == 'BOTH')):
                raise ValueError(T("mhwi.quick.wide_settings"))
            root = apply_workspace(context)
            qm.restore_rest(ref)
            with quick_output.session(root) as output:
                with quick_output.bindings(scene, entry, output):
                    if not bind_parts(context, entry, mesh_col):
                        raise ValueError(T("mhwi.quick.require_materials"))
                    qm.select_only(context, (ref,), ref)
                    export_filter.last_failures = None
                    result = bpy.ops.mhwi.batch_export('EXEC_DEFAULT')
                    if export_filter.last_failures:
                        raise ValueError(T("core.unity_flow.export_failed").format(n=export_filter.last_failures))
                    if 'FINISHED' not in result or export_filter.last_failures is None:
                        return {'CANCELLED'}
                    quick_output.verify_parts(scene, entry, parts, output)
                paths = list(filter(None, mesh_col.get(KEY_TEXTURES, "").split("|")))
                if output.fresh_textures and not mesh_col.get(KEY_MATERIALS):
                    raise ValueError(T("mhwi.matcap.incomplete"))
                if not paths and not output.fresh_textures:
                    folder = output.root / "nativePC" / qm.texture_base(ws)
                    paths = [str(f) for f in folder.rglob("*.tex")]
                    self.report({'WARNING'}, T("mhwi.quick.custom_tex").format(path=folder))
                output.textures(paths)
                if ws.write_modinfo:
                    qm.write_modinfo(ws, str(output.stage))
                output.write_physics_note()
                requirements = output.requirements(output.extended_slots, bool(mesh_col.get(KEY_MATERIALS)))
                archive = qm.make_zip(ws, str(output.stage), PROFILE.zip_prefix) if ws.make_zip else None
                published = output.commit(archive)
        except Exception as exc:
            self.report({'ERROR'}, T("mhwi.quick.publish_error").format(err=extended_export.message(exc)))
            return {'CANCELLED'}
        self.report({'INFO'}, T("mhws.quick.export_done").format(root=root))
        if published:
            _remember_archive(scene, published)
            self.report({'INFO'}, T("mhws.quick.zip_done").format(path=published))
        if output.extended_slots or output.part_slots:
            self.report({'INFO'}, T("mhwi.quick.note_written"))
        if requirements:
            self.report({'INFO'}, T("mhwi.quick.requirements").format(names=", ".join(requirements)))
        return {'FINISHED'}


class MHWI_OT_MakeMod(quick_flow.MakeModStep, bpy.types.Operator):
    """直出 Mod：导入、T-pose、转换、材质、拆分物理骨、物理、形态键、导出；做过的步骤跳过。"""
    bl_idname = "mhwi.make_mod"
    DESC = "mhwi.quick.make_desc"

    def execute(self, context):
        context.scene.mhwi_quick_ws.last_zip = ""
        return super().execute(context)

    @classmethod
    def poll(cls, context):
        return poll_msg.addon(cls, 'mhw_ctc', 'create_ctc_collection', "MHW Model Editor")

    def make(self, context, game):
        from . import quick_output
        root = qm.mod_folder(context.scene.mhwi_quick_ws)
        try:
            with quick_output.session(root):
                return self._make_staged(context, game)
        except (ValueError, OSError) as exc:
            self.report({'ERROR'}, T("mhwi.quick.publish_error").format(err=exc))
            return False

    def _make_staged(self, context, game):
        ws = context.scene.mhwi_quick_ws
        wm = context.window_manager
        if not qm.is_vrchat(ws):
            self.report({'ERROR'}, T("mhwi.quick.make_vrchat_only"))
            return False
        # 追加服装还不支持 MHWI：物理骨拆分改名后，新服装接不回去
        try:
            src = quick_flow.unity_armature(context, ws)
            record = quick_flow.import_ops.read_source(src) if src is not None else None
            if record and quick_flow.workspace.additions(record, ws):
                raise ValueError(T("core.unity_flow.different_prefab"))
        except ValueError as e:
            self.report({'ERROR'}, T("core.unity_flow.stopped").format(stage=T("core.unity_flow.import"), err=e))
            return False
        ref = quick_flow.run_model(self, context, game, model_only=True)
        if not ref:
            return False
        mesh_col = qm.mesh_collection_of(ref)
        wm.progress_update(1)

        # 材质要在拆分之前做，这时全部材质还在一个集合里
        if not materials_made(ws, mesh_col):
            qm.select_only(context, (ref,), ref)
            if not quick_flow._call(self, "materials", bpy.ops.mhwi.quick_materials, 'EXEC_DEFAULT'):
                return False
            if not mesh_col.get(KEY_MATERIALS):
                self.report({'ERROR'}, T("mhwi.matcap.incomplete"))
                return False
        wm.progress_update(2)

        from . import extended_export
        parts = part_collections(mesh_col)
        requested = 'body_arm' if ws.prefer_body_arm else 'auto'
        previous = ref.get("mt_mhwi_split_mode")
        if (previous and previous != requested) or (not previous and ws.prefer_body_arm and len(parts) > 1):
            self.report({'ERROR'}, T("mhwi.quick.reconvert"))
            return False
        if unnumbered_bones([ref]) or (ws.prefer_body_arm and not previous):
            if len(parts) > 1 or any(ctc_bound(ref)) or ref.get(extended_export.KEY):
                self.report({'ERROR'}, T("mhwi.quick.reconvert"))
                return False
            qm.select_only(context, (ref,), ref)
            if not quick_flow._call(self, "split", bpy.ops.mhwi.split_physics_bones, 'EXEC_DEFAULT',
                                    prefer_body_arm=ws.prefer_body_arm, extended=ws.allow_extended):
                return False
            ref["mt_mhwi_split_mode"] = requested
        if ws.bind_physics and not self._physics(context, ref, mesh_col):
            return False
        delete_loose(o for col in part_collections(mesh_col).values() for o in col.all_objects if o.type == 'MESH')
        return self.export(context, game, ref)

    def _physics(self, context, ref, mesh_col):
        from ...core.unity import physics
        plan = physics.Plan.load(ref[physics.KEY_PLAN]) if physics.KEY_PLAN in ref else None
        if plan is None or not plan.paths:
            self.report({'INFO'}, T("core.unity_flow.no_physics"))
            return True
        parts = [(_armature_in(col), col.name) for col in part_collections(mesh_col).values()]
        try:
            _keep, pending = _ctc_tasks(plan, parts)
        except ValueError as exc:
            self.report({'ERROR'}, str(exc))
            return False
        if not pending:
            return True
        qm.select_only(context, (ref,), ref)
        return quick_flow._call(self, "chains", bpy.ops.mhwi.quick_physics)


classes = [MatCapMaterial, MhwiQuickWorkspace, MHWI_OT_FilterAvatarMeshes, MHWI_OT_QuickWorkspace, MHWI_OT_QuickTpose, MHWI_OT_QuickConvert, MHWI_OT_QuickPhysics,
           MHWI_OT_QuickMaterials, MHWI_OT_QuickExport, MHWI_OT_OpenModFolder, MHWI_OT_MakeMod]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.mhwi_quick_ws = bpy.props.PointerProperty(type=MhwiQuickWorkspace)


def unregister():
    del bpy.types.Scene.mhwi_quick_ws
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
