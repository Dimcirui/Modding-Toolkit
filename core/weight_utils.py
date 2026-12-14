import bpy
from mathutils import Vector

from . import pose_bake, twist_chain

def merge_vertex_groups(mesh_objects, merge_map):
    """把 merge_map {被合并组名: 目标组名} 里每个组的权重累加进目标组，再删掉被合并组。

    只动顶点组，不碰骨骼——骨架不在手边（或骨骼本来就不打算建）时也能用。目标组不
    存在会新建。"""
    # 按**顶点**扫一遍，而不是「每根待删骨 × 全部顶点」。后者是这里原本的写法，代价
    # O(待删骨数 × 顶点数)，且每个顶点都要靠 vertex_group.weight() 抛 RuntimeError 来
    # 判断「不在这个组里」—— 异常在 Python 里极贵。合并整套表情骨时这是 370 × 全网格
    # 顶点数次带异常的调用。
    #
    # 换成遍历 vert.groups：它只列出该顶点**真正属于**的组，所以总代价降到「权重条目
    # 数」这个量级，而且一次异常都不抛。实测（荒野女性参考模型，32,291 顶点，合并
    # 370 根表情骨）：旧写法 40 根就要 1.32 秒（370 根按线性外推约 12 秒），新写法
    # 40 根 0.11 秒、**370 根 0.18 秒** —— 耗时几乎不再随合并骨数增长。
    for obj in mesh_objects:
        vg = obj.vertex_groups
        # 组索引 -> 目标组，一次解析好；顺带按需新建目标组
        targets = {}
        for delete, final_target in merge_map.items():
            delete_vg = vg.get(delete)
            if delete_vg is None:
                continue
            targets[delete_vg.index] = vg.get(final_target) or vg.new(name=final_target)
        if not targets:
            continue

        # 先收集再写入：写入会改变顶点的所属组，边遍历 vert.groups 边写有可能读到
        # 正在变动的集合。
        pending = {}
        for vert in obj.data.vertices:
            for g in vert.groups:
                target_vg = targets.get(g.group)
                if target_vg is not None and g.weight:
                    pending.setdefault(target_vg.index, []).append((vert.index, g.weight))

        for target_index, entries in pending.items():
            target_vg = vg[target_index]
            for vert_index, weight in entries:
                # 'ADD' 累加到已有权重（顶点原本不在组里时等同于赋值），Blender 自己
                # 把结果钳在 [0, 1]，与原先显式 min(..., 1.0) 的行为一致。
                target_vg.add([vert_index], weight, 'ADD')

        for delete in merge_map:
            delete_vg = vg.get(delete)
            if delete_vg is not None:
                vg.remove(delete_vg)


def co_weight(mesh_objects, owner):
    """按 *owner* {顶点组名: 归属键} 统计权重交叉。

    返回 (mass, pair)：mass {键: 权重总和}；pair {(键a, 键b): 同一顶点上两者较小一方的
    权重之和}，键按字典序排。用来判断哪些物理子树共用顶点、拆开会撕裂。"""
    mass, pair = {}, {}
    for obj in mesh_objects:
        idx = {vg.index: owner[vg.name] for vg in obj.vertex_groups if vg.name in owner}
        if not idx:
            continue
        for v in obj.data.vertices:
            per = {}
            for g in v.groups:
                k = idx.get(g.group)
                if k is not None and g.weight > 0:
                    per[k] = per.get(k, 0.0) + g.weight
            for k, w in per.items():
                mass[k] = mass.get(k, 0.0) + w
            if len(per) > 1:
                ks = sorted(per)
                for i, a in enumerate(ks):
                    for b in ks[i + 1:]:
                        pair[(a, b)] = pair.get((a, b), 0.0) + min(per[a], per[b])
    return mass, pair


