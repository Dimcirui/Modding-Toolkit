import json
import os
import bpy
import mathutils

from .i18n import T, get_lang

def set_roll_to_zero_recursive(root_bones):
    """递归将骨骼 Roll 设为 0"""
    processed = set()
    for root in root_bones:
        processed.add(root)
        for child in root.children_recursive:
            processed.add(child)
    
    count = 0
    for bone in processed:
        bone.roll = 0
        count += 1
    return count

def add_vertical_tail_bone(edit_bones, selected_bones):
    """
    为选中的末端骨骼添加垂直子骨骼
    """
    count = 0
    for bone in selected_bones:
        
        tail_pos = bone.tail.copy()
        
        # 创建新骨骼
        try:
            new_bone = edit_bones.new(bone.name + "_tail")
            new_bone.head = tail_pos
            # 默认长度为父骨骼长度，若父骨骼长度为0则设为0.1
            length = bone.length if bone.length > 0 else 0.1
            # 垂直向上 (Z轴)
            new_bone.tail = tail_pos + mathutils.Vector((0, 0, length))
            
            new_bone.parent = bone
            new_bone.use_connect = False
            
            count += 1
        except Exception as e:
            print(f"Error adding tail for {bone.name}: {e}")
            
    return count

def mirror_bone_transform(edit_bones, bone_names):
    """以 X+ 为基准镜像对齐 X-"""
    if len(bone_names) != 2:
        return False, "请选中两个骨骼"
    
    b1 = edit_bones.get(bone_names[0])
    b2 = edit_bones.get(bone_names[1])
    
    if not b1 or not b2:
        return False, "骨骼未找到"
        
    # 判定基准 (X > 0 为基准)
    if b1.head.x > 0:
        ref, mirror = b1, b2
    else:
        ref, mirror = b2, b1
        
    # 执行镜像
    mirror.head.x = -ref.head.x
    mirror.head.y = ref.head.y
    mirror.head.z = ref.head.z
    
    mirror.tail.x = -ref.tail.x
    mirror.tail.y = ref.tail.y
    mirror.tail.z = ref.tail.z
    
    # 同步 Roll (通常镜像需要取反或保持，视骨骼轴向而定，这里简单复制处理，视情况可调整)
    mirror.roll = -ref.roll 
    
    return True, "已将 %s 对齐到 %s", mirror.name, ref.name

def propagate_movement(bone, offset_vec):
    """递归移动子骨骼"""
    for child in bone.children:
        if child.use_connect:
            child.tail += offset_vec
        else:
            child.head += offset_vec
            child.tail += offset_vec
        propagate_movement(child, offset_vec)


def align_armatures_by_name(source_arm, target_arm, mode='POS_ONLY', skip_fn=None):
    """
    按骨骼名对齐两个骨架（调用前应处于 OBJECT 模式）。
    mode: 'FULL' = head+tail 全部对齐；'POS_ONLY' = 仅对齐 head，保持长度方向
    skip_fn: callable(bone_name) -> bool，返回 True 则跳过该骨骼
    返回对齐骨骼数。执行后处于 OBJECT 模式，active 对象为 target_arm。
    """
    s_mat = source_arm.matrix_world

    # 在 EDIT 模式读取源骨架，直接取 roll 数值
    bpy.context.view_layer.objects.active = source_arm
    bpy.ops.object.mode_set(mode='EDIT')
    src_data = {}
    for b in source_arm.data.edit_bones:
        src_data[b.name] = (s_mat @ b.head, s_mat @ b.tail, b.roll)
    bpy.ops.object.mode_set(mode='OBJECT')

    bpy.context.view_layer.update()
    bpy.context.view_layer.objects.active = target_arm
    bpy.ops.object.mode_set(mode='EDIT')
    t_mat_inv = target_arm.matrix_world.inverted()

    count = 0
    for b in target_arm.data.edit_bones:
        if b.name not in src_data:
            continue
        if skip_fn and skip_fn(b.name):
            continue
        src_head, src_tail, src_roll = src_data[b.name]
        old_head = b.head.copy()
        new_head = t_mat_inv @ src_head
        if mode == 'FULL':
            b.head = new_head
            b.tail = t_mat_inv @ src_tail
            # head/tail 完全照抄后骨骼方向与源一致，roll 定义基于骨骼方向，直接照抄即可精确对齐
            b.roll = src_roll
        elif mode == 'POS_ROLL':
            orig_vec = b.tail - b.head
            b.head = new_head
            b.tail = new_head + orig_vec
            b.roll = src_roll
        else:
            orig_vec = b.tail - b.head
            b.head = new_head
            b.tail = new_head + orig_vec
        propagate_movement(b, new_head - old_head)
        count += 1

    bpy.ops.object.mode_set(mode='OBJECT')
    return count

