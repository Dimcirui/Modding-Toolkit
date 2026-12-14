"""Write assets/presets/physics/body_colliders.json: RE Chain Editor's full body CLSP, rig-free.

    python scripts/gen_body_colliders.py <full_body.clsp.3>

The CLSP (RE-Chain-Editor-DimFork Presets/ClspPresets/full_body.clsp.3) holds each capsule's
two ends as offsets in its joints' frames on the MH Wilds player skeleton.  Placed on that
skeleton (assets/mhws/bonesystem, game space: Y up, X across, +Z forward), each end is
written from the shape's start bone, in a frame along an anchor segment.  A capsule between
two bones keeps its ends' place along that segment as a share of its length, so they stay
on the joints; everything else -- off the segment, along it for a one-bone shape, and the
radius -- is in metres, scaled on the target by the ratio of its hip-to-neck length to the
Wilds skeleton's ("torso").  A short anime neck then keeps a full-sized shoulder capsule.
core/collider_fit.preset_shape rebuilds the shapes on any rig.

Anchors: a two-bone capsule its own two bones; the torso and head shapes the hip-to-neck
segment, for its direction only.  The second axis is across the body (X) for the torso and
legs and forward (Z) for the arms, which lie along X in a T-pose and at 45 degrees in an
A-pose.
"""

import json
import os
import struct
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import importlib.util  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


pc = _load("pose_check", "core/pose_check.py")
SKELETON = "mhws/bonesystem/ch03_000_9000.fbxskel.7"
OUT = os.path.join(ROOT, "assets", "presets", "physics", "body_colliders.json")

#: CLSP entry: 8 uints (shape, joint hash, pair hash, ?, bit flags 0/1, ?, ?), 9 floats, 44 bytes
ENTRY = 112


def read_clsp(path):
    data = open(path, "rb").read()
    magic, count, off = struct.unpack_from("<IIQ", data, 0)
    assert magic == 1347636291, "not a CLSP"
    out = []
    for i in range(count):
        o = off + i * ENTRY
        shape, _j, _p, _u, bit0, _b1, _u9, _u10 = struct.unpack_from("<IIIIiiII", data, o)
        f = struct.unpack_from("<9f", data, o + 32)
        out.append({"shape": shape, "bit": bit0, "p0": f[0:3], "r0": f[3], "p1": f[4:7],
                    "r1": f[7], "r": f[8]})
    return out


#: template start bone -> anchor segment, for the shapes that do not span their own two bones
TORSO = ("Hip_HJ_00", "Neck_0")


def anchor(start, end):
    if start == end:                       # hip, spine and head shapes
        return TORSO
    return start, end


def ref_axis(start):
    return "z" if any(k in start for k in ("Arm", "Forearm", "Hand", "Neck_0")) else "x"


def frame(a, b, ref):
    u = b - a
    length = float(np.linalg.norm(u))
    u = u / length
    r = np.array([1.0, 0.0, 0.0]) if ref == "x" else np.array([0.0, 0.0, 1.0])
    v = r - (r @ u) * u
    v /= np.linalg.norm(v)
    return u, v, np.cross(u, v), length


def main():
    entries = read_clsp(sys.argv[1])
    cf = _load("collider_fit", "core/collider_fit.py")
    bones = pc.read_skeleton(os.path.join(ROOT, "assets", *SKELETON.split("/")))
    parents = {b["name"]: (bones[b["parent"]]["name"] if b["parent"] >= 0 else None) for b in bones}
    world = {}
    for b in bones:
        m = pc.compose(np.array(b["t"]), np.array(b["r"]), (1, 1, 1))
        world[b["name"]] = m if parents[b["name"]] is None else world[parents[b["name"]]] @ m
    by_bit = {e["bit"]: e for e in entries}
    shapes = []
    for start, end, bit in cf.BODY_TEMPLATE:
        e = by_bit[bit]
        assert e["shape"] == 1, (bit, "only capsules are expected")
        p0 = (world[start] @ np.array([*e["p0"], 1.0]))[:3]
        p1 = (world[end] @ np.array([*e["p1"], 1.0]))[:3]
        a_name, b_name = anchor(start, end)
        ref = ref_axis(start)
        u, v, w, length = frame(world[a_name][:3, 3], world[b_name][:3, 3], ref)
        span = start != end
        origin = world[start][:3, 3]

        def rel(p):
            x = (p - origin) @ np.stack([u, v, w]).T
            if span:
                x[0] /= length
            return [round(float(c), 5) for c in x]
        shapes.append({"start": start, "end": end, "bit": bit, "anchor": [a_name, b_name], "ref": ref,
                       "span": span, "p0": rel(p0), "p1": rel(p1), "r": round(e["r"], 5)})
    torso = float(np.linalg.norm(world[TORSO[1]][:3, 3] - world[TORSO[0]][:3, 3]))
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write('{\n  "source": "RE-Chain-Editor-DimFork Presets/ClspPresets/full_body.clsp.3 on ' + SKELETON + '",\n')
        f.write('  "frame": "ends from the start bone: along the anchor segment (a share of it where span), then the reference axis made square to it, then their cross product; metres otherwise, as is r",\n')
        f.write(f'  "torso": {round(torso, 5)},\n')
        f.write('  "shapes": [\n')
        for i, s in enumerate(shapes):
            f.write("    " + json.dumps(s) + ("," if i < len(shapes) - 1 else "") + "\n")
        f.write("  ]\n}\n")
    print(OUT, len(shapes))


if __name__ == "__main__":
    main()