def split_vertex_groups(mesh_objects, splits):
    """把 splits {被拆组名: share} 里每个组的权重按顶点位置拆给若干目标组，再删掉被拆组。

    *share(world_co)* 返回 [(目标组名, 比例), ...]，比例之和应为 1。和 merge_vertex_groups
    一样按顶点扫一遍、先收集再写入；目标组不存在会新建。"""
    for obj in mesh_objects:
        vg = obj.vertex_groups
        sources = {vg[name].index: share for name, share in splits.items() if name in vg}
        if not sources:
            continue
        mw = obj.matrix_world
        pending = {}
        for vert in obj.data.vertices:
            for g in vert.groups:
                share = sources.get(g.group)
                if share is None or not g.weight:
                    continue
                for target, frac in share(mw @ vert.co):
                    if frac > 0:
                        pending.setdefault(target, []).append((vert.index, g.weight * frac))
        for target, entries in pending.items():
            target_vg = vg.get(target) or vg.new(name=target)
            for vert_index, weight in entries:
                target_vg.add([vert_index], weight, 'ADD')
        for name in splits:
            src_vg = vg.get(name)
            if src_vg is not None:
                vg.remove(src_vg)


def bone_weight_mass(mesh_objects, names):
    """{骨名: 该骨在所有网格上的顶点权重之和}，只统计 names 里的骨，缺省为 0.0。"""
    wanted = set(names)
    mass = dict.fromkeys(wanted, 0.0)
    for obj in mesh_objects:
        idx2name = {vg.index: vg.name for vg in obj.vertex_groups if vg.name in wanted}
        if not idx2name:
            continue
        for vert in obj.data.vertices:
            for g in vert.groups:
                n = idx2name.get(g.group)
                if n is not None:
                    mass[n] += g.weight
    return mass


def merge_weights_and_delete_bones(armature_obj, bone_pairs):
    """
    bone_pairs: List of (keep_bone_name, delete_bone_name)
    """
    # 构建辅助结构：被删除骨骼集合，以及子→父映射
    deleted_set = {delete for _, delete in bone_pairs}
    child_to_parent = {child: parent for parent, child in bone_pairs}

    def find_final_target(bone_name):
        """沿父骨链向上，找到第一个不被删除的骨骼（最终存活祖先）。"""
        visited = set()
        current = bone_name
        while current in deleted_set and current not in visited:
            visited.add(current)
            parent = child_to_parent.get(current)
            if parent is None:
                break
            current = parent
        return current

    # 为每个被删除骨骼，直接计算其最终存活祖先（跳过中间已删除的骨骼）
    merge_map = {delete: find_final_target(parent)
                 for parent, delete in bone_pairs}

    # 1. 找到受该骨架影响的所有网格
    # 主：通过姿态修改器绑定
    bound_meshes = {o for o in bpy.data.objects
                    if o.type == 'MESH' and
                    any(m.type == 'ARMATURE' and m.object == armature_obj for m in o.modifiers)}
    # 补充：未绑定修改器但作为该骨架子级、且含有待删除骨骼同名顶点组的网格
    delete_names = set(merge_map.keys())
    extra_meshes = {o for o in bpy.data.objects
                    if o.type == 'MESH' and o not in bound_meshes and
                    o.parent == armature_obj and
                    any(vg.name in delete_names for vg in o.vertex_groups)}
    mesh_objects = bound_meshes | extra_meshes

    # 2. 遍历网格，将每个被删除骨骼的权重直接合并到其最终存活祖先
    #    （按顶点扫描的实现与耗时实测见 merge_vertex_groups）
    merge_vertex_groups(mesh_objects, merge_map)

    # 3. 删除骨骼
    bpy.context.view_layer.objects.active = armature_obj
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = armature_obj.data.edit_bones

    deleted_count = 0
    for _, delete in bone_pairs:
        if delete in edit_bones:
            edit_bones.remove(edit_bones[delete])
            deleted_count += 1

    bpy.ops.object.mode_set(mode='OBJECT')
    print(f"Deleted {deleted_count} bones.")
    
