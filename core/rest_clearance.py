"""Rest-pose clearance between chain nodes and the colliders they hit (chain-skill 04).

A node that already touches a collider it collides with jitters at rest.  The
skill's order of fixes is: 1. shrink the node's radius (down to 3-5 mm);
2. pull back a collider that sticks out of the skin; 3. drop the slot from the
group's CLSP Flags, adding a collider for the side it guarded.  Only the first
is mechanical and only touches values the one-click builder itself wrote, so
that is the only one done here; whatever it cannot settle is reported.

Which colliders a group meets follows RE Chain Editor's own reading
(DimFork's re_chain_interactions): the group's Chain Collisions / Scene
Colliders switches (its own attribute flags, or its setting's with Collision
from Setting), the 64-bit CLSP mask against a CLSP collider's slot bits, and
Collision Filter Flags for the chain's own colliders.

Positions are taken from the rest frames, so a posed rig reads the same.
"""

import numpy as np

from .collider_fit import read_colliders, segment_distance, surface_distance, arm_scale

#: Left between a shrunk node and the collider.
GAP = 0.001
#: The smallest radius shrinking may leave (chain-skill 04: 0.003-0.005).
MIN_NODE_RADIUS = 0.003
#: Node collision shapes that collide in MH Wilds (Sphere, Capsule).
_NODE_SPHERE, _NODE_CAPSULE = "1", "2"
#: Points sampled along a node capsule.
_SAMPLES = 9

COLLISION_DEFAULT = 0x8
COLLISION_MODEL = 0x20
COLLISION_CHARACTER = {"chain": 0x20000, "chain2": 0x10000}
FULL_MASK = (1 << 64) - 1


def clsp_mask(a, b):
    return (a & 0xFFFFFFFF) | ((b & 0xFFFFFFFF) << 32)


# ── geometry ────────────────────────────────────────────────────────────────

def _wilds_segment(a, b):
    # Wilds treats a capsule shorter than 1 cm as a sphere at its start.
    return (a, a) if (b - a) @ (b - a) < 1e-4 else (a, b)


def node_segment(p, p_next, shape, rate0=1.0, rate1=1.0, *, wilds=False):
    """The node's collision core as a segment (start == end for a sphere), or
    None when it does not collide (a capsule on the last node)."""
    p = np.asarray(p, float)
    if shape == _NODE_SPHERE:
        return p, p
    if shape == _NODE_CAPSULE and p_next is not None:
        q = np.asarray(p_next, float)
        ends = q + rate0 * (p - q), p + rate1 * (q - p)
        if wilds:
            return _wilds_segment(*ends) if rate0 + rate1 > 1.0 else None
        return ends
    return None


def _axis_distance(a, b, c, d):
    """Closest points on two segments are interior, or at least one is an endpoint."""
    u, v, w = b - a, d - c, a - c
    uu, uv, vv = u @ u, u @ v, v @ v
    if not uu:
        return segment_distance(a[None, :], c, d)[0][0]
    det = uu * vv - uv * uv
    if det > 0:
        s = (uv * (v @ w) - vv * (u @ w)) / det
        t = (uu * (v @ w) - uv * (u @ w)) / det
        if 0 <= s <= 1 and 0 <= t <= 1:
            return np.linalg.norm(w + s * u - t * v)
    return min(segment_distance(np.array([a, b]), c, d)[0].min(),
               segment_distance(np.array([c, d]), a, b)[0].min())


def clearance(segment, radius, collider, *, wilds=False):
    """Gap between a node's surface and a collider's surface (negative: overlap)."""
    a, b = segment
    if wilds and collider[2] == collider[3]:
        c, d = _wilds_segment(np.asarray(collider[0], float), np.asarray(collider[1], float))
        return float(_axis_distance(a, b, c, d)) - collider[2] - radius
    t = np.linspace(0.0, 1.0, _SAMPLES if np.any(a != b) else 1)
    pts = a + t[:, None] * (b - a)
    return float(np.min(surface_distance(pts, collider))) - radius


def shrunk_radius(radius, gaps):
    """The radius that leaves GAP to every collider in *gaps*, or None when that
    would go below MIN_NODE_RADIUS (the node sits in the collider: report it)."""
    worst = min(gaps)
    if worst >= 0:
        return radius
    new = radius + worst - GAP
    return new if new >= MIN_NODE_RADIUS else None


# ── which colliders a group meets ───────────────────────────────────────────

def group_attr(group_obj):
    attr = group_obj.re_chain_chaingroup.attrFlags
    setting = group_obj.parent
    if (attr & COLLISION_DEFAULT and setting is not None
            and setting.get("TYPE") == "RE_CHAIN_CHAINSETTINGS"):
        attr = setting.re_chain_chainsettings.groupDefaultAttr
    return attr


def _file_type(col):
    from .chain_convert import chain_file_type_for
    return chain_file_type_for(col.name) or "chain2"


