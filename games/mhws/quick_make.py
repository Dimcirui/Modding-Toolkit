"""快速制作：MMD / VRChat 模型转荒野猎人网格并导出的分步流程。

人要做的检查只有一处：「转为 T-pose」之后看手臂是否水平。「一键转换荒野模型」
先跑 ``mhws.preprocess_model``（导入参考骨架、落地、缩放、对齐），再接上后半段，
对应 REE-Modding-Skill ``mesh-skill/01-skeleton-port.md`` 第一节的第 8–13 步：
刷新骨骼颜色、合并辅助骨与表情骨（表情走形态键 / SKS，不加表情骨）、移植物理骨、重命名顶点组、改绑到荒野骨架、
根级骨检查、游戏站姿检查。每一步都是转换弹窗里的一个勾选项，默认值照 skill。
最后一步「生成材质并导出」用 Toolkit 自带的预制材质给每个网格材质生成 mdf2 与
贴图，绑定到所选部位，再走批量导出（未选部位用空模、骨骼方案用 CBS，照 release
skill）。选材质模板这种本该由人决定的事，在这里一律取最通用的那个。

源骨架和参考骨架在导入对齐时配成一对（ID 指针存在两边的自定义属性上），后面
的按钮从任一具骨架都能找到另一具，不用再按「先选来源、后选目标」的顺序选两具。
"""

import json
import os
import re

import bpy
from mathutils import Matrix, Vector

from ...core.i18n import T
from ...core.stable_enum import stable_enum
from ...core import pose_bake, weight_utils

#: 源骨架 -> 参考骨架、参考骨架 -> 源骨架，ID 指针
_KEY_REF = "mt_quick_ref"
_KEY_SRC = "mt_quick_src"
#: 导入对齐时选的扭转骨槽位；对齐与改名必须用同一个值
_KEY_TWIST = "mt_quick_keep_twist"
#: 转换完成的标记（在参考骨架上；源骨架上另记一份，配对丢了也认得出）
_KEY_DONE = "mt_quick_converted"
_KEY_DONE_SRC = "mt_quick_converted_src"
#: 源骨架已转过 T-pose（MMD 的 A 转 T 不能做两次）
_KEY_TPOSED = "mt_quick_tposed"
#: 源骨架已与参考骨架对齐
_KEY_ALIGNED = "mt_quick_aligned"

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
    from .operators import _detect_mhws_y_preset
    settings = context.scene.mhw_suite_settings
    x = resolve_source_preset(context, src)
    if x is None or routed_message(x):
        return "mhws.quick.no_source_preset"
    y = _detect_mhws_y_preset(ref)
    if y is None:
        return "mhws.operators.no_wilds_preset_detected"
    settings.import_preset_enum = x
    settings.pose_import_preset_enum = x
    settings.target_preset_enum = y
    settings.ignore_aux_bones = not _keep_twist(src, settings)
    return None


# ── 来源预设 ──────────────────────────────────────────────────────────────────
# 任何一份 Toolkit 骨骼预设（assets/presets/import）认得的骨架都能走这条流程。
# 例外是已经有专门移植的来源：RE Engine 的几款与猎人世界的网格本身就是对的，只是
# 骨骼约定不同，走重建流程反而有损，改用各自的移植。

#: 来源预设 -> 跨游戏移植的源游戏代码
_PORT_SOURCES = {"re4.json": "RE4", "re9.json": "RE9", "oni.json": "ONI",
                 "dmc5.json": "DMC5", "mhwr.json": "MHRS"}
_MHWI_SOURCE = "mhwi_world.json"
_WILDS_SOURCE = "mhws.json"

_source_item_cache = []


def _source_items(self, context):
    """工作区的来源预设：自动识别，或任选一份骨骼预设。"""
    import json as _json
    from ...core.bone_mapper import _list_preset_files
    items = [('AUTO', T("mhws.quick.source_auto"), "")]
    base = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "assets", "presets", "import")
    for name in _list_preset_files(True):
        label = name[:-5]
        try:
            with open(os.path.join(base, name), encoding="utf-8") as f:
                label = _json.load(f).get("preset_info", {}).get("name") or label
        except (OSError, ValueError):
            pass
        items.append((name, label, ""))
    if [i[:2] for i in items] != [i[:2] for i in _source_item_cache]:
        _source_item_cache[:] = items
    return _source_item_cache


def resolve_source_preset(context, src):
    """源骨架的骨骼预设文件名：工作区手选的，否则自动识别（全部预设中覆盖率最高、
    ≥95%），再不行退回 MMD / VRChat 的宽松识别。认不出时 None。"""
    ws = getattr(context.scene, "mhws_quick_ws", None)
    pick = getattr(ws, "source_preset", 'AUTO') if ws is not None else 'AUTO'
    if pick and pick != 'AUTO':
        return pick
    from ...core.bone_mapper import auto_detect_preset
    found = auto_detect_preset(src, True)
    if found:
        return found
    from .operators import _detect_source_preset
    return _detect_source_preset(src)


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


