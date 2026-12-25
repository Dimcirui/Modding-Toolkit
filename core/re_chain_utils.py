import sys
import time
import bpy
from dataclasses import dataclass
from ..core.bone_mapper import BoneMapManager, resolve_preset
from ..core.standard_ops import _build_fuzzy_preset_bones


@dataclass
class REChainConfig:
    chain_format: str = '.chain2'
    chain_file_type: str = 'chain2'
    auto_create_collection: bool = False
    collection_name: str = ''
    tuning: dict | None = None
    settings_mode: str = 'SHARED'
    selected_collection: str = ''
    sync_orientation: bool = False
    straighten_orientation: bool = False
    # 统一覆写 colliderFilterInfoPath：None=不动；""=留空(RE4/RE9，否则崩溃)；路径=MHWs 标准
    collider_filter_path: str | None = None
    # 创建完所有链之后自动对每个 ChainSettings 组应用角度限制坡度
    apply_angle_ramp: bool = False
    apply_angle_ramp_max: float = 1.047198   # ≈ 60°
    apply_angle_ramp_iter: int = 4
    # 建完后检查新节点静止时与碰撞体的间距，能缩半径分开的就缩（chain-skill 04）
    fix_rest_clearance: bool = False
    # 目标游戏代码：GUESS 写 groupDefaultAttr 时按它换位义（.chain 与 chain2 的位不同，
    # RE4 的 chain 自带碰撞体）。None = 不换。
    game: str | None = None
    # 文件头调校没写进去的字段（由 _apply_header_tuning 填）
    tuning_failed: list | None = None
    # 给定的链：[(链首骨名, [骨名, ...])]，代替 chain_role 标记与分解（Unity PhysBone）。
    # 目标集合里已有、或与已收路径共用骨骼的路径跳过。
    explicit_paths: list | None = None
    created_collections: list | None = None  # optional rollback log for callers


def _patch_chain_cleanup():
    """把所有模块里的 alignChains + setChainBoneColor 换成 no-op，返回原函数。

    返回值必须交给 _restore_chain_cleanup() 还原。早先的版本靠"再调一次本函数"来
    恢复，但那一遍只是重新收集**当前**属性——也就是 lambda——什么都没还原，于是
    第一次建链之后 RE Chain Editor / MHW Model Editor 的对齐与骨骼着色在整个会话里
    都是空函数。
    """
    saved = []
    for mod in list(sys.modules.values()):
        has_align = hasattr(mod, 'alignChains') and callable(mod.alignChains)
        has_color = hasattr(mod, 'setChainBoneColor') and callable(mod.setChainBoneColor)
        if has_align and has_color:
            saved.append((mod, mod.alignChains, mod.setChainBoneColor))
            mod.alignChains = lambda: None
            mod.setChainBoneColor = lambda x: None
    return saved


def _restore_chain_cleanup(saved):
    for mod, align, color in saved:
        mod.alignChains = align
        mod.setChainBoneColor = color


def _chain_cleanup_host(saved, category, op_name):
    """saved 里属于 bpy.ops.<category>.<op_name> 所在插件的那一项，找不到时取第一项。

    同时装着上游与 fork（或 RE Chain 与 MHW Model Editor）时，sys.modules 里排第一的
    未必是正在被驱动的那个插件，收尾的那一次对齐必须调它自己的。
    """
    if not saved:
        return None
    cls = bpy.types.Operator.bl_rna_get_subclass_py(f"{category.upper()}_OT_{op_name}")
    owner = getattr(cls, '__module__', '').split('.')
    def shared(entry):
        n = 0
        for a, b in zip(entry[0].__name__.split('.'), owner):
            if a != b:
                break
            n += 1
        return n
    best = max(saved, key=shared)
    return best if shared(best) else saved[0]


# ============================================================
# 加速 RE-Chain-Editor 的 chain/chain2 导入
# ============================================================
#
# 上游 importChainFile() 把 alignChains() 放在**链组循环内部**（每导入一个组调一次），
# 而 alignChains() 自身扫描**全场景**所有 RE_CHAIN_CHAINGROUP，并在其内层循环里调用
# bpy.context.view_layer.update() —— 那是一次全量依赖图求值。于是导入 G 个组的代价是
# O(G²·m) 次全量求值，且场景里已有的链也每次重扫。
#
# 实测（Blender 5.1，MHWilds_Chain_Editor 分支，196 组 / 820 节点的场景，
# 脏图后 19ms/次求值）：
#     一次 alignChains()            = 820 次求值 ≈ 15.8 s
#     导入 196 组                    ≈ 241,000 次求值 ≈ 78 分钟
#     提到循环外只调一次             ≈ 1,639 次求值 ≈ 32 s   （147×）
# 这不是理论问题：一次被 Ctrl+C 打断的 RE9 导入只建出 53 组里的前 43 组，links 全丢
# （links 在组循环之后才导入），静态看毫无异常。
#
# 补丁方式：不改上游源码（它已 archived，且分支众多 —— 见 CLAUDE.md）。
# alignChains() 在 importChainFile 函数体内是**运行时解析的模块全局**，所以把
# 模块属性换成 no-op 就能拦下；导入结束后恢复并只调用一次。
# 但 __init__.py 是 `from .modules.blender_re_chain import importChainFile`，算子持有
# 自己的绑定，所以 importChainFile 必须在**每个持有该属性的模块**上都包一层。

_FAST_IMPORT_MARK = "_mtk_fast_chain_import"

#: Groups / settings a .chain or .chain2 can hold (ubyte counts in the header).
CHAIN_UBYTE_LIMIT = 255


def _modules_with_attr(attr):
    """所有把 attr 作为可调用属性暴露出来的已加载模块。"""
    for mod in list(sys.modules.values()):
        if mod is None:
            continue
        try:
            if callable(getattr(mod, attr, None)):
                yield mod
        except Exception:
            continue


def _owner_first(saved, original):
    """*saved* ``[(host, fn)]`` with the host from *original*'s own addon first."""
    owner = (getattr(original, "__module__", "") or "").split(".")
    def shared(entry):
        n = 0
        for a, b in zip(getattr(entry[0], "__name__", "").split("."), owner):
            if a != b:
                break
            n += 1
        return n
    return sorted(saved, key=shared, reverse=True)


def _make_fast_import(original, align_hosts):
    def fast_import(*args, **kwargs):
        saved = []
        for host in align_hosts:
            try:
                saved.append((host, host.alignChains))
                host.alignChains = lambda: None
            except Exception:
                pass
        try:
            return original(*args, **kwargs)
        finally:
            for host, fn in saved:
                try:
                    host.alignChains = fn
                except Exception:
                    pass
            # 循环外补一次：最后一次 per-group 调用本来就会扫全场景，
            # 所以只调一次的终态与逐组调用的终态相同。
            # 调的必须是这次导入所属插件自己的 alignChains：上游和 fork 同时加载时，
            # saved 里排第一的可能是另一个插件的。
            for _host, fn in _owner_first(saved, original)[:1]:
                try:
                    t = time.perf_counter()
                    fn()
                    print(f"[ChainImport] alignChains once: "
                          f"{time.perf_counter() - t:.2f}s", file=sys.stderr)
                except Exception as e:
                    print(f"[ChainImport] alignChains failed: {e}", file=sys.stderr)

    setattr(fast_import, _FAST_IMPORT_MARK, True)
    fast_import._mtk_original = original
    return fast_import


