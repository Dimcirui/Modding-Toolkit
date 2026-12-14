"""碰撞体拟合的纯几何部分 —— core.collider_fit。

用合成的圆柱、圆锥点云核对 chain-skill 04 的几条规则：99 分位 + 5 mm、
锥形胶囊的覆盖直线、大腿起点 12 %、单骨碰撞体沿原轴向重新居中、
左右取小、链骨权重 >= 0.3 的顶点不算皮肤、点按最近的碰撞体分配。
"""

import numpy as np

import _harness

cf = _harness.load("mtk.core.collider_fit", "core/collider_fit.py", "mtk.core")

rng = np.random.default_rng(7)


def _cylinder(r0, r1, z0, z1, n=4000, x=0.0):
    """Surface points of a (possibly tapered) cylinder along +Z."""
    t = rng.uniform(0, 1, n)
    a = rng.uniform(0, 2 * np.pi, n)
    r = r0 + (r1 - r0) * t
    return np.stack([x + r * np.cos(a), r * np.sin(a), z0 + (z1 - z0) * t], axis=1)


def _close(a, b, eps):
    assert abs(a - b) <= eps, (a, b)


def test_segment_capsule():
    pts = _cylinder(0.06, 0.06, 0.0, 0.4)
    start, end, ra, rb = cf.fit_segment(pts, (0, 0, 0), (0, 0, 0.4))
    # slice centroids carry sampling noise, which tilts the axis by a few mm
    _close(ra, 0.06 + cf.MARGIN, 0.004)
    assert ra == rb
    _close(float(np.linalg.norm(start[:2])), 0.0, 0.004)   # axis through the centre
    _close(float(end[2]), 0.4, 0.01)


def test_tapered_covers_every_slice():
    pts = _cylinder(0.08, 0.05, 0.0, 0.4)
    start, end, ra, rb = cf.fit_segment(pts, (0, 0, 0), (0, 0, 0.4), tapered=True)
    assert ra > rb
    _close(ra, 0.08 + cf.MARGIN, 0.006)
    _close(rb, 0.05 + cf.MARGIN, 0.006)
    # every point is inside the fitted shape, give or take the percentile
    inside = cf.surface_distance(pts, (start, end, ra, rb)) <= 0
    assert inside.mean() > 0.98


def test_thigh_starts_at_twelve_percent():
    assert cf.start_fraction("L_Thigh", "L_Knee") == cf.THIGH_START
    assert cf.start_fraction("L_Shin", "L_Foot") == 0.0
    pts = _cylinder(0.08, 0.06, 0.0, 0.4)
    start, _end, _ra, _rb = cf.fit_segment(pts, (0, 0, 0), (0, 0, 0.4), True, cf.THIGH_START)
    _close(float(start[2]), 0.4 * cf.THIGH_START, 0.01)


def test_tapered_pairs():
    assert cf.is_tapered_pair("R_UpperArm", "R_Forearm")
    assert cf.is_tapered_pair("L_Foot", "L_Toe")
    assert not cf.is_tapered_pair("Neck_0", "L_UpperArm")
    assert not cf.is_tapered_pair("L_Hand", "L_MiddleF1")


def test_one_bone_capsule_keeps_axis():
    # a horizontal slab of torso: wide in X, ~0.1 deep and tall
    n = 3000
    pts = np.stack([rng.uniform(-0.15, 0.15, n), rng.uniform(-0.05, 0.05, n),
                    1.0 + rng.uniform(-0.05, 0.05, n)], axis=1)
    pts[:, 1:] += np.array([0.02, 0.0])
    start, end, r, _ = cf.fit_along(pts, (1, 0, 0))
    assert abs(start[1] - end[1]) < 1e-9 and abs(start[2] - end[2]) < 1e-9
    assert end[0] > start[0]
    # the radius takes in the slab's height as well as its depth (towards the
    # YZ corners), not just the half depth
    assert 0.05 + cf.MARGIN < r <= np.hypot(0.05, 0.05) + cf.MARGIN


def test_assign_nearest_and_gap():
    shapes = [((0, 0, 0), (0, 0, 0.4), 0.05, 0.05), ((0.5, 0, 0), (0.5, 0, 0.4), 0.05, 0.05)]
    pts = np.array([[0.06, 0, 0.2], [0.44, 0, 0.2], [2.0, 0, 0]])
    assert list(cf.assign(pts, shapes)) == [0, 1, -1]


