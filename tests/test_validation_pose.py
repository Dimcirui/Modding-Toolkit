"""assets/validation_poses/*.json: a game's standing frame, posed on that game's own skeleton file.

skeleton.5, refskel.8 and fbxskel.7 share one bone record layout (RE Mesh Editor reads them alike).

A frame holds the channels the motion keys; "base" (games where an unkeyed channel comes from the
motion) holds the motion's bone list for the rest. Posed on its vanilla skeleton, each character
must stand: hands down, feet on the ground.
"""

import json
import math
import os
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSES = os.path.join(ROOT, "assets", "validation_poses")


def read_fbxskel7(path):
    data = open(path, "rb").read()
    bone_off = struct.unpack_from("<Q", data, 16)[0]
    count = struct.unpack_from("<H", data, 32)[0]
    bones = []
    for i in range(count):
        o = bone_off + i * 64
        name_off, _h, parent, _id = struct.unpack_from("<QIhH", data, o)
        q = struct.unpack_from("<4f", data, o + 16)
        t = struct.unpack_from("<3f", data, o + 32)
        s = struct.unpack_from("<3f", data, o + 44)
        name, e = "", name_off
        while True:
            c = struct.unpack_from("<H", data, e)[0]
            e += 2
            if not c:
                break
            name += chr(c)
        bones.append({"name": name, "parent": parent, "r": q, "t": t, "s": s})
    return bones


def rotate(q, v):
    x, y, z, w = q
    u = (x, y, z)
    c1 = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    c2 = (u[1] * c1[2] - u[2] * c1[1], u[2] * c1[0] - u[0] * c1[2], u[0] * c1[1] - u[1] * c1[0])
    return tuple(v[i] + 2 * (w * c1[i] + c2[i]) for i in range(3))


def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz)


def world_positions(skel, channels):
    """Bone world positions; scale is left out (the hunter's frame scales only toes and weapons)."""
    pos, rot = {}, {}
    for b in skel:
        c = channels.get(b["name"], {})
        t, r = c.get("t", b["t"]), c.get("r", b["r"])
        if b["parent"] < 0:
            pos[b["name"]], rot[b["name"]] = tuple(t), tuple(r)
            continue
        p = skel[b["parent"]]["name"]
        off = rotate(rot[p], t)
        pos[b["name"]] = tuple(pos[p][i] + off[i] for i in range(3))
        rot[b["name"]] = qmul(rot[p], r)
    return pos


#: per file: the bones to stand by (hands, shoulders, toes, head)
CASES = {
    "mhws": (("L_Hand", "R_Hand"), ("L_Shoulder", "R_Shoulder"), ("L_Toe", "R_Toe"), "Head"),
    "re4": (("L_Hand", "R_Hand"), ("L_Shoulder", "R_Shoulder"), ("L_Toe", "R_Toe"), "Head"),
    "re9_ch01": (("L_Arm_Hand", "R_Arm_Hand"), ("L_Arm_Clavicle", "R_Arm_Clavicle"), ("L_Leg_Toes", "R_Leg_Toes"), "Head_0"),
    "re9_ch02": (("L_Arm_Hand", "R_Arm_Hand"), ("L_Arm_Clavicle", "R_Arm_Clavicle"), ("L_Leg_Toes", "R_Leg_Toes"), "Head_0"),
    "oni": (("L_Hand", "R_Hand"), ("L_Shoulder", "R_Shoulder"), ("L_Toe", "R_Toe"), "Head"),
}
IK_LIKE = ("_IK", "_Target", "Lookat", "Control")


def check(game, kind="stand"):
    stem = game if kind == "stand" else f"{game}_{kind}"
    pose = json.load(open(os.path.join(POSES, stem + ".json"), encoding="utf-8"))
    assert pose["game"] == game and pose["untracked"] in ("skeleton", "motion")
    assert pose.get("pose", "stand") == kind, stem
    assert ("base" in pose) == (pose["untracked"] == "motion")
    # games whose cutscenes key body translations to the skeleton file (checked without fakebones there)
    assert pose.get("no_fakebone") == (None if game == "mhws" else "skeleton"), game
    for block in ("bones", "base"):
        for name, c in pose.get(block, {}).items():
            assert c and set(c) <= {"t", "r", "s"}, name
            if "r" in c:
                assert abs(math.sqrt(sum(x * x for x in c["r"])) - 1) < 1e-5, name
            if block == "base":
                assert not set(c) & set(pose["bones"].get(name, {})), name   # base fills only unkeyed channels
    skel = read_fbxskel7(os.path.join(ROOT, "assets", *pose["skeleton"].split("/")))
    names = {b["name"] for b in skel}
    lacking = set(pose["bones"]) - names
    assert all(any(w in n for w in IK_LIKE) for n in lacking), lacking

    by_name = {b["name"]: b for b in skel}
    for name, c in pose.get("base", {}).items():               # the motion's bone list is the vanilla skeleton
        if "t" in c and name in by_name:
            assert math.dist(c["t"], by_name[name]["t"]) < 1e-3, (game, name)

    if kind != "stand":
        return
    hands, shoulders, toes, head = CASES[game]
    rest, posed = world_positions(skel, {}), world_positions(skel, pose["bones"])
    for hand, shoulder, toe in zip(hands, shoulders, toes):
        assert posed[hand][1] < rest[hand][1] - 0.1, (game, hand)                 # arms come down
        assert posed[hand][1] < posed[shoulder][1] - 0.4, (game, hand)
        assert posed[toe][1] < 0.045, (game, toe)                                 # feet on the ground
    assert posed[head][1] > 1.45, game


