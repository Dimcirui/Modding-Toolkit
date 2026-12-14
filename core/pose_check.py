"""Pose a rig the way the game's animation would, to see what the animation does to it.

A frame from assets/validation_poses/<name>.json is applied with the engine's rule
(scripts/gen_validation_pose.py): a channel the motion keys takes the motion's
value, local to the bone's parent; every other channel keeps the rig's own rest
value, which is what the exported skeleton file carries.

What comes out of it:

* **posed** -- every bone's posed matrix, for the pose shown in Blender.  A bone
  whose rest orientation differs from the vanilla mesh's turns by the
  difference, and wrong weights stretch; both are judged by eye there.  The
  skeleton files are no reference for orientation: MH Wilds' fbxskel rests in an
  A-pose while the meshes bind in a T-pose.
* **pulled** -- the games whose cutscenes key every body bone's translation to the
  vanilla skeleton file (``no_fakebone``; RE4 csa055 measured): the bones such a
  cutscene moves back to the vanilla place, listed in either mode.  With
  ``cutscene=True`` the rig is also posed at those spacings, the way a rig
  without fakebones looks there; without it the rig keeps its own spacing, the
  pose to judge weights by (some modders ship without fakebones on purpose, or
  as a separate add-on).  With fakebones a bone's local offset below its
  ``_end`` parent already is the vanilla one, so nothing moves.

Everything here is game space (Y up, parent-local), numpy only; the Blender side
is pose_check_ops.
"""

import json
import math
import os
import struct

import numpy as np

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")
POSE_DIR = os.path.join(ASSETS, "validation_poses")

#: game code -> the frames that may fit it (RE9 has one per character; pick_pose).
GAME_POSES = {
    "MHWS": ("mhws",),
    "RE4": ("re4",),
    "RE9": ("re9_ch01", "re9_ch02"),
    "ONI": ("oni",),
}

#: Below these a difference is noise (float rounding, exporter round trips).
PULL_MM = 0.5


def read_skeleton(path):
    """A .fbxskel / .skeleton / .refskel (version 5 and later, one record layout):
    [{name, parent (index, -1 for a root), t, r (x y z w), s}] in file order."""
    with open(path, "rb") as f:
        data = f.read()
    bone_off = struct.unpack_from("<Q", data, 16)[0]
    count = struct.unpack_from("<I", data, 32)[0]
    bones = []
    for i in range(count):
        o = bone_off + i * 64
        name_off, _hash, parent, _idx = struct.unpack_from("<QIhH", data, o)
        r = struct.unpack_from("<4f", data, o + 16)
        t = struct.unpack_from("<3f", data, o + 32)
        s = struct.unpack_from("<3f", data, o + 44)
        name, e = [], name_off
        while True:
            c = struct.unpack_from("<H", data, e)[0]
            e += 2
            if not c:
                break
            name.append(chr(c))
        bones.append({"name": "".join(name), "parent": parent, "t": t, "r": r, "s": s})
    return bones


#: Kinds of frame, in menu order.  "stand" is the frame GAME_POSES names; the
#: others sit beside it as ``<name>_<kind>.json``, where the game's motions
#: hold one: arms raised (shoulders, armpits), crouch (hips, knees, seat),
#: stride (inner thighs).  Picked from the games' own motions by measure
#: (scripts/gen_validation_pose.py --pose).
POSE_KINDS = ("stand", "arms", "crouch", "stride")


def pose_file(name, kind="stand"):
    return name if kind == "stand" else f"{name}_{kind}"


def available_kinds(game_code):
    """The kinds every one of the game's frames has a file for."""
    names = GAME_POSES.get(game_code, ())
    return [k for k in POSE_KINDS if names and all(
        os.path.exists(os.path.join(POSE_DIR, pose_file(n, k) + ".json")) for n in names)]


