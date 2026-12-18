"""MMD rigid bodies and joints as RE Engine chains: an approximation, not a fit.

mmd_tools imports a PMX's physics as objects -- one per rigid body (``mmd_type``
``RIGID_BODY``, fields in ``mmd_rigid`` and ``rigid_body``) and one per joint
(``JOINT``, ``mmd_joint`` and ``rigid_body_constraint``) -- under the model's root
empty.  Quick make transforms the armature and leaves them where they were, so only
what does not depend on the armature's placement is read: which bones carry a
physics body, which bodies a joint connects and in which frame, its rotation limits,
springs, mass and damping.

What it gives:

* chains: the bones whose rigid body is physics-driven (mode 1 or 2), split the
  one-click way -- a bone shared by several strands stays static and every strand
  starts its own chain at its first physics bone (whose Root Rotation turns it, so
  the first segment still swings); a fork ends the trunk and starts each branch.  A
  leaf's bodiless child (the MMD tip bone) is the last node;
* angle limits: the joint above each node, its twist axis (the joint axis closest
  to the segment) dropped, the larger swing as a cone.  MMD's limits are Bullet
  limits, which give, so the cone gets ``LIMIT_SLACK`` and a floor; a joint that
  locks the segment or frees it leaves the angle ramp's value;
* Chain Settings: the part preset (the classifier picks it, as one-click does),
  then two bounded factors from the bodies of the chains it serves -- damping from
  their damping (MMD's usual 0.99 keeps the preset, a lively 0.5 halves it, and it
  never grows past ``DAMP_MAX``, so a soft PMX does not turn stiff), and Spring
  Force from the joints' spring per unit mass.

Not carried over: colliders (the collider fit does those against the game body),
horizontal joints between strands (counted only), node radii (part defaults and
the rest-clearance pass).
"""

import math
import statistics

import bpy

PHYSICS_MODES = {"1", "2"}
#: Bullet's joint limits give under load: the cone is this much wider than the limit
LIMIT_SLACK = 1.25
#: full cone angle bounds, radians
ANGLE_MIN = math.radians(10.0)
ANGLE_MAX = math.radians(150.0)
#: half swing below this is a locked joint, at or above the upper one a free joint
LOCKED_DEG = 1.0
FREE_DEG = 90.0
DAMP_MIN, DAMP_MAX = 0.5, 1.2
#: raised damping stops here (or at the preset's own value, when that is higher)
DAMP_CEIL = 0.5
SPRING_MAX = 2.0


class Rigid:
    __slots__ = ("obj", "bone", "mode", "mass", "damping", "pos")

    def __init__(self, obj):
        m = obj.mmd_rigid
        rb = getattr(obj, "rigid_body", None)
        self.obj = obj
        self.bone = getattr(m, "bone", "") or ""
        self.mode = str(getattr(m, "type", "0"))
        self.mass = float(getattr(rb, "mass", 1.0)) if rb is not None else 1.0
        ld = min(max(float(getattr(rb, "linear_damping", 0.5)), 0.0), 1.0) if rb is not None else 0.5
        ad = min(max(float(getattr(rb, "angular_damping", 0.5)), 0.0), 1.0) if rb is not None else 0.5
        self.damping = (ld + ad) / 2.0
        self.pos = obj.matrix_world.translation.copy()


class Joint:
    __slots__ = ("obj", "a", "b", "lo", "hi", "spring", "frame", "pos")

    def __init__(self, obj, a, b):
        c = obj.rigid_body_constraint
        self.obj, self.a, self.b = obj, a, b
        self.lo = [float(getattr(c, f"limit_ang_{x}_lower", 0.0)) for x in "xyz"]
        self.hi = [float(getattr(c, f"limit_ang_{x}_upper", 0.0)) for x in "xyz"]
        mj = getattr(obj, "mmd_joint", None)
        self.spring = [abs(float(v)) for v in getattr(mj, "spring_angular", (0.0, 0.0, 0.0))]
        mw = obj.matrix_world
        self.frame = mw.to_3x3().normalized()
        self.pos = mw.translation.copy()


class Model:
    """The physics of one imported MMD model, keyed by the source armature's bone names."""

    def __init__(self, rigids, joints):
        self.rigids = rigids
        self.joints = joints
        self.by_bone = {}
        for r in rigids:
            old = self.by_bone.get(r.bone)
            if old is None or (r.mode in PHYSICS_MODES and old.mode not in PHYSICS_MODES):
                self.by_bone[r.bone] = r
        self.physics = {b for b, r in self.by_bone.items() if r.mode in PHYSICS_MODES}


def _root(obj):
    while obj is not None and getattr(obj, "mmd_type", "") != "ROOT":
        obj = obj.parent
    return obj


