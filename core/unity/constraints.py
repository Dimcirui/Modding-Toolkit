"""Unity and VRChat constraints on bones, as shares of the vertex weight.

A game without a constraint runtime (MHWI) cannot drive a helper bone, so conversion
folds it into its parent and the joint loses what the constraint gave it: a twist
bone that turns half with the hand, a skirt panel that follows its two neighbours.
Part of its weight moves to the bones it follows instead, the rest stays on it.

Rotation and Parent constraints, both Unity's own and VRChat's.  The others have no
such share and are only counted.
"""

import re

import numpy as np

NATIVE = {"RotationConstraint": "rotation", "PositionConstraint": "position", "ParentConstraint": "parent",
          "AimConstraint": "aim", "LookAtConstraint": "aim", "ScaleConstraint": "scale"}
KINDS = ("rotation", "parent")

_NUM = r"(-?[0-9.]+(?:[eE][-+]?\d+)?)"
_VRC_SOURCE = re.compile(r"(?m)^    source(\d+):\s*\n      SourceTransform: \{fileID: (-?\d+)[^}]*\}\s*\n      Weight: " + _NUM)
_VRC_MORE = re.compile(r"(?m)^    - SourceTransform: \{fileID: (-?\d+)[^}]*\}\s*\n      Weight: " + _NUM)
_OWN_SOURCE = re.compile(r"(?m)^  - sourceTransform: \{fileID: (-?\d+)[^}]*\}\s*\n    weight: " + _NUM)
_PROP = re.compile(r"(?:Sources\.source(\d+)|Sources\.overflowList\.Array\.data\[(\d+)\]|m_Sources\.Array\.data\[(\d+)\])"
                   r"\.([sS]ourceTransform|[wW]eight)")


def _num(doc, key, default):
    m = re.search(r"(?m)^  " + key + r": " + _NUM + r"\s*$", doc)
    return float(m.group(1)) if m else default


def read(kind, doc):
    """(fields, source ids, target id) of a constraint component, or None."""
    if kind in NATIVE:
        rows = [(int(i), float(w)) for i, w in _OWN_SOURCE.findall(doc)]
        fields = {"kind": NATIVE[kind], "active": _num(doc, "m_Active", _num(doc, "m_IsContraintActive", 1)),
                  "weight": _num(doc, "m_Weight", 1.0), "frozen": 0.0}
        target = 0
    elif kind == "MonoBehaviour" and "\n  Sources:" in doc and "\n  GlobalWeight:" in doc:
        has = lambda key: ("\n  " + key + ":") in doc
        if has("AimAxis") or has("UseUpTransform") or has("WorldUp"):
            what = "aim"
        elif has("AffectsScaleX"):
            what = "scale"
        elif has("AffectsRotationX"):
            what = "parent" if has("AffectsPositionX") else "rotation"
        elif has("AffectsPositionX"):
            what = "position"
        else:
            return None
        slots = {int(n): (int(i), float(w)) for n, i, w in _VRC_SOURCE.findall(doc)}
        rows = [slots.get(n, (0, 0.0)) for n in range(16)]
        rows += [(int(i), float(w)) for i, w in _VRC_MORE.findall(doc)]
        fields = {"kind": what, "active": _num(doc, "IsActive", 1), "weight": _num(doc, "GlobalWeight", 1.0),
                  "frozen": _num(doc, "FreezeToWorld", 0)}
        m = re.search(r"(?m)^  TargetTransform: \{fileID: (-?\d+)", doc)
        target = int(m.group(1)) if m else 0
    else:
        return None
    fields["weights"] = [w for _i, w in rows]
    return fields, [i for i, _w in rows], target


def apply_override(fields, refs, prop, value, ref):
    """A PrefabInstance modification of a constraint already read."""
    key = {"IsActive": "active", "m_Active": "active", "m_IsContraintActive": "active", "GlobalWeight": "weight",
           "m_Weight": "weight", "FreezeToWorld": "frozen"}.get(prop)
    if prop == "TargetTransform":
        refs["constraintTarget"] = [ref]
        return
    m = _PROP.fullmatch(prop)
    try:
        if key:
            fields[key] = float(value)
        elif prop == "m_Sources.Array.size":
            n = int(value)
            del fields["weights"][n:], refs["constraintSources"][n:]
        elif m:
            i = int(m[1] or m[3]) if m[2] is None else 16 + int(m[2])
            if i > 4096:
                return
            grow = i + 1 - len(fields["weights"])
            if grow > 0:
                fields["weights"] += [0.0] * grow
                refs["constraintSources"] += [0] * grow
            if m[4].lower() == "weight":
                fields["weights"][i] = float(value)
            else:
                refs["constraintSources"][i] = ref
    except ValueError:
        pass


def shares(fields, sources):
    """{source: share of the bone's weight}; what is missing to 1 stays on the bone.
    *sources* are names, None for a slot without a bone, "" for an empty one.
    None when a source with weight is not a bone: its motion is unknown."""
    rows = [(n, w) for n, w in zip(sources, fields["weights"]) if n != "" and w > 0]
    if not rows or any(n is None for n, _w in rows):
        return None
    total = sum(w for _n, w in rows)
    share = min(max(fields["weight"], 0.0), 1.0)
    out = {}
    for n, w in rows:
        out[n] = out.get(n, 0.0) + share * w / total
    return {n: w for n, w in out.items() if w > 1e-4}


def pivot_factor(points, weights, own, source):
    """How much of a rotation constraint's share is worth moving, 0..1.

    The bone turns about its own head, skin given to the source turns about the source's.
    With x the skin, the least-squares match of ``f * (x - source)`` to ``x - own`` over
    all turning axes: 1 when the heads coincide, 0 when the source is so far off that
    the skin would be dragged along rather than turned."""
    w = np.asarray(weights, float)
    a = np.asarray(points, float) - np.asarray(own, float)
    b = np.asarray(points, float) - np.asarray(source, float)
    dot = lambda p, q: float((w * (p * q).sum(1)).sum())
    ab, aa, bb = dot(a, b), dot(a, a), dot(b, b)
    if min(aa, bb) <= 1e-12:
        return float(aa <= 1e-12 and bb <= 1e-12)
    # the part of the motion it explains: below a fifth the weights are left alone
    return min(ab / bb, 1.0) if ab > 0 and ab * ab / (aa * bb) >= 0.2 else 0.0


def resolve(moves):
    """Follow constrained bones that follow constrained bones, cycles included.

    *moves*: {bone: {source: share}}.  Returns the same shape with every share on the
    bone it finally rests on; the bone's own entry is what stays."""
    names = sorted(moves)
    at = {n: i for i, n in enumerate(names)}
    ends = sorted({s for row in moves.values() for s in row if s not in at})
    col = {n: i for i, n in enumerate(ends)}
    n = len(names)
    step, rest = np.zeros((n, n)), np.zeros((n, n + len(ends)))
    for name, row in moves.items():
        i = at[name]
        for s, share in row.items():
            if s in at:
                step[i, at[s]] += share
            else:
                rest[i, n + col[s]] += share
        # a loop that keeps nothing for itself never settles: each keeps a trace
        rest[i, i] = max(1.0 - sum(row.values()), 0.0) + 1e-6
    out = np.linalg.solve(np.eye(n) - step * (1 - 1e-6), rest)
    out /= out.sum(1, keepdims=True)
    labels = names + ends
    return {name: {labels[j]: float(v) for j, v in enumerate(out[i]) if v > 1e-4} for name, i in at.items()}
