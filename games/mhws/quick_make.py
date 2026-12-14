"""快速制作：MMD / VRChat 模型转荒野猎人网格的分步流程。

``mhws.preprocess_model``（一键导入并对齐）做到对齐骨骼为止；这里补上后半段，
对应 REE-Modding-Skill ``mesh-skill/01-skeleton-port.md`` 第一节的第 8–13 步：
刷新骨骼颜色、合并辅助骨与表情骨、移植物理骨、重命名顶点组、改绑到荒野骨架、
根级骨检查、游戏站姿检查。每一步都是转换弹窗里的一个勾选项，默认值照 skill。

源骨架和参考骨架在导入对齐时配成一对（ID 指针存在两边的自定义属性上），后面
的按钮从任一具骨架都能找到另一具，不用再按「先选来源、后选目标」的顺序选两具。
"""

import json

import bpy
from mathutils import Matrix, Vector

from ...core.i18n import T
from ...core import pose_bake, weight_utils

#: 源骨架 -> 参考骨架、参考骨架 -> 源骨架，ID 指针
_KEY_REF = "mt_quick_ref"
_KEY_SRC = "mt_quick_src"
#: 导入对齐时选的扭转骨槽位；对齐与改名必须用同一个值
_KEY_TWIST = "mt_quick_keep_twist"
#: 转换完成的标记（在参考骨架上）；源骨架此时已隐藏，不能再转一次
_KEY_DONE = "mt_quick_converted"

_ROOT_BONE = "root"


# ── 配对 ──────────────────────────────────────────────────────────────────────

def link_pair(src, ref, *, keep_twist):
    src[_KEY_REF] = ref
    src[_KEY_TWIST] = bool(keep_twist)
    ref[_KEY_SRC] = src


def _armature(obj):
    return obj if isinstance(obj, bpy.types.Object) and obj.type == 'ARMATURE' else None


def _obj_prop(obj, key):
    """自定义属性里的物体指针；属性缺失或物体已删除时为 None。"""
    try:
        return obj.get(key)
    except (ReferenceError, TypeError):
        return None


def find_pair(context):
    """(源骨架, 参考骨架)，找不到时 (None, None)。

    先看活动骨架上记下的配对；没有配对时退回 skill 的选择约定：选中两具骨架，
    活动的是荒野骨架。"""
    active = _armature(context.active_object)
    if active is None and context.active_object is not None:
        # 活动的是挂在骨架下的网格
        active = _armature(context.active_object.parent)
    if active is not None:
        ref = _armature(_obj_prop(active, _KEY_REF))
        if ref is not None:
            return active, ref
        src = _armature(_obj_prop(active, _KEY_SRC))
        if src is not None:
            return src, active
    arms = [o for o in context.selected_objects if o.type == 'ARMATURE']
    if active is not None and len(arms) == 2 and active in arms:
        other = arms[0] if arms[1] == active else arms[1]
        return other, active
    return None, None


def _keep_twist(src, settings):
    v = src.get(_KEY_TWIST)
    return (not settings.ignore_aux_bones) if v is None else bool(v)


def set_presets(context, src, ref):
    """把面板上的来源 / 目标预设与扭转骨槽位设成这一对的。失败返回错误文案键。"""
    from .operators import _detect_source_preset, _detect_mhws_y_preset
    settings = context.scene.mhw_suite_settings
    x = _detect_source_preset(src)
    if x is None:
        return "mhws.operators.mmd_vrchat_only"
    y = _detect_mhws_y_preset(ref)
    if y is None:
        return "mhws.operators.no_wilds_preset_detected"
    settings.import_preset_enum = x
    settings.pose_import_preset_enum = x
    settings.target_preset_enum = y
    settings.ignore_aux_bones = not _keep_twist(src, settings)
    return None


def _select_only(context, objs, active):
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    context.view_layer.objects.active = active


# ── 导入对齐用到的两步 ────────────────────────────────────────────────────────

def drop_to_ground(context, arm):
    """骨架连同网格平移，使网格最低点落在 Z=0。返回移动的距离（米）。"""
    depsgraph = context.evaluated_depsgraph_get()
    lowest = None
    for mesh in pose_bake.attached_meshes(arm):
        ev = mesh.evaluated_get(depsgraph)
        mw = ev.matrix_world
        for corner in ev.bound_box:
            z = (mw @ Vector(corner)).z
            lowest = z if lowest is None else min(lowest, z)
    if lowest is None or abs(lowest) < 1e-6:
        return 0.0
    mw = arm.matrix_world.copy()
    mw.translation.z -= lowest
    arm.matrix_world = mw
    context.view_layer.update()
    return -lowest