def simplify_chain_weights(armature_obj, triples):
    """把每根待删骨的权重对半分给「前保留骨」和「后保留骨」。

    *triples* 是 ``[(keep_prev, delete, keep_next_or_None), ...]``。

    和 merge_weights_and_delete_bones 的区别：后者把被删骨的权重**整个**加到父骨上，
    于是「前保留骨 → 后保留骨」整段权重完全一致、梯度消失，简化后的物理会变僵硬。
    这里平分到两侧，过渡曲线得以保留；没有后骨时全部给前骨。

    为什么是固定的对半分、而不是按骨长比例：被删骨原本就是前后两骨之间的“分界”，
    对半分能让「两骨权重相等的交汇点」继续落在被删骨自己的位置上，权重分布的形状
    与简化前一致。若改成按骨长比例分配，交汇点会偏离原来的位置，反而与简化前的
    过渡曲线不一致。

    返回删掉的骨骼数。"""
    if not triples:
        return 0

    # 1. 受影响的网格（与 merge_weights_and_delete_bones 同口径：
    #    先看姿态修改器，再补上“手挂骨架子级但带待删顶点组”的网格）
    deleted_names = {delete for _, delete, _ in triples}
    bound_meshes = {o for o in bpy.data.objects
                    if o.type == 'MESH' and
                    any(m.type == 'ARMATURE' and m.object == armature_obj for m in o.modifiers)}
    extra_meshes = {o for o in bpy.data.objects
                    if o.type == 'MESH' and o not in bound_meshes and
                    o.parent == armature_obj and
                    any(vg.name in deleted_names for vg in o.vertex_groups)}
    mesh_objects = bound_meshes | extra_meshes

    # 2. 每根待删骨 -> 一份固定的分配表（两边各一半，与顶点坐标无关），
    #    交给 redistribute_vgroups 搬到目标组：它先读完所有源再写，目标是源也不会算两次，
    #    目标已有权重会累加。
    for obj in mesh_objects:
        vgs = obj.vertex_groups
        rows = []
        for keep_prev, delete, keep_next in triples:
            if vgs.get(delete) is None:
                continue
            if keep_next is None or keep_next == keep_prev:
                parts = [(keep_prev, 1.0)]
            else:
                parts = [(keep_prev, 0.5), (keep_next, 0.5)]
            rows.append((delete, parts))
        if rows:
            redistribute_vgroups(obj, rows)

    # 3. 删骨
    bpy.context.view_layer.objects.active = armature_obj
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = armature_obj.data.edit_bones
    deleted_count = 0
    for _, delete, _ in triples:
        if delete in edit_bones:
            edit_bones.remove(edit_bones[delete])
            deleted_count += 1
    bpy.ops.object.mode_set(mode='OBJECT')
    print(f"Deleted {deleted_count} bones (weights split 50/50 to both sides).")
    return deleted_count


def merge_vgroups_multi(obj, source_names, target_name):
    """
    将多个源顶点组权重合并到目标组（单次顶点遍历，上限1.0），合并后删除源组。
    obj: Mesh 对象
    source_names: 源顶点组名列表
    target_name: 目标顶点组名
    """
    target_vg = obj.vertex_groups.get(target_name)
    if target_vg is None:
        target_vg = obj.vertex_groups.new(name=target_name)

    active_sources = [vg for vg in (obj.vertex_groups.get(n) for n in source_names) if vg is not None]
    if not active_sources:
        return

    # 遍历顶点自己的 groups，而不是对每个组问一次 vg.weight()——后者对不在组里的
    # 顶点会抛 RuntimeError，等于把异常当控制流用，顶点一多开销就很可观。
    source_indices = {vg.index for vg in active_sources}
    target_index = target_vg.index

    # 先收集再写入：写入会改变顶点的所属组，边遍历 vert.groups 边写有可能读到
    # 正在变动的集合。
    pending = []
    for vert in obj.data.vertices:
        total_src_w = 0.0
        tgt_w = 0.0
        for g in vert.groups:
            if g.group in source_indices:
                total_src_w += g.weight
            elif g.group == target_index:
                tgt_w = g.weight
        if total_src_w <= 0.0:
            continue
        pending.append((vert.index, min(tgt_w + total_src_w, 1.0)))

    for vert_index, weight in pending:
        target_vg.add([vert_index], weight, 'REPLACE')

    for src_vg in active_sources:
        obj.vertex_groups.remove(src_vg)