def install_fast_chain_import():
    """给 RE-Chain-Editor 的 chain/chain2 导入打上快速补丁。返回被打补丁的绑定数。

    幂等；找不到 RE-Chain-Editor 时返回 0（不报错）。"""
    align_hosts = [m for m in _modules_with_attr("alignChains")
                   if getattr(m, "importChainFile", None) is not None]
    if not align_hosts:
        return 0

    patched = 0
    for mod in _modules_with_attr("importChainFile"):
        fn = mod.importChainFile
        if getattr(fn, _FAST_IMPORT_MARK, False):
            continue
        try:
            mod.importChainFile = _make_fast_import(fn, align_hosts)
            patched += 1
        except Exception:
            continue
    return patched


def uninstall_fast_chain_import():
    """撤销补丁，恢复上游原始行为。返回恢复的绑定数。"""
    restored = 0
    for mod in _modules_with_attr("importChainFile"):
        fn = mod.importChainFile
        if not getattr(fn, _FAST_IMPORT_MARK, False):
            continue
        try:
            mod.importChainFile = fn._mtk_original
            restored += 1
        except Exception:
            continue
    return restored


# ---------------------------------------------------------------------------
# 外部补丁 2：让 chainFileType 跟随当前活动集合
#
# chainFileType 是 **scene 级** 枚举，RE-Chain-Editor 只在 createChainCollection
# 里写过一次（blender_re_chain.py:96-100，从集合名后缀推断），此后没有任何东西
# 会重新推导它。于是场景里同时存在 .chain 和 .chain2 集合时，它永远停留在**最后
# 一次导入**的值。
#
# 这不是显示问题。它决定 Set Attribute Flag 用哪张位表
# （re_chain_operators.py:2123/2155）、header/settings/group/node 面板画哪些字段
# （ui_re_chain_panels.py:202/318/452-457/551）、chain2 subdata 面板的 poll(:416)，
# 以及全部 7 个 create 类算子。停在错误的值上编辑 .chain，写回去的就是 chain2 的
# 位含义——正是 chain_convert.translate_group_attr 修掉的那个错误，被手工重造。
#
# 用 msgbus 订阅"活动物体变化"，而不是 depsgraph handler：回调只在**选择改变**时
# 触发一次，没有逐帧成本。msgbus 订阅会在读取 .blend 时清空，所以要在 load_post
# 里重新订阅。
_SYNC_MARK = "_mtk_chain_type_sync"
_sync_owner = None


def _collection_parent_map():
    """{子集合名: 父集合}。集合数量是几十的量级，每次选择变化重建一次可以忽略。"""
    parents = {}
    for col in bpy.data.collections:
        for child in col.children:
            parents[child.name] = col
    return parents


def _owning_chain_collection(obj):
    """obj 所在的 chain/clsp 集合；碰撞体和 link 住在子集合里，所以要往上找。"""
    if obj is None:
        return None
    parents = _collection_parent_map()
    for col in obj.users_collection:
        seen = set()
        while col is not None and col.name not in seen:
            seen.add(col.name)
            if _is_valid_chain_collection(col):
                return col
            col = parents.get(col.name)
    return None


def _sync_chain_file_type(*_args):
    """把 toolpanel 指向活动物体真正所属的那个链集合。

    活动物体不在任何链集合里时**什么都不做**——用户可能只是点了骨架或网格，
    此时清空指针会比留着旧值更烦人。
    """
    try:
        toolpanel = getattr(bpy.context.scene, "re_chain_toolpanel", None)
        if toolpanel is None:
            return
        col = _owning_chain_collection(getattr(bpy.context, "active_object", None))
        if col is None:
            return
        from ..core.chain_convert import chain_file_type_for
        # 集合指针和格式一起走：只改其中一个会让 create 类算子把某个格式的对象
        # 建进另一个格式的集合里，比不改更糟。
        if toolpanel.chainCollection is not col:
            toolpanel.chainCollection = col
        file_type = chain_file_type_for(col.name)
        if file_type is not None and toolpanel.chainFileType != file_type:
            toolpanel.chainFileType = file_type
    except Exception:
        # msgbus 回调抛异常会污染整个 UI 事件循环，任何情况下都不能往外扔
        pass


@bpy.app.handlers.persistent
def _resubscribe_chain_type_sync(*_args):
    install_chain_type_sync()
    # The fast-import patch is otherwise only attempted for ~10 s after this
    # addon registers (__init__._patch_chain_import): RE Chain Editor, or its
    # fork, enabled later -- or a switch between the two mid-session -- stayed
    # on the O(G^2) import.  A file load is a cheap moment to catch up; the
    # install is idempotent.
    try:
        install_fast_chain_import()
    except Exception as e:
        print(f"[ChainImport] fast import patch skipped: {e}", file=sys.stderr)


def install_chain_type_sync():
    """订阅活动物体变化，保持 chainFileType 与所选集合一致。幂等。"""
    global _sync_owner
    if bpy.app.background:
        return 0            # 无 UI，没有"当前选择"可跟随
    if _sync_owner is None:
        _sync_owner = object()
    bpy.msgbus.clear_by_owner(_sync_owner)
    try:
        bpy.msgbus.subscribe_rna(
            key=(bpy.types.LayerObjects, "active"),
            owner=_sync_owner, args=(), notify=_sync_chain_file_type)
    except Exception:
        return 0
    handlers = bpy.app.handlers.load_post
    if not any(getattr(h, _SYNC_MARK, False) for h in handlers):
        setattr(_resubscribe_chain_type_sync, _SYNC_MARK, True)
        handlers.append(_resubscribe_chain_type_sync)
    return 1


def uninstall_chain_type_sync():
    """撤销订阅，恢复上游行为。"""
    global _sync_owner
    for h in [h for h in bpy.app.handlers.load_post
              if getattr(h, _SYNC_MARK, False)]:
        bpy.app.handlers.load_post.remove(h)
    if _sync_owner is not None:
        try:
            bpy.msgbus.clear_by_owner(_sync_owner)
        except Exception:
            pass
        _sync_owner = None
    return 1


