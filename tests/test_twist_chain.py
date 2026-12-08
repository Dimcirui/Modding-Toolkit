"""core.twist_chain — 扭转链跨游戏重采样。

夹具是**实测值**，不是构造的：t 由 Blender 5.1 导入插件自带的参考骨架
(assets/reference_skeletons/) 后，把每根扭转骨的头部投影到「段首关节 -> 段尾关节」
轴上算出，所有真扭转骨的垂距均为 0.0 mm。

这个测试存在的理由是回答一个具体担心：按位置分配顶点组会不会过矫或偏差。
因此除了映射本身，它还断言四件事——权重守恒、区间分配的滚转残差为 0、同位吸附误差
不超过 SAME_T、落点无反转。前两者分开断言是必要的：吸附误差(实测 ada 上臂 2.3e-4)
会把"分配是精确的"这条主张淹掉。
"""

import _harness

# ---- 实测夹具（左侧；右侧镜像，数值相同）---------------------------------
# role: 上臂/大腿 = cancel（段骨自转，贴躯干的皮肤要抵消）
#       前臂/小腿 = inherit（滚转由腕/踝传入）
ROLE = {"upperarm": "cancel", "forearm": "inherit",
        "thigh": "cancel", "shin": "inherit"}

RE4_ADA = {
    "upperarm": [("L_UpperArm_Twist_s1", 0.3335), ("L_UpperArm_Twist_s2", 0.6669)],
    "forearm":  [("L_Forearm_Twist_s1", 0.3335), ("L_Forearm_Twist_s2", 0.6670),
                 ("L_Wrist_Twist_s", 1.0000)],
    "thigh":    [("L_Thigh_Twist_s1", 0.5263)],
    "shin":     [("L_Toe_Twist_s", 0.4684)],       # 名字里的 Toe 是误导，量在小腿中段
}
RE4_ASHLEY = {
    "upperarm": [("L_UpperArm_Twist_s1", 0.3335), ("L_UpperArm_Twist_s2", 0.6669)],
    "forearm":  [("L_Forearm_Twist_s1", 0.3335), ("L_Forearm_Twist_s2", 0.6670),
                 ("L_Wrist_Twist_s", 0.9941)],
    "thigh":    [("L_Thigh_Twist_s1", 0.5428)],
    "shin":     [("L_Foot_Twist_s0", 0.4947)],
}
RE4_LEON = {
    "upperarm": [("L_UpperArm_Twist_s1", 0.4332), ("L_UpperArm_Twist_s2", 0.7942)],
    "forearm":  [("L_Forearm_Twist_s1", 0.2276), ("L_Forearm_Twist_s2", 0.6069),
                 ("L_Wrist_Twist_s", 0.9937)],
    "thigh":    [("L_Thigh_Twist_s", 0.4937)],
    "shin":     [("L_Shin_Twist_s", 0.7058)],
}
RE9_GRACE = {
    # 上臂无 _3：抵消型在子端系数本就是 0，jcns 里也没有这条约束
    "upperarm": [("L_Arm_Upper_Twist_0", 0.0), ("L_Arm_Upper_Twist_1", 1 / 3),
                 ("L_Arm_Upper_Twist_2", 2 / 3)],
    "forearm":  [("L_Arm_Lower_Twist_%d" % i, t)
                 for i, t in enumerate((0.0, 1 / 3, 2 / 3, 1.0))],
    "thigh":    [("L_Leg_Upper_Twist_%d" % i, t)
                 for i, t in enumerate((0.0, 1 / 3, 2 / 3, 1.0))],
    "shin":     [("L_Leg_Lower_Twist_%d" % i, t)
                 for i, t in enumerate((0.0, 1 / 3, 2 / 3, 1.0))],
}
MHWS_FEMALE = {
    "upperarm": [("L_UpperArmTwist_HJ_01", 0.3462), ("L_UpperArmTwist_HJ_02", 0.6923)],
    "forearm":  [("L_ForearmTwist_HJ_00", 0.1569), ("L_ForearmTwist_HJ_01", 0.4706),
                 ("L_ForearmTwist_HJ_02", 0.7843)],
    "thigh":    [("L_ThighTwist_HJ_00", 0.0455), ("L_ThighTwist_HJ_01", 0.4091),
                 ("L_ThighTwist_HJ_02", 0.7500)],
    "shin":     [],                                # jcns 证实荒野没有小腿扭转骨
}
SEG_BONE = {                       # (段骨, 子关节骨)，用于虚拟端点
    "RE4": {"upperarm": ("L_UpperArm", "L_Forearm"), "forearm": ("L_Forearm", "L_Hand"),
            "thigh": ("L_Thigh", "L_Shin"), "shin": ("L_Shin", "L_Foot")},
    "RE9": {"upperarm": ("L_Arm_Upper", "L_Arm_Lower"),
            "forearm": ("L_Arm_Lower", "L_Arm_Hand"),
            "thigh": ("L_Leg_Upper", "L_Leg_Lower"),
            "shin": ("L_Leg_Lower", "L_Leg_Ankle")},
    "MHWS": {"upperarm": ("L_UpperArm", "L_Forearm"), "forearm": ("L_Forearm", "L_Hand"),
             "thigh": ("L_Thigh", "L_Shin"), "shin": ("L_Shin", "L_Foot")},
}

