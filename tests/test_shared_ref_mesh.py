"""core.shared_ref_mesh 的纯计算部分与 core.reference_pack 的安装计划。

Blender 一侧（导入、贴骨、摆回原版朝向）对 13 个参考角色的检查：骨的朝向与静止表
逐根相同，骨数与原版 FBX 导入后合并的结果相同。这里只钉住不需要 Blender 的部分：

- 部位变换把源骨段送到目标骨段，子部位头部落在目标位置；
- 手的横向（食指 → 小指）随之对齐；
- 权重改名：扭转骨等两边都有的槽位保留，目标没有的槽位并入父部位，面部骨并入头；
- 摆回原版朝向后每根骨的朝向等于原版，骨与父骨的相对位置不变；
- 每个有静止表的参考角色都能找到全部核心部位；
- 参考模型包只装参考目录下的 FBX，不装荒野女体，不接受路径穿越。
"""

import json
import os

import numpy as np

import _harness


def _rot_z(deg):
    a = np.radians(deg)
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def main():
    _harness.setup(version=(4, 3, 0))
    srm = _harness.load_standalone("shared_ref_mesh", "core/shared_ref_mesh.py")
    rp = _harness.load_standalone("reference_pack", "core/reference_pack.py")

    gp = {"pelvis": "", "spine_01": "pelvis", "upperarm_L": "spine_01",
          "forearm_L": "upperarm_L", "hand_L": "forearm_L",
          "index_01_L": "hand_L", "middle_01_L": "hand_L", "pinky_01_L": "hand_L"}
    parts = list(gp)

    # 1. 骨段对齐：目标手臂水平、长 1.2 倍，子部位头部落到目标位置
    src = {"pelvis": [0, 0, 1], "spine_01": [0, 0, 1.2], "upperarm_L": [0.2, 0, 1.4],
           "forearm_L": [0.4, 0, 1.2], "hand_L": [0.6, 0, 1.0],
           "middle_01_L": [0.7, 0, 0.9], "index_01_L": [0.68, -0.03, 0.92],
           "pinky_01_L": [0.68, 0.03, 0.88]}
    tgt = {k: list(v) for k, v in src.items()}
    tgt["forearm_L"] = [0.2 + np.hypot(0.2, 0.2) * 1.2, 0, 1.4]
    xf = srm.part_transforms(src, tgt, parts, gp)
    for p, (t, r) in xf.items():
        h = (t @ np.append(src[p], 1.0))[:3]
        assert np.allclose(h, tgt[p], atol=1e-9), (p, h, tgt[p])
        assert np.allclose(r @ r.T, np.eye(3), atol=1e-9), p
    t, _r = xf["upperarm_L"]
    child = (t @ np.append(src["forearm_L"], 1.0))[:3]
    assert np.allclose(child, tgt["forearm_L"], atol=1e-9), child

    # 2. 手绕前臂转 90°：横向随之对齐
    tgt2 = {k: list(v) for k, v in src.items()}
    hand = np.array(src["hand_L"])
    for f in ("middle_01_L", "index_01_L", "pinky_01_L"):
        d = np.array(src[f]) - hand
        axis = np.array(src["middle_01_L"]) - hand
        axis /= np.linalg.norm(axis)
        k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
        rot = np.eye(3) + k + k @ k        # 绕 axis 90°
        tgt2[f] = list(hand + rot @ d)
    xf2 = srm.part_transforms(src, tgt2, parts, gp)
    _t, r = xf2["hand_L"]
    side_s = np.array(src["index_01_L"]) - np.array(src["pinky_01_L"])
    side_t = np.array(tgt2["index_01_L"]) - np.array(tgt2["pinky_01_L"])
    got = r @ side_s
    assert np.dot(got, side_t) / np.linalg.norm(got) / np.linalg.norm(side_t) > 0.999

    # 3. 权重改名
    parents = {"Hip": None, "Spine_0": "Hip", "Spine_1": "Spine_0", "Head": "Spine_1",
               "Face_Jaw": "Head", "L_UpperArm": "Spine_1",
               "L_UpperArmTwist_HJ_00": "L_UpperArm", "L_UpperArmTwist_HJ_02": "L_UpperArm"}
    src_map = {"pelvis": "Hip", "spine_01": "Spine_0", "head": "Head", "upperarm_L": "L_UpperArm",
               "upperarm_twist_01_L": "L_UpperArmTwist_HJ_00",
               "upperarm_twist_03_L": "L_UpperArmTwist_HJ_02"}
    tgt_map = {"pelvis": "Hip", "spine_01": "Spine_1", "head": "Head", "upperarm_L": "L_UpperArm",
               "upperarm_twist_01_L": "L_UpperArm_Twist_s1"}
    ren = srm.group_renames(parents, src_map, tgt_map)
    assert ren["L_UpperArmTwist_HJ_00"] == "L_UpperArm_Twist_s1", ren
    assert ren["L_UpperArmTwist_HJ_02"] == "L_UpperArm", ren        # 目标没有第 3 节
    assert ren["Face_Jaw"] == "Head", ren
    assert ren["Spine_1"] == "Spine_1", ren                          # 未映射，并入 Spine_0 槽位
    assert ren["Spine_0"] == "Spine_1", ren

    # 4. 摆回原版朝向
    orig = {}
    snapped = {}
    for name, rz, pos in (("a", 0, [0, 0, 0]), ("b", 30, [0, 1, 0]), ("c", -50, [0.5, 1.5, 0])):
        m = np.eye(4)
        m[:3, :3] = _rot_z(rz)
        m[:3, 3] = pos
        orig[name] = m
        s = np.eye(4)
        s[:3, :3] = _rot_z(rz + 25) @ m[:3, :3] @ np.linalg.inv(_rot_z(rz))
        s[:3, 3] = np.array(pos) * 1.3
        snapped[name] = s
    bones = [("a", None), ("b", "a"), ("c", "b")]
    basis = srm.pose_back(bones, snapped, orig)
    posed = {}
    for name, parent in bones:
        rel = snapped[name] if parent is None else np.linalg.inv(snapped[parent]) @ snapped[name]
        base = np.eye(4) if parent is None else posed[parent]
        posed[name] = base @ rel @ basis[name]
        assert np.allclose(posed[name][:3, :3], orig[name][:3, :3], atol=1e-9), name
    rel_c = np.linalg.inv(posed["b"]) @ posed["c"]
    rest_c = np.linalg.inv(snapped["b"]) @ snapped["c"]
    assert np.allclose(rel_c[:3, 3], rest_c[:3, 3], atol=1e-9), (rel_c, rest_c)

    # 5. 每个有静止表的参考角色：核心部位全部能在静止表里找到
    ss = _harness.load_standalone("skeleton_spec", "core/skeleton_spec.py")
    root = os.path.join(_harness.ROOT, "assets", "reference_skeletons")
    src_core = [p for p in ss.CORE_PARTS if p in srm.mapping("MHWS")]
    for sub, code in (("re4", "RE4"), ("re9", "RE9"), ("dmc5", "DMC5"), ("mhrs", "MHRS"),
                      ("oni", "ONI")):
        tm = srm.mapping(code)
        for f in sorted(os.listdir(os.path.join(root, sub))):
            if not f.endswith(".rest.json"):
                continue
            with open(os.path.join(root, sub, f), encoding="utf-8") as fh:
                names = {b["name"] for b in json.load(fh)["bones"]}
            missing = [p for p in src_core if p in tm and tm[p] not in names]
            assert not missing, (sub, f, missing)

    # 6. 参考模型包的安装计划
    names = ["Modding-Toolkit/assets/reference_skeletons/re4/leon.fbx",
             "Modding-Toolkit/assets/reference_skeletons/mhws/MHWilds_Female.fbx",
             "Modding-Toolkit/assets/reference_skeletons/../../__init__.py",
             "Modding-Toolkit/assets/reference_skeletons/re4/../x.fbx",
             "Modding-Toolkit/assets/reference_skeletons/nogame/a.fbx",
             "Modding-Toolkit/core/evil.py"]
    plan = rp.plan_install(names, _harness.ROOT)
    assert [e for e, _d in plan] == [names[0]], plan
    shipped = {"assets/reference_skeletons/dmc5/v.rest.json",
               "assets/reference_skeletons/mhws/MHWilds_Female.rest.json"}
    assert rp.is_pack_file("assets/reference_skeletons/dmc5/v.fbx", shipped)
    assert not rp.is_pack_file("assets/reference_skeletons/mhws/MHWilds_Female.fbx", shipped)
    assert not rp.is_pack_file("assets/reference_skeletons/dmc5/v.rest.json", shipped)
    assert not rp.is_pack_file("assets/reference_skeletons/re4/ada_face.fbx", shipped)
    print("PASS")


if __name__ == "__main__":
    main()
