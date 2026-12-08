"""Leg/foot placement of 优化荒野骨架 (games/mhws/operators.py, MHWS_OT_OptimizeSkeleton).

The operator module imports half the addon, so the pure helpers (``_OPT_*``
constants and ``_opt_*`` functions) are lifted out with ``ast`` and executed
against a small Vector / EditBone stand-in.  The real operator is exercised in
Blender by tests/blender_optimize_skeleton.py.

    python tests/test_optimize_skeleton.py
"""

import ast
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OPS = os.path.join(ROOT, "games", "mhws", "operators.py")
REF = os.path.join(ROOT, "assets", "reference_skeletons", "mhws", "MHWilds_Female.bones.json")


class Vector:
    __slots__ = ("x", "y", "z")

    def __init__(self, v=(0.0, 0.0, 0.0)):
        self.x, self.y, self.z = (float(c) for c in v)

    def __iter__(self):
        return iter((self.x, self.y, self.z))

    def __add__(self, o):
        return Vector((self.x + o.x, self.y + o.y, self.z + o.z))

    def __sub__(self, o):
        return Vector((self.x - o.x, self.y - o.y, self.z - o.z))

    def __neg__(self):
        return Vector((-self.x, -self.y, -self.z))

    def __mul__(self, k):
        return Vector((self.x * k, self.y * k, self.z * k))

    __rmul__ = __mul__

    def __truediv__(self, k):
        return Vector((self.x / k, self.y / k, self.z / k))

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

    def cross(self, o):
        return Vector((self.y * o.z - self.z * o.y,
                       self.z * o.x - self.x * o.z,
                       self.x * o.y - self.y * o.x))

    @property
    def length(self):
        return math.sqrt(self.dot(self))

    def normalized(self):
        return self / self.length

    def copy(self):
        return Vector(self)


class EditBone:
    def __init__(self, name, head, tail):
        self.name = name
        self._head, self._tail = Vector(head), Vector(tail)
        self.parent = None
        self.children = []

    # Blender copies on assignment; mutating .head.z writes through.
    head = property(lambda s: s._head, lambda s, v: setattr(s, "_head", Vector(v)))
    tail = property(lambda s: s._tail, lambda s, v: setattr(s, "_tail", Vector(v)))

    @property
    def children_recursive(self):
        out = []
        for c in self.children:
            out.append(c)
            out.extend(c.children_recursive)
        return out


class EditBones(dict):
    def get(self, name, default=None):
        return dict.get(self, name, default)


def load_helpers():
    tree = ast.parse(open(OPS, encoding="utf-8").read())
    keep = []
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id.startswith("_OPT_") for t in node.targets):
            keep.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name.startswith("_opt_"):
            keep.append(node)
    ns = {"Vector": Vector}
    exec(compile(ast.Module(body=keep, type_ignores=[]), OPS, "exec"), ns)
    return ns


H = load_helpers()


def build(heads):
    """heads: list of (name, parent, head).  Tail = head + 5 cm up (only heads matter here)."""
    bones = EditBones()
    for name, parent, head in heads:
        b = EditBone(name, head, (head[0], head[1], head[2] + 0.05))
        bones[name] = b
    for name, parent, _ in heads:
        if parent and parent in bones:
            bones[name].parent = bones[parent]
            bones[parent].children.append(bones[name])
    return bones


def reference_bones():
    data = json.load(open(REF, encoding="utf-8"))
    return build([tuple(b) for b in data["bones"]])


def snapshot(bones):
    return {n: (tuple(b.head), tuple(b.tail)) for n, b in bones.items()}


def max_diff(a, b):
    return max(abs(p - q) for n in a for va, vb in zip(a[n], b[n]) for p, q in zip(va, vb))


def run_legs(bones):
    H["_opt_place_feet"](bones)
    return None, H["_opt_place_knees"](bones)


def forward_offset(bones, side, name):
    origin, lateral = H["_opt_leg_lateral_axis"](bones, side)
    line = bones[f"{side}_Foot"].head - origin
    fwd = lateral.cross(line).normalized()
    if fwd.y > 0:
        fwd = -fwd
    rel = bones[f"{side}_{name}"].head - origin
    return rel.dot(fwd), rel.dot(lateral)


# ── tests ─────────────────────────────────────────────────────────────────────

def test_reference_skeleton_unchanged():
    bones = reference_bones()
    before = snapshot(bones)
    _, clamped = run_legs(bones)
    after = snapshot(bones)
    assert clamped == {}, clamped
    for side in "LR":
        for name in ("Instep", "Toe"):
            z = bones[f"{side}_{name}"].head.z
            assert abs(z - 0.028) < 1e-9, (side, name, z)
        for name in ("Knee", "Shin"):
            d = max(abs(p - q) for p, q in zip(before[f"{side}_{name}"][0], after[f"{side}_{name}"][0]))
            assert d < 1e-5, (side, name, d)
    # Vanilla Instep/Toe sit at 0.028076; only the 0.08 mm rounding moves.
    moved = max(abs(before[f"{s}_{n}"][0][2] - after[f"{s}_{n}"][0][2])
                for s in "LR" for n in ("Instep", "Toe"))
    assert moved < 1e-4, moved
    run_legs(bones)
    assert max_diff(after, snapshot(bones)) < 1e-6
    print("  reference: Instep/Toe 0.028, knees unchanged, idempotent")