# 荒野参考骨架上，各段落在骨轴上(垂距 0)的**全部**后代，含非扭转骨。
# 用来钉死「几何不足以判定」这一点。
MHWS_ON_AXIS_UPPERARM = [("L_UpperArmTwist_HJ_01", 0.3462), ("L_Biceps_HJ_00", 0.5385),
                         ("L_UpperArmTwist_HJ_02", 0.6923), ("L_Elbow_HJ_00", 0.9962)]


def _pairs(tc, src, dst, dst_game, label, out):
    """跑一对骨架的四段，并把四条不变量断言在每一段上。"""
    for seg in ("upperarm", "forearm", "thigh", "shin"):
        if not src[seg] or not dst[seg]:
            continue
        seg_bone, child_bone = SEG_BONE[dst_game][seg]
        transfer, rep = tc.build_transfer(src[seg], dst[seg], ROLE[seg],
                                          seg_bone, child_bone)
        assert rep["conserved"] < 1e-9, \
            "%s/%s 权重不守恒: %r" % (label, seg, rep["conserved"])
        # 区间分配的残差和同位吸附的残差必须分开断言。合在一起看的话，吸附那点
        # 2.3e-4（ada 上臂实测）会把"分配是精确的"这条主张淹掉 —— 第一版就是这么
        # 挂的，而挂的原因不是分配错了。
        assert rep["fidelity"] < 1e-12, \
            "%s/%s 区间分配的滚转残差 %.3g，分配过矫了" % (label, seg, rep["fidelity"])
        assert rep["snap_error"] <= tc.SAME_T + 1e-12, \
            "%s/%s 同位吸附误差 %.6f 超过 SAME_T" % (label, seg, rep["snap_error"])
        assert not rep["inverted"], "%s/%s 落点反转: %r" % (label, seg, rep["inverted"])
        out.append((label, seg, transfer, rep))


