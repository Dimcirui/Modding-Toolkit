"""物理骨分叉判定 —— core.fork_resolver（纯拓扑，不依赖 bpy）。

每个用例是一棵小树，固定一条判定规则的触发边界；顺序规则（marker > stub > dominant >
collinear > branches）和层数上限（第 2 层只留一支、其余跳过）也各有一例。
"""

import _harness


def run():
    fr = _harness.load_standalone("fork_resolver", "core/fork_resolver.py")
    P = fr.Params()

    def paths(res):
        return sorted((c.level, tuple(c.nodes), c.ends_at_fork) for c in res.chains)

    # 线性链：没有分叉，结果就是一条
    r = fr.resolve(fr.build_tree({"A": None, "B": "A", "C": "B"}), P)
    assert paths(r) == [(0, ("A", "B", "C"), False)] and not r.forks
    print("  线性链不产生分叉记录               OK")

    # stub：链首 A 只有 1 节且几乎没权重 → 删 A，B、C 各自升为链首
    t = fr.build_tree({"A": None, "B": "A", "B1": "B", "C": "A", "C1": "C"},
                      masses={"A": 0.5, "B": 5, "B1": 5, "C": 5, "C1": 5})
    r = fr.resolve(t, P)
    assert r.forks[0].outcome == "stub" and r.dropped == {"A": None}
    assert paths(r) == [(0, ("B", "B1"), False), (0, ("C", "C1"), False)]
    print("  主干很轻 → 删主干，子骨升为链首     OK")

    # stub 的边界：权重不轻就不删；权重未知也不删（不能在没数据时删骨）
    heavy = fr.build_tree({"A": None, "B": "A", "C": "A"},
                          masses={"A": 5, "B": 5, "C": 5})
    assert fr.resolve(heavy, P).forks[0].outcome == "branches"
    nomass = fr.build_tree({"A": None, "B": "A", "C": "A"})
    assert fr.resolve(nomass, P).forks[0].outcome == "branches"
    print("  权重不轻 / 权重未知 → 不删主干      OK")

    # 静态链首：只有 1 个子骨、完全没权重的公共 root（VRC 的 Breast_root）→ 删，子骨升为链首
    t = fr.build_tree({"R": None, "B": "R", "B1": "B"},
                      masses={"R": 0.0, "B": 5, "B1": 5})
    r = fr.resolve(t, P)
    assert r.dropped == {"R": None} and not r.forks
    assert paths(r) == [(0, ("B", "B1"), False)]
    print("  单子骨的空 root → 删，子骨升为链首   OK")

    # 多层空骨前缀（Backhair → _rotate → _pb → 真正的发链）一路删到第一根有权重的骨
    t = fr.build_tree({"H": None, "Hr": "H", "Hp": "Hr", "A": "Hp", "A1": "A", "B": "Hp", "B1": "B"},
                      masses={"H": 0, "Hr": 0, "Hp": 0, "A": 5, "A1": 5, "B": 5, "B1": 5})
    r = fr.resolve(t, P)
    assert set(r.dropped) == {"H", "Hr", "Hp"}, r.dropped
    assert paths(r) == [(0, ("A", "A1"), False), (0, ("B", "B1"), False)]
    print("  多层空骨前缀 → 逐层删完              OK")

    # 单子骨的阈值比分叉严：带一点权重（MMD 裙摆最上一排）不删；权重未知不删；
    # 整条链都没权重也不删（删了只是换一根空骨当链首）
    for masses in ({"R": 0.5, "B": 5, "B1": 5}, None, {"R": 0, "B": 0, "B1": 0}):
        t = fr.build_tree({"R": None, "B": "R", "B1": "B"}, masses=masses)
        assert not fr.resolve(t, P).dropped, masses
    print("  有权重 / 权重未知 / 全空链 → 不删    OK")

    # 链中间的空骨不动：只有链首才删
    t = fr.build_tree({"A": None, "B": "A", "C": "B"}, masses={"A": 5, "B": 0, "C": 5})
    assert not fr.resolve(t, P).dropped
    print("  链中间的空骨不删                     OK")

    # stub 只对第 0 层生效：分支链的链首不删
    t = fr.build_tree({"H": None, "A": "H", "A1": "A", "B": "H", "B1": "B",
                       "B2": "B", "B3": "B2", "B4": "B3"},
                      masses={n: 5 for n in ("H", "A", "A1", "B", "B1", "B2", "B3", "B4")}
                      | {"B": 0.1})
    r = fr.resolve(t, P)
    assert "B" not in r.dropped
    print("  stub 只在第 0 层                    OK")

    # dominant：B 支 3 节、C 支 1 节 → B 延续，C 另起一层
    t = fr.build_tree({"P": None, "A": "P", "B": "A", "B1": "B", "B2": "B1", "C": "A"},
                      masses={n: 5 for n in ("P", "A", "B", "B1", "B2", "C")})
    r = fr.resolve(t, P)
    f = r.forks[0]
    assert (f.outcome, f.keep, f.branches) == ("dominant", "B", ["C"]), f
    assert paths(r) == [(0, ("P", "A", "B", "B1", "B2"), False), (1, ("C",), False)]
    assert r.continues == {"B"}
    print("  一支明显更深 → 主链延续，另一支成链 OK")

    # collinear：深度相同，但 B 与主干同向、C 横出去
    t = fr.build_tree({"P": None, "A": "P", "B": "A", "B1": "B", "C": "A", "C1": "C"},
                      heads={"P": (0, 0, 1), "A": (0, 0, 0), "B": (0, 0, -1),
                             "B1": (0, 0, -2), "C": (1, 0, 0), "C1": (2, 0, 0)},
                      masses={n: 5 for n in ("P", "A", "B", "B1", "C", "C1")})
    r = fr.resolve(t, P)
    assert (r.forks[0].outcome, r.forks[0].keep) == ("collinear", "B"), r.forks[0]
    print("  深度相当、一支同向 → 同向者延续     OK")

    # branches：深度相同、方向对称 → 主干收尾，两支各成一层链
    t = fr.build_tree({"P": None, "A": "P", "B": "A", "B1": "B", "C": "A", "C1": "C"},
                      heads={"P": (0, 0, 1), "A": (0, 0, 0), "B": (-1, 0, -1),
                             "B1": (-1, 0, -2), "C": (1, 0, -1), "C1": (1, 0, -2)},
                      masses={n: 5 for n in ("P", "A", "B", "B1", "C", "C1")})
    r = fr.resolve(t, P)
    assert r.forks[0].outcome == "branches" and r.forks[0].keep is None
    assert paths(r) == [(0, ("P", "A"), True), (1, ("B", "B1"), False),
                        (1, ("C", "C1"), False)]
    print("  对称分叉 → 主干收尾，两支各成链     OK")

    # marker 优先：即使 C 更深，标了 marker 的 B 也是延续
    t = fr.build_tree({"P": None, "A": "P", "B": "A", "C": "A", "C1": "C", "C2": "C1"},
                      markers=["B"])
    r = fr.resolve(t, P)
    assert (r.forks[0].outcome, r.forks[0].keep) == ("marker", "B")
    print("  手动标记优先于自动判定              OK")

    # 第 2 层：H 分叉成 X、Y（对称，各成第 1 层链）；X 里又对称分叉成 X1、X2
    # → X 链只留一支延续，另一支整棵跳过，且不写进任何链
    sym = lambda n: {n: 5}
    names = ("H", "X", "Y", "Y1", "X1", "X1a", "X2", "X2a")
    t = fr.build_tree({"H": None, "X": "H", "Y": "H", "Y1": "Y",
                       "X1": "X", "X1a": "X1", "X2": "X", "X2a": "X2"},
                      heads={"H": (0, 0, 1), "X": (-1, 0, 0), "Y": (1, 0, 0),
                             "Y1": (1, 0, -1), "X1": (-2, 0, -1), "X1a": (-2, 0, -2),
                             "X2": (0, 0, -1), "X2a": (0, 0, -2)},
                      masses={n: 5 for n in names} | {"H": 20})
    r = fr.resolve(t, P)
    deep =[f for f in r.forks if f.bone == "X"][0]
    assert deep.outcome == "forced" and len(deep.skipped) == 1 and not deep.branches
    assert r.skipped == deep.skipped
    in_chains = {n for c in r.chains for n in c.nodes}
    assert r.skipped[0] not in in_chains
    assert max(c.level for c in r.chains) <= 1
    print("  第 2 层分叉 → 留一支、其余跳过      OK -> 跳过 %s" % r.skipped)

    # max_branch_level=0：第 0 层的分叉也不许再分支
    r0 = fr.resolve(fr.build_tree({"P": None, "A": "P", "B": "A", "C": "A"},
                                  masses={"P": 5, "A": 5, "B": 5, "C": 5}),
                    fr.Params(max_branch_level=0))
    assert r0.forks[0].outcome == "forced" and len(r0.skipped) == 1
    print("  max_branch_level=0 → 全部压成单链   OK")

    # 报告能生成，且点名了每个分叉
    text = fr.format_report(r)
    assert "X" in text and "跳过" in text
    print("  只读报告                            OK")

    # subtree / summary：被跳过的整棵子树都能取到（graft 要把它们全标成 no_chain）
    t2 = fr.build_tree({"H": None, "X": "H", "X1": "X", "X1a": "X1", "Y": "H"})
    assert sorted(fr.subtree(t2, "X")) == ["X", "X1", "X1a"]
    s = fr.summary(r)
    assert s == {"stubs": 0, "auto_continue": 0, "branch_forks": 1, "skipped": 1}, s
    print("  subtree / summary                   OK")

    # nodes_from_bones：用 Blender Bone 的鸭子类型建树
    class B:
        def __init__(self, name, parent=None):
            self.name, self.parent, self.children = name, parent, []
            if parent:
                parent.children.append(self)

    root = B("Spine")                       # 非物理父骨
    a = B("A", root); b = B("B", a); c = B("C", a)
    orphan = B("Z")                         # 没有任何父骨的链首
    z1 = B("Z1", orphan)
    zz = B("ZZ")                            # 物理链首、完全没有父骨
    zz1 = B("ZZ1", zz); zz2 = B("ZZ2", zz)
    bones = [root, a, b, c, orphan, z1, zz, zz1, zz2]
    phys = {"A", "B", "C", "ZZ", "ZZ1", "ZZ2"}
    heads = {"Spine": (0, 0, 2), "A": (0, 0, 1), "B": (-1, 0, 0), "C": (1, 0, 0),
             "ZZ": (5, 0, 1), "ZZ1": (5, 0, 0), "ZZ2": (6, 0, 0)}
    nodes = fr.nodes_from_bones(bones, phys, heads.__getitem__,
                                masses={"A": 1.0}, is_marker=lambda n: n == "C")
    assert set(nodes) == phys and nodes["A"].children == ["B", "C"]
    assert nodes["A"].anchor_head == (0, 0, 2) and nodes["A"].can_drop
    assert nodes["B"].parent == "A" and nodes["C"].marker and not nodes["B"].marker
    assert nodes["ZZ"].anchor_head is None and not nodes["ZZ"].can_drop
    print("  nodes_from_bones                    OK")

    # ---- MHWI 生成端：plan_ctc_chains / children_to_detach ----------------------
    def rig(spec):
        """spec: {名: (父名或None, 角色或None, (x,z))}；返回 (bones, role_of, head_of)。"""
        objs = {}
        for n, (par, _r, _p) in spec.items():
            objs[n] = B(n, objs[par] if par else None)
        roles = {n: s[1] for n, s in spec.items()}
        return (list(objs.values()), roles.get,
                lambda n: (spec[n][2][0], 0, spec[n][2][1]))

    # 嫁接的形状：A 分叉成两支（对称 → 各成链），A 下挂着一根没有角色的 _End
    bones_, role_of, head_of = rig({
        "Base": (None, None, (0, 2)),
        "P0": ("Base", "head", (0, 1.7)), "A": ("P0", None, (0, 1.5)),
        "A_End": ("A", None, (0, 1.4)),
        "B": ("A", "branch_head", (-0.2, 1.3)), "B1": ("B", None, (-0.2, 1.1)),
        "C": ("A", "branch_head", (0.2, 1.3)), "C1": ("C", None, (0.2, 1.1))})
    phys_ = {"P0", "A", "A_End", "B", "B1", "C", "C1"}
    plan = fr.plan_ctc_chains(bones_, phys_, role_of, head_of)
    assert sorted(plan.chains) == [["B", "B1"], ["C", "C1"], ["P0", "A", "A_End"]], plan.chains
    assert fr.children_to_detach(bones_, plan.chains) == {"B", "C"}
    print("  生成端：分叉收尾，_End 作末节点，分支摘走 OK")

    # 分叉处有 main_continue：不接 _End、继续往下；另一支单节点（带 _End）成短链
    bones_, role_of, head_of = rig({
        "Base": (None, None, (0, 2)),
        "P0": ("Base", "head", (0, 1.7)), "A": ("P0", None, (0, 1.5)),
        "B": ("A", "main_continue", (0, 1.3)), "B1": ("B", None, (0, 1.1)),
        "B2": ("B1", None, (0, 0.9)),
        "C": ("A", "branch_head", (0.3, 1.3)), "C_End": ("C", None, (0.3, 1.2))})
    plan = fr.plan_ctc_chains(bones_, {"P0", "A", "B", "B1", "B2", "C", "C_End"},
                              role_of, head_of)
    assert sorted(plan.chains) == [["C", "C_End"], ["P0", "A", "B", "B1", "B2"]], plan.chains
    assert fr.children_to_detach(bones_, plan.chains) == {"C"}
    print("  生成端：主链延续穿过分叉，另一支另起    OK")

    # no_chain 子树整棵排除：既不进任何链，也不算分叉的子骨
    bones_, role_of, head_of = rig({
        "Base": (None, None, (0, 2)),
        "X": ("Base", "head", (0, 1.7)),
        "X1": ("X", "main_continue", (0, 1.5)), "X1a": ("X1", None, (0, 1.3)),
        "X2": ("X", "no_chain", (0.3, 1.5)), "X2a": ("X2", "no_chain", (0.3, 1.3))})
    plan = fr.plan_ctc_chains(bones_, {"X", "X1", "X1a", "X2", "X2a"}, role_of, head_of)
    assert plan.chains == [["X", "X1", "X1a"]] and plan.no_chain_roots == ["X2"], plan
    assert fr.children_to_detach(bones_, plan.chains) == {"X2"}
    print("  生成端：no_chain 子树排除，仅摘走子树根  OK")

    # 链首自己就是分叉：有 _End 时 [F, F_End] 成链；没有时太短，但分支照常生成
    spec = {"Base": (None, None, (0, 2)), "F": ("Base", "head", (0, 1.7)),
            "B": ("F", "branch_head", (-0.2, 1.5)), "B1": ("B", None, (-0.2, 1.3)),
            "C": ("F", "branch_head", (0.2, 1.5)), "C1": ("C", None, (0.2, 1.3))}
    bones_, role_of, head_of = rig(spec)
    plan = fr.plan_ctc_chains(bones_, {"F", "B", "B1", "C", "C1"}, role_of, head_of)
    assert plan.too_short == ["F"] and sorted(plan.chains) == [["B", "B1"], ["C", "C1"]]
    bones_, role_of, head_of = rig(dict(spec, F_End=("F", None, (0, 1.6))))
    plan = fr.plan_ctc_chains(bones_, {"F", "F_End", "B", "B1", "C", "C1"}, role_of, head_of)
    assert ["F", "F_End"] in plan.chains and not plan.too_short
    print("  生成端：链首即分叉 / 太短的链首           OK")

    # 线性链原样：不摘任何骨
    bones_, role_of, head_of = rig({"Base": (None, None, (0, 2)),
                                    "L0": ("Base", "head", (0, 1)), "L1": ("L0", None, (0, .8)),
                                    "L2": ("L1", None, (0, .6))})
    plan = fr.plan_ctc_chains(bones_, {"L0", "L1", "L2"}, role_of, head_of)
    assert plan.chains == [["L0", "L1", "L2"]] and not fr.children_to_detach(bones_, plan.chains)
    print("  生成端：线性链不变                         OK")

    # can_drop=False 的链首即使很轻也不删（没有父骨就没地方并权重）
    nodes["ZZ"].mass, nodes["ZZ1"].mass, nodes["ZZ2"].mass = 0.0, 5.0, 5.0
    rr = fr.resolve({k: v for k, v in nodes.items() if k.startswith("ZZ")}, P)
    assert rr.forks[0].outcome == "branches" and not rr.dropped
    # 同样的树若有父骨则会删
    nodes["A"].mass, nodes["B"].mass, nodes["C"].mass = 0.0, 5.0, 5.0
    nodes["C"].marker = False
    assert fr.resolve({k: nodes[k] for k in ("A", "B", "C")}, P).dropped == {"A": None}
    print("  无父骨的轻链首不删，有父骨的删       OK")


if __name__ == "__main__":
    run()