def _decompose_chains(head_pb, armature, physics_bones, static=None):
    """将以 head_pb 为根的物理链递归分解为多条线性路径。

    链的起点（主链首或分支起点）有两根以上物理子骨、又没有标主干延续时，它是几条链
    共同的父骨（外套、眼镜的挂件根骨，蝴蝶结的结），自己不进链、保持静止，各子骨
    各自起链（chain-skill 06「清点可作物理的骨件」）。以前它被当成链首：带着 Free
    Root Rotation 的链首会转向下一节点，于是整件外套、整副眼镜跟着它翻。链中间的
    分叉（尾巴中段挂着缎带）照旧：主干到分叉骨收尾，各分支从子骨开始。
    *static* 给了就把这些静止的父骨名放进去。"""
    paths = []

    def walk(pb, current_path):
        bone_data = armature.data.bones.get(pb.name)
        physics_children = [
            armature.pose.bones[c.name]
            for c in (bone_data.children if bone_data else ())
            if c.name in physics_bones
            and armature.pose.bones.get(c.name)
            and not c.name.endswith('_End')
        ]
        if (not current_path and len(physics_children) >= 2
                and not any(c.get("chain_role") == "main_continue" for c in physics_children)):
            if static is not None:
                static.add(pb.name)
            for child in physics_children:
                walk(child, [])
            return

        current_path = current_path + [pb.name]
        if not bone_data:
            paths.append(current_path)
            return

        if not physics_children:
            end_pb = armature.pose.bones.get(f"{pb.name}_End")
            if end_pb and end_pb.name in physics_bones:
                current_path = current_path + [end_pb.name]
            paths.append(current_path)
            return

        if len(physics_children) == 1:
            walk(physics_children[0], current_path)
            return

        main_child = next(
            (c for c in physics_children if c.get("chain_role") == "main_continue"),
            None
        )

        if main_child:
            walk(main_child, current_path)
            for branch in physics_children:
                if branch != main_child:
                    walk(branch, [])
        else:
            end_pb = armature.pose.bones.get(f"{pb.name}_End")
            if end_pb and end_pb.name in physics_bones:
                current_path = current_path + [end_pb.name]
            paths.append(current_path)
            for child in physics_children:
                walk(child, [])

    walk(head_pb, [])
    return paths


def _existing_chain_paths(col):
    """已在 col 里的每条链的骨骼序列，读法与导出器相同：从 Chain Group 起逐级跟
    RE_CHAIN_NODE 子对象，取各节点 BoneName 约束的 subtarget。子组与 jiggle 不跟。"""
    paths = set()
    for grp in col.all_objects:
        if grp.get("TYPE") != "RE_CHAIN_CHAINGROUP":
            continue
        seq = []
        node = next((c for c in grp.children if c.get("TYPE") == "RE_CHAIN_NODE"), None)
        while node is not None:
            con = node.constraints.get("BoneName")
            seq.append(con.subtarget if con else "")
            node = next((c for c in node.children if c.get("TYPE") == "RE_CHAIN_NODE"), None)
        if seq:
            paths.add(tuple(seq))
    return paths


def _collect_chain_entries(chain_heads, armature, physics_bones, existing=(), static=None):
    """把各链首分解出的路径收成 [(head_pb, paths, path)]，同一条骨骼序列只留一份。

    去重不能省：分叉骨的物理子骨同时被标成 branch_head，而 _decompose_chains 从
    主链首往下走时本来就会把每条分支拆出来，于是分支会作为链首再被分解一次——
    每条分支生成两遍，嵌套分叉里的生成三遍。head 排在 branch_head 前面，重复的
    路径就留主链首那份（GUESS 模式按链首分类，结果因此是确定的）。

    不只比整条序列：分解把物理骨分成互不相交的路径，所以和已收的路径**共用任何一根骨**
    的路径都是重复。链首标记是存下来的属性，拓扑变了不会自己更新——智能嫁接原样抄来源
    骨架的标记，来源分叉处的一根子骨被当辅助骨删掉后，剩下那根仍标着 branch_head，
    实际已在线性链中间；从它分解出的是主链的一截尾巴，整条比较认不出，链就叠了一份。
    链首按到链根的深度排（外层先收），这截尾巴总是后到、被跳过。

    existing 是目标集合里已有链的骨骼序列，重复点生成时不再叠一份。
    返回 (entries, 跳过的重复条数)。
    """
    def depth(pb):
        d = 0
        b = armature.data.bones.get(pb.name)
        while b is not None and b.parent is not None and b.parent.name in physics_bones:
            d += 1
            b = b.parent
        return d

    ordered = sorted(chain_heads, key=lambda pb: (depth(pb), pb.get("chain_role") != "head"))
    used = {b for p in existing for b in p}
    entries = []
    dup = 0
    for head_pb in ordered:
        paths = _decompose_chains(head_pb, armature, physics_bones, static)
        for path in paths:
            if len(path) < 2:
                print(f"[ChainGen] skip single-bone path: {path[0] if path else '?'} "
                      f"(RE Chain requires at least head + tail)", file=sys.stderr)
                continue
            if used.intersection(path):
                dup += 1
                continue
            used.update(path)
            entries.append((head_pb, paths, path))
    return entries, dup


def branch_levels(paths, parent_of):
    """``{path: level}`` for chain paths (tuples of bone names, root first).

    A path whose first bone hangs under a bone of another path is a branch of
    it, one level deeper; any other path is level 0.  chain2 steps the groups
    in batches by Exe Order and a batch reads the pose from before it started,
    so a branch in its trunk's batch does not see the trunk move this frame and
    swings 30-40% less (chain-skill 03-group-node.md, 分支链).  The level is
    that Exe Order.  *parent_of* maps a bone name to its parent's (or None).
    """
    owner = {b: p for p in paths for b in p}
    levels = {}

    def level(path, seen=()):
        if path in levels:
            return levels[path]
        up = owner.get(parent_of(path[0])) if path else None
        lv = 0 if up is None or up == path or up in seen else level(up, seen + (path,)) + 1
        levels[path] = lv
        return lv

    for p in paths:
        level(p)
    return levels


#: Group attribute Self Collision, the same bit in .chain and .chain2.
_SELF_COLLISION = 16


def _clear_self_collision(col, before):
    """Turn Self Collision off on the groups this run made.  RE Chain Editor
    seeds every new .chain group with it (ChainGroupData's 33971); with its
    0.03 node spheres on millimetre segments the nodes push each other apart
    at rest and short chains splay.  Finished chains do not use it."""
    n = 0
    for o in col.all_objects:
        if o.name in before or o.get("TYPE") != "RE_CHAIN_CHAINGROUP":
            continue
        g = getattr(o, "re_chain_chaingroup", None)
        if g is not None and int(g.attrFlags) & _SELF_COLLISION:
            g.attrFlags = int(g.attrFlags) & ~_SELF_COLLISION
            n += 1
    return n