def run():
    tc = _harness.load_standalone("twist_chain", "core/twist_chain.py")

    # 1. 恒等：同一具骨架自映射必须全是系数 1 的改名，不能引入任何分配
    rows = []
    _pairs(tc, RE9_GRACE, RE9_GRACE, "RE9", "re9->re9", rows)
    for _l, _seg, transfer, _r in rows:
        for src, tgt in transfer.items():
            assert tgt == [(src, 1.0)], "自映射被拆开了: %s -> %r" % (src, tgt)
    print("  自映射退化为改名           OK -> %d 段无分配" % len(rows))

    # 2. 手臂 RE4 -> RE9：ada 的 1/3、2/3、1 与 RE9 逐个同位，结果必须是纯改名。
    #    这正是被删掉的 _re4_re9_twists 表里唯一正确的那部分。
    rows = []
    _pairs(tc, RE4_ADA, RE9_GRACE, "RE9", "ada->re9", rows)
    arm = [r for r in rows if r[1] == "forearm"][0][2]
    assert arm["L_Forearm_Twist_s1"] == [("L_Arm_Lower_Twist_1", 1.0)], arm
    assert arm["L_Forearm_Twist_s2"] == [("L_Arm_Lower_Twist_2", 1.0)], arm
    assert arm["L_Wrist_Twist_s"] == [("L_Arm_Lower_Twist_3", 1.0)], arm
    print("  ada 手臂复现旧表正确部分   OK -> 3/3 纯改名")

    # 3. leon 同一段的位置不同(0.2276/0.6069)，必须走分配而不是改名 ——
    #    旧的名字表对三具骨架给同一答案，这里三具各按自己的实测位置走。
    rows = []
    _pairs(tc, RE4_LEON, RE9_GRACE, "RE9", "leon->re9", rows)
    leon_fa = [r for r in rows if r[1] == "forearm"][0][2]
    got = leon_fa["L_Forearm_Twist_s1"]
    assert len(got) == 2, got
    assert [n for n, _f in got] == ["L_Arm_Lower_Twist_0", "L_Arm_Lower_Twist_1"], got
    assert abs(got[1][1] - 0.6828) < 1e-3, got
    print("  leon 同段走分配而非改名    OK -> s1 拆成 %.4f / %.4f"
          % (got[0][1], got[1][1]))

    # 4. 「2 等分对 3 等分」的正主：RE4 腿只有 1 根内部骨，RE9 有 2 根
    rows = []
    for name, rig in (("ada", RE4_ADA), ("ashley", RE4_ASHLEY), ("leon", RE4_LEON)):
        _pairs(tc, rig, RE9_GRACE, "RE9", name + "->re9", rows)
    th = [r for r in rows if r[0] == "ada->re9" and r[1] == "thigh"][0][2]
    got = th["L_Thigh_Twist_s1"]
    assert [n for n, _f in got] == ["L_Leg_Upper_Twist_1", "L_Leg_Upper_Twist_2"], got
    assert abs(got[0][1] - 0.4211) < 1e-3 and abs(got[1][1] - 0.5789) < 1e-3, got
    rep_th = [r for r in rows if r[0] == "ada->re9" and r[1] == "thigh"][0][3]
    assert rep_th["fidelity"] == 0.0 or rep_th["fidelity"] < 1e-15, rep_th
    print("  1 根内部骨 -> 2 根         OK -> %.4f / %.4f，分配残差 %.1g"
          % (got[0][1], got[1][1], rep_th["fidelity"]))

    # 5. 降级：RE9 4 根 -> RE4 ada 1 根。低 t 端无处可去，必须钳位并报出残余滚转。
    transfer, rep = tc.build_transfer(RE9_GRACE["thigh"], RE4_ADA["thigh"],
                                      "cancel", "L_Thigh", "L_Shin")
    assert rep["conserved"] < 1e-9, rep
    assert not rep["inverted"], rep
    names = [c["bone"] for c in rep["clamped"]]
    assert names == ["L_Leg_Upper_Twist_0", "L_Leg_Upper_Twist_1"], names
    assert abs(rep["clamped"][0]["roll_residual"] - 0.5263) < 1e-3, rep["clamped"]
    assert "L_Thigh" in rep["virtual_endpoints"], rep
    print("  降级钳位并报残差           OK -> %d 根钳位，最大残余滚转 %.4f"
          % (len(rep["clamped"]),
             max(abs(c["roll_residual"]) for c in rep["clamped"])))

    # 6. 全组合扫一遍：任意两具骨架、任意方向，四条不变量都要成立
    rigs = {"ada": (RE4_ADA, "RE4"), "ashley": (RE4_ASHLEY, "RE4"),
            "leon": (RE4_LEON, "RE4"), "grace": (RE9_GRACE, "RE9"),
            "wilds": (MHWS_FEMALE, "MHWS")}
    n = 0
    for sn, (sr, _sg) in rigs.items():
        for dn, (dr, dg) in rigs.items():
            if sn == dn:
                continue
            rows = []
            _pairs(tc, sr, dr, dg, "%s->%s" % (sn, dn), rows)
            n += len(rows)
    print("  全组合四条不变量           OK -> %d 个 (骨架对 × 段)" % n)

    # 7. 几何只提候选不做判定：荒野上臂的轴上后代里混着两根非扭转骨，
    #    candidates() 会如实全部返回 —— 这是设计，不是缺陷。
    bones = [(nm, (t, 0.0, 0.0)) for nm, t in MHWS_ON_AXIS_UPPERARM]
    cands = tc.candidates(bones, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0))
    assert [nm for nm, _t in cands] == [nm for nm, _t in MHWS_ON_AXIS_UPPERARM], cands
    got_names = [nm for nm, _t in cands]
    assert "L_Biceps_HJ_00" in got_names and "L_Elbow_HJ_00" in got_names
    print("  几何只提候选不做判定       OK -> 4 个候选含 2 个已知假阳")

    # 7b. 名字判据的两类已知假阳，实测于八具 VRChat 头像骨架：末端骨越过了子关节
    #     (t=1.12)，布料伴生骨与真扭转骨同处 t=0.998。两者都带 twist 字样。
    yes = ["L_UpperArm_Twist_s1", "L_Arm_Lower_Twist_2", "L_ForearmTwist_HJ_00",
           "UpperArm_twist_L", "Twist elbow_L", "Bip001_LUpArmTwist1",
           "L_Arm_02_T", "L_Leg_00_W", "腕捩.L"]
    no = ["Twist elbow_L_end", "Twist wrist_L_end", "Upper_arm_Cloth_Twist_L",
          "Lower_arm_Cloth_Twist_L", "knees_L", "Lace_L.000", "Costume_support1.L",
          "MhBone_080", "L_ForeArm_1", "L_Biceps_HJ_00", "人指先.L"]
    bad = [n for n in yes if not tc.is_twist_name(n)] +           [n for n in no if tc.is_twist_name(n)]
    assert not bad, "名字判据判错: %r" % bad
    print("  名字判据(含末端/布料排除)  OK -> %d 正 / %d 负，MhBone_080 与 "
          "L_ForeArm_1 如预期漏判" % (len(yes), len(no)))

    # 8. 权重施加：逐顶点总权重不变（不做归一化的前提）
    store = {("L_Thigh_Twist_s1", 0): 0.8, ("L_Thigh_Twist_s1", 1): 0.25}

    def get(g, v):
        return store.get((g, v), 0.0)

    def put(g, v, w):
        store[(g, v)] = w

    before = {v: sum(w for (_g, vv), w in store.items() if vv == v) for v in (0, 1)}
    tc.apply_to_weights(get, put, th, [0, 1])
    for key in [k for k in store if k[0] == "L_Thigh_Twist_s1"]:
        del store[key]
    after = {v: sum(w for (_g, vv), w in store.items() if vv == v) for v in (0, 1)}
    assert all(abs(before[v] - after[v]) < 1e-12 for v in (0, 1)), (before, after)
    print("  顶点总权重不变             OK -> %s"
          % {k: round(v, 6) for k, v in after.items()})


