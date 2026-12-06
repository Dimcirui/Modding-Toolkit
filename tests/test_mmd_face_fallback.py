"""MMD 面部权重的形态键回退 —— core.mesh_ops._mmd_pick_scheme / _mmd_key_lookup。

回退的规矩：
  * 全半角（ｳｨﾝｸ２右 / ウィンク2右）等同
  * 双眼是整体：任何一只眼没有可用的键，两只眼一起换下一套
  * "可用"= 键存在且真的有形变（空键与缺键同等对待）
  * 一套都凑不齐时，取能出权重的行最多的那套（只有一只眼的键，也要那只眼）
真正的权重值由 Blender 里的实测核对（见提交说明），这里只钉选择逻辑。
"""

import sys
import types

import _harness


class _KB:
    def __init__(self, name):
        self.name = name


class _Keys:
    def __init__(self, names):
        self.reference_key = _KB("基型")
        self.key_blocks = [self.reference_key] + [_KB(n) for n in names]


def _pick(mo, names, deforming=None):
    """deforming: 能出形变的键名（规范化后）；默认全部都有。"""
    keys = _Keys(names)
    lookup = mo._mmd_key_lookup(keys)
    ok = None if deforming is None else {mo._mmd_norm(n) for n in deforming}

    def fake(obj, kb, basis, direction=None, side=None, dry_run=False, **kw):
        assert dry_run
        return 1 if ok is None or mo._mmd_norm(kb.name) in ok else None

    mo.weight_utils = types.SimpleNamespace(shape_key_to_weights=fake)
    out = []
    for slots, schemes in ((("eye_l", "eye_r"), mo._MMD_EYE_SCHEMES), (("mouth",), mo._MMD_MOUTH_SCHEMES)):
        rows = [r for r in mo._MMD_FACE_ENTRIES if r[0] in slots]
        plan, idx = mo._mmd_pick_scheme(None, keys.reference_key, lookup, rows, schemes)
        out.append((idx, [(kb.name if kb else None, side) for _r, kb, side in plan]))
    return out


def run():
    _harness.setup(version=(4, 3, 0))
    # 真的 weight_utils 要 mathutils；这里只测选择逻辑，shape_key_to_weights 由 _pick 替身
    sys.modules["mtk.core.weight_utils"] = types.ModuleType("mtk.core.weight_utils")
    sys.modules["mtk.core"].weight_utils = sys.modules["mtk.core.weight_utils"]
    mo = _harness.load("mtk.core.mesh_ops", "core/mesh_ops.py", "mtk.core")

    assert mo._mmd_norm("ｳｨﾝｸ２右") == mo._mmd_norm("ウィンク2右") == "ウィンク2右"
    assert mo._mmd_norm("あ２") == "あ2" and mo._mmd_norm("ｷﾘｯ") == "キリッ"
    print("  全半角等同                       OK -> 半角假名与全角数字折叠为同一写法")

    full = ["ウィンク２", "ｳｨﾝｸ２右", "まばたき", "ウィンク", "ウィンク右", "なごみ", "笑い",
            "あ", "あ２", "えー", "ワ", "え", "い"]
    eye, mouth = _pick(mo, full)
    assert eye[0] == 0 and [k for k, _ in eye[1]] == ["ウィンク２", "ウィンク２", "ｳｨﾝｸ２右", "ｳｨﾝｸ２右"]
    assert all(s is None for _k, s in eye[1]), "首选方案按键分左右，不该再用 X 掩码"
    assert mouth[0] == 0 and mouth[1][0][0] == "あ"
    print("  首选                             OK")

    # 写法不同也认
    eye, _ = _pick(mo, ["ｳｨﾝｸ2", "ウィンク2右", "あ"])
    assert eye[0] == 0 and eye[1][0][0] == "ｳｨﾝｸ2" and eye[1][2][0] == "ウィンク2右"
    print("  写法不同仍命中首选               OK")

    # 只坏一只眼 -> 双眼整体换套，且用 X 掩码（+X=左）
    eye, _ = _pick(mo, [n for n in full if n != "ｳｨﾝｸ２右"])
    assert eye[0] == 1 and {k for k, _ in eye[1]} == {"まばたき"}
    assert [s for _k, s in eye[1]] == [1, 1, -1, -1]
    print("  一只眼失败 -> 双眼整体换套       OK -> まばたき，左 +X / 右 -X")

    # 键在但没形变，与缺键同等
    eye, mouth = _pick(mo, full, deforming=[n for n in full if n not in ("ウィンク２", "あ")])
    assert eye[0] == 1 and mouth[0] == 1 and mouth[1][0][0] == "あ２"
    print("  空键等同缺键                     OK")

    # 回退顺序
    seq = ["ウィンク２", "まばたき", "ウィンク", "なごみ", "笑い"]
    names = list(seq)
    for want in seq:
        eye, _ = _pick(mo, [n for n in names] + [n + "右" for n in names if n in ("ウィンク２", "ウィンク")])
        assert mo._mmd_norm(eye[1][0][0]) == mo._mmd_norm(want), (want, eye)
        names.remove(want)
    mseq = ["あ", "あ２", "えー", "ワ", "え"]
    for i, want in enumerate(mseq):
        _, mouth = _pick(mo, mseq[i:] + ["い", "お", "う"])
        assert mouth[1][0][0] == want, (want, mouth)
    print("  回退顺序                         OK -> 眼 ウィンク２→まばたき→ウィンク→なごみ→笑い；嘴 あ→あ２→えー→ワ→え")

    # い/お/う 不是 あ 的替身
    _, mouth = _pick(mo, ["い", "お", "う"])
    assert all(k is None for k, _ in mouth[1])
    print("  い/お/う 不顶替                  OK")

    # 都凑不齐 -> 取能出权重行最多的一套
    eye, _ = _pick(mo, ["ウィンク２"])
    assert eye[0] == 0 and [k for k, _ in eye[1]] == ["ウィンク２", "ウィンク２", None, None]
    eye, _ = _pick(mo, [])
    assert all(k is None for k, _ in eye[1])
    print("  凑不齐时取最多                   OK -> 只有左眼键就只出左眼")


if __name__ == "__main__":
    run()