def _has_clsp(col, file_type):
    if file_type == "chain2":
        return True
    header = next((o for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_HEADER"), None)
    try:
        return int(getattr(header.re_chain_header, "version", 0)) >= 55 if header else False
    except (TypeError, ValueError):
        return False


def met_colliders(group_obj, node, file_type, has_clsp, own, external):
    """The collider dicts (read_colliders) that *node* of *group_obj* collides with."""
    attr = group_attr(group_obj)
    internal_on = bool(attr & COLLISION_MODEL)
    external_on = bool(attr & COLLISION_CHARACTER[file_type])
    gpg = group_obj.re_chain_chaingroup
    out = []
    if internal_on:
        nf = node.re_chain_chainnode.collisionFilterFlags
        if file_type == "chain":
            nf &= gpg.collisionFilterFlags
        for c in own:
            cpg = c["obj"].re_chain_chaincollision
            # minExeOrder 只有 DimFork 有；rotationOrder 在上游是字符串枚举。
            if file_type == "chain2" and int(gpg.rotationOrder) < getattr(cpg, "minExeOrder", 0):
                continue
            if nf & cpg.collisionFilterFlags:
                out.append(c)
    if external_on and has_clsp:
        mask = clsp_mask(gpg.clspFlags0, gpg.clspFlags1)
        for c in external:
            cpg = c["obj"].re_chain_chaincollision
            if mask & clsp_mask(cpg.clspBitFlag0, cpg.clspBitFlag1):
                out.append(c)
    return out


# ── scene ───────────────────────────────────────────────────────────────────

def _node_bone(node):
    con = node.constraints.get("BoneName")
    return getattr(con, "subtarget", "") if con is not None else ""


def _next_node(node):
    return next((c for c in node.children if c.get("TYPE") == "RE_CHAIN_NODE"), None)


def _groups(col):
    return [o for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_CHAINGROUP"]


def _nodes(group_obj):
    return [c for c in group_obj.children_recursive if c.get("TYPE") == "RE_CHAIN_NODE"]


def check(chain_col, arm, clsp_cols, groups=None, planes=(), *, wilds=False):
    """``[contact]`` for every node of *chain_col* touching a collider it meets.

    A contact is a dict: ``node``, ``group``, ``colliders`` (names), ``radius``
    (the node's current one), ``new_radius`` (None: shrinking cannot clear it).
    *groups* limits the check to those group objects (one-click: the new ones).
    *planes* supplies (object, world point, unit normal) for generated planes,
    which read_colliders omits. The minimum signed distance is at an endpoint.
    *wilds* applies the game's capsule cutoffs and exact untapered axis distances.
    """
    file_type = _file_type(chain_col)
    has_clsp = _has_clsp(chain_col, file_type)
    own = read_colliders(chain_col, arm)
    external = [c for col in clsp_cols for c in read_colliders(col, arm)]
    for obj, point, normal in planes:
        (external if file_type == "chain2" else own).append(
            {"obj": obj, "plane": (np.asarray(point, float), np.asarray(normal, float))})
    if not own and not external:
        return []
    s = arm_scale(arm)
    head = {b.name: np.array(arm.matrix_world @ b.head_local) for b in arm.data.bones}
    out = []
    for g in (groups if groups is not None else _groups(chain_col)):
        for node in _nodes(g):
            npg = node.re_chain_chainnode
            if npg.collisionShape not in (_NODE_SPHERE, _NODE_CAPSULE) or npg.collisionRadius <= 0:
                continue
            p = head.get(_node_bone(node))
            if p is None:
                continue
            nxt = _next_node(node)
            q = head.get(_node_bone(nxt)) if nxt is not None else None
            seg = node_segment(p, q, npg.collisionShape,
                               npg.capsuleStretchRate0, npg.capsuleStretchRate1, wilds=wilds)
            if seg is None:
                continue
            r = npg.collisionRadius * s
            hits = []
            for c in met_colliders(g, node, file_type, has_clsp, own, external):
                if "plane" in c:
                    point, normal = c["plane"]
                    gap = min(float((end - point) @ normal) for end in seg) - r
                else:
                    gap = clearance(seg, r, c["shape"], wilds=wilds)
                if gap < 0:
                    hits.append((c["obj"].name, gap))
            if not hits:
                continue
            new = shrunk_radius(r, [h[1] for h in hits])
            out.append({"node": node, "group": g, "colliders": [h[0] for h in hits],
                        "radius": npg.collisionRadius,
                        "new_radius": None if new is None else new / s})
    return out


def apply(contacts):
    """Shrink every node that can be cleared; returns how many changed."""
    n = 0
    for c in contacts:
        if c["new_radius"] is not None and c["new_radius"] < c["radius"]:
            c["node"].re_chain_chainnode.collisionRadius = c["new_radius"]
            n += 1
    return n


def clsp_for(arm):
    from .collider_fit import clsp_collections
    return clsp_collections(arm)