# ---- 合成骨架：名字与 t 都是实测值，坐标沿 X 轴摆开即可 -------------------
def _rig(chains, seg_pairs):
    """按 {段: [(骨名, t)]} 和 {段: (首骨, 尾骨)} 造一具最小骨架。

    每段占 X 上的一个整数区间，扭转骨挂在段骨下（真实骨架就是这样：荒野并联挂在
    段骨下，RE9 串联；归属都在段骨的子树里，这里取并联，因为链的顺序由 t 决定）。
    """
    positions, parents = {}, {}
    for i, (seg, (head, tail)) in enumerate(sorted(seg_pairs.items())):
        base = float(i * 10)
        positions.setdefault(head, (base, 0.0, 0.0))
        positions.setdefault(tail, (base + 1.0, 0.0, 0.0))
        parents.setdefault(head, None)
        parents.setdefault(tail, head)
        for name, t in chains.get(seg, ()):
            positions[name] = (base + t, 0.0, 0.0)
            parents[name] = head
    return {"positions": positions, "parents": parents}


SEG_PAIRS_RE4 = {"upperarm": ("L_UpperArm", "L_Forearm"),
                 "forearm": ("L_Forearm2", "L_Hand"),
                 "thigh": ("L_Thigh", "L_Shin"),
                 "shin": ("L_Shin2", "L_Foot")}