def redistribute_vgroups(obj, rows):
    """Move each source group's weights onto its targets by fraction, then delete
    the sources.  *rows*: ``[(source group, parts), ...]`` where *parts* is
    ``[(target group, fraction), ...]`` or a callable taking the mesh vertex and
    returning that list (a split that depends on where the vertex is).

    Every source is read before anything is written, so a target that is also a
    source (VRChat ``Chest`` onto DMC5's ``Chest``) is not counted twice.  A
    target that already holds weights keeps them and gains the moved ones.
    Returns whether anything was moved."""
    vgs = obj.vertex_groups
    rows = [(vgs[s], parts) for s, parts in rows if vgs.get(s) is not None]
    if not rows:
        return False
    by_index = {vg.index: parts for vg, parts in rows}
    moved = {}
    for vert in obj.data.vertices:
        for g in vert.groups:
            parts = by_index.get(g.group)
            if parts is None or not g.weight:
                continue
            if callable(parts):
                parts = parts(vert)
            for dst, f in parts:
                cell = moved.setdefault(dst, {})
                cell[vert.index] = cell.get(vert.index, 0.0) + g.weight * f
    for vg, _parts in rows:
        vgs.remove(vg)
    for dst, cells in moved.items():
        vg = vgs.get(dst) or vgs.new(name=dst)
        idx = vg.index
        for vid, w in cells.items():
            old = next((g.weight for g in obj.data.vertices[vid].groups if g.group == idx), 0.0)
            vg.add([vid], min(1.0, old + w), 'REPLACE')
    return True


def rename_or_merge_vgroup(obj, old_name, new_name):
    """
    将顶点组重命名（目标不存在时）或合并权重（目标已存在时），合并后删除旧组。
    返回 True 表示执行了操作，False 表示旧组不存在。
    """
    old_vg = obj.vertex_groups.get(old_name)
    if old_vg is None:
        return False
    existing_vg = obj.vertex_groups.get(new_name)
    if existing_vg is None:
        old_vg.name = new_name
        return True
    old_index = old_vg.index
    existing_index = existing_vg.index
    pending = []
    for vert in obj.data.vertices:
        old_w = None
        existing_w = 0.0
        for g in vert.groups:
            if g.group == old_index:
                old_w = g.weight
            elif g.group == existing_index:
                existing_w = g.weight
        if old_w is None:
            continue
        pending.append((vert.index, min(existing_w + old_w, 1.0)))

    for vert_index, weight in pending:
        existing_vg.add([vert_index], weight, 'REPLACE')
    obj.vertex_groups.remove(old_vg)
    return True


# Outer-surface normalisation (mouth groups): the reference displacement is this
# percentile of the displacement over outer-surface vertices, not the mesh maximum.
SURFACE_REF_PERCENTILE = 0.95
# Inside/outside test: a vertex is "inside" (mouth cavity, teeth, tongue) when a
# ray cast forward from it hits the same mesh again.
_INTERIOR_RAY_DIR = (0.0, -1.0, 0.0)
_INTERIOR_RAY_START_OFFSET = 0.0005
_INTERIOR_RAY_MAX_DIST = 0.06


