"""共享参考网格：荒野女体网格配任一 REE 游戏、任一角色的参考骨架。

参考模型对用户的意义是骨架（骨名、层级、角色特有的骨）；网格只用来看轮廓，
反正最后都要换成自己的骨架。角色骨架已经全部存在静止表（``<stem>.rest.json``）里，
所以插件只带一份网格：``assets/reference_skeletons/mhws/MHWilds_Female.fbx``。
其他角色的原版 FBX 放进可选的参考模型包；装了包，导入走原版 FBX，没装就走这里。

网格不动，骨架贴到网格上：

1. 由静止表重建目标角色的骨架（含它特有的骨）。
2. 每个身体部位（``<游戏>_mapping.json`` 中两边都有的核心部位）求一个从目标骨段到
   荒野骨段的变换：先沿用父部位的旋转，再把骨段方向最小旋转对齐，沿骨段方向按长度
   比拉伸；手另按食指到小指的横向对齐绕前臂方向的转动。末端部位（头、脚趾、手指
   末节）沿用父部位的旋转。
3. 骨骼移动：两边都有槽位的骨（核心部位、扭转骨、手肘、膝盖、手掌……）头部放到荒野
   该槽位骨的位置；其余骨（角色特有的挂件、物理骨、面部骨）随最近的部位变换。朝向
   一律只乘部位的旋转，保持该游戏自己的骨轴约定。
4. 权重按槽位改名：荒野骨向上找到第一根「两边都有槽位」的主骨，权重并入目标游戏
   该槽位的骨。
5. 摆回原版朝向（:func:`pose_back`）：每根骨转回原版静止朝向，网格随骨架进入该游戏
   自己的静止姿态（RE4 的 A-pose、MHRS 与鬼武者的 T-pose），再把姿态应用为静止。
   结果：骨的朝向与原版逐根相同，骨段长度取荒野女体，之后的合并与转 T-pose 照常。

纯计算部分不依赖 bpy，由 tests/test_shared_ref_mesh.py 覆盖；导入与写回在
:func:`build_model`。
"""

import os

import numpy as np

from . import skeleton_spec

#: 共享网格所在的参考目录与文件
SHARED_SUBDIR = "mhws"
SHARED_FILE = "MHWilds_Female.fbx"
SHARED_CODE = "MHWS"

#: 有多个子部位时，骨段指向哪一个；None 表示不按骨段对齐（只平移）。
_SEGMENT_CHILD = {"pelvis": None, "spine_02": "neck", "spine_03": "neck",
                  "hand_L": "middle_01_L", "hand_R": "middle_01_R"}

#: 手的横向参考：食指根 → 小指根
_HAND_SIDE = {"hand_L": ("index_01_L", "pinky_01_L"),
              "hand_R": ("index_01_R", "pinky_01_R")}

#: 拉伸比的范围，避免骨段极短或两边约定不同时骨位被拉坏
_STRETCH_RANGE = (0.6, 1.6)


def mapping(code):
    """*code* 的槽位映射 ``{槽位: 主骨名}``（只取 main 的第一个）。"""
    out = {}
    for slot, entry in skeleton_spec.mapping_file(code).get("mappings", {}).items():
        main = entry.get("main") or ()
        if main:
            out[slot] = main[0]
    return out


def part_tree(parts, generic_parents):
    """``(parent, child)``：每个部位在 *parts* 内的父部位与骨段指向的子部位。"""
    parts = set(parts)
    parent = {}
    for p in parts:
        q = generic_parents.get(p) or None
        while q and q not in parts:
            q = generic_parents.get(q) or None
        parent[p] = q
    kids = {}
    for p, q in parent.items():
        if q:
            kids.setdefault(q, []).append(p)
    child = {}
    for p in parts:
        if p in _SEGMENT_CHILD:
            c = _SEGMENT_CHILD[p]
            child[p] = c if c in parts else None
        else:
            k = kids.get(p, ())
            child[p] = k[0] if len(k) == 1 else None
    return parent, child


def _min_rotation(a, b):
    """把向量 a 转到 b 的最小旋转（3x3）。"""
    a = np.asarray(a, float) / np.linalg.norm(a)
    b = np.asarray(b, float) / np.linalg.norm(b)
    v = np.cross(a, b)
    c = float(np.dot(a, b))
    s = float(np.linalg.norm(v))
    if s < 1e-9:
        if c > 0:
            return np.eye(3)
        axis = np.cross(a, [1.0, 0.0, 0.0])
        if np.linalg.norm(axis) < 1e-6:
            axis = np.cross(a, [0.0, 1.0, 0.0])
        axis /= np.linalg.norm(axis)
        return 2.0 * np.outer(axis, axis) - np.eye(3)
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k * ((1 - c) / (s * s))


