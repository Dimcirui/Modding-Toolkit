"""一键生成 RE Chain 的路径去重 —— core.re_chain_utils._collect_chain_entries。

复现的是真 bug：分叉骨的物理子骨被 standard_ops._detect_chain_roles 标成
branch_head，而 _decompose_chains 从主链首往下走时本来就会把每条分支拆出来。
链首列表同时收 head 与 branch_head，于是每条分支被分解两次、嵌套分叉里的三次，
chain_from_bone 就在同一串骨骼上叠出两三条物理链。

夹具是一棵假骨架（只给 _decompose_chains 用到的那几个属性），跑的是真的
_decompose_chains；链首角色按 _detect_chain_roles 的规则现算，不手填。
"""

import sys
import types

import _harness


class _Bone:
    def __init__(self, name):
        self.name = name
        self.children = []
        self.parent = None


class _PoseBone(dict):
    def __init__(self, name):
        super().__init__()
        self.name = name

    def __bool__(self):
        # 真 PoseBone 恒为真；空 dict 为假会让 _decompose_chains 的 .get() 判断落空
        return True


class _Armature:
    def __init__(self, tree):
        bones = {}
        for parent, kids in tree.items():
            for n in [parent] + kids:
                bones.setdefault(n, _Bone(n))
        for parent, kids in tree.items():
            bones[parent].children = [bones[k] for k in kids]
            for k in kids:
                bones[k].parent = bones[parent]
        self.data = types.SimpleNamespace(bones=bones)
        self.pose = types.SimpleNamespace(bones={n: _PoseBone(n) for n in bones})


def _mark_roles(arm, physics):
    """standard_ops._detect_chain_roles 的规则：父骨不是物理骨 → head；
    父骨有 >=2 个物理子骨 → branch_head。"""
    parent = {c.name: b.name for b in arm.data.bones.values() for c in b.children}
    forks = {b.name for b in arm.data.bones.values()
             if sum(c.name in physics for c in b.children) >= 2}
    for name in physics:
        p = parent.get(name)
        if p not in physics:
            arm.pose.bones[name]["chain_role"] = "head"
        elif p in forks:
            arm.pose.bones[name]["chain_role"] = "branch_head"


def _heads(arm):
    # 与 auto_create_re_chains 一致：按骨骼顺序，两种角色都收
    return [pb for pb in arm.pose.bones.values()
            if pb.get("chain_role") in ("head", "branch_head")]