SEG_PAIRS_RE9 = {"upperarm": ("L_Arm_Upper", "L_Arm_Lower"),
                 "forearm": ("L_Arm_Lower2", "L_Arm_Hand"),
                 "thigh": ("L_Leg_Upper", "L_Leg_Lower"),
                 "shin": ("L_Leg_Lower2", "L_Leg_Ankle")}


def integration():
    """9~11：预设推段落、整具规划、以及接进 build_port_plan 之后的实际去向。"""
    # bone_mapper 和 mesh_port 都 import bpy，要先装 fake_bpy 和包树
    _bpy, _ns = _harness.setup(version=(4, 3, 0))
    tc = _harness.load_standalone("twist_chain", "core/twist_chain.py")
    bm = _harness.load_standalone("bone_mapper", "core/bone_mapper.py")
    mp = _harness.load("mtk.core.mesh_port", "core/mesh_port.py")

    # 9. 段落端点从预设里取，不另建表
    src_m, dst_m = bm.BoneMapManager(), bm.BoneMapManager()
    assert src_m.load_preset("re4.json") and dst_m.load_preset("re9.json")
    segs = tc.segments_from_presets(src_m, dst_m)
    assert len(segs) == 8, segs                     # 4 段 × 2 侧
    by_label = {lb: (a, b, r) for lb, a, b, r in segs}
    assert by_label["thigh_L"][0] == ("L_Thigh", "L_Shin"), by_label["thigh_L"]
    assert by_label["thigh_L"][1] == ("L_Leg_Upper", "L_Leg_Lower"), by_label["thigh_L"]
    assert by_label["thigh_L"][2] == "cancel"
    assert by_label["forearm_R"][2] == "inherit"
    print("  段落端点由预设推出         OK -> 8 段，role 为常量")

    # 10. 整具规划：手臂同位 -> 系数 1 的单项；腿部 1 对 2 -> 两项
    src_rig = _rig({"upperarm": RE4_ADA["upperarm"], "thigh": RE4_ADA["thigh"]},
                   SEG_PAIRS_RE4)
    dst_rig = _rig({"upperarm": RE9_GRACE["upperarm"], "thigh": RE9_GRACE["thigh"]},
                   SEG_PAIRS_RE9)
    only = [s for s in segs if s[0] in ("upperarm_L", "thigh_L")]
    transfer, reports = tc.plan_transfers(src_rig, dst_rig, only)
    assert set(reports) == {"upperarm_L", "thigh_L"}, sorted(reports)
    assert transfer["L_UpperArm_Twist_s1"] == [("L_Arm_Upper_Twist_1", 1.0)], transfer
    assert len(transfer["L_Thigh_Twist_s1"]) == 2, transfer["L_Thigh_Twist_s1"]
    print("  整具规划                   OK -> %d 根源骨，%d 段有链"
          % (len(transfer), len(reports)))

    # 11. 接进 build_port_plan。同一份输入跑两次，唯一差别是有没有 twist_transfer：
    #     没有它，L_Thigh_Twist_s1 落到"未映射的原生骨"那条路上被并进 L_Thigh，
    #     整条滚转梯度塌到髋关节；有它，权重按位置分给 RE9 的两根。
    cross = bm.build_cross_game_map("re4.json", "re9.json")
    src_bones = list(src_rig["positions"])
    parents = {k: v for k, v in src_rig["parents"].items() if v}
    common = dict(cross_map=cross, dst_game="RE9", src_parents=parents,
                  src_native_bones=set(src_bones))

    plan_before = mp.build_port_plan(src_bones, **common)
    # 落点是 RE9 的大腿骨：辅助骨槽位落地后，thigh_twist_01_L 在 RE9 侧没有对应槽，
    # 于是退回父段 thigh_L。跟从前经"未映射原生骨 -> 最近已映射祖先"到达 L_Thigh
    # 是同一根骨，只是这次它一步就带上了目标游戏的名字。
    # Named by the survivor's source name (merges run before renames).
    assert ("L_Thigh_Twist_s1", "L_Thigh") in plan_before.merges, plan_before.merges
    assert ("L_Thigh", "L_Leg_Upper") in plan_before.renames, plan_before.renames
    assert not plan_before.splits

    plan_after = mp.build_port_plan(src_bones, twist_transfer=transfer, **common)
    assert not [m for m in plan_after.merges if m[0] == "L_Thigh_Twist_s1"],         plan_after.merges
    split = dict(plan_after.splits)
    assert "L_Thigh_Twist_s1" in split, plan_after.splits
    assert [n for n, _f in split["L_Thigh_Twist_s1"]] ==         ["L_Leg_Upper_Twist_1", "L_Leg_Upper_Twist_2"], split
    # 手臂同位那根走 rename，不进 splits —— 等长链的计划与旧表逐字节相同
    assert ("L_UpperArm_Twist_s1", "L_Arm_Upper_Twist_1") in plan_after.renames,         plan_after.renames
    assert not plan_after.splits_unbacked, plan_after.splits_unbacked
    print("  接入后腿部由合并改为分配   OK -> 合并 %d 项 -> 分配 %d 项，无悬空目标"
          % (len(plan_before.merges), len(plan_after.splits)))