#: chain-skill 06-build "节点与碰撞": the groups that do not collide at all,
#: and the long strips that collide as capsules.  Keys are chain_classifier's.
_NO_COLLISION_TYPES = frozenset({"ear", "accessory_bouncy", "body_jiggle"})
_STRIP_TYPES = frozenset({
    "hair_generic", "hair_front_bangs", "hair_long_curly", "hair_long_wavy",
    "hair_long_straight", "hair_short", "hair_medium", "hair_twintail",
    "hair_braided", "accessory_ribbon", "accessory_ribbon_long",
    "cloth_sleeves", "fur_tail", "cloth_coat"})
_SHAPE_NONE, _SHAPE_SPHERE, _SHAPE_CAPSULE = "0", "1", "2"
_NONE_RADIUS = 0.001


def node_shape_plan(type_key, count):
    """(shapes, collides) for a group of *count* nodes of chain type *type_key*.

    chain-skill 06-build: the root node is None; a group that does not
    collide (ears, dangling accessories, breast jiggle) is None throughout;
    a long strip is Capsule up to the last node, which is a Sphere; the rest
    keep the builder's Sphere.  *collides* False also means CLSP Flags A = 0."""
    if count <= 0:
        return [], True
    if type_key in _NO_COLLISION_TYPES:
        return [_SHAPE_NONE] * count, False
    body = _SHAPE_CAPSULE if type_key in _STRIP_TYPES else _SHAPE_SPHERE
    shapes = [_SHAPE_NONE] + [body] * (count - 1)
    if count > 1:
        shapes[-1] = _SHAPE_SPHERE
    return shapes, True


def _group_nodes(group_obj):
    """The group's nodes root first (each node parents the next)."""
    node = next((c for c in group_obj.children if c.get("TYPE") == "RE_CHAIN_NODE"), None)
    out = []
    while node is not None:
        out.append(node)
        node = next((c for c in node.children if c.get("TYPE") == "RE_CHAIN_NODE"), None)
    return out


def _rewrite_node_shapes(col, before, entries, types_by_head):
    """Give the groups this run made chain-skill's node shapes, whatever RE
    Chain Editor version built them (every one seeds Sphere 0.03 and CLSP
    Flags -1/-1).  Returns {"groups", "silent"}: groups rewritten, and how
    many of them collide with nothing."""
    type_by_terminal = {path[-1]: types_by_head.get(head.name)
                        for head, _paths, path in entries if path}
    n = silent = 0
    # A snapshot: setting a node's shape makes RE Chain Editor add capsule
    # display objects to the collection, and iterating all_objects through
    # that crashes Blender.
    groups = [o for o in col.all_objects
              if o.name not in before and o.get("TYPE") == "RE_CHAIN_CHAINGROUP"]
    for o in groups:
        con = next((c for c in o.constraints if c.type == 'COPY_LOCATION'), None)
        t = type_by_terminal.get(con.subtarget) if con is not None else None
        nodes = _group_nodes(o)
        shapes, collides = node_shape_plan(t, len(nodes))
        for node, shape in zip(nodes, shapes):
            pg = getattr(node, "re_chain_chainnode", None)
            if pg is None:
                continue
            if pg.collisionShape != shape:
                pg.collisionShape = shape
            if shape == _SHAPE_NONE:
                pg.collisionRadius = _NONE_RADIUS
        g = getattr(o, "re_chain_chaingroup", None)
        if g is not None:
            if hasattr(g, "clspFlags1"):
                g.clspFlags1 = 0
            if not collides and hasattr(g, "clspFlags0"):
                g.clspFlags0 = 0
        n += 1
        silent += not collides
    return {"groups": n, "silent": silent}