def test_mirror_and_symmetrize():
    assert cf.mirror_name("L_Thigh") == "R_Thigh"
    assert cf.mirror_name("Spine_L_Ribbon") == "Spine_R_Ribbon"
    assert cf.mirror_name("Spine_0") is None
    cols = [{"start_bone": "L_Shin", "end_bone": "L_Foot"},
            {"start_bone": "R_Shin", "end_bone": "R_Foot"}]
    res = {0: (np.array([0.10, 0, 1]), np.array([0.10, 0, 0.6]), 0.07, 0.05, "tapered"),
           1: (np.array([-0.12, 0, 1]), np.array([-0.10, 0, 0.6]), 0.06, 0.055, "tapered")}
    cf._symmetrize(cols, res)
    assert res[0][2:4] == (0.06, 0.05) and res[1][2:4] == (0.06, 0.05)
    # the axes are averaged with each other's mirror image
    assert np.allclose(res[0][0], [0.11, 0, 1]) and np.allclose(res[1][0], [-0.11, 0, 1])


def test_eligibility():
    parent_of = {"Spine_2": None, "Neck_0": "Spine_2", "Head": "Neck_0", "Jaw": "Head",
                 "L_Shoulder": "Spine_2", "L_UpperArm": "L_Shoulder",
                 "L_Foot": "L_Shin", "L_Shin": None, "L_ToeHelper": "L_Foot"}
    cols = [{"start_bone": "Neck_0", "end_bone": "Head"},          # 0 neck
            {"start_bone": "Head", "end_bone": "Head"},            # 1 head
            {"start_bone": "Neck_0", "end_bone": "L_UpperArm"},    # 2 shoulder
            {"start_bone": "L_Shin", "end_bone": "L_Foot"},        # 3 shin
            {"start_bone": "L_Foot", "end_bone": "L_Toe"},         # 4 foot
            {"start_bone": "Spine_2", "end_bone": "Spine_2"}]      # 5 chest
    m = cf.eligibility(["Jaw", "Spine_2", "L_ToeHelper", "L_UpperArm", "Root"], parent_of, cols)
    assert not m[0][0] and m[0][1]          # chin: head, not the neck that ends at Head
    assert m[1].all()                        # Spine_2-weighted neck skin: geometry decides
    assert not m[2][3] and m[2][4]           # top of the foot: foot, not the shin
    assert m[3].all()                        # nobody starts on L_UpperArm: nothing ruled out
    assert m[4].all()                        # under nothing referenced


def test_default_ticked():
    assert cf.default_ticked("Group_0_Sub_3__Body", 0.11)
    assert not cf.default_ticked("Group_0_Sub_3__Body", 0.5)          # mostly chain
    assert not cf.default_ticked("Group_0_Sub_19__Shoes", 0.0)
    assert not cf.default_ticked("Group_0_Sub_21__Sleeves", 0.0)
    assert not cf.default_ticked("外套", 0.0)


def test_segment_needs_three_slices():
    pts = _cylinder(0.04, 0.04, 0.33, 0.4)          # only the last sixth of the segment
    assert cf.fit_segment(pts, (0, 0, 0), (0, 0, 0.4)) is None


def test_skin_filter():
    # columns: base, base, chain
    w = np.array([[1.0, 0.0, 0.0],      # skin
                  [0.5, 0.2, 0.3],      # 30 % chain -> cloth
                  [0.6, 0.2, 0.2],      # 20 % chain -> skin
                  [0.0, 0.0, 1.0],      # all chain
                  [0.0, 0.0, 0.0]])     # unweighted
    assert list(cf.skin_filter(w, [2])) == [True, False, True, False, False]


def test_fit_all_two_limbs():
    left = _cylinder(0.05, 0.07, 0.0, 0.4, x=0.1)
    right = _cylinder(0.05, 0.065, 0.0, 0.4, x=-0.1)
    pts = np.concatenate([left, right])
    cols = []
    for side, x in (("L", 0.1), ("R", -0.1)):
        a, b = np.array([x, 0, 0.4]), np.array([x, 0, 0.0])
        cols.append({"start_bone": f"{side}_Shin", "end_bone": f"{side}_Foot", "kind": "capsule",
                     "shape": (a, b, 0.06, 0.06), "a": a, "b": b, "direction": b - a})
    res = cf.fit_all(pts, cols)
    assert set(res) == {0, 1}
    assert res[0][4] == "tapered"
    assert res[0][2:4] == res[1][2:4]          # symmetric
    # the shin starts at the top (a) and the radius there is the larger
    assert res[0][2] > res[0][3]