def _twist_to(rot, axis, src_side, tgt_side):
    """绕 *axis* 再转一次，使 ``rot @ src_side`` 在垂直于 axis 的平面上对齐 *tgt_side*。"""
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    a = rot @ np.asarray(src_side, float)
    a = a - axis * np.dot(a, axis)
    b = np.asarray(tgt_side, float)
    b = b - axis * np.dot(b, axis)
    if np.linalg.norm(a) < 1e-6 or np.linalg.norm(b) < 1e-6:
        return rot
    return _min_rotation(a, b) @ rot


def part_transforms(src, tgt, parts, generic_parents=None):
    """每个部位的 ``(4x4 变换, 3x3 旋转)``，把 *src* 的骨段送到 *tgt* 的骨段。

    *src*、*tgt*：``{部位: 骨头世界坐标}``；只处理 *parts* 中两边都有的部位。
    变换含沿骨段方向的拉伸，旋转不含。
    """
    if generic_parents is None:
        generic_parents = skeleton_spec.generic().get("parents", {})
    parts = [p for p in parts if p in src and p in tgt]
    parent, child = part_tree(parts, generic_parents)
    rots, out = {}, {}

    def solve(p):
        if p in rots:
            return rots[p]
        q = parent[p]
        r = solve(q) if q else np.eye(3)
        k, sd = 1.0, None
        c = child[p]
        if c is not None:
            s_vec = np.asarray(src[c], float) - np.asarray(src[p], float)
            t_vec = np.asarray(tgt[c], float) - np.asarray(tgt[p], float)
            ls, lt = np.linalg.norm(s_vec), np.linalg.norm(t_vec)
            if ls > 1e-5 and lt > 1e-5:
                r = _min_rotation(r @ s_vec, t_vec) @ r
                k = float(np.clip(lt / ls, *_STRETCH_RANGE))
                sd = s_vec / ls
                side = _HAND_SIDE.get(p)
                if side and all(s in src and s in tgt for s in side):
                    r = _twist_to(r, t_vec,
                                  np.asarray(src[side[0]], float) - np.asarray(src[side[1]], float),
                                  np.asarray(tgt[side[0]], float) - np.asarray(tgt[side[1]], float))
        rots[p] = r
        m = r if sd is None else r @ (np.eye(3) + (k - 1.0) * np.outer(sd, sd))
        t = np.eye(4)
        t[:3, :3] = m
        t[:3, 3] = np.asarray(tgt[p], float) - m @ np.asarray(src[p], float)
        out[p] = (t, r)
        return r

    for p in parts:
        solve(p)
    return out


def nearest_mapped(bone_parents, bone_to_key):
    """``{骨: 键}``：每根骨自身或向上第一根在 *bone_to_key* 中的骨所对应的键。"""
    out = {}
    for b in bone_parents:
        q = b
        while q is not None and q not in bone_to_key:
            q = bone_parents.get(q)
        if q is not None:
            out[b] = bone_to_key[q]
    return out


def group_renames(bone_parents, src_map, tgt_map):
    """``{源骨: 目标骨}``：源骨向上找到第一根两边都有槽位的主骨，换成目标游戏该槽位的骨。"""
    slot_of = {bone: slot for slot, bone in src_map.items() if slot in tgt_map}
    return {b: tgt_map[s] for b, s in nearest_mapped(bone_parents, slot_of).items()}


def bone_targets(bones, tgt_map, src_map, src_heads_by_slot, xf):
    """每根目标骨的新 ``(头部, 3x3 旋转)``，世界坐标。

    *bones*：``[(名, 父名或 None, 头部世界坐标)]``，父在子前。
    *src_heads_by_slot*：荒野各槽位骨的头部世界坐标。
    *xf*：:func:`part_transforms` 的结果（目标 → 荒野）。
    """
    parents = {n: p for n, p, _h in bones}
    part_bone = {tgt_map[p]: p for p in xf}
    part_of = nearest_mapped(parents, part_bone)
    slot_bone = {b: s for s, b in tgt_map.items() if s in src_map}
    fallback = xf.get("pelvis")
    out = {}
    for name, _parent, head in bones:
        p = part_of.get(name)
        t, r = xf[p] if p in xf else (fallback if fallback else (np.eye(4), np.eye(3)))
        slot = slot_bone.get(name)
        if slot in src_heads_by_slot:
            new_head = np.asarray(src_heads_by_slot[slot], float)
        else:
            new_head = (t @ np.append(np.asarray(head, float), 1.0))[:3]
        out[name] = (new_head, r)
    return out