def check_source(op, context, src):
    """来源预设；认不出、该改道或骨架不能直接用时 report 并返回 None。"""
    preset = resolve_source_preset(context, src)
    if preset is None:
        op.report({'WARNING'}, T("mhws.quick.no_source_preset"))
        return None
    msg = routed_message(preset)
    if msg:
        op.report({'WARNING'}, msg)
        return None
    # 没有专属准备步骤的来源，静置姿态与当前姿态又差得远：照做会悄悄产出错的骨架
    prof = source_profile(preset)
    if not (prof and prof.get("fbx_prep")) and not src.get(_KEY_TPOSED) \
            and rest_differs_from_pose(src, preset):
        op.report({'WARNING'}, T("mhws.quick.rest_pose_unusable"))
        return None
    return preset


def _select_only(context, objs, active):
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    context.view_layer.objects.active = active


# ── 来源专属的处理（REE-Modding-Skill sources/<来源>/03-mesh-port.md）──────────
# 只有通用流程覆盖不了的来源才在这里有一行。键是骨骼预设文件名的前缀。

#: 源骨架已做过来源专属的导入准备
_KEY_PREPARED = "mt_quick_prepared"

SOURCE_PROFILES = {
    # 终末地 FBX：静置姿态是躺倒的（Y 向上），由当前姿态里骨盆的 90° 旋转扶正，外面
    # 还套着 0.01 缩放的空物体；当前姿态里可能存了一套连锁骨一起转平的 T-pose。
    "arknights": {
        "fbx_prep": True,
        # 网格名里的这些是 LOD1+ 与阴影代理，只留 LOD0
        "drop_mesh_patterns": ("*_lod[1-9]", "*shadowproxy*"),
        # 当前姿态里锁骨的旋转不要：锁骨被转平时角色在游戏内耸肩
        "zero_pose_slots": ("clavicle_L", "clavicle_R"),
        # 表情走形态键：face_Head 整棵子树并进头部；修正骨、喉部骨并进父骨
        "merge_subtrees": ("face_Head",),
        "merge_patterns": ("*_bend_jnt", "throat_M_a_*"),
        # 换成猎人骨架后锁骨的子骨抬 12°，否则塌肩
        "clavicle_raise": 12.0,
    },
}


def source_profile(preset):
    if not preset:
        return None
    for prefix, prof in SOURCE_PROFILES.items():
        if preset.lower().startswith(prefix):
            return prof
    return None


def _fbx_root(obj):
    while obj.parent is not None:
        obj = obj.parent
    return obj


def _unparent_keep(obj):
    world = obj.matrix_world.copy()
    obj.parent = None
    obj.matrix_world = world


def prepare_source(context, src, preset):
    """来源专属的导入准备，做过一次就不再做。返回做了什么的说明，或 None。

    按 skill 的顺序：删 LOD1+ / 阴影代理网格与空物体 → 骨架、网格解除父级并应用
    全部变换（父级的缩放不进姿态骨的平移，要手动乘上）→ 清零指定骨的姿态 → 按当前
    姿态烘焙网格并应用为静置姿态 → 身高不在 Z 上时绕 X 转 90°。"""
    import fnmatch
    prof = source_profile(preset)
    if prof is None or not prof.get("fbx_prep") or src.get(_KEY_PREPARED):
        return None
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    root = _fbx_root(src)
    meshes = pose_bake.attached_meshes(src)
    drop = [m for m in meshes
            if any(fnmatch.fnmatch(m.name.lower(), pat) for pat in prof["drop_mesh_patterns"])]
    keep = [m for m in meshes if m not in drop]
    for m in drop:
        bpy.data.objects.remove(m, do_unlink=True)

    scale = src.matrix_world.to_scale().x
    for obj in [src] + keep:
        _unparent_keep(obj)
    empties = [o for o in ([root] + list(root.children_recursive))
               if o.type == 'EMPTY'] if root is not src else []
    for o in empties:
        bpy.data.objects.remove(o, do_unlink=True)

    for m in keep:
        if m.data.users > 1:
            m.data = m.data.copy()
    _select_only(context, [src] + keep, src)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if abs(scale - 1.0) > 1e-6:
        for pb in src.pose.bones:
            pb.location = pb.location * scale

    from ...core.bone_mapper import BoneMapManager
    mapper = BoneMapManager()
    zeroed = []
    if mapper.load_preset(preset, is_import_x=True):
        for slot in prof.get("zero_pose_slots", ()):
            name, _aux = mapper.get_matches_for_standard(src, slot)
            pb = src.pose.bones.get(name or "")
            if pb is not None:
                pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
                pb.rotation_euler = (0.0, 0.0, 0.0)
                zeroed.append(pb.name)

    # 烘焙读的是骨骼的求值矩阵：上面改了姿态平移与锁骨，不刷新就按旧姿态烘焙
    context.view_layer.update()
    pose_bake.bake_pose_to_rest(src, context)

    # 单位：以默认全局缩放 1 导入带 0.01 空物体的 FBX，模型只有约 2 cm 高（skill 要求
    # 这种 FBX 用全局缩放 100 导入）。后面落地、对齐的容差都按米算，所以放大到米级。
    # 姿态此时已烘焙为静置，没有姿态骨平移要跟着缩放。
    import math
    unit = 1.0
    pts = [m.matrix_world @ Vector(c) for m in keep for c in m.bound_box]
    if pts:
        height = max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3))
        if 0.0 < height < 0.2:
            unit = 10.0 ** round(math.log10(1.7 / height))
            for obj in [src] + keep:
                obj.matrix_world = Matrix.Scale(unit, 4) @ obj.matrix_world
            context.view_layer.update()
            _select_only(context, [src] + keep, src)
            bpy.ops.object.transform_apply(location=True, rotation=False, scale=True)

    # 身高轴：网格包围盒 Y 跨度大于 Z 时模型还是 Y 向上
    pts = [m.matrix_world @ Vector(c) for m in keep for c in m.bound_box]
    if pts:
        span = [max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3)]
        if span[1] > span[2]:
            _select_only(context, [src] + keep, src)
            src.rotation_euler.x += math.radians(90.0)
            for m in keep:
                if m.parent is None:
                    m.rotation_euler.x += math.radians(90.0)
            context.view_layer.update()
            bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    # 网格挂回骨架：后面的落地、缩放只动骨架物体，不是子级的网格会弹回原处
    context.view_layer.update()
    for m in keep:
        world = m.matrix_world.copy()
        m.parent = src
        m.matrix_parent_inverse = src.matrix_world.inverted()
        m.matrix_world = world

    src[_KEY_PREPARED] = True
    _select_only(context, (src,), src)
    return T("mhws.quick.prepared").format(
        lods=len(drop), empties=len(empties), zeroed=", ".join(zeroed) or "-",
        unit=f"×{unit:g}")