def _interior_depths(me):
    """Per vertex: distance to the surface in front of it, or None for outer surface.

    The ray starts a hair in front of the vertex so it does not hit its own faces.
    Distances are in the mesh's local units, like the displacements.
    """
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    bvh = BVHTree.FromPolygons([v.co.copy() for v in me.vertices],
                               [tuple(p.vertices) for p in me.polygons])
    fwd = Vector(_INTERIOR_RAY_DIR)
    depths = [None] * len(me.vertices)
    for v in me.vertices:
        hit = bvh.ray_cast(v.co + fwd * _INTERIOR_RAY_START_OFFSET, fwd,
                           _INTERIOR_RAY_MAX_DIST)
        if hit[0] is not None:
            depths[v.index] = hit[3]
    return depths


def shape_key_to_weights(obj, active_kb, basis_kb, ignore_threshold=0.001,
                         weight_strength=1.0, smooth_factor=0.5,
                         smooth_iters=10, sync_seams=True, direction=None,
                         vg_name=None, surface_ref=False, interior_falloff=None,
                         side=None, dry_run=False):
    """
    Convert a shape key to a vertex group using normalized, Laplacian-smoothed weights.

    Weights are normalized so the vertex with the largest displacement always gets 1.0,
    with others scaled proportionally. Coincident vertices (UV seam duplicates) are
    synced after each smoothing pass to prevent tearing.

    direction: optional normalized Vector. When set, only vertices whose displacement
    projects positively onto this axis contribute; weight = dot product magnitude.
    This lets you split a single shape key (e.g. blink) into per-direction groups
    (upper eyelid vs lower eyelid) by running the operator twice with opposite signs.

    surface_ref: normalise by the SURFACE_REF_PERCENTILE of the displacement over
    outer-surface vertices instead of the whole-mesh maximum. For an open mouth the
    teeth, tongue and cavity wall move further than the lips, so the maximum leaves
    the lips with only a fraction of the weight. Falls back to the maximum when no
    outer-surface vertex moves.

    interior_falloff: optional (d0, d1) in local units. Interior vertices (see
    _interior_depths) keep full weight up to depth d0, then fade linearly to 0 at d1.

    side: +1 / -1 keeps only vertices whose rest position lies on the +X / -X side of the
    object's world origin. For a key that moves both eyes at once (blink), this is how one
    eye's group is cut out of it.

    dry_run: stop after the displacement scan and return what a real run would return,
    without touching vertex groups -- lets a caller test whether a key is usable before
    committing to it.

    Returns the number of affected vertices, or None if no valid displacement is found.
    """
    vertices = obj.data.vertices
    v_count = len(vertices)
    raw_weights = [0.0] * v_count
    max_val = 0.0
    valid_count = 0

    filter_dir = Vector(direction).normalized() if direction is not None else None
    world_mat3 = obj.matrix_world.to_3x3() if filter_dir is not None else None

    seam_groups = []
    if sync_seams and not dry_run:
        coincident = {}
        for i, v in enumerate(vertices):
            key = (round(v.co.x, 5), round(v.co.y, 5), round(v.co.z, 5))
            coincident.setdefault(key, []).append(i)
        # Split coincident groups by normal similarity: true UV-seam duplicates share
        # nearly identical normals, while touching-but-separate geometry (e.g. upper/lower
        # lip when mouth is closed) faces opposite directions and must not be averaged.
        for group in coincident.values():
            if len(group) < 2:
                continue
            sub: list[list[int]] = []
            for v_idx in group:
                n = vertices[v_idx].normal
                for sg in sub:
                    if vertices[sg[0]].normal.dot(n) > 0.9:
                        sg.append(v_idx)
                        break
                else:
                    sub.append([v_idx])
            seam_groups.extend(sg for sg in sub if len(sg) > 1)

    mat_world = obj.matrix_world if side is not None else None

    for i in range(v_count):
        if side is not None and (mat_world @ basis_kb.data[i].co).x * side <= 0:
            continue
        disp = active_kb.data[i].co - basis_kb.data[i].co
        if filter_dir is not None:
            val = (world_mat3 @ disp).dot(filter_dir)
            if val <= ignore_threshold:
                continue
        else:
            val = disp.length
            if val <= ignore_threshold:
                continue
        if val > max_val:
            max_val = val
        raw_weights[i] = val
        valid_count += 1

    if valid_count == 0 or max_val == 0:
        return None
    if dry_run:
        return valid_count

    depths = (_interior_depths(obj.data)
              if surface_ref or interior_falloff is not None else None)

    ref_val = max_val
    if surface_ref:
        surface_vals = sorted(raw_weights[i] for i in range(v_count)
                              if raw_weights[i] > 0 and depths[i] is None)
        if surface_vals:
            ref_val = surface_vals[int(SURFACE_REF_PERCENTILE * (len(surface_vals) - 1))]

    for i in range(v_count):
        if raw_weights[i] > 0:
            raw_weights[i] = min(1.0, (raw_weights[i] / ref_val) * weight_strength)
            if interior_falloff is not None and depths[i] is not None:
                d0, d1 = interior_falloff
                raw_weights[i] *= max(0.0, min(1.0, 1.0 - (depths[i] - d0) / (d1 - d0)))

    for group in seam_groups:
        avg = sum(raw_weights[idx] for idx in group) / len(group)
        for idx in group:
            raw_weights[idx] = avg

    if smooth_iters > 0:
        adj = {i: [] for i in range(v_count)}
        for edge in obj.data.edges:
            adj[edge.vertices[0]].append(edge.vertices[1])
            adj[edge.vertices[1]].append(edge.vertices[0])

        for _ in range(smooth_iters):
            new_weights = raw_weights.copy()
            for i in range(v_count):
                neighbors = adj[i]
                if not neighbors:
                    continue
                avg_n = sum(raw_weights[n] for n in neighbors) / len(neighbors)
                new_weights[i] = (raw_weights[i] * (1.0 - smooth_factor)
                                  + avg_n * smooth_factor)
            if sync_seams:
                for group in seam_groups:
                    avg = sum(new_weights[idx] for idx in group) / len(group)
                    for idx in group:
                        new_weights[idx] = avg
            raw_weights = new_weights

    if vg_name is None:
        vg_name = active_kb.name
    existing = obj.vertex_groups.get(vg_name)
    if existing:
        obj.vertex_groups.remove(existing)
    vg = obj.vertex_groups.new(name=vg_name)

    for i, w in enumerate(raw_weights):
        if w > 0.001:
            vg.add([i], min(1.0, w), 'REPLACE')

    return valid_count


