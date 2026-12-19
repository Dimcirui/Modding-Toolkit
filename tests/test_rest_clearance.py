"""静止间距的纯几何部分 —— core.rest_clearance。

节点表面到碰撞体表面的间距（锥形胶囊按位置插值半径）、只缩半径的修正
（留 1 mm，下限 3 mm，缩不开的交给报告）、CLSP 64 位掩码的拼法。
"""

import numpy as np

import _harness

_harness.load("mtk.core.collider_fit", "core/collider_fit.py", "mtk.core")
rc = _harness.load("mtk.core.rest_clearance", "core/rest_clearance.py", "mtk.core")

CAPSULE = ((0, 0, 0), (0, 0, 0.4), 0.05, 0.05)
TAPERED = ((0, 0, 0), (0, 0, 0.4), 0.08, 0.04)


def _close(a, b, eps=1e-6):
    assert abs(a - b) <= eps, (a, b)


def test_sphere_node():
    seg = rc.node_segment((0.1, 0, 0.2), None, "1")
    _close(rc.clearance(seg, 0.03, CAPSULE), 0.1 - 0.05 - 0.03)


def test_tapered_radius_interpolates():
    seg = rc.node_segment((0.1, 0, 0.0), None, "1")
    _close(rc.clearance(seg, 0.01, TAPERED), 0.1 - 0.08 - 0.01)
    seg = rc.node_segment((0.1, 0, 0.4), None, "1")
    _close(rc.clearance(seg, 0.01, TAPERED), 0.1 - 0.04 - 0.01)


def test_capsule_node_takes_nearest_point():
    # from far away down to 0.06 from the axis
    seg = rc.node_segment((0.3, 0, 0.2), (0.06, 0, 0.2), "2")
    _close(rc.clearance(seg, 0.005, CAPSULE), 0.06 - 0.05 - 0.005)
    # a capsule on the last node does not collide
    assert rc.node_segment((0, 0, 0), None, "2") is None
    assert rc.node_segment((0, 0, 0), None, "0") is None


def test_stretch_rate_shortens_capsule():
    seg = rc.node_segment((0.3, 0, 0.2), (0.06, 0, 0.2), "2", 1.0, 0.5)
    _close(float(seg[1][0]), 0.18)


def test_wilds_capsule_contacts():
    # Two thin capsules cross between sample points.
    seg = rc.node_segment((0, 0, 0), (1, 0, 0), "2", wilds=True)
    thin = ((.06, -.1, 0), (.06, .1, 0), .001, .001)
    _close(rc.clearance(seg, .002, thin, wilds=True), -.003)
    # Parallel segments and closest endpoints.
    parallel = ((.3, .01, 0), (.6, .01, 0), .002, .002)
    _close(rc.clearance(seg, .001, parallel, wilds=True), .007)
    # A short axis becomes its first point. A collapsed stretch range is skipped.
    tiny = ((0, .008, 0), (0, 0, 0), .001, .001)
    _close(rc.clearance(seg, .002, tiny, wilds=True), .005)
    a, b = rc.node_segment(*tiny[:2], "2", wilds=True)
    assert np.array_equal(a, b) and a[1] == .008
    assert rc.node_segment(*thin[:2], "2", .5, .5, wilds=True) is None


def test_shrink():
    assert rc.shrunk_radius(0.03, [0.01]) == 0.03                  # clear: untouched
    _close(rc.shrunk_radius(0.03, [-0.01, -0.02]), 0.03 - 0.02 - rc.GAP)
    assert rc.shrunk_radius(0.03, [-0.05]) is None                 # in the collider


def test_mask():
    assert rc.clsp_mask(-1, 0) == 0xFFFFFFFF
    assert rc.clsp_mask(0, 2048) == 2048 << 32
    assert rc.clsp_mask(-1, -1) == rc.FULL_MASK


def run():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("PASS")


if __name__ == "__main__":
    run()