def load_pose(name):
    with open(os.path.join(POSE_DIR, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def pick_pose(game_code, bone_names, hint="", kind="stand"):
    """The frame of *kind* for *game_code*, or None.

    Where the game has several (RE9: one per character), the one whose id
    (``re9_ch01`` -> ``ch01``) appears in *hint* -- the armature's and its meshes'
    names, which carry the character id (``ch0100_20_00``) -- else the one whose
    skeleton file the rig has the largest share of.  Bone names alone do not tell
    RE9's characters apart: a body rig holds every bone of both skeleton files.
    """
    names = GAME_POSES.get(game_code)
    if not names or kind not in available_kinds(game_code):
        return None
    poses = [load_pose(n) for n in names]
    if len(poses) == 1:
        return load_pose(pose_file(names[0], kind))
    hint = hint.lower()
    named = [p for p in poses if p["game"].split("_", 1)[-1] in hint]
    if len(named) == 1:
        best = named[0]
    else:
        bone_names = set(bone_names)

        def share(p):
            skel = {b["name"] for b in read_skeleton(os.path.join(ASSETS, *p["skeleton"].split("/")))}
            return len(bone_names & skel) / max(1, len(skel))
        best = max(poses, key=share)
    return load_pose(pose_file(best["game"], kind))


def vanilla_locals(pose):
    """{name: (parent name or None, t, r)} of the frame's vanilla skeleton file."""
    bones = read_skeleton(os.path.join(ASSETS, *pose["skeleton"].split("/")))
    return {b["name"]: (bones[b["parent"]]["name"] if b["parent"] >= 0 else None,
                        np.array(b["t"], float), np.array(b["r"], float)) for b in bones}


# -- matrices ---------------------------------------------------------------------

def quat_matrix(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def matrix_quat(m):
    """Rotation part of a 3x3 (orthonormal) as x y z w."""
    tr = m[0, 0] + m[1, 1] + m[2, 2]
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        q = ((m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, 0.25 * s)
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1.0 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = (0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s, (m[2, 1] - m[1, 2]) / s)
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1.0 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = ((m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s, (m[0, 2] - m[2, 0]) / s)
    else:
        s = math.sqrt(1.0 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = ((m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s, (m[1, 0] - m[0, 1]) / s)
    q = np.array(q)
    return q / np.linalg.norm(q)


def compose(t, r, s):
    m = np.eye(4)
    m[:3, :3] = quat_matrix(r) * np.asarray(s, float)
    m[:3, 3] = t
    return m


def decompose(m):
    s = np.linalg.norm(m[:3, :3], axis=0)
    return m[:3, 3].copy(), matrix_quat(m[:3, :3] / s), s


def quat_angle(a, b):
    """Degrees between two rotations."""
    d = min(1.0, abs(float(np.dot(a, b))))
    return math.degrees(2 * math.acos(d))


# -- the pose ---------------------------------------------------------------------

def hierarchy_order(parents):
    """Bone names, every parent before its children."""
    order, done = [], set()

    def visit(n):
        if n in done:
            return
        p = parents.get(n)
        if p is not None and p in parents:
            visit(p)
        done.add(n)
        order.append(n)
    for n in parents:
        visit(n)
    return order


def has_cutscene_spacing(game_code):
    """Whether any of the game's frames carries the cutscene rule (``no_fakebone``)."""
    return any(load_pose(n).get("no_fakebone") == "skeleton" for n in GAME_POSES.get(game_code, ()))


def evaluate(parents, rest_world, pose, vanilla=None, cutscene=False, joints=None):
    """Pose the rig.

    *parents*     {bone: parent bone or None}
    *rest_world*  {bone: 4x4 rest matrix in game model space}
    *pose*        a validation pose (load_pose)
    *vanilla*     vanilla_locals(pose); needed for ``no_fakebone``
    *cutscene*    pose at the vanilla spacing where the frame has ``no_fakebone``
    *joints*      {bone: posed 4x4} of another rig of the same character: those
                  bones take it as is.  The game runs one set of joints for all
                  the parts and each part mesh skins against its own bind pose,
                  so two part files that disagree on a bone's rest still follow
                  one joint

    Returns {"posed": {bone: 4x4}, "pulled": [(bone, mm)]}, largest first.
    """
    keyed = pose["bones"]
    pull = pose.get("no_fakebone") == "skeleton" and vanilla is not None
    posed, pulled = {}, []
    for name in hierarchy_order(parents):
        parent = parents[name]
        if joints is not None and name in joints:
            posed[name] = joints[name]
            continue
        rest = rest_world[name]
        local = rest if parent is None else np.linalg.inv(rest_world[parent]) @ rest
        t, r, s = decompose(local)
        ch = keyed.get(name, {})
        van = vanilla.get(name) if vanilla else None
        if "t" in ch:
            t = np.array(ch["t"], float)
        elif pull and van is not None and parent is not None:
            moved = float(np.linalg.norm(van[1] - t)) * 1000
            if moved > PULL_MM:
                pulled.append((name, moved))
            if cutscene:
                t = van[1]
        if "r" in ch:
            r = np.array(ch["r"], float)
        if "s" in ch:
            s = np.array(ch["s"], float)
        m = compose(t, r, s)
        posed[name] = m if parent is None else posed[parent] @ m
    if joints is None:
        _centre(posed, rest_world, _file_root(vanilla))
    pulled.sort(key=lambda x: -x[1])
    return {"posed": posed, "pulled": pulled}


def _file_root(vanilla):
    """The skeleton file's root bone (where a motion's travel goes), or "root"."""
    if vanilla:
        tops = [n for n, v in vanilla.items() if v[0] is None]
        if tops:
            return tops[0]
    return "root"


def _centre(posed, rest_world, root):
    """Put the root back where it rests, carrying the rig with it.

    The skeleton file's root bone holds the motion's travel (root motion): a
    stride or a turn frame moves and turns it, and a rig posed with that walks
    away from its mesh.  A rig without that bone (a part mesh's own armature)
    never takes the travel, so it is left as it is."""
    if root not in posed or root not in rest_world:
        return
    fix = rest_world[root] @ np.linalg.inv(posed[root])
    if np.allclose(fix, np.eye(4), atol=1e-9):
        return
    for n in posed:
        posed[n] = fix @ posed[n]