def run():
    bpy, _ns = _harness.setup(version=(4, 3, 0))
    # re_chain_utils 在模块层注册一个 load_post 处理器；这里只要装饰器能过
    if not hasattr(bpy.app, "handlers"):
        bpy.app.handlers = types.SimpleNamespace(persistent=lambda f: f, load_post=[])
    for stub, attrs in (("mtk.core.bone_mapper", ("BoneMapManager", "resolve_preset")),
                        ("mtk.core.standard_ops", ("_build_fuzzy_preset_bones",))):
        m = types.ModuleType(stub)
        for a in attrs:
            setattr(m, a, None)
        sys.modules[stub] = m
    rcu = _harness.load("mtk.core.re_chain_utils", "core/re_chain_utils.py", "mtk.core")

    # 发根 H0 -> H1 分叉成 A、B 两支，B1 再分叉成 C、D。叶子故意放在 dict 最前，
    # 让骨骼顺序里 branch_head 排在 head 前面 —— 验证保留的是主链首那份
    tree = {"C0": ["C1"], "D0": ["D1"], "A0": ["A1"], "A1": ["A2"],
            "B0": ["B1"], "B1": ["C0", "D0"], "H1": ["A0", "B0"], "H0": ["H1"]}
    arm = _Armature(tree)
    physics = set(arm.data.bones)
    _mark_roles(arm, physics)
    heads = _heads(arm)
    assert heads[0].get("chain_role") == "branch_head", "夹具应让 branch_head 先出现"

    # 修复前的行为：逐链首分解、不去重
    raw = [tuple(p) for h in heads for p in rcu._decompose_chains(h, arm, physics)
           if len(p) >= 2]
    counts = {p: raw.count(p) for p in set(raw)}
    assert counts[("A0", "A1", "A2")] == 2 and counts[("C0", "C1")] == 3, counts
    print("  复现：分支生成 2 遍、嵌套分叉 3 遍   OK -> %d 条里只有 %d 条不同"
          % (len(raw), len(counts)))

    entries, dup = rcu._collect_chain_entries(heads, arm, physics)
    paths = [tuple(e[2]) for e in entries]
    want = {("H0", "H1"), ("A0", "A1", "A2"), ("B0", "B1"), ("C0", "C1"), ("D0", "D1")}
    assert sorted(paths) == sorted(want), paths
    assert dup == len(raw) - len(want), dup
    print("  去重后每条骨骼序列一份           OK -> %d 条，跳过 %d 条重复" % (len(paths), dup))

    owner = {tuple(e[2]): e[0].name for e in entries}
    assert all(v == "H0" for v in owner.values()), owner
    print("  重复路径保留主链首那份           OK -> 全部归 H0，GUESS 分类因此确定")

    # 已在集合里的链不再叠一份
    entries2, dup2 = rcu._collect_chain_entries(
        heads, arm, physics, existing={("A0", "A1", "A2"), ("H0", "H1")})
    assert sorted(tuple(e[2]) for e in entries2) == sorted(
        want - {("A0", "A1", "A2"), ("H0", "H1")})
    print("  集合里已有的链跳过               OK -> 重复点生成只补缺的 %d 条" % len(entries2))

    # 过期的链首标记：嫁接后 H1 原来的另一根子骨 X0（辅助骨）被删掉，A0 仍标着
    # branch_head，但它已在 H0-H1-A0-A1-A2 这条线性链中间。从它分解出 (A0, A1, A2)，
    # 是主链的尾巴，整条比较认不出，以前就多建一条叠在主链上。
    stale = _Armature({"A0": ["A1"], "A1": ["A2"], "H1": ["A0"], "H0": ["H1"]})
    st_phys = set(stale.data.bones)
    _mark_roles(stale, st_phys)
    stale.pose.bones["A0"]["chain_role"] = "branch_head"
    e5, d5 = rcu._collect_chain_entries(_heads(stale), stale, st_phys)
    assert [tuple(e[2]) for e in e5] == [("H0", "H1", "A0", "A1", "A2")] and d5 == 1, (e5, d5)
    # 过期的 head 排在骨骼顺序最前也一样：深度小的先收
    stale.pose.bones["A0"]["chain_role"] = "head"
    e6, d6 = rcu._collect_chain_entries(_heads(stale), stale, st_phys)
    assert [tuple(e[2]) for e in e6] == [("H0", "H1", "A0", "A1", "A2")] and d6 == 1, (e6, d6)
    # 集合里已有一条链用了 A1：和它共用骨的新路径不再叠
    e7, d7 = rcu._collect_chain_entries(_heads(stale), stale, st_phys, existing={("A1", "A2")})
    assert e7 == [] and d7 >= 1, (e7, d7)
    print("  过期标记造成的半截重复           OK -> 只留整条主链")

    # 没有分叉时行为不变
    lin = _Armature({"X0": ["X1"], "X1": ["X2"]})
    lin_phys = set(lin.data.bones)
    _mark_roles(lin, lin_phys)
    e3, d3 = rcu._collect_chain_entries(_heads(lin), lin, lin_phys)
    assert [tuple(e[2]) for e in e3] == [("X0", "X1", "X2")] and d3 == 0
    print("  无分叉的链不受影响               OK")

    # 支链层级 = Exe Order：主干 0，从主干分出 1，再分出 2
    parent = {c.name: b.name for b in arm.data.bones.values() for c in b.children}
    lv = rcu.branch_levels(paths, parent.get)
    assert lv == {("H0", "H1"): 0, ("A0", "A1", "A2"): 1, ("B0", "B1"): 1,
                  ("C0", "C1"): 2, ("D0", "D1"): 2}, lv
    print("  支链层级（无延续标记）           OK -> 主干 0，A/B 1，C/D 2")

    # H1 处标了延续 B0：主干穿过分叉，A 是 1；B1 处没标，C/D 从主干分出也是 1
    arm2 = _Armature(tree)
    _mark_roles(arm2, physics)
    arm2.pose.bones["B0"]["chain_role"] = "main_continue"
    e4, _d4 = rcu._collect_chain_entries(_heads(arm2), arm2, physics)
    p4 = [tuple(e[2]) for e in e4]
    lv4 = rcu.branch_levels(p4, parent.get)
    assert lv4 == {("H0", "H1", "B0", "B1"): 0, ("A0", "A1", "A2"): 1,
                   ("C0", "C1"): 1, ("D0", "D1"): 1}, lv4
    print("  支链层级（有延续标记）           OK -> 主干穿过分叉，支链都是 1")

    # 几条链共同的父骨（外套根骨）：链首有两根物理子骨 -> 自己静止，各子骨起链。
    # 分支起点同理（尾巴中段挂的缎带结 K）；链中间的分叉（T1）照旧收尾。
    hub = _Armature({"R": ["A0", "B0"], "A0": ["A1"], "B0": ["B1"],
                     "T0": ["T1"], "T1": ["T2", "K"], "K": ["K1", "K2"]})
    h_phys = set(hub.data.bones)
    _mark_roles(hub, h_phys)
    static = set()
    eh, _dh = rcu._collect_chain_entries(_heads(hub), hub, h_phys, static=static)
    ph = sorted(tuple(e[2]) for e in eh)
    assert ph == sorted([("A0", "A1"), ("B0", "B1"), ("T0", "T1")]), ph
    assert static == {"R", "K"}, static
    print("  共同父骨静止，各子骨起链         OK -> R、K 不进链，T1 照旧收尾")
    # 标了主干延续就照旧穿过
    hub.pose.bones["A0"]["chain_role"] = "main_continue"
    static2 = set()
    eh2, _ = rcu._collect_chain_entries(_heads(hub), hub, h_phys, static=static2)
    assert ("R", "A0", "A1") in [tuple(e[2]) for e in eh2] and "R" not in static2, eh2
    print("  标了主干延续的父骨照旧进链       OK")

    # 节点改写（chain-skill 06-build）：根 None；耳朵/挂饰/胸不碰撞；长条 Capsule、末节 Sphere
    plan = rcu.node_shape_plan
    assert plan("hair_generic", 4) == (["0", "2", "2", "1"], True)
    assert plan("accessory_bouncy", 3) == (["0", "0", "0"], False)
    assert plan("body_jiggle", 2) == (["0", "0"], False)
    assert plan("cloth_skirt", 3) == (["0", "1", "1"], True)
    assert plan(None, 3) == (["0", "1", "1"], True)
    assert plan("fur_tail", 1) == (["0"], True)
    assert plan("hair_short", 0) == ([], True)
    print("  节点形状改写                     OK -> 根 None、挂饰全 None、长条 Capsule+末节 Sphere")

    assert rcu.branch_levels([("X0", "X1", "X2")], {"X1": "X0", "X2": "X1"}.get) == \
        {("X0", "X1", "X2"): 0}
    assert rcu.branch_levels([], parent.get) == {}
    print("  单链、空表                       OK -> 0 / 空")