def _bones(path):
    import json
    import os
    full = os.path.join(_harness.ROOT, "assets", *path.split("/"))
    if full.endswith(".json"):
        with open(full, encoding="utf-8") as f:
            return [b[0] for b in json.load(f)["bones"]]
    pc = _harness.load("mtk.core.pose_check", "core/pose_check.py", "mtk.core")
    return [b["name"] for b in pc.read_skeleton(full)]


def test_body_pairs_per_game():
    """全身碰撞体模板在各游戏骨架上的骨骼对：荒野原样 21 个；RE4/DMC5/RE9 的
    膝在小腿骨上；崛起只有两节脊椎，中间那节没有对应。"""
    wilds = cf.body_pairs(_bones("reference_skeletons/mhws/MHWilds_Female.bones.json"))
    assert wilds == list(cf.BODY_TEMPLATE)
    leon = cf.body_pairs(_bones("native_skeletons/re4/leon.skeleton.5"))
    assert len(leon) == 21
    assert len(cf.body_pairs(_bones("native_skeletons/re4/leon.skeleton.5"), bits=False)) == 20
    assert ("L_Thigh", "L_Shin", 0x4000) in leon and ("Hip", "Hip", 0x1) in leon
    dante = cf.body_pairs(_bones("native_skeletons/dmc5/pl0000.fbxskel.3"))
    assert len(dante) == 21 and ("Waist", "Waist", 0x2) in dante and ("Neck", "Head", 0x1000) in dante
    rise = cf.body_pairs(_bones("reference_skeletons/mhrs/f_shadow.bones.json"))
    assert len(rise) == 20 and not any(bit == 0x4 for _, _, bit in rise)
    assert ("L_Leg_00", "L_Leg_01", 0x4000) in rise and ("Spine_01", "Spine_01", 0x8) in rise
    re9 = cf.body_pairs(_bones("native_skeletons/re9/ch01.refskel.8"))
    assert ("L_Arm_Upper", "L_Arm_Lower", 0x40) in re9 and ("L_Leg_Ankle", "L_Leg_Toes", 0x40000) in re9
    assert cf.body_pairs(["root"]) == []


def test_preset_shapes_on_other_skeletons():
    """全身 CLSP 形状按锚定骨段重建：在 RE4 / 鬼武者的原版骨架上左右对称、半径合理，
    且每个形状都能重建（只有崛起缺的那节脊椎例外）。"""
    pc = _harness.load("mtk.core.pose_check", "core/pose_check.py", "mtk.core")
    import os
    for rel in ("native_skeletons/re4/leon.skeleton.5", "native_skeletons/oni/ch001_00_90.fbxskel.7"):
        bones = pc.read_skeleton(os.path.join(_harness.ROOT, "assets", *rel.split("/")))
        parents = {b["name"]: (bones[b["parent"]]["name"] if b["parent"] >= 0 else None) for b in bones}
        world = {}
        for b in bones:
            m = pc.compose(np.array(b["t"]), np.array(b["r"]), (1, 1, 1))
            world[b["name"]] = m if parents[b["name"]] is None else world[parents[b["name"]]] @ m
        names = set(world)

        def head(t):
            n = cf.body_name(t, names)
            return None if n is None else world[n][:3, 3]
        across, forward = np.array([1.0, 0, 0]), np.array([0, 0, 1.0])
        shapes = {bit: cf.preset_shape(bit, head, across, forward) for _s, _e, bit in cf.BODY_TEMPLATE}
        assert all(v is not None for v in shapes.values()), rel
        for _s, _e, bit in cf.BODY_TEMPLATE:
            p0, p1, r, _ = shapes[bit]
            assert 0.02 < r < 0.25, (rel, bit, r)
        flip = np.array([-1.0, 1, 1])
        for left, right in ((0x10, 0x20), (0x40, 0x80), (0x100, 0x200), (0x4000, 0x8000), (0x40000, 0x80000)):
            a, b = shapes[left], shapes[right]
            assert np.allclose(a[0] * flip, b[0], atol=0.01) and np.allclose(a[1] * flip, b[1], atol=0.01), (rel, left)
            _close(a[2], b[2], 0.002)


def run():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("PASS")


if __name__ == "__main__":
    run()
