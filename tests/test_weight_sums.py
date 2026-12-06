"""权重总和判定 + 姿态驱动修正骨判定，两者的夹具都是实测值。

第一部分：core.pre_export_check.classify_weight_sum — 权重总和的四种判定。

``unweighted`` 与 ``under`` 必须分开，因为处置完全不同：``under`` 归一化就能修，
``unweighted`` 是 0/0，归一化救不了，两个导出器都会为它写出全零权重行，进游戏后
顶点留在骨架原点。把两者合成一条报，用户就分不出"顺手修掉"和"必须补权重"。

阈值取 1e-4：量化到 255 / 1023 的导出器本身有 1/255 ≈ 0.004 的粒度，再严格无意义；
而实测八具 VRChat 头像里偏差最大的一具均值 0.7247、最小非零总和 0.1034，1e-4 足够。
"""

import _harness


def run():
    wu = _harness.load_standalone("pre_export_check", "core/pre_export_check.py")
    c = wu.classify_weight_sum

    cases = [
        (1.0, "ok"),
        (1.0 + 1e-9, "ok"),
        (1.0 - 1e-9, "ok"),
        (0.0, "unweighted"),
        (1e-9, "unweighted"),
        (wu.WEIGHT_SUM_EPS, "unweighted"),          # 恰在阈值上算无权重
        (0.1034, "under"),                          # 实测最小非零总和
        (0.7247, "under"),                          # 实测最差网格的均值
        (0.999, "under"),
        (1.001, "over"),
        (1.1369, "over"),                           # 实测 Hair.002 的均值
    ]
    for total, want in cases:
        got = c(total)
        assert got == want, "%r -> %r, 期望 %r" % (total, got, want)
    print("  四种判定                   OK -> %d 例（含 5 个实测值）" % len(cases))

    # 量化粒度以内的偏差不该报：1/255 的四舍五入天然带来这个量级
    assert c(1.0 + 1.0 / 255 / 4) == "over", "粒度四分之一仍应视为偏差"
    assert c(1.0 - 5e-5) == "ok", "远小于粒度的偏差不该报"
    print("  阈值与量化粒度的关系       OK -> 1e-4 < 1/255，粒度内不误报")

    # 归一化的算术：逐顶点缩放到 1，比例不变
    rows = [0.5, 0.15, 0.07]
    total = sum(rows)
    scaled = [w / total for w in rows]
    assert abs(sum(scaled) - 1.0) < 1e-12
    for a, b in zip(rows, scaled):
        assert abs(a / total - b) < 1e-15
    # 缩放保序：最大的还是最大的，所以不会把主导骨换掉
    assert sorted(range(3), key=lambda i: rows[i]) == \
        sorted(range(3), key=lambda i: scaled[i])
    print("  按比例缩放保序             OK -> 主导骨不会被换掉")




def correctives():
    """chain_classifier.classify_corrective — 四种判定，夹具全是实测值。

    区分 heavy 与 suspect 是有理由的：并进父骨在静止与刚性跟随上是恒等的
    (M_B·M_B_rest⁻¹ = M_A·M_A_rest⁻¹ 当 B 是无驱动刚性子骨)，而那个恒等式与**权重
    大小无关**。所以权重离群只说明"它可能不是修正骨"，不说明"并不了"——处置不变，
    但要报。有子骨或父骨未映射才真正影响正确性，那才换处置。
    """
    cc = _harness.load_standalone("chain_classifier", "core/chain_classifier.py")
    C = cc.classify_corrective

    # 名字判据：终末地两套命名都要认，其它辅助骨族不能误收
    for n in ("Bip001_L_Thigh_ty_plus", "Bip001_R_Calf_ty_minus",
              "Bip001_L_Thigh_tz_minus", "corrective_Knee_L_ty_minus",
              "corrective_Wrist_L_tz_plus"):
        assert cc.is_corrective_name(n), n
    for n in ("Bip001_L_UpArmTwist1", "L_UpperArmTwist_HJ_01", "L_Knee_SR",
              "L_Biceps_HJ_00", "MhBone_080", "gs_base_R_b_01_jnt",
              "faceMdToothUpJoint", "Bip001_L_Thigh"):
        assert not cc.is_corrective_name(n), n
    print("  修正骨名字判据             OK -> 5 正 / 8 负")

    # 实测 Root：28/28 确认，均值区间 0.036~0.232
    assert C("Bip001_L_Thigh_ty_plus", True, True, 0.036) == "corrective"
    assert C("Bip001_L_Calf_ty_plus", True, True, 0.232) == "corrective"
    # 实测 Root.001：这两根均值 0.506，是已确认者最高值(0.261)的两倍 -> heavy
    assert C("Bip001_L_Foot_ty_minus", True, True, 0.5063) == "heavy"
    assert C("Bip001_R_Foot_ty_minus", True, True, 0.5056) == "heavy"
    # 结构不对 -> suspect（换处置）
    assert C("Bip001_L_Thigh_ty_plus", False, True, 0.05) == "suspect", "有子骨"
    assert C("Bip001_L_Thigh_ty_plus", True, False, 0.05) == "suspect", "父骨未映射"
    # 结构不对时权重再小也不救
    assert C("Bip001_L_Thigh_ty_plus", False, False, 0.0) == "suspect"
    # 没有网格可量时权重判据不参与，不能因此变成 suspect
    assert C("Bip001_L_Thigh_ty_plus", True, True, None) == "corrective"
    assert C("Bip001_L_Thigh", True, True, 0.9) is None
    print("  四种判定(含 4 个实测值)    OK -> heavy 不改处置，suspect 改")


if __name__ == "__main__":
    run()
    correctives()
    print("PASS")