def rest_differs_from_pose(src, preset, tolerance=0.2):
    """基础骨在静置姿态与当前姿态下的世界位置相差超过模型高度的 *tolerance* 时为
    True：真正的骨架存在当前姿态里（终末地这类 FBX），静置姿态不能直接用。"""
    from ...core.bone_mapper import BoneMapManager
    mapper = BoneMapManager()
    if not mapper.load_preset(preset, is_import_x=True):
        return False
    mw = src.matrix_world
    pairs = []
    for key in mapper.mapping_data:
        name, _aux = mapper.get_matches_for_standard(src, key)
        pb = src.pose.bones.get(name or "")
        if pb is not None:
            pairs.append((mw @ pb.bone.head_local, mw @ pb.head))
    if len(pairs) < 4:
        return False
    zs = [p[1].z for p in pairs]
    height = max(zs) - min(zs)
    if height <= 0:
        return False
    return max((a - b).length for a, b in pairs) > tolerance * height


def profile_merge_names(src, preset):
    """来源配置里要并进父骨的骨（整棵子树与按名字匹配的）。"""
    import fnmatch
    prof = source_profile(preset)
    if prof is None:
        return []
    bones = src.data.bones
    out = []
    for root_name in prof.get("merge_subtrees", ()):
        b = bones.get(root_name)
        if b is not None:
            out.append(b.name)
            out.extend(c.name for c in b.children_recursive)
    pats = prof.get("merge_patterns", ())
    out.extend(b.name for b in bones if any(fnmatch.fnmatchcase(b.name, p) for p in pats))
    seen = set()
    return [n for n in out if not (n in seen or seen.add(n))]


def raise_clavicle_children(context, ref, degrees):
    """锁骨的直接子骨（上臂与挂在锁骨上的辅助骨）头部绕锁骨头部上抬 *degrees*：
    锁骨的朝向与头部不动，子骨朝向不变、整棵子树随之平移；网格中锁骨权重的部分
    转同一角度，子树的权重部分按各自的平移移动（skill：锁骨倾角的调整）。
    返回抬起的锁骨名。"""
    import math
    from mathutils import Matrix as M
    from ...core.bone_mapper import BoneMapManager
    from .operators import _detect_mhws_y_preset
    mapper = BoneMapManager()
    y = _detect_mhws_y_preset(ref)
    if not y or not mapper.load_preset(y, is_import_x=False):
        return []
    clavs = []
    for slot in ("clavicle_L", "clavicle_R"):
        mains = (mapper.mapping_data.get(slot) or {}).get("main") or []
        if mains and mains[0] in ref.data.bones and ref.data.bones[mains[0]].children:
            clavs.append(mains[0])
    if not clavs:
        return []

    bones = ref.data.bones
    # 锁骨的静置朝向事后还原
    saved = {n: (bones[n].head_local.copy(), bones[n].tail_local.copy()) for n in clavs}
    _select_only(context, (ref,), ref)
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = ref.data.edit_bones
    rolls = {n: ebs[n].roll for n in clavs}
    for n in clavs:
        for ch in ebs[n].children:
            ch.use_connect = False
    bpy.ops.object.mode_set(mode='POSE')
    for pb in ref.pose.bones:
        pb.matrix_basis = M.Identity(4)
    context.view_layer.update()

    up = Vector((0.0, 0.0, 1.0))
    for n in clavs:
        pb = ref.pose.bones[n]
        head = pb.head.copy()
        child = max(pb.children, key=lambda c: len(c.children_recursive))
        h = child.head - head
        h.z = 0.0
        if h.length < 1e-6:
            continue
        axis = h.normalized().cross(up).normalized()
        rot = M.Rotation(math.radians(degrees), 4, axis)
        pivot = M.Translation(head) @ rot @ M.Translation(-head)
        child_mats = {c.name: c.matrix.copy() for c in pb.children}
        pb.matrix = pivot @ pb.matrix
        context.view_layer.update()
        for c in pb.children:
            target = child_mats[c.name].copy()
            target.translation = pivot @ child_mats[c.name].translation
            c.matrix = target
            context.view_layer.update()

    pose_bake.bake_pose_to_rest(ref, context)

    # 锁骨本身的朝向还原（头部本来就没动）
    bpy.ops.object.mode_set(mode='EDIT')
    ebs = ref.data.edit_bones
    for n in clavs:
        head, tail = saved[n]
        eb = ebs[n]
        eb.tail = eb.head + (tail - head)
        eb.roll = rolls[n]
    bpy.ops.object.mode_set(mode='OBJECT')
    return clavs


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
    src[_KEY_ALIGNED] = True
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


