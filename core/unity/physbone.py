"""VRC PhysBone and PhysBone Collider fields, read from a prefab's text.

Components are recognized by their fields (the SDK's script may be missing from
the sources).  Curves are Unity AnimationCurves; ``curve_eval`` evaluates them the
way Unity does for unweighted keys (cubic Hermite on the in/out slopes), which is
what PhysBone curves use.  An empty curve means "no curve": the value is used as is.
"""

import re

_NUM = r"(-?[0-9.]+(?:[eE][-+]?\d+)?)"

FLOATS = ("pull", "spring", "stiffness", "gravity", "gravityFalloff", "immobile", "radius",
          "maxAngleX", "maxAngleZ", "maxStretch", "maxSquish")
INTS = ("integrationType", "multiChildType", "immobileType", "allowCollision", "limitType", "version")
CURVES = ("pullCurve", "springCurve", "stiffnessCurve", "gravityCurve", "immobileCurve",
          "radiusCurve", "maxAngleXCurve", "maxAngleZCurve", "limitRotationXCurve",
          "limitRotationYCurve", "limitRotationZCurve")


def is_physbone(text):
    return "\n  rootTransform:" in text and "\n  endpointPosition:" in text


def is_collider(text):
    return "\n  shapeType:" in text and "\n  insideBounds:" in text


def _scalar(text, key):
    m = re.search(r"(?m)^  " + key + r": " + _NUM + r"\s*$", text)
    return float(m.group(1)) if m else None


def _vec(text, key, n=3):
    m = re.search(r"(?m)^  " + key + r": \{([^}]*)\}", text)
    if not m:
        return None
    vals = dict(re.findall(r"(\w+): " + _NUM, m.group(1)))
    keys = "xyzw"[:n]
    try:
        return tuple(float(vals[k]) for k in keys)
    except KeyError:
        return None


def _curve(text, key):
    """Keys of an AnimationCurve field: [(time, value, inSlope, outSlope)]."""
    m = re.search(r"(?ms)^  " + key + r":\s*\n    serializedVersion: \d+\n    m_Curve:(.*?)\n    m_PreInfinity", text)
    if not m:
        return []
    keys = []
    for block in re.split(r"\n    - serializedVersion: \d+", m.group(1))[1:]:
        f = dict(re.findall(r"(\w+): " + _NUM, block))
        try:
            keys.append((float(f["time"]), float(f["value"]), float(f.get("inSlope", 0)), float(f.get("outSlope", 0))))
        except KeyError:
            continue
    return keys


def curve_eval(keys, t, default=1.0):
    """Unity AnimationCurve at *t* (clamped outside the keys); *default* for no keys."""
    if not keys:
        return default
    if t <= keys[0][0]:
        return keys[0][1]
    if t >= keys[-1][0]:
        return keys[-1][1]
    for (t0, v0, _i0, o0), (t1, v1, i1, _o1) in zip(keys, keys[1:]):
        if t0 <= t <= t1:
            dt = t1 - t0
            if dt <= 0:
                return v1
            if abs(o0) == float("inf") or abs(i1) == float("inf"):
                return v0                            # stepped key
            s = (t - t0) / dt
            h00 = 2 * s ** 3 - 3 * s ** 2 + 1
            h10 = s ** 3 - 2 * s ** 2 + s
            h01 = -2 * s ** 3 + 3 * s ** 2
            h11 = s ** 3 - s ** 2
            return h00 * v0 + h10 * dt * o0 + h01 * v1 + h11 * dt * i1
    return keys[-1][1]


def read_physbone(text):
    """The fields the port uses.  Missing scalars are left out (defaults apply)."""
    f = {}
    for k in FLOATS:
        v = _scalar(text, k)
        if v is not None:
            f[k] = v
    for k in INTS:
        v = _scalar(text, k)
        if v is not None:
            f[k] = int(v)
    for k in CURVES:
        f[k] = _curve(text, k)
    f["endpointPosition"] = _vec(text, "endpointPosition") or (0.0, 0.0, 0.0)
    f["limitRotation"] = _vec(text, "limitRotation") or (0.0, 0.0, 0.0)
    return f


def read_collider(text):
    f = {"shapeType": int(_scalar(text, "shapeType") or 0),
         "insideBounds": int(_scalar(text, "insideBounds") or 0),
         "bonesAsSpheres": int(_scalar(text, "bonesAsSpheres") or 0),
         "radius": _scalar(text, "radius") or 0.0,
         "height": _scalar(text, "height") or 0.0,
         "position": _vec(text, "position") or (0.0, 0.0, 0.0),
         "rotation": _vec(text, "rotation", 4) or (0.0, 0.0, 0.0, 1.0)}
    return f


def collider_refs(text):
    """fileIDs of the PhysBone's ``colliders:`` list (0 for an empty slot)."""
    m = re.search(r"(?m)^  colliders:[ \t]*(?:\[\])?((?:\n  -[ \t]*\{[^}]*\})*)", text)
    return [int(x) for x in re.findall(r"fileID: (-?\d+)", m.group(1))] if m else []


def apply_override(fields, refs, prop, value, ref):
    """Apply a PrefabInstance modification to the parsed component, not its base YAML.

    Reference overrides are already IDs in the enclosing instance. Scalar/curve
    changes are applied from the innermost prefab out, just like enable flags.
    """
    if prop == "rootTransform":
        refs[prop] = [ref]
        return
    array = re.fullmatch(r"(ignoreTransforms|colliders)\.Array\.(size|data\[(\d+)\])", prop)
    curve = re.fullmatch(r"(\w+)\.m_Curve\.Array\.(size|data\[(\d+)\]\.(time|value|inSlope|outSlope))", prop)
    try:
        if array or (curve and curve[1] in CURVES):
            m = array or curve
            seq = (refs if array else fields).setdefault(m[1], [])
            size = int(value) if m[2] == "size" else int(m[3]) + 1
            if not 0 <= size <= 65536:
                return
            if len(seq) < size:
                seq.extend([0 if array else (0., 0., 0., 0.)] * (size - len(seq)))
            if m[2] == "size":
                del seq[size:]
            elif array:
                seq[size - 1] = ref
            else:
                key = list(seq[size - 1])
                key[("time", "value", "inSlope", "outSlope").index(m[4])] = float(value)
                seq[size - 1] = tuple(key)
        elif prop in FLOATS or prop == "height":
            fields[prop] = float(value)
        elif prop in INTS or prop in ("insideBounds", "shapeType", "bonesAsSpheres"):
            fields[prop] = int(value)
        else:
            name, _, axis = prop.partition(".")
            v = fields.get(name)
            if isinstance(v, tuple) and axis in tuple("xyzw"[:len(v)]):
                vec = list(v)
                vec["xyzw".index(axis)] = float(value)
                fields[name] = tuple(vec)
    except (ValueError, OverflowError):
        return  # invalid serialized value: leave the base value in place
