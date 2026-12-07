"""Generate an RE Engine game's skeleton from its spec (phase 5 step 3c).

    build_skeleton(code, ref_file=None, proportions=None) -> Built

The result is the game's skeleton in the port's REE T-pose: every bone of the
structure file's ``parents`` (spec parts, the extra bones the census keeps, and
their ancestors), each with its parent, world head position and world rotation.

Where the numbers come from (docs/phase5-design.md, 3c):

- **Anchors** -- the pelvis, the head, the limb and finger parts (by spec part, the
  same meaning in every game), the palm (the first joint of a four-joint finger
  chain), and the spine / neck joints when the game's chain has the generic
  skeleton's joint count.  Their positions are the *proportions*: generic joint
  name -> position, e.g. a source model's mapped parts after its T-pose.  Joints
  the caller leaves out come from the generic skeleton (generic.json) scaled by
  height.
- **Every other bone** (root, COG, the joints a game adds inside a chain such as
  MHWS's Knee / Instep, twist bones, extras) -- where the target game's reference
  character holds it in T-pose, relative to the anchor segment it belongs to: its
  fraction t along A -> B plus the perpendicular offset, turned and scaled with the
  segment.  Proportions taken from that same reference rebuild it exactly.
- **Orientation** -- the reference character's T-pose world rotation, always: a
  motion-driven bone's frame has to match the game's (roadmap "朝向例外").

A bone the chosen reference lacks is placed from another of the game's references
that has it; a twist part no reference has (MHWS's UpperArmTwist_HJ_00, from the
game's fbxskel) sits at its structure ``t`` with its segment's rotation.

No Blender import: works on plain lists, so it runs in the offline tests.
"""

import json
import math
import os
from dataclasses import dataclass

from . import skeleton_spec

#: the reference character used when the caller names none
DEFAULT_REFERENCE = {"RE4": "leon.fbx", "RE9": "leon.fbx"}

GROUND = "__ground__"

#: a segment shorter than this is skipped for the next joint along (metres)
MIN_SEGMENT = 0.01

FINGERS = ("thumb", "index", "middle", "ring", "pinky")
_LIMB_PARTS = (("clavicle", "upperarm", "forearm", "hand"), ("thigh", "shin", "foot", "toe"))


@dataclass(frozen=True)
class BuiltBone:
    name: str
    parent: str
    head: tuple
    rotation: tuple          # rows of the world 3x3
    source: str              # reference file it was placed from, or "twist_t"


@dataclass(frozen=True)
class Built:
    code: str
    reference: str
    bones: tuple             # BuiltBone, parents before children
    anchors: object          # bone -> generic joint it took its position from


_TPOSE = {}


def tpose_table(code):
    """``{reference file: {bone: [head, rotation rows]}}`` (assets/skeleton_specs/
    <code lower>_tpose.json), ``{}`` when the game has none."""
    if code not in _TPOSE:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "assets", "skeleton_specs", code.lower() + "_tpose.json")
        data = {}
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                data = json.load(f).get("references", {})
        _TPOSE[code] = data
    return _TPOSE[code]


# ── small vector helpers ────────────────────────────────────────────────────────

def _sub(a, b):
    return [a[i] - b[i] for i in range(3)]


def _add(a, b):
    return [a[i] + b[i] for i in range(3)]


def _mul(a, s):
    return [x * s for x in a]


def _dot(a, b):
    return sum(a[i] * b[i] for i in range(3))


def _len(a):
    return math.sqrt(_dot(a, a))