def source_of(context):
    """要转换的源骨架：已配对的那具，否则是活动骨架。"""
    src, _ref = find_pair(context)
    return src if src is not None else _armature(context.active_object)


#: 上臂→前臂、前臂→手 偏离水平的容差（度）
_TPOSE_TOLERANCE = 2.0
_ARM_SEGMENTS = (("upperarm_L", "forearm_L"), ("forearm_L", "hand_L"),
                 ("upperarm_R", "forearm_R"), ("forearm_R", "hand_R"))


def arm_tilt(src, preset):
    """[(段, 偏离水平的度数)]：猎人参考骨架的上臂、前臂、手三段是水平的。"""
    import math
    from ...core.bone_mapper import BoneMapManager
    mapper = BoneMapManager()
    if not mapper.load_preset(preset, is_import_x=True):
        return []
    mw = src.matrix_world
    out = []
    for a, b in _ARM_SEGMENTS:
        na, _ = mapper.get_matches_for_standard(src, a)
        nb, _ = mapper.get_matches_for_standard(src, b)
        pa, pb = src.pose.bones.get(na or ""), src.pose.bones.get(nb or "")
        if pa is None or pb is None:
            continue
        d = (mw @ pb.head) - (mw @ pa.head)
        if d.length < 1e-6:
            continue
        out.append((f"{na} → {nb}", math.degrees(math.asin(min(1.0, abs(d.z) / d.length)))))
    return out


def tilted_segments(src, preset):
    return [(seg, deg) for seg, deg in arm_tilt(src, preset) if deg > _TPOSE_TOLERANCE]


def level_to_tpose(context, src, preset):
    """手臂不水平就转成 T-pose：RE Engine 骨架用「REE 转 Tpose」，其余按预设的上臂、
    前臂、手槽位调平（「A 转 Tpose」，名字带 MMD，实际按预设走）。已经水平的不动：
    调平会把姿态应用为静置姿态，没必要时不碰。返回是否转过。"""
    from ...core.source_tools import REE_TPOSE_SOURCES
    if src.get(_KEY_TPOSED) or not tilted_segments(src, preset):
        src[_KEY_TPOSED] = True
        return False
    _select_only(context, (src,), src)
    context.scene.mhw_suite_settings.import_preset_enum = preset
    if preset in REE_TPOSE_SOURCES:
        bpy.ops.modder.ree_to_tpose()
    else:
        bpy.ops.modder.mmd_a_to_tpose()
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    src[_KEY_TPOSED] = True
    return True