def bone_has_weights(bone_name, mesh_objects):
    """检查骨骼在绑定网格中是否有任何顶点权重（用于尾骨判断）"""
    for obj in mesh_objects:
        vg = obj.vertex_groups.get(bone_name)
        if vg is None:
            continue
        vg_index = vg.index
        for v in obj.data.vertices:
            for g in v.groups:
                if g.group == vg_index and g.weight > 0:
                    return True
    return False


def build_bone_chains(selected_names, arm_obj):
    """
    从选中骨骼中重建链结构（需在 EDIT 模式下调用）。
    返回 list of lists，每个子列表是一条从根到末的骨骼名链。
    分叉点处截断当前链，每个分支各自开始新链。
    """
    selected_set = set(selected_names)
    bones = arm_obj.data.edit_bones
    chains = []

    def traverse(name, current_chain):
        current_chain.append(name)
        bone = bones.get(name)
        if not bone:
            chains.append(list(current_chain))
            return
        sel_children = [c.name for c in bone.children if c.name in selected_set]
        if len(sel_children) == 0:
            chains.append(list(current_chain))
        elif len(sel_children) == 1:
            traverse(sel_children[0], current_chain)
        else:
            # 分叉：当前链在此截断，每个分支独立开始
            chains.append(list(current_chain))
            for child_name in sel_children:
                traverse(child_name, [])

    roots = [n for n in selected_names
             if bones.get(n) and
             (bones[n].parent is None or bones[n].parent.name not in selected_set)]

    for root in roots:
        traverse(root, [])

    return chains