KINDS = ("arms", "crouch", "stride")


def _split(stem):
    for k in KINDS:
        if stem.endswith("_" + k):
            return stem[:-len(k) - 1], k
    return stem, "stand"


def test_all():
    files = [_split(f[:-5]) for f in os.listdir(POSES) if f.endswith(".json")]
    assert set(CASES) == {g for g, k in files if k == "stand"}
    assert {g for g, _k in files} == set(CASES), files      # no extra frame without a standing one
    for game, kind in files:
        check(game, kind)
    mhws = json.load(open(os.path.join(POSES, "mhws.json"), encoding="utf-8"))["bones"]
    # the hunter's body moves on COG; Hip and below are rotation only
    assert "t" in mhws["COG"] and "t" not in mhws["Hip"] and "t" not in mhws["L_Thigh"]


def test_kinds_pose_what_they_say():
    """Posed the way the tool poses (root put back, core/pose_check.py), each extra
    frame does what its kind says: arms up to the shoulders, a crouch with the
    feet down, a stride with the thighs apart."""
    import importlib.util
    import numpy as np
    sp = importlib.util.spec_from_file_location("pose_check", os.path.join(ROOT, "core", "pose_check.py"))
    pc = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(pc)
    side = {"mhws": ("L_UpperArm", "L_Hand", "L_Thigh", "L_Knee", "L_Toe"),
            "re4": ("L_UpperArm", "L_Hand", "L_Thigh", "L_Shin", "L_Toe"),
            "re9_ch01": ("L_Arm_Upper", "L_Arm_Hand", "L_Leg_Upper", "L_Leg_Lower", "L_Leg_Toes"),
            "re9_ch02": ("L_Arm_Upper", "L_Arm_Hand", "L_Leg_Upper", "L_Leg_Lower", "L_Leg_Toes"),
            "oni": ("L_UpperArm", "L_Hand", "L_Thigh", "L_Knee", "L_Toe")}
    for f in sorted(os.listdir(POSES)):
        game, kind = _split(f[:-5])
        if kind == "stand":
            continue
        pose = pc.load_pose(f[:-5])
        bones = pc.read_skeleton(os.path.join(ROOT, "assets", *pose["skeleton"].split("/")))
        parents = {b["name"]: (bones[b["parent"]]["name"] if b["parent"] >= 0 else None) for b in bones}
        world = {}
        for b in bones:
            m = pc.compose(np.array(b["t"]), np.array(b["r"]), (1, 1, 1))
            world[b["name"]] = m if parents[b["name"]] is None else world[parents[b["name"]]] @ m
        posed = pc.evaluate(parents, world, pose, pc.vanilla_locals(pose))["posed"]
        y = lambda n, m=posed: m[n][1, 3]
        arm, hand, thigh, knee, toe = side[game]
        mirror = lambda n: "R" + n[1:]
        if kind == "arms":
            for a, h in ((arm, hand), (mirror(arm), mirror(hand))):
                assert y(h) > y(a) - 0.25, (f, h)        # hanging is ~0.65 below
        elif kind == "crouch":
            hip = "Hip"
            assert y(hip) < 0.65 * y(hip, world), f
            assert min(y(toe), y(mirror(toe))) < 0.1, f
        else:
            a = posed[knee][:3, 3] - posed[thigh][:3, 3]
            b = posed[mirror(knee)][:3, 3] - posed[mirror(thigh)][:3, 3]
            assert math.degrees(math.acos(a @ b / np.linalg.norm(a) / np.linalg.norm(b))) > 55, f


if __name__ == "__main__":
    test_all()
    test_kinds_pose_what_they_say()
    print("PASS")