class MHWS_OT_QuickTpose(bpy.types.Operator):
    bl_idname = "mhws.quick_tpose"
    bl_label = "Convert to T-Pose"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.quick.tpose_desc")

    @classmethod
    def poll(cls, context):
        if source_of(context) is None:
            cls.poll_message_set(T("mhws.quick.need_source"))
            return False
        return True

    def execute(self, context):
        src = source_of(context)
        if src is None:
            return {'CANCELLED'}
        if src.get(_KEY_DONE_SRC):
            self.report({'WARNING'}, T("mhws.quick.already_converted"))
            return {'CANCELLED'}
        preset = check_source(self, context, src)
        if preset is None:
            return {'CANCELLED'}
        done = prepare_source(context, src, preset)
        if done:
            self.report({'INFO'}, done)
        # 手臂不水平才转（MMD 的 A-pose 会转，VRChat 一般已经是 T-pose）
        level_to_tpose(context, src, preset)
        _select_only(context, (src,), src)

        tilts = tilted_segments(src, preset)
        if tilts:
            self.report({'WARNING'}, T("mhws.quick.tpose_tilted").format(
                segments=", ".join(f"{seg} {deg:.1f}°" for seg, deg in tilts)))
        else:
            self.report({'INFO'}, T("mhws.quick.tpose_ok").format(preset=preset))
        return {'FINISHED'}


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
        if source_of(context) is None:
            cls.poll_message_set(T("mhws.quick.need_source"))
            return False
        return True

    def invoke(self, context, event):
        src = source_of(context)
        if src is not None and not src.get(_KEY_DONE_SRC) \
                and check_source(self, context, src) is None:
            return {'CANCELLED'}
        # 有选中的骨就默认勾上合并：选骨本身就是为了这一步
        self.merge_selected = bool(src is not None and selected_bone_names(src))
        twist = src.get(_KEY_TWIST) if src is not None else None
        self.keep_twist = (not context.scene.mhw_suite_settings.ignore_aux_bones
                           if twist is None else bool(twist))
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=T("mhws.quick.convert_title"))

    def draw(self, context):
        layout = self.layout
        src = source_of(context)
        _s, ref = find_pair(context)
        if src is not None:
            row = layout.row()
            row.active = False
            row.label(text=T("mhws.quick.pair_label").format(
                src=src.name, ref=ref.name if ref else T("mhws.quick.ref_pending")),
                icon='ARMATURE_DATA')
            preset = resolve_source_preset(context, src)
            row = layout.row()
            row.active = False
            row.label(text=T("mhws.quick.source_detected").format(preset=preset or "?"))
            if not src.get(_KEY_TPOSED):
                row = layout.row()
                row.active = False
                row.label(text=T("mhws.quick.tpose_auto_note"), icon='INFO')

        box = layout.box()
        col = box.column(align=True)
        # 已导入参考骨架时这几项已经做过了
        col.enabled = src is not None and not src.get(_KEY_ALIGNED)
        col.prop(self, "ground_to_mesh", text=T("mhws.quick.opt_ground"))
        col.prop(self, "keep_twist", text=T("mhws.quick.opt_keep_twist"))
        col.prop(self, "optimize_skeleton", text=T("mhws.quick.opt_optimize"))

        box = layout.box()
        col = box.column(align=True)
        n = len(selected_bone_names(src)) if src is not None else 0
        col.prop(self, "merge_selected",
                 text=T("mhws.quick.opt_merge_selected").format(n=n))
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
        src = source_of(context)
        if src is None:
            self.report({'WARNING'}, T("mhws.quick.need_source"))
            return {'CANCELLED'}
        if src.get(_KEY_DONE_SRC):
            self.report({'WARNING'}, T("mhws.quick.already_converted"))
            return {'CANCELLED'}
        if check_source(self, context, src) is None:
            return {'CANCELLED'}
        if not src.visible_get():
            src.hide_set(False)
        # 要合并的骨先记下名字：导入对齐会换选择
        merge_names = selected_bone_names(src) if self.merge_selected else []
        preset = resolve_source_preset(context, src)
        done = prepare_source(context, src, preset)
        if done:
            self.report({'INFO'}, done)
        auto = profile_merge_names(src, preset)
        merge_names += [n for n in auto if n not in merge_names]

        # 0. 导入参考骨架、落地、缩放、对齐（还没转 T-pose 的 MMD 顺带转）
        _s, ref = find_pair(context)
        if ref is None:
            _select_only(context, (src,), src)
            r = bpy.ops.mhws.preprocess_model(
                'EXEC_DEFAULT', tpose=True, ground_to_mesh=self.ground_to_mesh,
                keep_twist=self.keep_twist, align_bones=True,
                optimize=self.optimize_skeleton)
            ref = _armature(_obj_prop(src, _KEY_REF))
            if 'FINISHED' not in r or ref is None:
                return {'CANCELLED'}
        elif not src.get(_KEY_ALIGNED):
            err = set_presets(context, src, ref)
            if err:
                self.report({'WARNING'}, T(err))
                return {'CANCELLED'}
            align_pair(context, src, ref, optimize=self.optimize_skeleton)
            src[_KEY_ALIGNED] = True
        err = set_presets(context, src, ref)
        if err:
            self.report({'WARNING'}, T(err))
            return {'CANCELLED'}

        # 1. 选中的骨（辅助骨、表情骨）连权重并进父骨。表情走形态键（SKS），
        #    不留表情骨权重的备份
        if merge_names:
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

        # 6.5 来源专属：锁骨子骨上抬（终末地 12°）。在物理与碰撞体之前做
        prof = source_profile(preset)
        if self.rebind and prof and prof.get("clavicle_raise"):
            raised = raise_clavicle_children(context, ref, prof["clavicle_raise"])
            if raised:
                self.report({'INFO'}, T("mhws.quick.clavicle_raised").format(
                    deg=prof["clavicle_raise"], bones=", ".join(raised)))

        # 7. 辅助骨与权重：要网格已绑在荒野骨架上才有意义
        if self.optimize_aux and self.rebind:
            _select_only(context, (ref,), ref)
            bpy.ops.mhws.optimize_aux_bones()

        if self.hide_source and self.rebind:
            src.hide_set(True)
        if self.rebind:
            ref[_KEY_DONE] = True
            src[_KEY_DONE_SRC] = True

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