def align_pair(context, src, ref, *, optimize=True):
    """荒野骨架的基础骨对齐到源骨架，再按 skill 摆膝、脚、Hip/Spine_0。"""
    _select_only(context, (src, ref), ref)
    bpy.ops.modder.universal_snap()
    if optimize:
        _select_only(context, (ref,), ref)
        bpy.ops.mhws.optimize_skeleton()


# ── 转换的各步 ────────────────────────────────────────────────────────────────

def selected_bone_names(arm):
    """骨架上选中的骨骼名（物体模式下也能读）。"""
    out = []
    for pb in arm.pose.bones:
        sel = getattr(pb, "select", None)     # 5.0 起选择状态在姿态骨上
        if sel is None:
            sel = pb.bone.select
        if sel:
            out.append(pb.name)
    return out


def backup_weighted_meshes(context, src, bone_names):
    """带 *bone_names* 权重的网格连同一具骨架副本放进排除的集合，留作之后做表情
    形态键的底子。副本绑在副本骨架上，不参与后面的剔除辅助骨与改名。"""
    names = set(bone_names)
    meshes = [m for m in pose_bake.attached_meshes(src)
              if any(vg.name in names for vg in m.vertex_groups)]
    if not meshes:
        return None
    col = bpy.data.collections.new(f"{src.name}_WeightBackup")
    context.scene.collection.children.link(col)
    arm_c = src.copy()
    arm_c.data = src.data.copy()
    col.objects.link(arm_c)
    for m in meshes:
        mc = m.copy()
        mc.data = m.data.copy()
        col.objects.link(mc)
        if mc.parent == src:
            mc.parent = arm_c
        for mod in mc.modifiers:
            if mod.type == 'ARMATURE' and mod.object == src:
                mod.object = arm_c
    lc = context.view_layer.layer_collection.children.get(col.name)
    if lc is not None:
        lc.exclude = True
    return col


def merge_bones_into_parent(context, arm, bone_names):
    bones = arm.data.bones
    pairs = [(bones[n].parent.name, n) for n in bone_names
             if n in bones and bones[n].parent is not None]
    if pairs:
        _select_only(context, (arm,), arm)
        weight_utils.merge_weights_and_delete_bones(arm, pairs)
    return len(pairs)


def _mapped_source_bones(context, src):
    """来源预设里有对应的源骨（main 与 aux），也就是改名时会被处理的那些。"""
    from ...core.bone_mapper import BoneMapManager
    mapper = BoneMapManager()
    if not mapper.load_preset(context.scene.mhw_suite_settings.import_preset_enum,
                              is_import_x=True):
        return set()
    out = set()
    for key in mapper.mapping_data:
        main, aux = mapper.get_matches_for_standard(src, key)
        if main:
            out.add(main)
        out.update(aux)
    return out


def merge_orphan_groups(context, src, ref, meshes):
    """改名前：既不会被改名、荒野骨架上也没有同名骨（没移植过去）的源骨顶点组，
    权重并进最近的会留下来的祖先。返回并掉的组数。"""
    keep = _mapped_source_bones(context, src) | set(ref.data.bones.keys())
    bones = src.data.bones
    total = 0
    for mesh in meshes:
        merge = {}
        for vg in mesh.vertex_groups:
            if vg.name in keep or vg.name not in bones:
                continue
            anc = bones[vg.name].parent
            while anc is not None and anc.name not in keep:
                anc = anc.parent
            if anc is not None:
                merge[vg.name] = anc.name
        if merge:
            weight_utils.merge_vertex_groups([mesh], merge)
            total += len(merge)
    return total


def rename_vertex_groups(context, meshes):
    if not meshes:
        return
    _select_only(context, meshes, meshes[0])
    bpy.ops.modder.direct_convert()


def rebind_meshes(context, meshes, ref):
    """网格改绑到荒野骨架（保持世界变换），移进它所在的 mesh 集合。"""
    target = ref.users_collection[0] if ref.users_collection else context.scene.collection
    for mesh in meshes:
        world = mesh.matrix_world.copy()
        mesh.parent = ref
        mesh.parent_type = 'OBJECT'
        mesh.matrix_parent_inverse = Matrix.Identity(4)
        mesh.matrix_world = world
        pose_bake.rebind(mesh, ref)
        for c in list(mesh.users_collection):
            if c != target:
                c.objects.unlink(mesh)
        if target not in mesh.users_collection:
            target.objects.link(mesh)


def _body_bones(ref):
    """移植前就在荒野骨架上的骨（smart_graft 记的快照）。"""
    try:
        return set(json.loads(ref.get("transplant_protected_bones", "[]")))
    except (TypeError, ValueError):
        return set()