def _rotation(u, v):
    """3x3 rows turning direction u onto direction v by the shortest arc."""
    u, v = _mul(u, 1 / _len(u)), _mul(v, 1 / _len(v))
    c = _dot(u, v)
    k = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    s = _len(k)
    if s < 1e-12:
        if c > 0:
            return [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        # opposite: half turn about any axis perpendicular to u
        a = [1, 0, 0] if abs(u[0]) < 0.9 else [0, 1, 0]
        k = [u[1] * a[2] - u[2] * a[1], u[2] * a[0] - u[0] * a[2], u[0] * a[1] - u[1] * a[0]]
        k, s, c = _mul(k, 1 / _len(k)), 0.0, -1.0
    else:
        k = _mul(k, 1 / s)
    K = [[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]]
    KK = [[sum(K[i][m] * K[m][j] for m in range(3)) for j in range(3)] for i in range(3)]
    return [[(1 if i == j else 0) + s * K[i][j] + (1 - c) * KK[i][j] for j in range(3)]
            for i in range(3)]


def _apply(R, v):
    return [_dot(R[i], v) for i in range(3)]


# ── anchors ─────────────────────────────────────────────────────────────────────

def anchors(code):
    """``{target bone: generic joint}`` for *code*: the bones whose position comes
    from the proportions."""
    spec = skeleton_spec.get(code)
    st = skeleton_spec.structure(code)
    g = skeleton_spec.generic()
    b, ch, gch = spec.bones, st["chains"], g["chains"]
    out = {b["pelvis"]: "pelvis", b["head"]: "head"}
    for key in ("spine", "neck"):
        if len(ch[key]) == len(gch[key]):
            out.update(zip(ch[key], gch[key]))
    for s in ("L", "R"):
        for parts in _LIMB_PARTS:
            for p in parts:
                if f"{p}_{s}" in b:
                    out[b[f"{p}_{s}"]] = f"{p}_{s}"
        for f in FINGERS:
            for i in range(1, 4):
                if f"{f}_{i:02d}_{s}" in b:
                    out[b[f"{f}_{i:02d}_{s}"]] = f"{f}_{i:02d}_{s}"
            if len(ch[f"{f}_{s}"]) == 4 and f"palm_{s}" in g["joints"]:
                out[ch[f"{f}_{s}"][0]] = f"palm_{s}"
    return out


def _generic_next(g):
    """generic joint -> the joint its segment runs to, along the generic chains."""
    nxt = {}
    order = g["chains"]["spine"] + g["chains"]["neck"] + ["head", "head_top"]
    for a, b in zip(order, order[1:]):
        nxt[a] = b
    # the pelvis (and what hangs above or beside it: root, COG, hip helpers) is
    # placed against the whole torso, not the 0.2 mm Hip -> Spine_0 gap of RE4
    nxt["pelvis"] = "head"
    nxt[GROUND] = "pelvis"
    for s in ("L", "R"):
        for key in ("arm_" + s, "leg_" + s) + tuple(f"{f}_{s}" for f in FINGERS):
            c = g["chains"][key]
            for a, b in zip(c, c[1:]):
                nxt.setdefault(a, b)
        nxt[f"hand_{s}"] = f"middle_01_{s}"
    return nxt


def _segment(joint, positions, nxt, prev):
    """(origin, direction) of *joint*'s segment among the anchored joints present in
    *positions*: to the next anchored joint, or -- at a chain's end -- continuing
    the last segment past it."""
    n = nxt.get(joint)
    while n and (n not in positions or _len(_sub(positions[n], positions[joint])) < MIN_SEGMENT):
        n = nxt.get(n)
    if n:
        return positions[joint], _sub(positions[n], positions[joint])
    p = prev.get(joint)
    while p and p not in positions:
        p = prev.get(p)
    if p is None:
        raise ValueError(f"no segment for {joint}")
    return positions[joint], _sub(positions[joint], positions[p])


def reference_proportions(code, ref_file):
    """The generic joints' positions in reference *ref_file* of *code*: what a
    source model's mapped parts would give, for rebuilding a reference from its
    own proportions."""
    table = tpose_table(code)[ref_file]
    return {gj: table[bone][0] for bone, gj in anchors(code).items() if bone in table}


def _proportions(proportions):
    """Every generic joint: the caller's, the rest from generic.json scaled by height."""
    g = skeleton_spec.generic()
    joints = g["joints"]
    if not proportions:
        return {k: list(v) for k, v in joints.items()}
    scale = 1.0
    if "head_top" in proportions:
        scale = proportions["head_top"][2] / g["height"]
    elif "pelvis" in proportions:
        scale = proportions["pelvis"][2] / joints["pelvis"][2]
    out = {k: _mul(v, scale) for k, v in joints.items()}
    out.update({k: list(v) for k, v in proportions.items()})
    return out


def build_skeleton(code, ref_file=None, proportions=None):
    """*code*'s skeleton in T-pose: see the module docstring.  *ref_file* names the
    reference character (default :data:`DEFAULT_REFERENCE`, else the game's first);
    *proportions* maps generic joint names to positions (default: generic.json)."""
    table = tpose_table(code)
    if not table:
        raise ValueError(f"{code}: no T-pose table")
    refs = sorted(table)
    ref_file = ref_file or DEFAULT_REFERENCE.get(code) or refs[0]
    order = [ref_file] + [f for f in refs if f != ref_file]
    st = skeleton_spec.structure(code)
    parents = st["parents"]
    g = skeleton_spec.generic()
    nxt = _generic_next(g)
    prev = {b: a for a, b in nxt.items() if a != "pelvis"}
    anc = anchors(code)
    gen_of = {gj: bone for bone, gj in anc.items()}
    P = _proportions(proportions)
    placed_pos = {gj: P[gj] for gj in anc.values()}     # anchored joints, generated

    def anchor_joint(bone):
        """the generic joint of *bone*'s segment: its nearest anchored ancestor, or
        -- above the pelvis: root, COG, what hangs from them -- the ground."""
        n = bone
        while n:
            if n in anc:
                return anc[n]
            n = parents.get(n)
        return GROUND

    def with_ground(pos):
        # the ground under the pelvis, at the toes' height: bones above the pelvis
        # sit on the segment from it up to the pelvis, so the root stays on the
        # floor and COG with the hips whatever the legs' length
        toes = [pos[k][2] for k in ("toe_L", "toe_R") if k in pos]
        pos[GROUND] = [pos["pelvis"][0], pos["pelvis"][1], min(toes)]
        return pos
    placed_pos = with_ground(placed_pos)

    out = []
    for bone in parents:
        par = parents[bone]
        src = next((f for f in order if bone in table[f]), None)
        if bone in anc:
            gj = anc[bone]
            head = P[gj]
            rot = table[src][bone][1] if src else None
        elif src:
            ref = table[src]
            ref_pos = with_ground({gj: ref[b][0] for gj, b in gen_of.items() if b in ref})
            gj = anchor_joint(bone)
            o_ref, d_ref = _segment(gj, ref_pos, nxt, prev)
            o_new, d_new = _segment(gj, placed_pos, nxt, prev)
            r = _sub(ref[bone][0], o_ref)
            t = _dot(r, d_ref) / _dot(d_ref, d_ref)
            perp = _sub(r, _mul(d_ref, t))
            perp = _mul(_apply(_rotation(d_ref, d_new), perp), _len(d_new) / _len(d_ref))
            head = _add(_add(o_new, _mul(d_new, t)), perp)
            rot = ref[bone][1]
        else:
            tw = next((v for v in st.get("twists", {}).values() if v["bone"] == bone), None)
            if tw is None:
                raise ValueError(f"{code}: {bone} has no T-pose data and is no twist part")
            a, b = (P[anc[x]] for x in tw["segment"])
            t = sum(tw["t"].values()) / len(tw["t"])
            head = _add(a, _mul(_sub(b, a), t))
            seg_src = next(f for f in order if tw["segment"][0] in table[f])
            rot = table[seg_src][tw["segment"][0]][1]
            src = "twist_t"
        out.append(BuiltBone(bone, par, tuple(head), tuple(tuple(r) for r in rot), src))
    return Built(code, ref_file, tuple(out), anc)


def clear_cache():
    _TPOSE.clear()