# ── 生成材质并导出 ────────────────────────────────────────────────────────────

#: Toolkit 自带的荒野预制材质（assets/mdf_presets/mhws）
_PRESET_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), "assets", "mdf_presets", "mhws")
_GENERIC_PRESET = "standard"
#: 按材质名选预制材质时的关键字（小写子串）；都不中时用通用材质
_AUTO_PRESET_KEYWORDS = (
    ("hair", ("hair", "髪", "髮", "头发", "頭髪", "bang", "ahoge", "ponytail")),
    ("skin", ("skin", "body", "肌", "皮肤", "face", "顔", "脸")),
)

_PART_ITEMS = (
    ("2", "Body", ""), ("1", "Arm", ""), ("3", "Helmet", ""),
    ("4", "Leg", ""), ("5", "Waist", ""),
)


def preset_path(name):
    return os.path.join(_PRESET_DIR, name + ".json")


def pick_preset(material_name, mode):
    if mode == 'AUTO':
        low = material_name.lower()
        for preset, words in _AUTO_PRESET_KEYWORDS:
            if any(w in low for w in words):
                return preset_path(preset)
    return preset_path(_GENERIC_PRESET)


def ascii_slug(text, fallback):
    slug = re.sub(r"[^A-Za-z0-9_]+", "_", text).strip("_")
    return slug or fallback


def mesh_collection_of(ref):
    for col in ref.users_collection:
        if col.get("~TYPE") == "RE_MESH_COLLECTION":
            return col
    return None


def _mdf_names(mdf_col):
    return {o.re_mdf_material.materialName for o in mdf_col.all_objects
            if o.get("~TYPE") == "RE_MDF_MATERIAL"}


def _used_materials(mesh_col):
    seen, out = set(), []
    for obj in mesh_col.all_objects:
        if obj.type != 'MESH':
            continue
        for slot in obj.material_slots:
            mat = slot.material
            if mat is not None and mat.name not in seen:
                seen.add(mat.name)
                out.append(mat)
    return out


def generate_quick_materials(context, mesh_col, base_path, natives_root, mode, toon):
    """mesh 集合里每个 mdf2 还没有的 Blender 材质，按预制材质生成 mdf2 材质与贴图，
    再按材质拆分网格并改成 RE 的命名。返回 (mdf 集合, 成功数, 失败数, 未解析通道)。"""
    from ...core.mdf_generator_base import (
        generator_for, generate_materials, QuickEntry, MdfGenProcessBase,
        _separate_mesh_by_material)
    cls = generator_for('MHWS')
    gen_settings = context.scene.mhws_mdf_generator
    mdf_col = MdfGenProcessBase._get_or_create_mdf_collection(
        None, context, mesh_col, gen_settings)
    have = _mdf_names(mdf_col)
    entries = []
    for mat in _used_materials(mesh_col):
        if mat.name in have:
            continue
        entry = QuickEntry(mat, pick_preset(mat.name, mode))
        if not entry.preset_locked:
            # 预制材质在 RE Mesh Editor 的 Presets 之外，只能走 override
            entry.preset_locked = True
            entry.preset_path_override = entry.material_preset
        entry.use_toon = toon
        entries.append(entry)
    ok = failed = 0
    unresolved = []
    if entries:
        base = base_path.strip().strip("/\\")
        if cls._path_fixed_prefix:
            base = cls._path_fixed_prefix.strip("/") + "/" + base
        ok, failed, unresolved = generate_materials(
            context, cls, entries, gen_settings, mesh_col, mdf_col, natives_root, base)
        _separate_mesh_by_material(context, mesh_col)
    return mdf_col, ok, failed, unresolved


def _single_collection(type_tag):
    cols = [c for c in bpy.data.collections if c.get("~TYPE") == type_tag]
    return cols[0] if len(cols) == 1 else None


# ── Mod 工作区 ────────────────────────────────────────────────────────────────
# 一次填好，存在场景里：mod 文件夹、名字与 modinfo、装备与部位、材质与骨骼方案的
# 选择。设定时同时写进批量导出 / 生成器各自的设置（Mod Root、贴图路径、fbxskel
# 名…），所以那些面板单独打开时也已经填好。

#: Windows 文件夹名里不能出现的字符
_BAD_DIR_CHARS = re.compile(r'[<>:"/\\|?*]')


class MhwsQuickWorkspace(bpy.types.PropertyGroup):
    source_preset: stable_enum("source_preset", _source_items)
    mods_dir: bpy.props.StringProperty(subtype='DIR_PATH')
    mod_name: bpy.props.StringProperty()
    author: bpy.props.StringProperty()
    version: bpy.props.StringProperty(default="v1.0.0")
    description: bpy.props.StringProperty()
    part: bpy.props.EnumProperty(items=_PART_ITEMS, default="2")
    material_mode: bpy.props.EnumProperty(
        items=(('STANDARD', "Generic", ""), ('AUTO', "By Name", "")), default='STANDARD')
    toon: bpy.props.BoolProperty(default=False)
    bind_physics: bpy.props.BoolProperty(default=True)
    use_blank: bpy.props.BoolProperty(default=True)
    use_bonesystem: bpy.props.BoolProperty(default=True)
    write_modinfo: bpy.props.BoolProperty(default=True)
    make_zip: bpy.props.BoolProperty(default=False)


