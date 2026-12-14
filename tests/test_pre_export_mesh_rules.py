"""导出前检查补漏的网格 / 骨架规则 —— core.shapekey_seams 与
core.pre_export_check.wilds_skeleton_problems。

接缝：静置重合、键中位移不同的顶点才算（位移相同的重合顶点不动）；错开时
各组第一个不动，其余按 0.01 mm 递增。RE4 估算：下限按每个键各自移动的行，
上限按任一键移动的行乘键数。荒野骨架：Hip/Spine_0 落在 COG、COG 高 1.020、
膝在髋踝连线上、Toe/Instep 的原版偏移、root 唯一根级骨。
"""

import numpy as np

import _harness

sks = _harness.load("mtk.core.shapekey_seams", "core/shapekey_seams.py", "mtk.core")


def test_seam_groups():
    basis = np.array([[0, 0, 0], [0, 0, 0], [1, 0, 0], [1, 0, 0], [2, 0, 0]], float)
    key = basis.copy()
    key[0] += (0, 0, 0.01)          # 0 and 1 coincide but move apart: a seam
    key[2] += (0, 0, 0.01)
    key[3] += (0, 0, 0.01)          # 2 and 3 coincide and move together: fine
    groups = sks.seam_groups(basis, [key])
    assert [sorted(g.tolist()) for g in groups] == [[0, 1]], groups
    assert sks.seam_offsets([np.array([0, 1, 5])]) == {1: sks.STEP, 5: 2 * sks.STEP}
    assert sks.seam_groups(basis, []) == []


def test_moved_rows_and_budget():
    basis = np.zeros((10, 3))
    k1 = basis.copy(); k1[:4, 2] = 0.01
    k2 = basis.copy(); k2[2:6, 2] = 0.01
    s, u = sks.moved_rows(basis, [k1, k2])
    assert (s, u) == (8, 6)
    low, high = sks.re4_budget([(s, u, 2)])
    assert low == 8 * sks.ROW_BYTES and high == 6 * 2 * sks.ROW_BYTES


def test_wilds_skeleton():
    _harness.setup(version=(4, 3, 0))
    pc = _harness.load("mtk.core.pre_export_check", "core/pre_export_check.py", "mtk.core")
    heads = {"root": (0, 0, 0), "COG": (0, 0, 1.020), "Hip": (0, 0, 1.020), "Spine_0": (0, 0, 1.020),
             "L_Thigh": (0.08, 0, 0.95), "L_Foot": (0.08, 0, 0.10),
             "L_Knee": (0.08, -0.01, 0.52), "L_Shin": (0.08, -0.01, 0.51),
             "L_Instep": (0.08 - 0.020, -0.080, 0.028), "L_Toe": (0.08 - 0.005, -0.135, 0.028)}
    parents = {n: (None if n == "root" else "root") for n in heads}
    assert pc.wilds_skeleton_problems(heads, parents) == []
    bad = dict(heads, Hip=(0, 0.01, 1.02), COG=(0, 0, 1.083), L_Knee=(0.1, -0.01, 0.52),
               L_Toe=(0.08, -0.10, 0.028))
    codes = {c for c, _f in pc.wilds_skeleton_problems(bad, dict(parents, Extra=None))}
    assert codes == {"hip_cog", "cog_height", "knee_line", "foot_offset", "roots"}, codes
    assert pc.wilds_skeleton_problems({"Hip": (0, 0, 1)}, {"Hip": None}) == []   # not a hunter rig


def run():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
    print("PASS")


if __name__ == "__main__":
    run()