def standardize():
    """core.twist_chain.plan_slot_resample — 标准化路径：目标装不下时按位置分配。

    和跨游戏移植不同，这条路两边的坐标**都是源骨架自己的**（标准化只改名不动骨），
    所以不需要参考骨架、也不需要假设"等分"——实测 leon 的上臂扭转在 0.43/0.79 而不是
    1/3、2/3，等分假设本来就是错的。

    这里刻意**不做跨序号重编号**（把 slot_02 改名成目标的 slot_01）。目标游戏的
    jcns 是按骨名给系数的，改序号等于静默换掉滚转量，而目标那几根的真实 t 我们并不
    知道——正是本模块开头拒绝建名字表的同一个理由。
    """
    tc = _harness.load_standalone("twist_chain", "core/twist_chain.py")

    # 序号上限必须和 bone_mapper 的权威列表一致，否则 5 节的 sf6 会静默漏掉一根
    bm = _harness.load_standalone("bone_mapper_ord", "core/bone_mapper.py")
    ords = {int(k.split("_")[2]) for k in bm.AUX_BONE_NAMES if "_twist_" in k}
    assert max(ords) == tc.MAX_TWIST_ORDINAL, (max(ords), tc.MAX_TWIST_ORDINAL)
    print("  序号上限与权威列表一致     OK -> %d" % tc.MAX_TWIST_ORDINAL)

    # 标准化之后骨名就是标准键本身，所以 std_to_bone 是恒等的
    def rig(seg, side, ts):
        """把 t 值摆成一条直段上的真实坐标：段首在原点，段尾在 (0,0,1)。"""
        std, pos = {}, {}
        head, tail = "%s_%s" % (seg, side), {"upperarm": "forearm", "forearm": "hand",
                                             "thigh": "shin", "shin": "foot"}[seg]
        tail = "%s_%s" % (tail, side)
        std[head], std[tail] = head, tail
        pos[head], pos[tail] = (0.0, 0.0, 0.0), (0.0, 0.0, 1.0)
        for i, t in ts:
            k = "%s_twist_%02d_%s" % (seg, i, side)
            std[k] = k
            pos[k] = (0.0, 0.0, t)
        return std, pos

    # 1. 荒野(3 节, 实测 t) -> 世界(1 节)。留下 01，02/03 按位置分给它和段骨。
    #    HJ_00/01/02 实测 0.0455/0.4091/0.7500（大腿），上臂 0/0.3462/0.6923。
    std, pos = rig("upperarm", "L", [(1, 0.0), (2, 0.3462), (3, 0.6923)])
    splits, reports = tc.plan_slot_resample(std, pos, {"upperarm_twist_01_L"})
    rows = dict(splits)
    assert set(rows) == {"upperarm_twist_02_L", "upperarm_twist_03_L"}, sorted(rows)
    for src, targets in rows.items():
        assert abs(sum(f for _n, f in targets) - 1.0) < 1e-12, (src, targets)
        for n, _f in targets:
            assert n in ("upperarm_twist_01_L", "upperarm_L"), (src, n)
    rep = reports["upperarm_L"]
    assert rep["fidelity"] < 1e-12, rep["fidelity"]          # 区间分配是精确的
    assert not rep["inverted"], rep["inverted"]
    assert rep["kept"] == ["upperarm_twist_01_L"], rep["kept"]
    # cancel 段的虚拟端点是段骨自己(t=1)，不是凭空造的骨
    assert rep["virtual_endpoints"] == ["upperarm_L"], rep["virtual_endpoints"]
    d3 = dict(rows["upperarm_twist_03_L"])
    assert abs(d3["upperarm_twist_01_L"] - (1 - 0.6923)) < 1e-9, d3
    print("  荒野 3 节 -> 1 节           OK -> 02/03 按位置分给 01 与段骨，残差 0")

    # 2. 装得下就什么都不做：目标能叫出全部三个槽位时 splits 为空
    splits2, reports2 = tc.plan_slot_resample(
        std, pos, {"upperarm_twist_0%d_L" % i for i in (1, 2, 3)})
    assert splits2 == [] and reports2 == {}, (splits2, reports2)
    print("  装得下则不动               OK -> 无分配、无报告")

    # 3. 一根都叫不出来 -> no_target，调用方退回并进段骨（也就是今天的行为）
    splits3, reports3 = tc.plan_slot_resample(std, pos, set())
    assert splits3 == [], splits3
    assert reports3["upperarm_L"]["no_target"] is True, reports3
    print("  一根不剩 -> no_target      OK -> 退回并进段骨，不静默")

    # 4. inherit 段两端都有替身：前臂 3 节 -> 1 节，落点可以是腕骨
    stdf, posf = rig("forearm", "L", [(1, 0.1569), (2, 0.4706), (3, 0.7843)])
    splits4, reports4 = tc.plan_slot_resample(stdf, posf, {"forearm_twist_01_L"})
    r4 = dict(splits4)
    tgts = {n for tt in r4.values() for n, _f in tt}
    assert tgts <= {"forearm_twist_01_L", "forearm_L", "hand_L"}, tgts
    assert "hand_L" in tgts, tgts        # inherit 的 t=1 端由子关节承担
    assert reports4["forearm_L"]["fidelity"] < 1e-12
    print("  inherit 段两端都有替身     OK -> 落点含腕骨，残差 0")

    # 5. 落点绝不能是另一根同样要被删掉的骨（那等于把权重扔掉）——
    #    plan_slot_resample 内部就断言了这一点，这里跑一遍 5 节的 sf6 形状确认
    stds, poss = rig("forearm", "L", [(i, (i - 1) / 4.0) for i in range(1, 6)])
    splits5, _r5 = tc.plan_slot_resample(stds, poss, {"forearm_twist_01_L",
                                                      "forearm_twist_05_L"})
    dropped = {s for s, _t in splits5}
    assert dropped == {"forearm_twist_0%d_L" % i for i in (2, 3, 4)}, dropped
    for _s, targets in splits5:
        assert not (dropped & {n for n, _f in targets})
    print("  5 节 -> 保留首尾           OK -> 中间三根不会落到彼此身上")