def gather(src):
    """The MMD physics *src* (the source armature) came with, or None.

    With several MMD models in the file, the one whose bodies name the most of
    *src*'s bones."""
    if src is None or src.type != 'ARMATURE':
        return None
    bones = src.data.bones
    by_root = {}
    for o in bpy.data.objects:
        if getattr(o, "mmd_type", "") != "RIGID_BODY" or getattr(o, "mmd_rigid", None) is None:
            continue
        by_root.setdefault(_root(o), []).append(o)
    best, hits = None, 0
    for root, objs in by_root.items():
        n = sum(1 for o in objs if getattr(o.mmd_rigid, "bone", "") in bones)
        if n > hits:
            best, hits = root, n
    if not hits:
        return None
    rigids = {o: Rigid(o) for o in by_root[best] if getattr(o.mmd_rigid, "bone", "") in bones}
    joints = []
    for o in bpy.data.objects:
        if getattr(o, "mmd_type", "") != "JOINT" or _root(o) is not best:
            continue
        c = getattr(o, "rigid_body_constraint", None)
        if c is None:
            continue
        a, b = rigids.get(c.object1), rigids.get(c.object2)
        if a is not None and b is not None:
            joints.append(Joint(o, a, b))
    model = Model(list(rigids.values()), joints)
    return model if model.physics else None


# ── chains ──────────────────────────────────────────────────────────────────

def _is_ancestor(bones, anc, name):
    b = bones.get(name)
    b = b.parent if b is not None else None
    while b is not None:
        if b.name == anc:
            return True
        b = b.parent
    return False


def chain_paths(model, src, tgt):
    """[(head, [bone, ...])] on *tgt*: the physics bones of *src* split into chains."""
    bones = src.data.bones
    have = tgt.data.bones
    phys = {b for b in model.physics if b in bones and b in have}

    def phys_kids(b):
        return [c for c in b.children if c.name in phys]

    def tip(b):
        end = b.name + "_End"                   # quick make's added end bone
        if end in have:
            return end
        for c in b.children:
            if c.name in have and c.name not in model.by_bone and not c.children:
                return c.name
        return None

    paths = []

    def walk(b, path):
        kids = phys_kids(b)
        if not path and len(kids) >= 2:          # a shared parent: static, strands start below
            for c in kids:
                walk(c, [])
            return
        path = path + [b.name]
        if len(kids) == 1:
            walk(kids[0], path)
            return
        if not kids:
            t = tip(b)
            if t:
                path.append(t)
        if len(path) >= 2:
            paths.append(path)
        for c in kids:                          # a fork: each branch its own chain
            walk(c, [])

    tops = sorted((bones[n] for n in phys if bones[n].parent is None or bones[n].parent.name not in phys),
                  key=lambda b: list(bones).index(b))
    for top in tops:
        walk(top, [])
    return [(p[0], p) for p in paths]


def _vertical_joint(model, bones, bone):
    """The joint that holds *bone*'s body to a body above it, or None."""
    r = model.by_bone.get(bone)
    if r is None:
        return None
    best = None
    for j in model.joints:
        other = j.a if j.b is r else (j.b if j.a is r else None)
        if other is None or other is r:
            continue
        if other.bone == bone or _is_ancestor(bones, other.bone, bone):
            if best is None or j.b is r:        # PMX writes the parent body first
                best = j
    return best


def limit_angle(model, bones, bone, next_bone):
    """``(full cone angle, why)``: angle None when the joint locks, frees or is missing."""
    j = _vertical_joint(model, bones, bone)
    if j is None:
        return None, "none"
    r = model.by_bone[bone]
    d = r.pos - j.pos
    if d.length < 1e-6 and next_bone in model.by_bone:
        d = model.by_bone[next_bone].pos - r.pos
    if d.length < 1e-6:
        return None, "none"
    local = j.frame.transposed() @ d.normalized()
    twist = max(range(3), key=lambda i: abs(local[i]))
    half = max(max(abs(j.lo[i]), abs(j.hi[i])) for i in range(3) if i != twist)
    deg = math.degrees(half)
    if deg < LOCKED_DEG:
        return None, "locked"
    if deg >= FREE_DEG:
        return None, "free"
    return min(max(2.0 * half * LIMIT_SLACK, ANGLE_MIN), ANGLE_MAX), "set"


# ── Chain Settings ──────────────────────────────────────────────────────────

def damping_factor(damping):
    """MMD body damping (0..1) -> factor on the preset's damping.

    Per second Bullet keeps 1 - d of the velocity; MMD's usual 0.99 is the preset
    as it is, every tenfold more kept takes a quarter off.  Capped at DAMP_MAX."""
    kept = max(1.0 - damping, 1e-4)
    f = 1.0 + 0.25 * math.log10(0.01 / kept)
    return min(max(f, DAMP_MIN), DAMP_MAX)


def spring_factor(stiffness_per_mass):
    """Joint angular spring / body mass -> factor on the preset's Spring Force (1 for none)."""
    if stiffness_per_mass <= 0.0:
        return 1.0
    return min(1.0 + 0.25 * math.log10(1.0 + stiffness_per_mass), SPRING_MAX)