def existing_paths():
    """_existing_chain_paths 按导出器的读法取骨骼序列：沿 RE_CHAIN_NODE 子对象走，
    子组与 jiggle 不跟。"""
    rcu = sys.modules["mtk.core.re_chain_utils"]

    class _Obj(dict):
        def __init__(self, typ, children=(), bone=None):
            super().__init__(TYPE=typ)
            self.children = list(children)
            con = types.SimpleNamespace(subtarget=bone) if bone else None
            self.constraints = {"BoneName": con} if con else {}

    def node(bone, *kids):
        return _Obj("RE_CHAIN_NODE", kids, bone)

    n = node("A0", node("A1", node("A2"), _Obj("RE_CHAIN_NODE_FRAME")),
             _Obj("RE_CHAIN_JIGGLE"))
    sub = _Obj("RE_CHAIN_SUBGROUP", [node("A0", node("A1"))])
    grp = _Obj("RE_CHAIN_CHAINGROUP", [sub, n])
    col = types.SimpleNamespace(all_objects=[grp, sub, _Obj("RE_CHAIN_CHAINSETTINGS")])
    assert rcu._existing_chain_paths(col) == {("A0", "A1", "A2")}
    print("  已有链的读法                     OK -> 子组、frame、jiggle 都不混进序列")


def guess_group_attr():
    """猜测分组：Settings 全不碰撞（groupDefaultAttr 0）时组自己的碰撞开关也关掉，
    其余组不动；Collision from Setting 不算碰撞开关。"""
    rcu = sys.modules["mtk.core.re_chain_utils"]
    f = rcu.group_attr_for_settings
    # .chain：RE Chain 默认 33971 = 1|2|16|32|128|1024|32768
    assert f(33971, 0, False) == 1 | 2 | 1024 | 32768
    assert f(33971, 32, False) == 33971                # 碰撞体照常
    assert f(33971 | 8, 8, False) == (1 | 2 | 8 | 1024 | 32768)
    # .chain2：CollisionCharacter 是 65536
    assert f(99339, 65536, True) == 99339
    assert f(99339, 0, True) & rcu._collision_bits(True) == 0
    print("  猜测分组的组级碰撞开关           OK -> 不碰撞的类型清掉，其余不动")


def stale_heads():
    """旧转换留下的链首标记：当前预设下已不是物理骨的不建链。"""
    rcu = sys.modules["mtk.core.re_chain_utils"]
    heads = [types.SimpleNamespace(name=n) for n in ("Twist elbow_L", "Hair_00", "Cheek1_L")]
    kept = rcu._drop_stale_heads(heads, {"Hair_00", "Hair_01"})
    assert [h.name for h in kept] == ["Hair_00"]
    print("  过期链首标记                     OK -> 不再是物理骨的链首被跳过")


if __name__ == "__main__":
    run()
    existing_paths()
    guess_group_attr()
    stale_heads()