def mod_folder(ws):
    name = _BAD_DIR_CHARS.sub("_", ws.mod_name.strip()).strip(" .")
    if not ws.mods_dir.strip() or not name:
        return ""
    return os.path.join(bpy.path.abspath(ws.mods_dir.strip()), name)


def texture_base(ws):
    """Art/ 之下的贴图路径：作者/模型名，照生成器的提示。"""
    mod = ascii_slug(ws.mod_name, "Mod")
    author = ascii_slug(ws.author, "")
    return f"{author}/{mod}" if author else f"QuickMake/{mod}"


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
    from .profile import PROFILE
    from ...core import mod_root
    scene = context.scene
    ws = scene.mhws_quick_ws
    root = mod_folder(ws)
    if not root:
        return ""
    os.makedirs(root, exist_ok=True)
    mod_root.clear_cache()
    scene[PROFILE.natives.root_key] = root
    scene.mhws_mdf_generator.texture_base_path = texture_base(ws)
    settings = scene.mhw_suite_settings
    settings.mhws_use_blank_export = ws.use_blank
    settings.mhws_use_bonesystem = ws.use_bonesystem
    if ws.use_bonesystem:
        settings.mhws_fbxskel_name = fbxskel_name(ws)
    return root


def modinfo_text(ws):
    # 说明原样照作者写的，不替作者加任何内容
    lines = [f"name={ws.mod_name.strip()}",
             f"version={ws.version.strip() or 'v1.0.0'}",
             f"description={ws.description.strip()}"]
    if ws.author.strip():
        lines.append(f"author={ws.author.strip()}")
    lines.append("category=Apparel")
    return "\r\n".join(lines) + "\r\n"


def write_modinfo(ws, root):
    path = os.path.join(root, "modinfo.ini")
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(modinfo_text(ws))
    return path


def make_zip(ws, root):
    """<游戏> - <名字> v<版本>.zip，放在 mod 文件夹旁边，zip 里是这个文件夹。"""
    import shutil
    version = ws.version.strip() or "v1.0.0"
    if not version.lower().startswith("v"):
        version = "v" + version
    stem = _BAD_DIR_CHARS.sub("_", f"MHWilds - {ws.mod_name.strip()} {version}")
    base = os.path.join(os.path.dirname(root), stem)
    return shutil.make_archive(base, "zip", os.path.dirname(root), os.path.basename(root))


def draw_workspace(layout, context):
    from .batch_export_ui import _get_armor_label
    from .batch_export import _PART_LABEL_KEYS
    ws = context.scene.mhws_quick_ws
    settings = context.scene.mhw_suite_settings

    box = layout.box()
    box.label(text=T("mhws.quick.ws_section_source"), icon='ARMATURE_DATA')
    box.prop(ws, "source_preset", text=T("mhws.quick.source_label"))
    src = source_of(context)
    if src is not None and ws.source_preset == 'AUTO':
        hint = box.row()
        hint.active = False
        found = resolve_source_preset(context, src)
        hint.label(text=T("mhws.quick.source_detected").format(preset=found) if found
                   else T("mhws.quick.no_source_preset"))

    box = layout.box()
    box.label(text=T("mhws.quick.ws_section_mod"), icon='FILE_FOLDER')
    box.prop(ws, "mods_dir", text=T("mhws.quick.ws_mods_dir"))
    box.prop(ws, "mod_name", text=T("mhws.quick.ws_mod_name"))
    root = mod_folder(ws)
    hint = box.row()
    hint.active = False
    hint.label(text=T("mhws.quick.ws_root_preview").format(path=root) if root
               else T("mhws.quick.ws_root_unset"))
    box.prop(ws, "author", text=T("mhws.quick.ws_author"))
    box.prop(ws, "version", text=T("mhws.quick.ws_version"))
    box.prop(ws, "description", text=T("mhws.quick.ws_description"))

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

    box = layout.box()
    box.label(text=T("mhws.quick.section_material"), icon='MATERIAL')
    row = box.row(align=True)
    row.prop_enum(ws, "material_mode", 'STANDARD', text=T("mhws.quick.mode_standard"))
    row.prop_enum(ws, "material_mode", 'AUTO', text=T("mhws.quick.mode_auto"))
    hint = box.row()
    hint.active = False
    hint.label(text=T("mhws.quick.material_mode_hint_auto" if ws.material_mode == 'AUTO'
                      else "mhws.quick.material_mode_hint_standard"))
    box.prop(ws, "toon", text=T("mhws.quick.opt_toon"))
    hint = box.row()
    hint.active = False
    hint.label(text=T("mhws.quick.ws_derived").format(
        tex=texture_base(ws), skel=fbxskel_name(ws)))


