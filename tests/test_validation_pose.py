"""assets/validation_poses/*.json: a game's standing frame, posed on that game's own skeleton file.

The frame holds only the channels the motion keys; every other channel comes from the skeleton
file, as in the engine. Posed that way the vanilla hunter must stand: hands down, feet on the ground.
"""

import json
import math
import os
import struct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSES = os.path.join(ROOT, "assets", "validation_poses")
IK_TARGETS = {"R_Leg_IK", "L_Leg_IK", "R_Hand_IK", "L_Hand_IK"}    # in the motion, not in the fbxskel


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


def test_mhws():
    pose = json.load(open(os.path.join(POSES, "mhws.json"), encoding="utf-8"))
    bones = pose["bones"]
    for name, c in bones.items():
        assert set(c) <= {"t", "r", "s"}, name
        if "r" in c:
            assert abs(math.sqrt(sum(x * x for x in c["r"])) - 1) < 1e-5, name
    skel = read_fbxskel7(os.path.join(ROOT, "assets", "mhws", "bonesystem", "ch03_000_9000.fbxskel.7"))
    names = {b["name"] for b in skel}
    assert set(bones) - names == IK_TARGETS, set(bones) - names
    # the body moves on COG; Hip and below are rotation only
    assert "t" in bones["COG"] and "t" not in bones["Hip"] and "t" not in bones["L_Thigh"]

    rest, posed = world_positions(skel, {}), world_positions(skel, bones)
    for side in ("L", "R"):
        assert rest[side + "_Hand"][1] > 1.0 and posed[side + "_Hand"][1] < 0.95      # T-pose -> hands down
        assert posed[side + "_Toe"][1] < 0.03                                          # foot on the ground
        assert posed[side + "_Hand"][1] < posed[side + "_Shoulder"][1] - 0.4
    assert posed["Head"][1] > 1.5


if __name__ == "__main__":
    test_mhws()
    print("PASS")