def chain_stats(model, bones, path):
    """(damping values, spring-per-mass values) of the bodies on *path*."""
    damp, spring = [], []
    for b in path:
        r = model.by_bone.get(b)
        if r is None or r.mode not in PHYSICS_MODES:
            continue
        damp.append(r.damping)
        j = _vertical_joint(model, bones, b)
        if j is not None:
            spring.append(sum(j.spring) / 3.0 / max(r.mass, 1e-3))
    return damp, spring


def settings_factors(damp, spring):
    """(damping factor, spring factor) from the pooled values of one Chain Settings."""
    fd = damping_factor(statistics.median(damp)) if damp else 1.0
    fs = spring_factor(statistics.median(spring)) if spring else 1.0
    return fd, fs


DAMPING_FIELDS = ("damping", "secondDamping", "minDamping", "secondMinDamping")


def scale_settings(pg, fd, fs):
    """Apply the factors to a ``re_chain_chainsettings`` property group."""
    for f in DAMPING_FIELDS:
        if hasattr(pg, f):
            v = getattr(pg, f)
            # raising never takes a value past max(itself, DAMP_CEIL): a preset that is
            # heavy on purpose (a hood's tip) stays as it is instead of freezing
            setattr(pg, f, min(max(v * fd, 0.0), max(v, DAMP_CEIL)) if fd > 1.0 else max(v * fd, 0.0))
    if hasattr(pg, "springForce"):
        pg.springForce = getattr(pg, "springForce") * fs


def horizontal_joints(model, bones):
    """Joints between two physics bodies neither of which is above the other (skirt rings)."""
    n = 0
    for j in model.joints:
        if j.a.mode in PHYSICS_MODES and j.b.mode in PHYSICS_MODES and j.a.bone != j.b.bone \
                and not _is_ancestor(bones, j.a.bone, j.b.bone) and not _is_ancestor(bones, j.b.bone, j.a.bone):
            n += 1
    return n


# ── building ────────────────────────────────────────────────────────────────

def _settings_of(group):
    o = group.parent
    while o is not None and o.get("TYPE") != "RE_CHAIN_CHAINSETTINGS":
        o = o.parent
    return o


def _terminal(group):
    con = next((c for c in group.constraints if c.type == 'COPY_LOCATION'), None)
    return con.subtarget if con is not None else None


def build(context, game, src, tgt, model, stem):
    """Chains on *tgt* (the game skeleton) from *model* (the physics of *src*).
    Returns a report dict, or raises ValueError."""
    from . import chain_convert, re_chain_utils
    rep = dict(chains=0, groups=0, limits=0, locked=0, free=0, settings=0, links=0, collection=None)
    bones = src.data.bones
    explicit = chain_paths(model, src, tgt)
    rep["links"] = horizontal_joints(model, bones)
    if not explicit:
        return rep
    by_terminal = {p[-1]: p for _h, p in explicit}
    chain2 = chain_convert.is_chain2(game)
    config = re_chain_utils.REChainConfig(
        chain_format=chain_convert.chain_ext(game),
        chain_file_type="chain2" if chain2 else "chain",
        auto_create_collection=True, collection_name=stem, settings_mode='GUESS',
        tuning=chain_convert.chain2_header(game) or None,
        collider_filter_path=chain_convert.collider_filter(game),
        game=game, explicit_paths=explicit, apply_angle_ramp=True, fix_rest_clearance=True)
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    context.view_layer.objects.active = tgt
    bpy.ops.object.mode_set(mode='POSE')
    try:
        status = re_chain_utils.auto_create_re_chains(context, tgt, config)
    finally:
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
    col = context.scene.re_chain_toolpanel.chainCollection
    if status != {'FINISHED'} or col is None:
        raise ValueError("chain creation failed")
    rep["collection"] = col.name
    rep["chains"] = len(explicit)

    pooled = {}
    for g in [o for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_CHAINGROUP"]:
        path = by_terminal.get(_terminal(g))
        if path is None:
            continue
        rep["groups"] += 1
        nodes = re_chain_utils._group_nodes(g)
        for i, node in enumerate(nodes[:-1]):
            if i >= len(path):
                break
            angle, why = limit_angle(model, bones, path[i], path[i + 1] if i + 1 < len(path) else None)
            if angle is None:
                if why in ("locked", "free"):
                    rep[why] += 1
                continue
            np_ = node.re_chain_chainnode
            if np_.angleMode == "0":
                np_.angleMode = "1"
            np_.angleLimitRad = angle
            rep["limits"] += 1
        cs = _settings_of(g)
        if cs is not None:
            d, s = chain_stats(model, bones, path)
            acc = pooled.setdefault(cs.name, ([], []))
            acc[0].extend(d)
            acc[1].extend(s)
    rep["factors"] = {}
    for name, (d, s) in pooled.items():
        cs = bpy.data.objects.get(name)
        pg = getattr(cs, "re_chain_chainsettings", None)
        if pg is None:
            continue
        fd, fs = settings_factors(d, s)
        scale_settings(pg, fd, fs)
        rep["settings"] += 1
        rep["factors"][name] = (round(fd, 3), round(fs, 3))
    return rep