def coincident():
    """Several target bones at one t (MHWilds: UpperArmTwist_HJ_01/_02 at 0.5,
    ThighTwist_HJ_00/_01 at 0).  Found on MHWS -> ONI, the same skeleton on both
    sides: the snap used to send both sources to the first target, leaving the
    other one unproduced and the port blocked on it."""
    tc = _harness.load_standalone("twist_chain", "core/twist_chain.py")
    chain = [("T_00", 0.0), ("T_01", 0.0), ("T_02", 1.026)]
    transfer, _rep = tc.build_transfer(chain, chain, "cancel", "Thigh", "Knee")
    assert transfer == {n: [(n, 1.0)] for n, _t in chain}, transfer
    arm = [("U_01", 0.5), ("U_02", 0.5)]
    transfer, _rep = tc.build_transfer(arm, arm, "cancel", "UpperArm", "Forearm")
    assert transfer == {"U_01": [("U_01", 1.0)], "U_02": [("U_02", 1.0)]}, transfer
    # differently named but co-located: still one source per target
    transfer, _rep = tc.build_transfer([("a", 0.5), ("b", 0.5)], arm, "cancel",
                                       "UpperArm", "Forearm")
    assert sorted(r[0][0] for r in transfer.values()) == ["U_01", "U_02"], transfer
    print("  co-located targets          OK -> same name first, then an unclaimed one")

    # Same name, same parent on both rigs -> kept, even when the target's own
    # segment geometry pushes it out of the candidate range.  Measured case:
    # ONI's L_Shin sits above its knee, so ThighTwist_HJ_02 lands at t=1.0216.
    def rig(shin_z):
        pos = {"Thigh": (0, 0, 0.95), "Shin": (0, 0, shin_z), "Knee": (0, 0, 0.56),
               "TT_00": (0, 0, 0.95), "TT_02": (0, 0, 0.56)}
        par = {"Thigh": None, "Knee": "Thigh", "Shin": "Knee",
               "TT_00": "Thigh", "TT_02": "Thigh"}
        return {"positions": pos, "parents": par}
    segs = [("thigh_L", ("Thigh", "Shin"), ("Thigh", "Shin"), "cancel")]
    filt = lambda n: n.startswith("TT_")
    transfer, reps = tc.plan_transfers(rig(0.56), rig(0.5684), segs, name_filter=filt)
    assert transfer == {"TT_00": [("TT_00", 1.0)], "TT_02": [("TT_02", 1.0)]}, transfer
    assert reps["thigh_L"]["kept_by_name"] == ["TT_00", "TT_02"]
    print("  same name + parent kept     OK -> no resample across one skeleton")