def build_chain_from_head(head_name, arm_obj):
    """
    从 head_name 骨骼向下遍历，返回骨骼名列表（从根到末）。
    遇到分叉（多个子骨）时截断，不进入任何分支。
    需在 EDIT 模式下调用。
    """
    bones = arm_obj.data.edit_bones
    chain = []
    current = head_name
    while current:
        bone = bones.get(current)
        if bone is None:
            break
        chain.append(current)
        children = bone.children
        if len(children) == 1:
            current = children[0].name
        else:
            break
    return chain

# ---------------------------------------------------------------------------
# 权重归一化
# ---------------------------------------------------------------------------

# 纯判据住在 pre_export_check（bpy-free 那一层），本模块 import mathutils，
# 离线测试装不进来。这里只做转发，保持单一实现。
from .pre_export_check import WEIGHT_SUM_EPS, classify_weight_sum  # noqa: F401


#: mmd_tools 在导入时打的两个纯标记用顶点组，权重值是"边缘缩放系数"/"顶点顺序"这类
#: 元数据，不对应任何骨骼，也从不该参与形变。留着它们不会被 deform_group_indices
#: 误算进总和，但会占外部（游戏引擎/其他 addon）不做骨名过滤、直接按顶点组数量
#: 分配权重槽位的那类导出路径的名额，把真正的骨骼权重挤掉——所以要在归一化前先删。
MMD_JUNK_GROUP_NAMES = {"mmd_edge_scale", "mmd_vertex_order"}


def strip_mmd_junk_groups(mesh_objs):
    """删掉每个网格上的 mmd_edge_scale / mmd_vertex_order 顶点组，返回删除总数。"""
    removed = 0
    for mesh_obj in mesh_objs:
        for name in MMD_JUNK_GROUP_NAMES:
            vg = mesh_obj.vertex_groups.get(name)
            if vg is not None:
                mesh_obj.vertex_groups.remove(vg)
                removed += 1
    return removed


def deform_group_indices(mesh_obj, armature_obj):
    """*mesh_obj* 上真正参与骨架形变的顶点组下标集合。

    按骨名匹配，并且尊重 ``bone.use_deform``。**不能**图省事用全部顶点组：
    头像网格上常有形状遮罩、UV 遮罩一类的非形变组，把它们一起归一化就是破坏数据。
    """
    if armature_obj is None:
        return set()
    deform = {b.name for b in armature_obj.data.bones if b.use_deform}
    return {vg.index for vg in mesh_obj.vertex_groups if vg.name in deform}