def fix_root_bones(context, ref):
    """移植后荒野骨架只能有 root 一个根级骨：多出来的（来源里不在身体层级下的挂件）
    挂到头部最近的身体骨下。返回 [(骨, 新父骨)]。"""
    body = _body_bones(ref) - {_ROOT_BONE}
    bones = ref.data.bones
    strays = [b.name for b in bones
              if b.parent is None and b.name != _ROOT_BONE and b.name not in body]
    body = [n for n in body if n in bones]
    if not strays or not body:
        return []
    moved = []
    _select_only(context, (ref,), ref)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = ref.data.edit_bones
    for name in strays:
        eb = ebs.get(name)
        if eb is None:
            continue
        nearest = min(body, key=lambda n: (ebs[n].head - eb.head).length_squared)
        eb.use_connect = False
        eb.parent = ebs[nearest]
        moved.append((name, nearest))
    bpy.ops.object.mode_set(mode='OBJECT')
    return moved


def drop_empty_unmatched(meshes, ref):
    """删掉荒野骨架上没有同名骨、也没有任何非零权重的顶点组（mmd_tools 给每根骨
    都建组，全ての親、センター、足IK 这些控制骨的组是空的）。返回删掉的组数。"""
    bones = set(ref.data.bones.keys())
    removed = 0
    for m in meshes:
        cand = {vg.index: vg for vg in m.vertex_groups if vg.name not in bones}
        if not cand:
            continue
        used = {g.group for v in m.data.vertices for g in v.groups
                if g.weight > 0 and g.group in cand}
        for idx, vg in cand.items():
            if idx not in used:
                m.vertex_groups.remove(vg)
                removed += 1
    return removed


def unmatched_groups(meshes, ref):
    """顶点组名在荒野骨架上没有同名骨的 {组名}。"""
    bones = set(ref.data.bones.keys())
    return sorted({vg.name for m in meshes for vg in m.vertex_groups} - bones)


def extra_roots(ref):
    return sorted(b.name for b in ref.data.bones if b.parent is None and b.name != _ROOT_BONE)


# ── 操作符 ────────────────────────────────────────────────────────────────────

def _pair_or_report(op, context):
    src, ref = find_pair(context)
    if src is None:
        op.report({'WARNING'}, T("mhws.quick.no_pair"))
    return src, ref


class MHWS_OT_QuickAlign(bpy.types.Operator):
    bl_idname = "mhws.quick_align"
    bl_label = "Re-align Bones"
    bl_options = {'REGISTER', 'UNDO'}

    optimize: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("mhws.quick.align_desc")

    @classmethod
    def poll(cls, context):
        src, _ref = find_pair(context)
        if src is None:
            cls.poll_message_set(T("mhws.quick.no_pair"))
            return False
        return True

    def execute(self, context):
        src, ref = _pair_or_report(self, context)
        if src is None:
            return {'CANCELLED'}
        if ref.get(_KEY_DONE):
            self.report({'WARNING'}, T("mhws.quick.already_converted"))
            return {'CANCELLED'}
        err = set_presets(context, src, ref)
        if err:
            self.report({'WARNING'}, T(err))
            return {'CANCELLED'}
        align_pair(context, src, ref, optimize=self.optimize)
        self.report({'INFO'}, T("mhws.quick.align_done"))
        return {'FINISHED'}