def keep_unmatched_relative(arm_obj, matched, before):
    """Put every bone of *arm_obj* not in *matched* back at its rest transform
    relative to its parent, as recorded in *before* (``{name: matrix_local}``
    taken before an alignment).  Returns the number of bones moved.

    ``align_armatures_by_name`` carries a bone it has no source for along with its
    parent's translation only, so when the parent also turned (A-pose native
    skeleton aligned onto a T-posed body), the bone keeps its old world frame and
    ends up rotated against its parent -- RE9's ``L_Wep``/``R_Wep`` by 66 deg.
    Parents first, so a chain of unmatched bones follows its first matched
    ancestor.  Enters and leaves Edit Mode on *arm_obj*.
    """
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    moved = 0

    def walk(eb):
        nonlocal moved
        p = eb.parent
        if (eb.name not in matched and p is not None
                and eb.name in before and p.name in before):
            length = eb.length
            eb.use_connect = False
            eb.matrix = p.matrix @ before[p.name].inverted() @ before[eb.name]
            eb.length = length
            moved += 1
        for child in eb.children:
            walk(child)

    for root in [eb for eb in arm_obj.data.edit_bones if eb.parent is None]:
        walk(root)
    bpy.ops.object.mode_set(mode='OBJECT')
    return moved


_armature_enum_cache = []


def duplicate_armature_with_meshes(arm_obj, name=None, only=None):
    """Deep-copy an armature and every mesh bound to it. Returns the new armature.

    *only*, when given, limits the meshes copied to those in it.

    The meshes have to come along: a cross-game port merges supernumerary bones, and
    merging moves vertex groups, which live on the mesh. Copying the armature alone
    would leave nothing to transfer the weights on.

    Copied by hand rather than through ``bpy.ops.object.duplicate()`` because the
    operator needs the objects visible and selectable -- collections hidden in the
    viewport make ``select_set()`` a silent no-op -- and because the armature modifier
    on each copied mesh has to be repointed at the copied armature, not the original.
    """
    new_arm = arm_obj.copy()
    new_arm.data = arm_obj.data.copy()
    new_arm.name = name or f"{arm_obj.name}_copy"
    new_arm.data.name = new_arm.name
    for coll in arm_obj.users_collection:
        coll.objects.link(new_arm)

    # Which meshes come along is ``pose_bake.attached_meshes``, not "has a modifier
    # pointing here": a mesh parented to the rig with an empty-target Armature
    # modifier belongs to it just as much, and testing the modifier target silently
    # left those behind (measured: 5 of one MHWI model's 19 meshes).
    from . import pose_bake

    for mesh_obj in pose_bake.attached_meshes(arm_obj):
        if only is not None and mesh_obj not in only:
            continue
        new_mesh = mesh_obj.copy()
        new_mesh.data = mesh_obj.data.copy()
        # An empty target is left empty on purpose.  Duplicating preserves state; it
        # is the *port* that decides a rescued mesh should end up bound, and it says
        # so explicitly (``pose_bake.rebind``).  Binding here instead would make the
        # copy deform where the original does not, which is a different bug in the
        # same place.  The copy still travels with the rig through its parent, which
        # is how ``attached_meshes`` finds it again.
        for m in new_mesh.modifiers:
            if m.type == 'ARMATURE' and m.object == arm_obj:
                m.object = new_arm
        if new_mesh.parent == arm_obj:
            new_mesh.parent = new_arm
        for coll in mesh_obj.users_collection:
            coll.objects.link(new_mesh)
    return new_arm


def get_armature_enum_items(self, context):
    """通用骨架下拉框回调：列出场景中所有骨架物体。
    保留全局引用防止 Blender 因 GC 出现野指针崩溃。"""
    global _armature_enum_cache
    _armature_enum_cache.clear()
    for obj in bpy.data.objects:
        if obj.type == 'ARMATURE':
            _armature_enum_cache.append((obj.name, obj.name, ""))
    if not _armature_enum_cache:
        _armature_enum_cache.append(("NONE", T("core.bone_utils.no_armature"), ""))
    return _armature_enum_cache


def find_bone_smart(bones, name):
    """
    智能查找骨骼：
    1. 精确查找
    2. 尝试互换 'MhBone_' 和 'bonefunction_' 前缀
    3. 忽略大小写查找 (兼容 3.x)
    """
    # 1. 精确匹配
    if name in bones:
        return bones[name]
    
    # 2. 前缀互换
    alt_name = None
    if "MhBone_" in name:
        alt_name = name.replace("MhBone_", "bonefunction_")
    elif "bonefunction_" in name:
        alt_name = name.replace("bonefunction_", "MhBone_")
    
    if alt_name and alt_name in bones:
        return bones[alt_name]
    
    # 3. 最后的手段：忽略大小写遍历 (较慢，仅作兜底)
    target_lower = name.lower()
    alt_lower = alt_name.lower() if alt_name else ""
    
    for b in bones:
        b_lower = b.name.lower()
        if b_lower == target_lower or (alt_lower and b_lower == alt_lower):
            return b
            
    return None