def _apply_branch_exe_orders(armature, col, before, paths):
    """Write each new group's Exe Order from its path's branch level and raise
    the header's Last Exe Order to match.  chain2 only: in a .chain the same
    field is the rotation order.  Returns the highest level written."""
    from .chain_convert import chain_file_type_for, exe_order, set_exe_order
    if chain_file_type_for(col.name) == "chain":
        return 0
    bones = armature.data.bones

    def parent_of(name):
        b = bones.get(name)
        return b.parent.name if b is not None and b.parent is not None else None

    levels = branch_levels([tuple(p) for p in paths], parent_of)
    by_terminal = {p[-1]: lv for p, lv in levels.items() if p}
    top = 0
    for o in col.all_objects:
        if o.name in before or o.get("TYPE") != "RE_CHAIN_CHAINGROUP":
            continue
        # chain_from_bone puts the group on the last bone of the path
        con = next((c for c in o.constraints if c.type == 'COPY_LOCATION'), None)
        lv = by_terminal.get(con.subtarget) if con is not None else None
        g = getattr(o, "re_chain_chaingroup", None)
        if not lv or g is None:
            continue
        # 上游 RE Chain Editor 的枚举只到 5，更深的分支写不进去就保持原值。
        if set_exe_order(g, lv):
            top = max(top, lv)
    header = next((o for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_HEADER"), None)
    hpg = getattr(header, "re_chain_header", None)
    if hpg is not None and top > exe_order(hpg):
        set_exe_order(hpg, top)
    return top


def _is_valid_chain_collection(col):
    """与 RE Chain Editor 的 filterChainCollection 逻辑一致"""
    t = col.get("~TYPE", "")
    return (t in ("RE_CHAIN_COLLECTION", "RE_CLSP_COLLECTION")
            and (".chain" in col.name or ".clsp" in col.name))


def _straighten_chain_orientations(armature, physics_bones):
    """在 Edit 模式下将所有物理骨骼调整为竖直向上（+Z）、扭转归零。"""
    from mathutils import Vector
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = armature.data.edit_bones
    up = Vector((0.0, 0.0, 1.0))
    count = 0
    for eb in edit_bones:
        if eb.name in physics_bones:
            length = max(eb.length, 1e-6)
            eb.tail = eb.head + up * length
            eb.roll = 0.0
            count += 1
    bpy.ops.object.mode_set(mode='POSE')
    return count


def _drop_stale_heads(chain_heads, physics_bones, report=None):
    """The chain heads that are still physics bones under the import preset.

    chain_role marks stay on the bones from the conversion that wrote them;
    an import preset fixed since (twist and face helpers moved out of physics)
    does not reach a rig converted before, so its helpers came out as chains.
    The marks are left on the bones; the chains just are not made."""
    kept = [pb for pb in chain_heads if pb.name in physics_bones]
    dropped = sorted(pb.name for pb in chain_heads if pb.name not in physics_bones)
    if dropped:
        print(f"[ChainGen] not physics under the import preset, no chain: {', '.join(dropped)}",
              file=sys.stderr)
        if report is not None:
            from .i18n import T
            report({'INFO'}, T("core.re_chain_utils.stale_heads").format(
                n=len(dropped), bones=", ".join(dropped[:6]) + (" ..." if len(dropped) > 6 else "")))
    return kept


def _build_physics_bones_set(context, armature):
    """构建物理骨骼名称集合（排除预设骨）。"""
    settings = context.scene.mhw_suite_settings
    mapper = BoneMapManager()
    _x, _ = resolve_preset(settings.import_preset_enum, armature, True)
    if _x and mapper.load_preset(_x, is_import_x=True):
        preset_bones = _build_fuzzy_preset_bones(mapper, armature)
    else:
        preset_bones = set()
    return {b.name for b in armature.data.bones if b.name not in preset_bones}


def _file_type_for_format(chain_format, fallback):
    """RE Chain Editor's chainFileType for a chain format ('.chain' / '.chain2')."""
    if chain_format == '.chain2':
        return 'chain2'
    if chain_format == '.chain':
        return 'chain'
    return fallback


def _apply_header_tuning(config, col, header):
    """把 config.tuning 写进 chain2 文件头；写不进的字段名记在 config.tuning_failed。

    只对 chain2 集合写：这些字段（wilds_unkn1/2 等）是 chain2 文件头的，.chain 没有。
    """
    from .chain_convert import apply_header_values, chain_file_type_for
    config.tuning_failed = []
    if not config.tuning or header is None or chain_file_type_for(col.name) == "chain":
        return 0
    pg = getattr(header, "re_chain_header", None)
    if pg is None:
        config.tuning_failed = sorted(config.tuning)
        return 0
    changed, failed = apply_header_values(pg, config.tuning)
    config.tuning_failed = failed
    return changed


def _auto_create_chain_collection(config: REChainConfig):
    """创建集合 + Chain Header 并应用游戏特调。

    调用 RE Chain Editor 的 create_chain_header 操作符，
    post-hoc 覆盖调优字段。

    返回 (collection, header_obj, error_message | None)。
    """
    toolpanel = getattr(bpy.context.scene, 're_chain_toolpanel', None)
    if toolpanel is None:
        return None, None, "RE Chain Editor toolpanel not found"

    old_active = bpy.context.view_layer.objects.active

    try:
        # Must be set before create_chain_header so the header object gets the right data type.
        # createChainCollection (inside create_chain_header) will also set chainFileType based
        # on the collection name, so we don't restore it here — the caller owns that.
        # From the format being created, not from a per-game constant: the
        # dialog lets the user pick .chain or .chain2, and upstream reads this
        # flag *before* it corrects it from the name, so a mismatch gave the
        # header the other format's data class.
        toolpanel.chainFileType = _file_type_for_format(config.chain_format, config.chain_file_type)

        before = set(bpy.data.collections.keys())
        result = bpy.ops.re_chain.create_chain_header(
            collectionName=config.collection_name,
            chainFormat=config.chain_format,
        )
        if result != {'FINISHED'}:
            return None, None, "create_chain_header failed"

        # Upstream builds with collections.new(), so a taken name comes back as
        # "X.chain2.001" -- and points chainCollection at it.  Looking the
        # requested name up instead returned the *old* collection: a second
        # run (or MHWS's name prefilled from the vanilla import) built every
        # chain into the previous result and left the new one holding only a
        # header.
        full_name = config.collection_name.strip() + config.chain_format
        col = toolpanel.chainCollection
        if col is None or col.name not in (set(bpy.data.collections.keys()) - before):
            created = [n for n in set(bpy.data.collections.keys()) - before
                       if n == full_name or n.startswith(full_name + ".")]
            col = bpy.data.collections.get(created[0]) if len(created) == 1 else None
        if col is None:
            return None, None, f"Collection not found: {full_name}"

        if config.created_collections is not None:
            config.created_collections.append(col.name)
        header = next(
            (o for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_HEADER"),
            None
        )
        if header is None:
            return None, None, f"No chain header in {col.name}"

        _apply_header_tuning(config, col, header)
        return col, header, None

    finally:
        if old_active and old_active.name in bpy.data.objects:
            bpy.context.view_layer.objects.active = old_active
            old_active.select_set(True)
            if old_active.type == 'ARMATURE' and bpy.context.mode != 'POSE':
                bpy.ops.object.mode_set(mode='POSE')


def _sync_chain_orientations(armature, chain_head_names, physics_bones):
    """在 Edit 模式下将所有物理链首（及其物理子孙）对齐到各自的身体父级朝向。

    chain_head_names: 链首骨骼名称列表（pose bone 名，在 edit 模式下同样有效）
    physics_bones:    物理骨骼名称集合，用于在递归时跳过身体骨子树
    """
    bpy.ops.object.mode_set(mode='EDIT')
    edit_bones = armature.data.edit_bones

    def align_to_parent(eb):
        parent = eb.parent
        if parent is None:
            return
        parent_dir = (parent.tail - parent.head).normalized()
        eb.tail = eb.head + parent_dir * eb.length
        eb.roll = parent.roll

    def recurse(eb):
        align_to_parent(eb)
        for child in eb.children:
            if child.name in physics_bones:
                recurse(child)
            # body-bone children and their subtrees are silently skipped

    synced = 0
    for name in chain_head_names:
        eb = edit_bones.get(name)
        if eb is None:
            continue
        recurse(eb)
        synced += 1

    bpy.ops.object.mode_set(mode='POSE')
    return synced


# 物理参数写入：跳过的元数据键 / 向量键 / 枚举键
_PARAM_SKIP_KEYS = {"presetVersion", "presetType", "subDataValues", "id",
                    "unknQuaternion", "unknPos"}
_PARAM_VECTOR_KEYS = {"gravity"}
_PARAM_ENUM_KEYS = {"windDelayType", "springCalcType", "motionForceCalcType"}


def _settings_attr_for(value, chain2, game):
    """预设里的 groupDefaultAttr 是 chain2 的位义；写进 .chain 时换成 .chain 的位，
    再把 CollisionCharacter 换成 CollisionModel：.chain 没有 .clsp，碰撞体都在自己里面
    （chain_convert.owns_colliders）。"""
    from . import chain_convert
    if chain2:
        return value
    value, _dropped = chain_convert.translate_group_attr(value, True, False)
    return chain_convert.own_collider_settings_attr(value)


#: The group attribute switches that make a chain collide, by name (the bits
#: differ between .chain and .chain2).  Collision from Setting is not one: it
#: only says where the switches are read from.
_COLLISION_FLAG_NAMES = ("CollisionSelf", "CollisionModel", "CollisionVGround",
                         "CollisionCollider", "CollisionGroup", "CollisionCharacter")


def _collision_bits(chain2):
    from . import chain_convert
    table = chain_convert.GROUP_ATTR_FLAGS_CHAIN2 if chain2 else chain_convert.GROUP_ATTR_FLAGS_CHAIN
    bits = 0
    for name in _COLLISION_FLAG_NAMES:
        bits |= table[name]
    return bits


def group_attr_for_settings(group_attr, settings_attr, chain2):
    """A new group's attrFlags given its settings' groupDefaultAttr.

    RE Chain Editor seeds every group with its own default switches, Chain
    Collisions on, and without Collision from Setting the game reads only the
    group's.  A settings whose preset turns every collision off (breasts,
    flesh, floating parts: groupDefaultAttr 0) was therefore ignored, and the
    breast nodes, inside the chest collider at rest, were pushed out of it.
    Such a group loses its collision switches too; any other is left as it is.
    """
    bits = _collision_bits(chain2)
    if int(settings_attr) & bits:
        return int(group_attr)
    return int(group_attr) & ~bits


def _apply_params_to_cs(cs_obj, params, chain2=True, game=None):
    """把物理参数写入 ChainSettings 对象的 PropertyGroup，返回未能写入的字段名列表。

    *params* 用 chain2 的位义（physics_presets.json）；*chain2* 为 False 时
    groupDefaultAttr 先经 :func:`_settings_attr_for` 换位义。
    """
    pg = getattr(cs_obj, "re_chain_chainsettings", None)
    if pg is None:
        return ["<no re_chain_chainsettings>"]
    skipped = []
    for key, val in params.items():
        if key in _PARAM_SKIP_KEYS:
            continue
        if key == "groupDefaultAttr":
            val = _settings_attr_for(int(val), chain2, game)
        if key in _PARAM_VECTOR_KEYS and isinstance(val, list):
            val = tuple(val)
        try:
            setattr(pg, key, val)
            continue
        except (AttributeError, TypeError, ValueError):
            pass
        # 枚举字段可能要求字符串整数（如 windDelayType）
        if key in _PARAM_ENUM_KEYS:
            try:
                setattr(pg, key, str(int(val)))
                continue
            except (AttributeError, TypeError, ValueError):
                pass
        skipped.append(key)
    return skipped


def _is_settings_obj(o):
    return ("SETTING" in str(o.get("TYPE", "")).upper()
            or "SETTING" in o.name.upper())


def _find_new_settings(col, before_names):
    """create_chain_settings 后，从集合里找出新建的 ChainSettings 对象。"""
    new_objs = [o for o in col.all_objects if o.name not in before_names]
    if not new_objs:
        return None
    typed = [o for o in new_objs if _is_settings_obj(o)]
    return typed[0] if typed else new_objs[0]


def _apply_collider_filter(col, before_names, path):
    """对本次新建的所有 ChainSettings 统一设定 colliderFilterInfoPath，返回设定数量。"""
    n = 0
    for o in col.all_objects:
        if o.name in before_names or not _is_settings_obj(o):
            continue
        pg = getattr(o, "re_chain_chainsettings", None)
        if pg is None:
            continue
        try:
            pg.colliderFilterInfoPath = path
            n += 1
        except (AttributeError, TypeError, ValueError):
            pass
    return n


def _apply_angle_ramp_all(context, armature, col, max_angle, iterations, skip=frozenset()):
    """创建完成后，对集合中所有 chain group 应用角度限制坡度。

    re_chain.apply_angle_limit_ramp 算子会遍历 bpy.context.selected_objects 中
    所有 RE_CHAIN_CHAINGROUP / RE_CHAIN_SUBGROUP 一次性处理，并要求 OBJECT 模式、
    active_object 为 chain group。它读取的是 bpy.context.selected_objects——在外层
    算子 execute() 深处直接 bpy.ops 调用时，仅靠 select_set 设置的选择状态不一定被
    算子上下文采纳，一旦为空算子就静默 CANCELLED。因此这里用 temp_override 显式传入
    selected_objects + active_object，并同时真实 select_set 作双保险，单次调用处理全部组。
    """
    # *skip*: objects already in the collection before this run -- their angles may be
    # hand-tuned, and the ramp is now on by default
    group_objs = [o for o in col.all_objects
                  if o.get("TYPE") in ("RE_CHAIN_CHAINGROUP", "RE_CHAIN_SUBGROUP")
                  and o.name not in skip]
    if not group_objs:
        print("[ChainGen] apply_angle_ramp: no chain group objects found in collection",
              file=sys.stderr)
        return

    from .compat import op_available
    if not op_available('re_chain', 'apply_angle_limit_ramp'):
        print("[ChainGen] apply_angle_ramp: operator re_chain.apply_angle_limit_ramp unavailable",
              file=sys.stderr)
        return

    prev_active = context.view_layer.objects.active
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    # 真实选择（双保险：覆盖那些读取实际选择标志而非上下文的算子内部逻辑）
    try:
        bpy.ops.object.select_all(action='DESELECT')
    except Exception:
        pass
    for o in group_objs:
        try:
            o.select_set(True)
        except Exception:
            pass
    context.view_layer.objects.active = group_objs[0]

    try:
        with context.temp_override(active_object=group_objs[0],
                                   object=group_objs[0],
                                   selected_objects=group_objs,
                                   selected_editable_objects=group_objs):
            res = bpy.ops.re_chain.apply_angle_limit_ramp(
                maxAngleLimit=max_angle, maxIteration=iterations)
        print(f"[ChainGen] apply_angle_ramp: {res} on {len(group_objs)} group(s)",
              file=sys.stderr)
    except Exception as e:
        print(f"[ChainGen] apply_angle_ramp failed: {e}", file=sys.stderr)

    # 恢复活动对象（mode 由调用方保持 OBJECT 即可）
    try:
        bpy.ops.object.select_all(action='DESELECT')
    except Exception:
        pass
    context.view_layer.objects.active = prev_active
    if prev_active:
        try:
            prev_active.select_set(True)
        except Exception:
            pass


def _make_one_chain(armature, toolpanel, path):
    """选中 path 上的骨骼并调用 chain_from_bone，返回是否成功。"""
    bpy.ops.pose.select_all(action='DESELECT')
    for bone_name in path:
        pb2 = armature.pose.bones.get(bone_name)
        if pb2:
            # Blender 4.x: selection lives on Bone data; 5.x: moved to PoseBone
            if hasattr(pb2, 'select'):
                pb2.select = True
            else:
                pb2.bone.select = True
    first_pb = armature.pose.bones.get(path[0]) if path else None
    if first_pb:
        armature.data.bones.active = first_pb.bone
    toolpanel.experimentalPoseModeOptions = True
    return bpy.ops.re_chain.chain_from_bone() == {'FINISHED'}


def _create_chains_guess(armature, toolpanel, col, all_entries, chain_heads, physics_bones,
                         game=None):
    """猜测分组模式：按推测类型分组，每组一个 ChainSettings（含参数），
    第 0 组（None）收纳无匹配的链，不写参数。返回 (created, skipped)。"""
    from collections import OrderedDict
    from .chain_classifier import classify_heads, get_physics_params
    from .chain_convert import chain_file_type_for
    chain2 = chain_file_type_for(col.name) != "chain"

    heads = {pb.name: pb.bone for pb in chain_heads}
    types_by_head = classify_heads(heads, physics_bones)

    groups = OrderedDict()
    groups[None] = []  # 无匹配组排在最前
    for entry in all_entries:
        head_pb = entry[0]
        t = types_by_head.get(head_pb.name)
        groups.setdefault(t, []).append(entry)

    created = 0
    skipped = 0
    for type_key, entries in groups.items():
        if not entries:
            continue
        label = type_key or "unmatched"
        before = {o.name for o in col.all_objects}
        if bpy.ops.re_chain.create_chain_settings() != {'FINISHED'}:
            skipped += len(entries)
            continue
        if type_key is not None:
            cs = _find_new_settings(col, before)
            params = get_physics_params(type_key)
            if cs is not None and params:
                miss = _apply_params_to_cs(cs, params, chain2, game)
                if miss:
                    print(f"[ChainGen GUESS] {label}: skipped params {miss}", file=sys.stderr)
            elif cs is None:
                print(f"[ChainGen GUESS] {label}: settings object not found", file=sys.stderr)
        grp_created = 0
        for entry in entries:
            if _make_one_chain(armature, toolpanel, entry[2]):
                created += 1
                grp_created += 1
            else:
                skipped += 1
        cs = _find_new_settings(col, before) if type_key is not None else None
        spg = getattr(cs, "re_chain_chainsettings", None)
        if spg is not None and hasattr(spg, "groupDefaultAttr"):
            silenced = 0
            for o in col.all_objects:
                if o.name in before or o.get("TYPE") != "RE_CHAIN_CHAINGROUP":
                    continue
                g = getattr(o, "re_chain_chaingroup", None)
                if g is None:
                    continue
                new_attr = group_attr_for_settings(g.attrFlags, spg.groupDefaultAttr, chain2)
                if new_attr != int(g.attrFlags):
                    g.attrFlags = new_attr
                    silenced += 1
            if silenced:
                print(f"[ChainGen GUESS] {label}: collision off on {silenced} groups "
                      f"(settings collide with nothing)", file=sys.stderr)
        print(f"[ChainGen GUESS] group={label:24s} chains={grp_created}/{len(entries)}",
              file=sys.stderr)

    return created, skipped


def _fix_rest_clearance(armature, col, before_names, report):
    """Shrink the new nodes that touch a collider at rest; report what that
    cannot clear.  Never fails the run: the chains are built either way."""
    from .i18n import T
    from . import rest_clearance
    try:
        groups = [o for o in col.all_objects
                  if o.get("TYPE") == "RE_CHAIN_CHAINGROUP" and o.name not in before_names]
        contacts = rest_clearance.check(col, armature, rest_clearance.clsp_for(armature),
                                        groups=groups)
        n = rest_clearance.apply(contacts)
    except Exception as e:      # a broken collider must not cost the user their chains
        print(f"[ChainGen] rest clearance skipped: {e!r}", file=sys.stderr)
        return
    stuck = [c["node"].name for c in contacts if c["new_radius"] is None]
    print(f"[ChainGen] rest clearance: {n} shrunk, {len(stuck)} inside", file=sys.stderr)
    if report is None:
        return
    if n:
        report({'INFO'}, T("core.re_chain_utils.clearance_shrunk").format(n=n))
    if stuck:
        shown = ", ".join(stuck[:8]) + (" …" if len(stuck) > 8 else "")
        report({'WARNING'}, T("core.re_chain_utils.clearance_stuck").format(
            n=len(stuck), names=shown))


def auto_create_re_chains(context, armature, config: REChainConfig, report=None):
    """核心 RE Chain 创建逻辑，按游戏参数化配置。"""
    col = None

    if config.auto_create_collection:
        col, header, error = _auto_create_chain_collection(config)
        if error or col is None:
            return {'CANCELLED'}
    else:
        col = bpy.data.collections.get(config.selected_collection)
        if col is None:
            toolpanel = getattr(context.scene, 're_chain_toolpanel', None)
            if toolpanel and toolpanel.chainCollection:
                col = toolpanel.chainCollection
        if col is None:
            return {'CANCELLED'}
        header = next(
            (o for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_HEADER"),
            None
        )
        if header is None:
            return {'CANCELLED'}
        # 写进已有集合时也调文件头（以前只在自动建集合时写）
        _apply_header_tuning(config, col, header)

    if config.tuning_failed and report is not None:
        report({'WARNING'}, "Chain header fields not set: " + ", ".join(config.tuning_failed))
    print(f"[ChainGen] header tuning failed: {config.tuning_failed}" if config.tuning_failed
          else "[ChainGen] header tuning ok", file=sys.stderr)

    toolpanel = getattr(context.scene, 're_chain_toolpanel', None)
    if toolpanel is None:
        return {'CANCELLED'}
    toolpanel.chainCollection = col
    saved_file_type = toolpanel.chainFileType
    # The collection decides, not the game: an existing target can be either
    # format, and forcing the game's constant gave a .chain the chain2 settings
    # vocabulary (65536 = CollisionCharacter in chain2 is ScaleAnimation in v1).
    from .chain_convert import chain_file_type_for
    toolpanel.chainFileType = chain_file_type_for(col.name) or config.chain_file_type

    if config.explicit_paths is not None:
        chain_heads, physics_bones, all_entries = _explicit_entries(armature, config.explicit_paths, col)
        if not all_entries:
            toolpanel.chainFileType = saved_file_type
            return {'CANCELLED'}
        return _build_entries(context, armature, config, report, col, toolpanel, saved_file_type,
                              chain_heads, physics_bones, all_entries)

    chain_heads = [pb for pb in armature.pose.bones if pb.get("chain_role") in ("head", "branch_head")]
    if not chain_heads:
        toolpanel.chainFileType = saved_file_type
        return {'CANCELLED'}

    physics_bones = _build_physics_bones_set(context, armature)
    chain_heads = _drop_stale_heads(chain_heads, physics_bones, report)
    if not chain_heads:
        toolpanel.chainFileType = saved_file_type
        return {'CANCELLED'}

    if config.sync_orientation:
        chain_head_names = [pb.name for pb in chain_heads]
        n = _sync_chain_orientations(armature, chain_head_names, physics_bones)
        print(f"[ChainGen] sync_orientation: aligned {n} chain heads", file=sys.stderr)
        chain_heads = [pb for pb in armature.pose.bones
                       if pb.get("chain_role") in ("head", "branch_head") and pb.name in physics_bones]

    if config.straighten_orientation:
        n = _straighten_chain_orientations(armature, physics_bones)
        print(f"[ChainGen] straighten_orientation: straightened {n} physics bones", file=sys.stderr)
        chain_heads = [pb for pb in armature.pose.bones
                       if pb.get("chain_role") in ("head", "branch_head") and pb.name in physics_bones]

    t_decompose = time.perf_counter()
    static_hubs = set()
    all_entries, dup = _collect_chain_entries(
        chain_heads, armature, physics_bones, _existing_chain_paths(col), static_hubs)
    if static_hubs:
        print(f"[ChainGen] shared parents kept static: {', '.join(sorted(static_hubs))}",
              file=sys.stderr)
        if report is not None:
            from .i18n import T
            report({'INFO'}, T("core.re_chain_utils.static_hubs").format(
                n=len(static_hubs), bones=", ".join(sorted(static_hubs)[:6])
                + (" ..." if len(static_hubs) > 6 else "")))
    t_decompose = time.perf_counter() - t_decompose
    print(f"[ChainGen] _decompose_chains: {t_decompose:.4f}s  "
          f"({len(chain_heads)} heads -> {len(all_entries)} paths, "
          f"{dup} duplicate(s) skipped)", file=sys.stderr)

    return _build_entries(context, armature, config, report, col, toolpanel, saved_file_type,
                          chain_heads, physics_bones, all_entries)


def _explicit_entries(armature, explicit, col):
    """``(chain_heads, physics_bones, entries)`` for ``REChainConfig.explicit_paths``."""
    pose = armature.pose.bones
    used = {b for p in _existing_chain_paths(col) for b in p}
    heads, entries = [], []
    for head, path in explicit:
        if head not in pose or len(path) < 2 or any(n not in pose for n in path) or used & set(path):
            continue
        used.update(path)
        if pose[head] not in heads:
            heads.append(pose[head])
        entries.append((pose[head], None, list(path)))
    return heads, {n for _h, _p, path in entries for n in path}, entries


def _build_entries(context, armature, config, report, col, toolpanel, saved_file_type,
                   chain_heads, physics_bones, all_entries):
    """Build *all_entries* into *col*: settings per guessed type, then the shared
    post-processing (collider filter, self collision, node shapes, Exe Order, rest
    clearance, angle ramp, as *config* asks)."""
    # .chain / .chain2 store their group and settings counts as ubyte (RE Chain
    # Editor's file_re_chain header): past 255 its exporter dies on a bare
    # struct.error long after this has built everything.  SEPARATE makes one
    # settings per chain, so both limits are the same count there.
    existing = sum(1 for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_CHAINGROUP")
    if existing + len(all_entries) > CHAIN_UBYTE_LIMIT:
        from .i18n import T
        msg = T("core.re_chain_utils.too_many_chains").format(
            n=existing + len(all_entries), existing=existing, limit=CHAIN_UBYTE_LIMIT)
        print(f"[ChainGen] {msg}", file=sys.stderr)
        if report is not None:
            report({'ERROR'}, msg)
        toolpanel.chainFileType = saved_file_type
        if config.auto_create_collection:
            # Created a moment ago for this run and still holding only its header.
            for obj in list(col.all_objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.collections.remove(col)
        return {'CANCELLED'}

    created = 0
    skipped = 0

    # 记录创建前已有的对象，用于事后定位本次新建的 ChainSettings（统一覆写 collider filter）
    cs_before = {o.name for o in col.all_objects}

    # SHARED：循环外创建唯一 Chain Settings；GUESS 在 _create_chains_guess 内分组创建
    if config.settings_mode == 'SHARED':
        if bpy.ops.re_chain.create_chain_settings() != {'FINISHED'}:
            toolpanel.chainFileType = saved_file_type
            return {'CANCELLED'}

    saved_experimental = getattr(toolpanel, 'experimentalPoseModeOptions', False)
    _patches = _patch_chain_cleanup()

    t_loop = time.perf_counter()
    try:
        if config.settings_mode == 'GUESS':
            created, skipped = _create_chains_guess(
                armature, toolpanel, col, all_entries, chain_heads, physics_bones,
                game=config.game)
        else:
            for idx, (_head_pb, _head_paths, path) in enumerate(all_entries, 1):
                if config.settings_mode == 'SEPARATE':
                    if bpy.ops.re_chain.create_chain_settings() != {'FINISHED'}:
                        skipped += 1
                        continue
                if _make_one_chain(armature, toolpanel, path):
                    created += 1
                else:
                    skipped += 1
    finally:
        _restore_chain_cleanup(_patches)
        host = _chain_cleanup_host(_patches, 're_chain', 'create_chain_settings')
        if host and created > 0:
            mod, _align, _color = host
            if config.explicit_paths is not None and not config.auto_create_collection:
                # alignChains() without an argument resets even manually edited
                # nodes on other outfits. Limit the pass to this append.
                groups = [o for o in col.all_objects if o.name not in cs_before
                          and o.get("TYPE") == "RE_CHAIN_CHAINGROUP"]
                if hasattr(mod, "alignChainGroups"):
                    mod.alignChainGroups(groups)
                else:
                    import inspect
                    if inspect.signature(_align).parameters:
                        _align(groups)
            else:
                _align()
            _color(armature)
        toolpanel.experimentalPoseModeOptions = saved_experimental
        toolpanel.chainFileType = saved_file_type

    # 统一覆写 collider filter：MHWs 用标准路径；RE4/RE9 留空（否则游戏崩溃）
    if config.collider_filter_path is not None:
        n = _apply_collider_filter(col, cs_before, config.collider_filter_path)
        print(f"[ChainGen] collider filter set on {n} settings -> "
              f"'{config.collider_filter_path}'", file=sys.stderr)

    if created > 0:
        n = _clear_self_collision(col, cs_before)
        print(f"[ChainGen] Self Collision cleared on {n} groups", file=sys.stderr)
        from .chain_classifier import classify_heads
        types_by_head = classify_heads({pb.name: pb.bone for pb in chain_heads}, physics_bones)
        res = _rewrite_node_shapes(col, cs_before, all_entries, types_by_head)
        print(f"[ChainGen] node shapes rewritten on {res['groups']} groups "
              f"({res['silent']} without collision)", file=sys.stderr)
        top = _apply_branch_exe_orders(armature, col, cs_before,
                                       [path for _h, _p, path in all_entries])
        print(f"[ChainGen] branch Exe Order: highest level {top}", file=sys.stderr)

    t_loop = time.perf_counter() - t_loop
    print(f"[ChainGen] --- loop: {t_loop:.4f}s  created={created}  skipped={skipped} ---",
          file=sys.stderr)

    if config.fix_rest_clearance and created > 0:
        _fix_rest_clearance(armature, col, cs_before, report)

    # 所有链及 collider filter 设定完成后，对每个 ChainSettings 组应用角度限制坡度
    if config.apply_angle_ramp and created > 0:
        toolpanel.chainCollection = col  # alignChains() 可能改变了集合指针，重新断言
        _apply_angle_ramp_all(context, armature, col,
                              config.apply_angle_ramp_max, config.apply_angle_ramp_iter,
                              skip=cs_before)

    return {'FINISHED'}