def pose_back(bones, snapped, original):
    """把贴好的骨架摆回原版朝向的姿态：``{骨: matrix_basis (4x4)}``。

    *bones*：``[(名, 父名或 None)]``，父在子前。*snapped*：贴到网格后的静止矩阵；
    *original*：原版静止矩阵（都在骨架空间）。摆好后每根骨的朝向等于原版，头部随
    父骨移动，骨与父骨的相对位置不变。只适用于默认的继承设置（静止表全部如此）。
    """
    posed, out = {}, {}
    for name, parent in bones:
        m = np.asarray(snapped[name], float)
        r0 = np.asarray(original[name], float)[:3, :3]
        if parent is None:
            head = m[:3, 3]
            rel_rest = m
        else:
            mp = np.asarray(snapped[parent], float)
            rel_rest = np.linalg.inv(mp) @ m
            head = (posed[parent] @ rel_rest)[:3, 3]
        p = np.eye(4)
        p[:3, :3] = r0
        p[:3, 3] = head
        posed[name] = p
        rel_pose = p if parent is None else np.linalg.inv(posed[parent]) @ p
        out[name] = np.linalg.inv(rel_rest) @ rel_pose
    return out


# ── Blender ───────────────────────────────────────────────────────────────────

def _world_heads(arm_obj, names):
    mw = arm_obj.matrix_world
    bones = arm_obj.data.bones
    return {k: np.array(mw @ bones[b].head_local) for k, b in names.items() if b in bones}


def _core_parts():
    return [p for p in skeleton_spec.CORE_PARTS]