def synthetic_bones(knee_forward):
    """Left leg with the knee `knee_forward` m ahead of the Thigh→Foot line, 2 cm outward.
    Right leg mirrored but with the knee 5 mm behind the line."""
    heads = [("Hip", None, (0, 0, 0.95))]
    for side, sx, kf in (("L", 1.0, knee_forward), ("R", -1.0, -0.005)):
        heads += [
            (f"{side}_Thigh", "Hip", (0.10 * sx, 0.0, 0.91)),
            (f"{side}_Knee", f"{side}_Thigh", (0.14 * sx, -kf, 0.50)),
            (f"{side}_Shin", f"{side}_Knee", (0.14 * sx, -kf, 0.50)),
            (f"{side}_Foot", f"{side}_Shin", (0.11 * sx, 0.0, 0.09)),
            (f"{side}_Instep", f"{side}_Foot", (0.11 * sx, -0.03, 0.06)),
            (f"{side}_Toe", f"{side}_Instep", (0.11 * sx, -0.05, 0.073)),
            (f"{side}_Toe_HJ_00", f"{side}_Toe", (0.11 * sx, -0.06, 0.073)),
        ]
    return build(heads)


def test_knee_forward_clamped():
    bones = synthetic_bones(0.0276)
    _, clamped = run_legs(bones)
    assert set(clamped) == {"L"}, clamped
    names = {n: f for n, f in clamped["L"]}
    assert set(names) == {"L_Knee", "L_Shin"}, names
    for n, f in names.items():
        assert 0.0270 < f < 0.0280, (n, f)
    for name in ("Knee", "Shin"):
        fwd, lat = forward_offset(bones, "L", name)
        assert abs(fwd - 0.01) < 1e-6, (name, fwd)
        assert abs(lat) < 1e-6, (name, lat)
        fwd, lat = forward_offset(bones, "R", name)
        assert -0.0055 < fwd < -0.0045, (name, fwd)   # behind the line: left alone
        assert abs(lat) < 1e-6, (name, lat)
    # Knee above Shin by 1 cm along Z, as before.
    assert abs((bones["L_Knee"].head.z - bones["L_Shin"].head.z) - 0.01) < 2e-3
    first = snapshot(bones)
    _, again = run_legs(bones)
    assert again == {}, again
    assert max_diff(first, snapshot(bones)) < 1e-6
    print(f"  synthetic: L knee fwd {names['L_Knee'] * 1000:.1f} mm -> 10.0 mm, "
          "R behind untouched, idempotent")


def test_foot_height_fixed():
    bones = synthetic_bones(0.0)
    run_legs(bones)
    for side in "LR":
        for n in ("Instep", "Toe"):
            assert abs(bones[f"{side}_{n}"].head.z - 0.028) < 1e-9, (side, n)
    # descendants travel with Toe
    assert abs(bones["L_Toe_HJ_00"].head.z - 0.028) < 1e-9
    assert abs(bones["L_Toe_HJ_00"].head.y - (bones["L_Toe"].head.y - 0.01)) < 1e-9
    foot = bones["L_Foot"].head
    assert abs(bones["L_Toe"].head.y - (foot.y - 0.135)) < 1e-9
    assert abs(bones["R_Toe"].head.x - (bones["R_Foot"].head.x + 0.005)) < 1e-9
    print("  Instep/Toe at 0.028, descendants follow")


def test_spine2_native_ratio():
    """Spine_2 keeps the vanilla ratio along Spine_1 -> Neck_0, not the midpoint."""
    ref = {b[0]: Vector(b[2]) for b in json.load(open(REF, encoding="utf-8"))["bones"]}
    for name, const in (("Spine_1", "_OPT_SPINE1_REST_HEAD"), ("Spine_2", "_OPT_SPINE2_REST_HEAD"),
                        ("Neck_0", "_OPT_NECK0_REST_HEAD")):
        assert (Vector(H[const]) - ref[name]).length < 2e-6, name
    f = H["_opt_spine2_head"]
    s1, n0, s2 = ref["Spine_1"], ref["Neck_0"], ref["Spine_2"]
    d = (f(s1, n0) - s2).length
    assert d < 2e-6, d                   # constants are rounded to the micrometre
    mid = ((s1 + n0) / 2 - s2).length
    assert 0.039 < mid < 0.040, mid          # what the MBT midpoint rule did
    # A longer, forward-leaning chain: same ratio along it, offset scaled with it.
    n0b = s1 + Vector((0.0, -0.03, 0.40))
    p = f(s1, n0b)
    line = n0b - s1
    t = (p - s1).dot(line) / line.dot(line)
    t0 = (s2 - s1).dot(n0 - s1) / (n0 - s1).dot(n0 - s1)
    assert abs(t - t0) < 1e-5 and 0.37 < t < 0.39, t
    perp = (p - s1 - line * t).length / line.length
    perp0 = (s2 - s1 - (n0 - s1) * t0).length / (n0 - s1).length
    assert abs(perp - perp0) < 1e-5, (perp, perp0)
    assert abs(p.x) < 1e-12
    assert f(s1, s1) is None
    print(f"  Spine_2: reference unchanged (midpoint was {mid * 1000:.1f} mm off), t = {t0:.3f}")


def test_strings():
    src = open(os.path.join(ROOT, "core", "i18n_strings", "mhws.py"), encoding="utf-8").read()
    assert '"mhws.operators.optimize_skeleton_knee_clamped"' in src
    for key in ("optimize_skeleton_sole", "optimize_skeleton_no_sole"):
        assert f'"mhws.operators.{key}"' not in src, key
    ops = open(OPS, encoding="utf-8").read()
    assert "_OPT_INSTEP_Z = 0.028" in ops and "_opt_sole_heights" not in ops
    print("  strings present")


def run():
    test_reference_skeleton_unchanged()
    test_knee_forward_clamped()
    test_foot_height_fixed()
    test_spine2_native_ratio()
    test_strings()
    print("PASS")


if __name__ == "__main__":
    run()