def normalize_deform_weights(mesh_objs, armature_obj, eps=WEIGHT_SUM_EPS):
    """把每个网格的骨骼形变组逐顶点归一化到 1，返回统计 dict。

    直接写 ``MeshVertex.groups[i].weight``，**不走** ``bpy.ops``：

    - ``vertex_group_normalize_all`` 的 ``lock_active`` 默认 ``True``，会漏掉当前
      活动组，而哪个组是活动的取决于 UI 状态 —— 结果不可复现。
    - 它的 ``group_select_mode`` 是动态枚举、默认空字符串，留空会退到 ``ALL``，
      把非形变顶点组一起归一化。
    - 走操作符还得管模式和活动物体。

    归一化**不改变当前外观**：Blender 的骨架形变本身就除以权重总和，RE Mesh Editor
    与 mod3 的导出器同样先 ``/ weightSums`` 再量化到 255 / 1023。它的价值在于把隐患
    拆掉 —— 总和跑偏的顶点一旦被刷过一笔，Auto Normalize 会把其余组按比例放大，
    原本 0.02 的幽灵残留变成 0.2，从看不见变成看得见的错误影响；Smooth/Blur 则把
    缺口摊给邻居。所以要在任何刷权重动作**之前**做。

    总和为 0 的顶点跳过并单独计数：0/0 没有归一化可言，那是真的洞，只能上报。
    """
    stats = {"meshes": 0, "verts": 0, "fixed": 0, "unweighted": 0,
             "worst_before": 1.0, "worst_mesh": None, "mmd_junk_removed": 0}
    stats["mmd_junk_removed"] = strip_mmd_junk_groups(mesh_objs)
    for mesh_obj in mesh_objs:
        idx = deform_group_indices(mesh_obj, armature_obj)
        if not idx:
            continue
        stats["meshes"] += 1
        touched = False
        for v in mesh_obj.data.vertices:
            rows = [g for g in v.groups if g.group in idx]
            if not rows:
                continue
            stats["verts"] += 1
            total = sum(g.weight for g in rows)
            verdict = classify_weight_sum(total, eps)
            if verdict == "unweighted":
                stats["unweighted"] += 1
                continue
            if verdict == "ok":
                continue
            if abs(total - 1.0) > abs(stats["worst_before"] - 1.0):
                stats["worst_before"] = total
                stats["worst_mesh"] = mesh_obj.name
            for g in rows:
                g.weight = g.weight / total
            stats["fixed"] += 1
            touched = True
        if touched:
            mesh_obj.data.update()
    return stats


def distribute_and_remove(arm_obj, splits, meshes=None, remove_bones=True):
    """Distribute each split source's weights over its targets, then remove it.

    *splits* is ``[(source_bone, [(target_bone, factor), ...]), ...]``.  Used by both
    conversion paths: the cross-game port (where the targets are the destination
    game's twist bones, built by the insert rules, so this must run **after** the
    insertions) and the standardise path (where the targets are the source rig's own
    surviving twist bones, so there is nothing to build first).

    Callers must have routed the source bones out of any rename/merge handling --
    this is the only place they are removed.

    The distribution itself is ``twist_chain.apply_to_weights``, not a second copy
    of the arithmetic: the offline tests assert weight conservation and roll
    fidelity against that function, and a private reimplementation here would be
    the one path those assertions do not cover.
    """
    if not splits:
        return 0

    # *meshes* overrides the attached set: the one-click converter works on the
    # user's selection and never touches the armature, so it passes its own list
    # together with remove_bones=False.
    if meshes is None:
        meshes = pose_bake.attached_meshes(arm_obj)
    done = 0
    for mesh_obj in meshes:
        vgs = mesh_obj.vertex_groups
        for src, rows in splits:
            src_vg = vgs.get(src)
            if src_vg is None:
                continue
            si = src_vg.index
            # Only the vertices actually in the source group: vertex_group.weight()
            # raises for a vertex it does not hold, so walking the whole mesh through
            # the generic accessor would be one exception per miss.
            ids = [v.index for v in mesh_obj.data.vertices
                   if any(g.group == si for g in v.groups)]
            if not ids:
                continue
            for dst, _factor in rows:
                if vgs.get(dst) is None:
                    vgs.new(name=dst)

            def get_weight(group, vid, _vgs=vgs):
                vg = _vgs.get(group)
                if vg is None:
                    return 0.0
                try:
                    return vg.weight(vid)
                except RuntimeError:
                    return 0.0

            def set_weight(group, vid, w, _vgs=vgs):
                _vgs[group].add([vid], w, 'REPLACE')

            twist_chain.apply_to_weights(get_weight, set_weight, {src: rows}, ids)
            vgs.remove(src_vg)
            done += 1

    # The bones go last, once every mesh has had its groups redistributed.
    names = {src for src, _rows in splits} if remove_bones else set()
    if names:
        bpy.context.view_layer.objects.active = arm_obj
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            eb = arm_obj.data.edit_bones
            for name in sorted(names):
                bone = eb.get(name)
                if bone is not None:
                    eb.remove(bone)
        finally:
            bpy.ops.object.mode_set(mode='OBJECT')
    return done