class MHWS_OT_QuickConvert(bpy.types.Operator):
    bl_idname = "mhws.quick_convert"
    bl_label = "Convert to Wilds Model"
    bl_options = {'REGISTER', 'UNDO'}

    merge_selected: bpy.props.BoolProperty(default=False, options={'SKIP_SAVE'})
    backup_weights: bpy.props.BoolProperty(default=True, options={'SKIP_SAVE'})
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
        src, _ref = find_pair(context)
        if src is None:
            cls.poll_message_set(T("mhws.quick.no_pair"))
            return False
        return True

    def invoke(self, context, event):
        src, _ref = find_pair(context)
        # 有选中的骨就默认勾上合并：选骨本身就是为了这一步
        self.merge_selected = bool(src is not None and selected_bone_names(src))
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=T("mhws.quick.convert_title"))

    def draw(self, context):
        layout = self.layout
        src, ref = find_pair(context)
        if src is not None:
            row = layout.row()
            row.active = False
            row.label(text=T("mhws.quick.pair_label").format(src=src.name, ref=ref.name),
                      icon='ARMATURE_DATA')

        box = layout.box()
        col = box.column(align=True)
        n = len(selected_bone_names(src)) if src is not None else 0
        col.prop(self, "merge_selected",
                 text=T("mhws.quick.opt_merge_selected").format(n=n))
        sub = col.row()
        sub.separator(factor=2.0)
        sub.enabled = self.merge_selected
        sub.prop(self, "backup_weights", text=T("mhws.quick.opt_backup"))
        if n == 0:
            hint = col.row()
            hint.active = False
            hint.label(text=T("mhws.quick.merge_hint"))

        box = layout.box()
        col = box.column(align=True)
        col.prop(self, "graft", text=T("mhws.quick.opt_graft"))
        for prop, key in (("drop_helpers", "core.standard_ops.graft_drop_helpers"),
                          ("add_end", "core.standard_ops.graft_add_end"),
                          ("resolve_forks", "core.standard_ops.graft_resolve_forks"),
                          ("decimate", "core.standard_ops.graft_decimate")):
            sub = col.row()
            sub.separator(factor=2.0)
            sub.enabled = self.graft
            sub.prop(self, prop, text=T(key))

        col = layout.column(align=True)
        col.prop(self, "merge_orphans", text=T("mhws.quick.opt_orphans"))
        col.prop(self, "rebind", text=T("mhws.quick.opt_rebind"))
        col.prop(self, "fix_roots", text=T("mhws.quick.opt_roots"))
        col.prop(self, "optimize_aux", text=T("mhws.quick.opt_optimize_aux"))
        col.prop(self, "hide_source", text=T("mhws.quick.opt_hide_source"))
        col.prop(self, "pose_check", text=T("mhws.quick.opt_pose_check"))

    def execute(self, context):
        src, ref = _pair_or_report(self, context)
        if src is None:
            return {'CANCELLED'}
        if ref.get(_KEY_DONE):
            self.report({'WARNING'}, T("mhws.quick.already_converted"))
            return {'CANCELLED'}
        if not src.visible_get():
            src.hide_set(False)
        err = set_presets(context, src, ref)
        if err:
            self.report({'WARNING'}, T(err))
            return {'CANCELLED'}

        # 1. 选中的骨（辅助骨、表情骨）并进父骨；先备份带这些权重的网格
        merge_names = selected_bone_names(src) if self.merge_selected else []
        if merge_names:
            if self.backup_weights:
                col = backup_weighted_meshes(context, src, merge_names)
                if col is not None:
                    self.report({'INFO'}, T("mhws.quick.backup_done").format(name=col.name))
            merge_bones_into_parent(context, src, merge_names)

        # 2. 刷新骨骼颜色：标出链首 / 链身，移植按它判链
        from ...core.standard_ops import _run_bone_color_refresh
        _select_only(context, (src,), src)
        _run_bone_color_refresh(context, src)
        bpy.ops.object.mode_set(mode='OBJECT')

        # 3. 移植物理骨
        if self.graft:
            _select_only(context, (src, ref), ref)
            bpy.ops.modder.smart_graft('EXEC_DEFAULT', drop_helpers=self.drop_helpers,
                                       add_end=self.add_end,
                                       resolve_forks=self.resolve_forks,
                                       decimate=self.decimate)

        meshes = pose_bake.attached_meshes(src)
        if not meshes:
            self.report({'WARNING'}, T("mhws.quick.no_meshes"))
            return {'CANCELLED'}

        # 4. 没去处的顶点组并进祖先，再按预设改名
        if self.merge_orphans:
            merge_orphan_groups(context, src, ref, meshes)
        rename_vertex_groups(context, meshes)
        if self.merge_orphans:
            drop_empty_unmatched(meshes, ref)

        # 5. 改绑到荒野骨架
        if self.rebind:
            rebind_meshes(context, meshes, ref)

        # 6. 多余的根级骨
        moved = fix_root_bones(context, ref) if self.fix_roots else []
        if moved:
            self.report({'INFO'}, T("mhws.quick.roots_moved").format(
                bones=", ".join(f"{a} → {b}" for a, b in moved)))

        # 7. 辅助骨与权重：要网格已绑在荒野骨架上才有意义
        if self.optimize_aux and self.rebind:
            _select_only(context, (ref,), ref)
            bpy.ops.mhws.optimize_aux_bones()

        if self.hide_source and self.rebind:
            src.hide_set(True)
        if self.rebind:
            ref[_KEY_DONE] = True

        # 8. 核对
        problems = False
        orphans = unmatched_groups(meshes, ref)
        if orphans:
            problems = True
            shown = ", ".join(orphans[:8]) + (" …" if len(orphans) > 8 else "")
            self.report({'WARNING'}, T("mhws.quick.unmatched_groups").format(
                n=len(orphans), names=shown))
        roots = extra_roots(ref)
        if roots:
            problems = True
            self.report({'WARNING'}, T("mhws.quick.extra_roots").format(
                names=", ".join(roots[:8])))

        _select_only(context, (ref,), ref)
        if self.pose_check:
            bpy.ops.modder.pose_check(game='MHWS')
        if not problems:
            self.report({'INFO'}, T("mhws.quick.convert_done"))
        return {'FINISHED'}


classes = [MHWS_OT_QuickAlign, MHWS_OT_QuickConvert]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