# 【关键】：全局缓存列表，防止 Blender C 层持有的字符串指针因 Python GC 变成野指针
# 这是 Blender EnumProperty 动态回调的已知陷阱：回调返回的列表必须有持久引用。
# 现在按"文件夹里的文件名 + 各自 mtime"缓存：没变就交还**同一个**列表对象，
# 只有预设增删改时才重建。以前每次回调（每次重绘、每次 Python 读取枚举值）都把 30 多份
# JSON 全部重新解析一遍；而且 core/stable_enum.py 的 get() 也要调这里，不能每次都重建。
_preset_items_cache = {}     # subdir -> (stamp, items)
_preset_callback_cache = {}  # subdir -> (stamp, items with AUTO in front)

def _read_preset_meta(filepath):
    """读取 preset_info 中的 name 和 category，文件损坏时 fallback。"""
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            pi = json.load(f).get('preset_info', {})
        return pi.get('name', ''), pi.get('category', '')
    except Exception:
        return '', ''

#: Preset category (as stored in each JSON's preset_info) -> header i18n key.
_CATEGORY_KEYS = {
    '怪猎系':       "core.bone_utils.cat_monster_hunter",
    'Capcom RE引擎': "core.bone_utils.cat_re_engine",
    '通用平台':     "core.bone_utils.cat_generic",
    '其他游戏':     "core.bone_utils.cat_other",
}

def _preset_dir(subdir):
    current_dir = os.path.dirname(os.path.abspath(__file__))
    root_dir = os.path.dirname(current_dir)
    return os.path.join(root_dir, "assets", subdir)

def _folder_stamp(preset_dir):
    """文件名 + mtime 的元组；目录不存在时为 None。目录自身的 mtime 不可靠，不用它。"""
    try:
        return tuple(sorted((e.name, e.stat().st_mtime_ns) for e in os.scandir(preset_dir)
                            if e.is_file() and e.name.endswith('.json')))
    except OSError:
        return None

def get_preset_items(subdir):
    """
    扫描指定子目录下的所有 .json 文件，按分类分组并插入分隔标题。
    subdir: "presets/import" 或 "presets/bone"
    显示名和分类均从 JSON 内 preset_info 读取，与文件名无关。
    文件夹没变时返回同一个列表对象（见上方缓存说明）。
    """
    preset_dir = _preset_dir(subdir)
    # The language too: the headers and tooltips below go through T().
    stamp = (_folder_stamp(preset_dir), get_lang())
    hit = _preset_items_cache.get(subdir)
    if hit is not None and hit[0] == stamp:
        return hit[1]

    files = stamp[0]
    if files is None:
        items = [('NONE', T("core.bone_utils.no_folder"), T("core.bone_utils.no_folder_desc"))]
    elif not files:
        items = [('NONE', T("core.bone_utils.no_presets"), "")]
    else:
        # 按分类分组，name/category 均从 JSON 内读取
        grouped = {}
        cat_order = ['怪猎系', 'Capcom RE引擎', '通用平台', '其他游戏']
        for f, _mtime in files:
            filepath = os.path.join(preset_dir, f)
            name, cat = _read_preset_meta(filepath)
            if not name:
                name = os.path.splitext(f)[0]  # fallback 到文件名 stem
            if not cat or cat not in cat_order:
                cat = '其他游戏'               # fallback 分类
            grouped.setdefault(cat, []).append((f, name))

        items = []
        for cat in cat_order:
            if cat not in grouped:
                continue
            # The category stays the internal id (it is what the JSON stores);
            # only the header shown is translated.
            items.append(('', T(_CATEGORY_KEYS[cat]), ''))  # 分组标题（不可选）
            for f, display_name in grouped[cat]:
                items.append((f, display_name,
                              T("core.bone_utils.load_preset").format(name=display_name)))
        if not items:
            items = [('NONE', T("core.bone_utils.no_presets"), "")]

    _preset_items_cache[subdir] = (stamp, items)
    return items

# --- 回调函数接口 ---

def _presets_with_auto(subdir):
    base = get_preset_items(subdir)
    hit = _preset_callback_cache.get(subdir)
    if hit is not None and hit[0] is base:
        return hit[1]
    items = [("AUTO", T("core.bone_utils.auto_detect"), T("core.bone_utils.auto_detect_desc"))] + base
    _preset_callback_cache[subdir] = (base, items)
    return items

def get_import_presets_callback(self, context):
    return _presets_with_auto("presets/import")

def get_target_presets_callback(self, context):
    return _presets_with_auto("presets/bone")

_VALID_ALIGN_MODES = ('FULL', 'POS_ONLY', 'POS_ROLL')

def get_default_align_mode(filename):
    """读取目标(Y)预设 preset_info.default_align_mode，未指定或预设不存在时回退 POS_ONLY。"""
    if not filename or filename in ("NONE", "AUTO"):
        return 'POS_ONLY'
    current_dir = os.path.dirname(os.path.abspath(__file__))
    root_dir = os.path.dirname(current_dir)
    filepath = os.path.join(root_dir, "assets", "presets", "bone", os.path.basename(filename))
    if not os.path.exists(filepath):
        return 'POS_ONLY'
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        mode = data.get('preset_info', {}).get('default_align_mode', 'POS_ONLY')
        return mode if mode in _VALID_ALIGN_MODES else 'POS_ONLY'
    except Exception:
        return 'POS_ONLY'