class MHWS_OT_QuickWorkspace(bpy.types.Operator):
    bl_idname = "mhws.quick_workspace"
    bl_label = "Set Up Mod Workspace"
    bl_options = {'REGISTER', 'UNDO'}

    #: 从「生成材质并导出」跳过来时：填齐后接着导出
    then_export: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return T("mhws.quick.ws_desc")

    def invoke(self, context, event):
        ws = context.scene.mhws_quick_ws
        if not ws.mod_name.strip():
            # 场景里的模型名先顶上：源骨架名去掉骨架后缀，或 .blend 文件名
            src, _ref = find_pair(context)
            guess = re.sub(r"[_ .]*(arm|armature)$", "", src.name, flags=re.I) if src else ""
            ws.mod_name = guess or bpy.path.display_name_from_filepath(bpy.data.filepath)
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
        if self.then_export:
            return bpy.ops.mhws.quick_export('EXEC_DEFAULT')
        return {'FINISHED'}


class MHWS_OT_QuickExport(bpy.types.Operator):
    bl_idname = "mhws.quick_export"
    bl_label = "Generate Materials & Export"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def description(cls, context, properties):
        return T("mhws.quick.export_desc")

    @classmethod
    def poll(cls, context):
        src, _ref = find_pair(context)
        if src is None:
            cls.poll_message_set(T("mhws.quick.no_pair"))
            return False
        return True

    def invoke(self, context, event):
        # 工作区没填齐就先打开它；填齐了直接导出，不再问任何东西
        if workspace_missing(context):
            return bpy.ops.mhws.quick_workspace('INVOKE_DEFAULT', then_export=True)
        return self.execute(context)

    def execute(self, context):
        from .profile import PROFILE
        from .batch_export import set_binding
        from ...core import mod_root
        from ...core.re_mesh_compat import re_mesh_op_available

        scene = context.scene
        settings = scene.mhw_suite_settings
        ws = scene.mhws_quick_ws
        src, ref = _pair_or_report(self, context)
        if src is None:
            return {'CANCELLED'}
        if not re_mesh_op_available('exportfile'):
            self.report({'ERROR'}, T("ui.main_panel.label_need_re_mesh_editor"))
            return {'CANCELLED'}
        mesh_col = mesh_collection_of(ref)
        if mesh_col is None or not ref.get(_KEY_DONE):
            self.report({'WARNING'}, T("mhws.quick.convert_first"))
            return {'CANCELLED'}
        missing = workspace_missing(context)
        if missing:
            for key in missing:
                self.report({'WARNING'}, T(key))
            return {'CANCELLED'}
        apply_workspace(context)
        natives_root = mod_root.read(scene, PROFILE.natives.root_key)
        armor_id = settings.mhws_selected_armor

        # 站姿检查还摆着的话先放回静置姿态：导出按静置姿态写
        from ...core.pose_check_ops import SAVED, _restore
        if SAVED in ref:
            _restore(ref)

        # 1. 材质
        mdf_col, ok, failed, unresolved = generate_quick_materials(
            context, mesh_col, texture_base(ws), natives_root, ws.material_mode, ws.toon)
        if failed:
            self.report({'WARNING'}, T("mhws.quick.materials_failed").format(n=failed))
        if unresolved:
            n = sum(len(c) for _m, c in unresolved)
            self.report({'INFO'}, T("mhws.quick.materials_unresolved").format(n=n))

        # 2. 绑定到所选部位
        variant = settings.mhws_armor_variant
        set_binding(scene, armor_id, variant, ws.part, "mesh", mesh_col.name)
        set_binding(scene, armor_id, variant, ws.part, "mdf2", mdf_col.name)
        if ws.bind_physics:
            for filetype, tag in (("chain2", "RE_CHAIN_COLLECTION"), ("clsp", "RE_CLSP_COLLECTION")):
                col = _single_collection(tag)
                if col is not None:
                    set_binding(scene, armor_id, variant, ws.part, filetype, col.name)
        if ws.use_bonesystem:
            settings.mhws_bs_armature = ref

        # 3. 导出、modinfo、zip
        _select_only(context, (ref,), ref)
        result = bpy.ops.mhws.batch_export('EXEC_DEFAULT')
        if 'FINISHED' not in result:
            return result
        if ws.write_modinfo:
            write_modinfo(ws, natives_root)
        self.report({'INFO'}, T("mhws.quick.export_done").format(
            materials=ok, root=natives_root))
        if ws.make_zip:
            self.report({'INFO'}, T("mhws.quick.zip_done").format(path=make_zip(ws, natives_root)))
        return result

classes = [MhwsQuickWorkspace, MHWS_OT_QuickWorkspace, MHWS_OT_QuickTpose,
           MHWS_OT_QuickConvert, MHWS_OT_QuickExport]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.mhws_quick_ws = bpy.props.PointerProperty(type=MhwsQuickWorkspace)


def unregister():
    del bpy.types.Scene.mhws_quick_ws
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