def build_model(game_code, filename, ref_dir_code):
    """导入共享网格，配上 *ref_dir_code*/*filename* 静止表重建、贴到网格上的骨架，
    返回骨架物体；没有静止表、映射或共享网格时返回 None。

    *game_code* 为大写游戏代码（RE4、RE9 ...），*ref_dir_code* 为参考目录名（re4 ...）。
    """
    import bpy
    import mathutils
    from . import ref_skeleton

    tgt_map = mapping(game_code)
    src_map = mapping(SHARED_CODE)
    rest = ref_skeleton.load_rest(ref_dir_code, filename)
    shared = os.path.join(ref_skeleton.get_reference_skeleton_dir(SHARED_SUBDIR), SHARED_FILE)
    if not tgt_map or not src_map or rest is None or not os.path.isfile(shared):
        return None

    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    before_objs = set(bpy.data.objects)
    before_cols = set(bpy.data.collections)
    bpy.ops.import_scene.fbx(filepath=shared, use_custom_props=True,
                             force_connect_children=False)
    made = [o for o in bpy.data.objects if o not in before_objs]
    src_arm = next((o for o in made if o.type == 'ARMATURE'), None)
    meshes = [o for o in made if o.type == 'MESH']
    if src_arm is None or not meshes:
        for o in made:
            bpy.data.objects.remove(o, do_unlink=True)
        return None

    tgt_arm = ref_skeleton.build_from_rest(ref_dir_code, filename, rest)

    parts = [p for p in _core_parts() if p in src_map and p in tgt_map]
    src_heads = _world_heads(src_arm, {s: src_map[s] for s in src_map if s in tgt_map})
    tgt_heads = _world_heads(tgt_arm, {p: tgt_map[p] for p in parts})
    xf = part_transforms(tgt_heads, src_heads, parts)

    # 骨架贴到网格上（编辑模式，骨架空间）
    mw = np.array(tgt_arm.matrix_world)
    mw_inv = np.linalg.inv(mw)
    rot_w = mw[:3, :3]
    rot_w_inv = np.linalg.inv(rot_w)
    bones = [(b.name, b.parent.name if b.parent else None,
              (mw @ np.append(np.array(b.head_local), 1.0))[:3]) for b in tgt_arm.data.bones]
    order = {b.name: i for i, b in enumerate(tgt_arm.data.bones)}
    bones.sort(key=lambda x: order[x[0]])
    targets = bone_targets(bones, tgt_map, src_map, src_heads, xf)

    bpy.ops.object.select_all(action='DESELECT')
    tgt_arm.select_set(True)
    bpy.context.view_layer.objects.active = tgt_arm
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        ebs = tgt_arm.data.edit_bones
        saved = {eb.name: (eb.matrix.copy(), eb.length) for eb in ebs}
        snapped = {}
        conn = {eb.name: eb.use_connect for eb in ebs}
        for eb in ebs:
            eb.use_connect = False
        for name, (head_w, r_w) in targets.items():
            m, length = saved[name]
            m = np.array(m)
            r_local = rot_w_inv @ r_w @ rot_w
            new = np.eye(4)
            new[:3, :3] = r_local @ m[:3, :3]
            new[:3, 3] = (mw_inv @ np.append(head_w, 1.0))[:3]
            eb = ebs[name]
            eb.matrix = mathutils.Matrix(new.tolist())
            eb.length = length
            snapped[name] = np.array(eb.matrix)
        for eb in ebs:
            if conn[eb.name] and eb.parent is not None and \
                    (eb.parent.tail - eb.head).length < 1e-5:
                eb.use_connect = True
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')

    # 权重改名，网格挂到目标骨架
    src_parents = {b.name: (b.parent.name if b.parent else None) for b in src_arm.data.bones}
    renames = group_renames(src_parents, src_map, tgt_map)
    tgt_bones = set(tgt_arm.data.bones.keys())
    for ob in meshes:
        me = ob.data
        n = len(me.vertices)
        names = {g.index: g.name for g in ob.vertex_groups}
        merged = {}
        for v in me.vertices:
            for ge in v.groups:
                new = renames.get(names.get(ge.group))
                if new in tgt_bones and ge.weight > 0:
                    acc = merged.setdefault(new, {})
                    acc[v.index] = acc.get(v.index, 0.0) + ge.weight
        ob.vertex_groups.clear()
        for name in sorted(merged):
            vg = ob.vertex_groups.new(name=name)
            by_weight = {}
            for i, w in merged[name].items():
                by_weight.setdefault(round(w, 6), []).append(i)
            for w, idx in by_weight.items():
                vg.add(idx, w, 'REPLACE')

        world = ob.matrix_world.copy()
        for md in ob.modifiers:
            if md.type == 'ARMATURE':
                md.object = tgt_arm
        if not any(md.type == 'ARMATURE' for md in ob.modifiers):
            ob.modifiers.new("Armature", 'ARMATURE').object = tgt_arm
        ob.parent = tgt_arm
        ob.matrix_world = world
        for col in list(ob.users_collection):
            col.objects.unlink(ob)
        for col in tgt_arm.users_collection:
            col.objects.link(ob)
        del n

    # 摆回原版朝向：网格随骨架转进该游戏自己的静止姿态（如 MHRS 的 T-pose），
    # 再把这个姿态应用为静止，骨的朝向因此与原版一致
    basis = pose_back([(b.name, b.parent.name if b.parent else None)
                       for b in tgt_arm.data.bones],
                      snapped, {k: np.array(v[0]) for k, v in saved.items()})
    for pb in tgt_arm.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.matrix_basis = mathutils.Matrix(basis[pb.name].tolist())
    bpy.context.view_layer.update()
    for ob in meshes:
        if ob.data.shape_keys:
            ob.shape_key_clear()
        bpy.ops.object.select_all(action='DESELECT')
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        md = next(md for md in ob.modifiers if md.type == 'ARMATURE')
        bpy.ops.object.modifier_apply(modifier=md.name)
    bpy.ops.object.select_all(action='DESELECT')
    tgt_arm.select_set(True)
    bpy.context.view_layer.objects.active = tgt_arm
    bpy.ops.object.mode_set(mode='POSE')
    try:
        bpy.ops.pose.armature_apply(selected=False)
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in meshes:
        ob.modifiers.new("Armature", 'ARMATURE').object = tgt_arm

    src_data = src_arm.data
    bpy.data.objects.remove(src_arm, do_unlink=True)
    if src_data.users == 0:
        bpy.data.armatures.remove(src_data)
    for col in list(bpy.data.collections):
        if col not in before_cols and not col.objects and not col.children:
            bpy.data.collections.remove(col)
    tgt_arm["mtk_shared_mesh"] = filename
    return tgt_arm
