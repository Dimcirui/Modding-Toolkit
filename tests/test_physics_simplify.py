"""移植精简规划 —— core.physics_simplify 与 core.mhwi_physics_budget（纯逻辑，不依赖 bpy）。"""

import math
import _harness


def run():
    ps = _harness.load_standalone("physics_simplify", "core/physics_simplify.py")
    pb = _harness.load_standalone("mhwi_physics_budget", "core/mhwi_physics_budget.py")

    def tree(parents):
        kids = {n: [] for n in parents}
        for n, p in parents.items():
            if p is not None:
                kids.setdefault(p, []).append(n)
        return lambda n: kids.get(n, [])

    # ---- 辅助骨 -----------------------------------------------------------
    ch = tree({"IK": None, "IKt": "IK", "H": None, "H1": "H", "H2": "H1"})
    phys = {"IK", "IKt", "H", "H1", "H2"}
    assert ps.helper_bones(phys, ch, weighted={"H2"}) == {"IK", "IKt"}
    print("  辅助骨：整棵子树都没权重才算            OK")

    # ---- 圈与中央链 ---------------------------------------------------------
    fwd, up = (0.0, -1.0, 0.0), (0.0, 0.0, 1.0)
    assert abs(ps.azimuth((0, -1, 0), fwd, up)) < 1e-9
    side = ps.azimuth((1, 0, 0), fwd, up)
    assert abs(abs(side) - 90) < 1e-9

    def ring_heads(n, offset=0.0):
        pos = {}
        for i in range(n):
            a = math.radians(offset + 360.0 * i / n)
            # 方位 0 = 正前方 (-Y)
            pos[f"S{i}"] = (math.sin(a) * 0.2, -math.cos(a) * 0.2, 1.0)
        return pos

    pos = ring_heads(9)
    rings = ps.find_rings(list(pos), lambda h: "hip", pos.__getitem__, fwd, up)
    assert len(rings) == 1 and abs(rings[0].spacing - 40) < 1e-6
    cc = ps.find_centre_chains(rings)
    assert [c.head for c in cc] == ["S0"] and {cc[0].left, cc[0].right} == {"S1", "S8"}
    print("  奇数列裙摆 → 正中一条是中央链          OK")

    # 同一圈挪到身体一侧（大腿上的饰带圈）→ 有中线时不算
    on_thigh = {h: (x + 0.15, y, z) for h, (x, y, z) in pos.items()}
    rings = ps.find_rings(list(on_thigh), lambda h: "thigh", on_thigh.__getitem__, fwd, up)
    assert ps.find_centre_chains(rings)                                  # 不看中线时会误判
    assert not ps.find_centre_chains(rings, midline=(0, 0, 1), forward=fwd)
    rings = ps.find_rings(list(pos), lambda h: "hip", pos.__getitem__, fwd, up)
    assert ps.find_centre_chains(rings, midline=(0, 0, 1), forward=fwd)
    print("  圈心偏离中线（大腿饰带）→ 不算        OK")

    pos = ring_heads(8, offset=22.5)
    rings = ps.find_rings(list(pos), lambda h: "hip", pos.__getitem__, fwd, up)
    assert not ps.find_centre_chains(rings)
    print("  偶数列（正前方是两条之间）→ 没有中央链 OK")

    # 只在前半圈的一排（前襟丝带）不是圈
    front = {f"R{i}": (x, -0.2, 1.0) for i, x in enumerate((-0.1, -0.05, 0.0, 0.05, 0.1))}
    assert not ps.find_rings(list(front), lambda h: "chest", front.__getitem__, fwd, up)
    # 不同锚点不凑成一圈；少于 4 条不算
    pos = ring_heads(9)
    assert not ps.find_rings(list(pos), lambda h: h, pos.__getitem__, fwd, up)
    pos3 = ring_heads(3)
    assert not ps.find_rings(list(pos3), lambda h: "hip", pos3.__getitem__, fwd, up)
    print("  半圈一排 / 不同锚点 / 少于 4 条 → 不算圈 OK")

    # 中央链按节对位到左右链，左右链短时落到末节
    ch = tree({"C0": None, "C1": "C0", "C2": "C1",
               "L0": None, "L1": "L0", "R0": None, "R1": "R0", "R2": "R1"})
    phys = {"C0", "C1", "C2", "L0", "L1", "R0", "R1", "R2"}
    c = ps.CentreChain("C0", "L0", "R0")
    assert ps.centre_targets(c, ch, phys) == {
        "C0": ("L0", "R0"), "C1": ("L1", "R1"), "C2": ("L1", "R2")}
    print("  中央链按节对位，短的一侧落到末节      OK")

    ring = ps.Ring("hip", (0, 0, 0), {"L0": 40.0, "R0": -40.0, "C0": 0.0}, 40.0)
    f_mid = ps.side_fraction((0, -1, 0), ring, c, fwd, up)
    vec_left = (math.sin(math.radians(40)), -math.cos(math.radians(40)), 0)
    assert abs(f_mid - 0.5) < 1e-9
    assert abs(ps.side_fraction(vec_left, ring, c, fwd, up) - 1.0) < 1e-9
    assert ps.side_fraction((-1, 0, 0) if side > 0 else (1, 0, 0), ring, c, fwd, up) == 0.0
    print("  左右拆分比例按方位线性、两侧钳住      OK")

    # ---- 抽稀 ---------------------------------------------------------------
    names = [f"N{i}" for i in range(11)]
    ch = tree({n: (names[i - 1] if i else None) for i, n in enumerate(names)})
    d = ps.decimate([names], ch, set(names))
    assert set(d) == {"N1", "N3", "N5", "N7", "N9"}
    assert d["N1"] == ("N0", "N2") and d["N9"] == ("N8", "N10")
    print("  11 节 → 删 5 根，首尾保留            OK")

    names4 = names[:4]
    d = ps.decimate([names4], ch, set(names))
    assert d == {"N1": ("N0", "N2")}, d
    assert ps.decimate([names[:3]], ch, set(names)) == {}
    print("  4 节删 1 根；3 节不动                 OK")

    # 受保护的节点（分叉延续）不删，从它重新数，不会连删两根
    d = ps.decimate([names], ch, set(names), protected={"N3"})
    assert "N3" not in d and not any(d.get(f"N{i}") and d.get(f"N{i+1}") for i in range(10))
    print("  保护节点不删、不会连删两根            OK")

    # 有两个物理子骨的节点（分叉）不删
    ch2 = tree({"A": None, "B": "A", "C": "B", "X": "B", "D": "C", "E": "D"})
    d = ps.decimate([["A", "B", "C", "D", "E"]], ch2, {"A", "B", "C", "D", "E", "X"})
    assert "B" not in d and "C" in d
    print("  分叉骨不删                            OK")

    assert ps.segment_fraction((0, 0, 0.25), (0, 0, 0), (0, 0, 1)) == 0.25
    assert ps.segment_fraction((0, 0, -1), (0, 0, 0), (0, 0, 1)) == 0.0
    assert ps.segment_fraction((0, 0, 3), (0, 0, 0), (0, 0, 1)) == 1.0
    print("  线段投影比例钳在 [0,1]                OK")

    ch = tree({"A": None, "B": "A", "C": "B", "D": "C"})
    assert ps.effective_children("A", ch, {"A", "C", "D"}, {"B"}) == ["C"]
    print("  越过被抽掉的骨找子骨                  OK")

    # ---- 名额 ---------------------------------------------------------------
    ch = tree({"A": None, "A1": "A", "A2": "A1", "B": None, "B1": "B"})
    items = pb.tree_items(["A", "B"], ch, weighted={"A", "A1", "A2", "B"})
    got = {i.root: (i.non_tail, i.tail) for i in items}
    # A2 有权重 → 自己非末端 + 补 _End；B1 没权重 → 自己就是末端
    assert got == {"A": (3, 1), "B": (1, 1)}, got
    items = pb.tree_items(["A"], ch, weighted={"A2"}, fork_ends={"A"})
    assert (items[0].non_tail, items[0].tail) == (3, 2)
    print("  移植后的非末端 / 末端计数             OK")

    It = pb.Item
    p = pb.pack([It("big", 100, 10), It("a", 40, 10), It("b", 40, 10), It("c", 40, 10)],
                86, unlocked=False)
    assert p.placed["big"] == "body" and not p.overflow
    assert {p.placed[k] for k in "abc"} == {"arm", "wst", "leg"}
    print("  无插件：超过 50 的进 body，其余进小槽 OK")

    # 小部位物理骨只有 150–199 共 50 个；第 51 根落在 200 上没有物理
    assert pb.SLOT_NON_TAIL == 50
    assert pb.pack([It("a", 51, 0)], 86, unlocked=False).placed["a"] == "body"
    assert pb.pack([It("a", 50, 0)], 86, unlocked=False).placed["a"] != "body"
    # Tail IDs and the CTC node limit are independent of the MOD3 bone count.
    assert pb.SLOT_TAIL == 298
    tail_ids = [i for lo, hi in pb.SLOT_TAIL_IDS for i in range(lo, hi + 1)]
    assert tail_ids == list(range(300, 512)) + list(range(200, 246)) + list(range(260, 300))
    assert pb.pack([It("a", 50, 87)], 86, unlocked=False).placed["a"] != "body"
    assert pb.pack([It("a", 50, 119)], 86, unlocked=False).placed["a"] != "body"
    for unlocked in (False, True):
        assert not pb.pack([It("a", 50, 50)], 86, unlocked, nodes={"a": 100}).overflow
        assert pb.pack([It("a", 51, 50)], 86, unlocked, nodes={"a": 101}).overflow_bones == 101
    assert pb.pack([It("a", 50, 120)], 86, unlocked=False).overflow_bones == 170   # 170 > 169，哪都放不下
    p = pb.pack([It("x", 150, 10), It("y", 150, 10)], 86, unlocked=False)
    assert p.placed["x"] == "body" and p.overflow_bones == 160
    print("  物理编号和 CTC 节点预算分别限制       OK")

    p = pb.pack([It(f"t{i}", 150, 19) for i in range(5)], 86, unlocked=True)
    assert len(p.placed) == 4 and p.overflow_bones == 169
    print("  装插件：四槽各 169，第五块溢出        OK")

    # ---- 拆分：并组与按区域放 ------------------------------------------------
    roots = ["A", "B", "C", "D"]
    mass = {"A": 10.0, "B": 10.0, "C": 10.0, "D": 10.0}
    groups = pb.group_roots(roots, {("A", "B"): 2.0, ("C", "D"): 0.5}, mass)
    assert sorted(sorted(g) for g in groups) == [["A", "B"], ["C"], ["D"]]
    print("  交叉 >=10% 并组，零星交叉不并        OK")

    by_root = {"A": It("A", 30, 5, region="lower"), "B": It("B", 5, 1, region="upper"),
               "C": It("C", 4, 1, region="head")}
    merged = pb.merge_items([["A", "B"], ["C"]], by_root)
    m = {i.root: i for i in merged}
    assert (m["A"].non_tail, m["A"].tail, m["A"].region, m["A"].roots) == (35, 6, "lower", ("A", "B"))
    print("  合并后数量相加、区域取多数           OK")

    rs = {"head": "arm", "upper": "body", "lower": "wst"}
    items = [It("h", 100, 20, region="head"), It("u", 100, 20, region="upper"),
             It("l", 100, 20, region="lower"), It("l2", 100, 20, region="lower")]
    p = pb.pack(items, 86, unlocked=True, region_slot=rs, spare="leg")
    assert (p.placed["h"], p.placed["u"]) == ("arm", "body")
    assert {p.placed["l"], p.placed["l2"]} == {"wst", "leg"}      # 第二块下半身进备用槽
    print("  装插件：按区域放，放不下进备用槽      OK")

    # 无插件：同区域的优先进已有同区域的小槽
    # b(45) 先进 arm，a(30) 放不进 arm 只能去 wst；c 两边都放得下：只看"最满"会进 arm，
    # 同区域优先则跟 a 进 wst
    items = [It("b", 45, 0, region="head"), It("a", 30, 0, region="lower"),
             It("c", 5, 0, region="lower")]
    p = pb.pack(items, 86, unlocked=False)
    assert p.placed["b"] == "arm" and p.placed["a"] == p.placed["c"] == "wst", p.placed
    print("  无插件：同区域的块尽量放一起          OK")


if __name__ == "__main__":
    run()
