import os
import bpy

#: reference directory -> game code, for the generated fallback (phase 5 step 3e);
#: MHWI and ONI's face skeleton have no spec, so no fallback
_SPEC_GAME = {"mhws": "MHWS", "re4": "RE4", "re9": "RE9", "oni": "ONI", "dmc5": "DMC5",
              "mhrs": "MHRS"}


def _addon_root_dir():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_reference_skeleton_dir(game_code):
    """assets/reference_skeletons/<game_code>/ 的绝对路径"""
    return os.path.join(_addon_root_dir(), "assets", "reference_skeletons", game_code)


# 【关键】：每个 game_code 各自持有一个全局缓存列表，防止 Blender C 层持有的字符串指针
# 因 Python GC 变成野指针 —— EnumProperty 动态回调返回的列表必须有持久引用
_ref_skeleton_item_caches = {}


def get_reference_skeleton_items(game_code, labels=None):
    """扫描 assets/reference_skeletons/<game_code>/ 下的 .fbx 文件，供 EnumProperty 使用。
    labels: {文件名: 显示名}，没列出的文件用文件名（不含扩展名）作显示名。"""
    cache = _ref_skeleton_item_caches.setdefault(game_code, [])
    cache.clear()
    d = get_reference_skeleton_dir(game_code)
    names = set()
    if os.path.isdir(d):
        names |= {f for f in os.listdir(d) if f.lower().endswith(".fbx")}
    # a reference whose FBX is gone is still offered when it can be generated
    names |= set(_generated_references(game_code))
    for fname in sorted(names):
        stem = os.path.splitext(fname)[0]
        cache.append((fname, (labels or {}).get(fname, stem), ""))
    if not cache:
        cache.append(("NONE", "无可用参考骨架", ""))
    return cache


def import_reference_armature(game_code, filename):
    """通过 Blender 内置 FBX 导入器导入 assets/reference_skeletons/<game_code>/<filename>。

    只保留导入产生的骨架物体本身（其余网格等物体一并清除，避免残留），骨架会被
    重新挂到场景根集合，所在的导入集合若因此变空也会一并清理。不依赖任何外部插件。
    返回骨架物体；导入结果中没有骨架时返回 None。

    文件不存在时退回由规格生成的骨架（:func:`build_reference_armature`，第五阶段
    3e），生成不了才返回 None。
    """
    filepath = os.path.join(get_reference_skeleton_dir(game_code), filename)
    if not os.path.isfile(filepath):
        return build_reference_armature(game_code, filename)

    before_objs = set(bpy.data.objects)
    before_cols = set(bpy.data.collections)

    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.import_scene.fbx(filepath=filepath)

    new_objs = [o for o in bpy.data.objects if o not in before_objs]
    new_cols = [c for c in bpy.data.collections if c not in before_cols]

    arm_obj = next((o for o in new_objs if o.type == 'ARMATURE'), None)
    if arm_obj is None:
        for o in new_objs:
            bpy.data.objects.remove(o, do_unlink=True)
        return None

    extras = [o for o in new_objs if o is not arm_obj]

    # 骨架先挂回场景根集合，确保它不随导入集合一起被清理掉
    scene_col = bpy.context.scene.collection
    if arm_obj.name not in scene_col.objects:
        scene_col.objects.link(arm_obj)
    for col in list(arm_obj.users_collection):
        if col != scene_col:
            col.objects.unlink(arm_obj)

    for o in extras:
        bpy.data.objects.remove(o, do_unlink=True)

    # 清理已变为空的导入集合（跳过场景根集合）
    for col in new_cols:
        if col.name in bpy.data.collections and len(col.objects) == 0 and len(col.children) == 0:
            bpy.data.collections.remove(col)

    return arm_obj


# ── generated fallback (phase 5 step 3e) ───────────────────────────────────────

def _generated_references(game_code):
    """Reference files of *game_code* (a reference directory) that can be generated."""
    from . import skeleton_build
    code = _SPEC_GAME.get(game_code)
    return sorted(skeleton_build.tpose_table(code)) if code else []


def built_reference_bones(game_code, filename):
    """The generated stand-in for reference *filename*: core.skeleton_build's bones
    with that character's own proportions, or None when it cannot be generated."""
    from . import skeleton_build
    code = _SPEC_GAME.get(game_code)
    if not code or filename not in skeleton_build.tpose_table(code):
        return None
    return skeleton_build.build_skeleton(
        code, filename, skeleton_build.reference_proportions(code, filename)).bones


def build_reference_armature(game_code, filename):
    """An armature standing in for a reference whose FBX is missing.

    Its bones are the spec's (parts, the extra bones the census keeps, their
    ancestors), each where the reference holds it after the port's REE T-pose and
    turned as it is there -- exactly that reference for those bones.  Face,
    physics and character-specific bones the census leaves out are not in it.
    Returns None when the reference cannot be generated.
    """
    import mathutils
    bones = built_reference_bones(game_code, filename)
    if bones is None:
        return None
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    name = os.path.splitext(filename)[0]
    data = bpy.data.armatures.new(name)
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    children = {}
    for b in bones:
        children.setdefault(b.parent, []).append(b)
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        made = {}
        for b in bones:
            head = mathutils.Vector(b.head)
            rot = mathutils.Matrix(b.rotation)
            length = 0.05
            for c in children.get(b.name, ()):
                d = (mathutils.Vector(c.head) - head).length
                if d > 1e-3:
                    length = d
                    break
            eb = data.edit_bones.new(b.name)
            eb.head = (0.0, 0.0, 0.0)
            eb.tail = (0.0, length, 0.0)
            m = rot.to_4x4()
            m.translation = head
            eb.matrix = m
            if b.parent:
                eb.parent = made[b.parent]
            made[b.name] = eb
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    obj["mtk_generated_reference"] = filename
    return obj