def port_filters():
    """RE4 tier-1 issues 1 and 2: target twist bones the source lacks are
    inserted from the reference rig; a model's own twist-named bone is not a
    chain member."""
    tc = _harness.load_standalone("twist_chain", "core/twist_chain.py")

    src = {"positions": {"UA": (0, 0, 1.5), "FA": (0, 0, 1.2),
                         "UATwist_HJ_00": (0, 0, 1.4), "Sleeve_Twist": (0, 0, 1.3)},
           "parents": {"UA": None, "FA": "UA", "UATwist_HJ_00": "UA",
                       "Sleeve_Twist": "UA"}}
    ref = {"positions": {"UA": (0, 0, 1.6), "FA": (0, 0, 1.0),
                         "UA_Twist_s1": (0, 0, 1.6 - 0.6 * 0.4332),
                         "UA_Twist_s2": (0, 0, 1.6 - 0.6 * 0.7942)},
           "parents": {"UA": None, "FA": "UA", "UA_Twist_s1": "UA", "UA_Twist_s2": "UA"}}
    segs = [("upperarm_L", ("UA", "FA"), ("UA", "FA"), "cancel")]

    native = {"UA", "FA", "UATwist_HJ_00"}
    filt = lambda n: tc.is_twist_name(n) and n in native
    transfer, _r = tc.plan_transfers(src, ref, segs, src_filter=filt)
    assert "UATwist_HJ_00" in transfer and "Sleeve_Twist" not in transfer, transfer
    loose, _r = tc.plan_transfers(src, ref, segs)
    assert "Sleeve_Twist" in loose, "without the filter the custom bone is resampled"
    print("  source filter               OK -> model's own twist-named bone kept out")

    rules = tc.reference_insert_rules(ref, segs)
    assert set(rules) == {"UA_Twist_s1", "UA_Twist_s2"}, rules
    rule, (a, b, t) = rules["UA_Twist_s1"]
    assert (rule, a, b) == ("fraction", "UA", "FA") and abs(t - 0.4332) < 1e-4, rules
    assert abs(rules["UA_Twist_s2"][1][2] - 0.7942) < 1e-4
    print("  reference insert rules      OK -> fraction rules at the reference's t")


if __name__ == "__main__":
    run()
    integration()
    standardize()
    coincident()
    port_filters()
    print("PASS")
