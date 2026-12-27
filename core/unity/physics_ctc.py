"""VRC PhysBones and their colliders as MHWI chains (.ctc) and colliders (.ccl).

Shares ``physics``'s plan with the RE Engine games: which bones each chain runs over,
its radii, angle limits and colliders.  What MHWI does differently:

* The physics bones are renamed to ``MhBone_xxx`` and may be split over the body, arm,
  waist and leg parts after the plan is made, each part numbering its own.  ``stamp``
  writes the planned name on every bone, which survives both; each part gets a .ctc /
  .ccl of its own.
* A .ccl has no per-chain list: a chain that collides at all meets every collider of its
  part.  A node resting inside, or touching, one its PhysBone does not list gets a
  smaller radius, or no collision when that leaves nothing.
* No planes and no inside colliders.  A floor plane becomes the chain's virtual ground flag.
* Chain values: ``physbone_ctc``.

Chains and colliders are created by MHW Model Editor's own import functions.
"""

import json
import math
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import physbone, physbone_ctc, physics
from .. import rest_clearance

KEY_BONE = "mt_plan_bone"
KEY_BONES = "mt_ctc_bones"
#: chain2 angle mode (``physics.limit_frame``) -> CTC's
ANGLE_MODES = {"1": "1", "2": "2", "4": "3"}
MAX_RADIUS = 0.25
#: A plane this close to the soles and this level counts as the floor
FLOOR_HEIGHT, FLOOR_LEVEL = 0.1, 0.9
SPHERE, CAPSULE = 1, 2


def stamp(context, src, ref):
    """Record what the later steps cannot recover once bones are renamed and split."""
    if physics.KEY_PLAN not in ref:
        return
    for b in ref.data.bones:
        b[KEY_BONE] = b.name
    mapping = physics.bone_map(context, src, ref)
    ref[KEY_BONES] = json.dumps(
        {b.name: mapping.get(b.name, b.name) for b in src.data.bones
         if mapping.get(b.name, b.name) in ref.data.bones}, ensure_ascii=False)


def has_plan(ref):
    return ref is not None and physics.KEY_PLAN in ref and KEY_BONES in ref


def _editor(tail):
    """MHW Model Editor's module ending in *tail*; raises when it is not there."""
    mod = next((m for k, m in list(sys.modules.items())
                if k.endswith("MHW_Model_Editor.modules." + tail)), None)
    if mod is None:
        raise RuntimeError(f"MHW Model Editor: {tail} not found")
    return mod


class _Part:
    def __init__(self, arm, stem):
        self.arm, self.stem = arm, stem
        self.bones = {b.get(KEY_BONE, b.name): b.name for b in arm.data.bones}
        self.chains = []

    def matrix(self, planned):
        return self.arm.matrix_world @ self.arm.data.bones[self.bones[planned]].matrix_local

    def head(self, planned):
        return self.matrix(planned).translation

    def depth(self, planned):
        return len(self.arm.data.bones[self.bones[planned]].parent_recursive)


def build(context, src, ref, parts, sole_z):
    """*parts*: ``[(armature, collection stem)]``, the body first.  Returns a report dict."""
    plan = physics.Plan.load(ref[physics.KEY_PLAN])
    rep = dict(chains=0, nodes=0, colliders=0, limits=0, collections=[], notes=list(plan.notes),
               skipped=plan.skipped, missing_roots=plan.missing_roots, missing=[], planes_skipped=[],
               inside_skipped=[], collider_failed=[], shrunk=0, freed=0, contacts=[], floor=0)
    names = json.loads(ref[KEY_BONES])
    parts = [_Part(arm, stem) for arm, stem in parts]
    for path in plan.paths:
        part = next((p for p in parts if all(t in p.bones for t in path.targets)), None)
        if part is None:
            rep["missing"].append(path.targets[0])
        else:
            part.chains.append(path)
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    created = []
    before = set(bpy.data.objects)
    tool = context.scene.mhw_ctc_toolpanel
    previous = tool.ctcCollection
    try:
        for part in parts:
            if part.chains:
                _build_part(context, src, plan, part, names, sole_z, rep, created)
    except Exception:
        tool.ctcCollection = previous
        for ob in set(bpy.data.objects) - before:
            bpy.data.objects.remove(ob, do_unlink=True)
        for col in reversed(created):
            for child in list(col.children):
                bpy.data.collections.remove(child)
            bpy.data.collections.remove(col)
        raise
    return rep


def _types(part):
    from ..chain_classifier import classify_heads

    class Named:
        """A bone under its planned name: renamed ones say nothing about the part type."""
        def __init__(self, b):
            self._b = b
            self.name = b.get(KEY_BONE, b.name)

        parent = property(lambda s: Named(s._b.parent) if s._b.parent else None)
        children = property(lambda s: [Named(c) for c in s._b.children])

    bones = part.arm.data.bones
    heads = {p.targets[0]: Named(bones[part.bones[p.targets[0]]]) for p in part.chains}
    return classify_heads(heads, {n for p in part.chains for n in p.targets}, region_defaults=False)


def _colliders(src, plan, part, types, names, sole_z, rep):
    """``({collider: (bone, a, b, radius)}, paths with a floor)`` for the part's chains."""
    wanted, floor = {}, set()
    for path in part.chains:
        if types.get(path.targets[0]) == "body_jiggle":
            continue
        for c in plan.chains[path.component].colliders:
            wanted.setdefault(c, []).append(id(path))
    out = {}
    for c, users in wanted.items():
        f = c.fields
        if f["insideBounds"]:
            rep["inside_skipped"].append(c.name)
            continue
        centre, axis, r, half = physics.collider_world(src, c, plan.scale)
        if f["shapeType"] == 2:
            if abs(axis.z) >= FLOOR_LEVEL and abs(centre.z - sole_z) <= FLOOR_HEIGHT:
                floor.update(users)
            else:
                rep["planes_skipped"].append(c.name)
            continue
        b = src.data.bones.get(c.bone or "")
        while b is not None and names.get(b.name) not in part.bones:
            b = b.parent
        if b is None or f["shapeType"] not in (0, 1) or r <= 1e-5:
            rep["collider_failed"].append(c.name)
            continue
        a, d = centre - axis * half, centre + axis * half
        source = src.data.bones.get(c.bone or "")
        correction = source.get("mt_mhwi_ccl_linear") if source else None
        if correction is not None:
            # Anchor-relative mapping also works after whole-model translation.
            # Transform both endpoints so a fitted sleeve and its CCL agree.
            rest = src.matrix_world @ source.matrix_local
            rotation = rest.to_3x3().normalized()
            local = Matrix([correction[i:i + 3] for i in (0, 3, 6)])
            linear = rotation @ local @ rotation.inverted_safe()
            a = rest.translation + linear @ (a - rest.translation)
            d = rest.translation + linear @ (d - rest.translation)
        out[c] = (names[b.name], a, d, r)
    return out, floor


def _node_shape(plan, path, i, heads, own, others, floor, rep):
    """(shape, radius) of node *i*, cleared of the colliders in *others*."""
    f = plan.chains[path.component].fields
    radius = min(abs(f.get("radius", 0.0)) * physbone.curve_eval(f.get("radiusCurve"), path.sample(i)) * plan.scale,
                 MAX_RADIUS)
    if i == 0 or not (own or floor):
        return 0, 0.0
    radius = max(radius, physics.MIN_RADIUS)
    shape = SPHERE if i == len(heads) - 1 or any(c.fields.get("bonesAsSpheres") for c in own) else CAPSULE

    def gap(collider, shape):
        a = np.array(heads[i])
        b = np.array(heads[i + 1]) if shape == CAPSULE else a
        _bone, c, d, r = collider
        return float(rest_clearance._axis_distance(a, b, np.array(c), np.array(d))) - r

    room = min((gap(c, shape) for c in others), default=math.inf)
    if room < radius and shape == CAPSULE:          # the segment may touch where the joint does not
        sphere = min(gap(c, SPHERE) for c in others)
        if sphere > room:
            shape, room = SPHERE, sphere
    if room < radius:
        radius = room - rest_clearance.GAP
        if radius < rest_clearance.MIN_NODE_RADIUS:
            rep["freed"] += 1
            return 0, 0.0
        rep["shrunk"] += 1
    return shape, radius


def _frame(part, path, i, W):
    """The angle limit frame in the bone's axes; *W* None: X towards the next bone."""
    rot = part.matrix(path.targets[i]).to_3x3().normalized()
    if W is None:
        if i + 1 == len(path.targets):
            return Matrix.Identity(4)
        d = part.head(path.targets[i + 1]) - part.head(path.targets[i])
        if d.length < 1e-7:
            return Matrix.Identity(4)
        W = Vector((1.0, 0.0, 0.0)).rotation_difference(d.normalized()).to_matrix()
    return (rot.transposed() @ W).to_4x4()


def _build_part(context, src, plan, part, names, sole_z, rep, created):
    ctc, ccl = _editor("ctc.file_ctc"), _editor("ccl.file_ccl")
    make_chains = _editor("ctc.ctc_functions").importChains
    make_colliders = _editor("ccl.ccl_functions").importCollisions
    context.view_layer.update()
    types = _types(part)
    colliders, floor = _colliders(src, plan, part, types, names, sole_z, rep)
    # a chain is solved after the one it hangs from
    order = sorted(part.chains, key=lambda p: part.depth(p.targets[0]))

    chains = []
    for path in order:
        ch = plan.chains[path.component]
        part_type = types.get(path.targets[0])
        own = [c for c in ch.colliders if c in colliders] if part_type != "body_jiggle" else []
        others = [colliders[c] for c in colliders if c not in own] if own else []
        heads = [part.head(t) for t in path.targets]
        values = physbone_ctc.chain_values(ch.fields, part_type)
        chain = ctc.Chain()
        chain.NodeCount = len(path.targets)
        chain.CollisionAttrFlag.asInt32 = ((physbone_ctc.COLLIDE_MODEL if own else 0)
                                           | (physbone_ctc.COLLIDE_GROUND if id(path) in floor else 0))
        chain.ChainAttrFlag.asInt32 = physbone_ctc.chain_flags(ch.fields)
        rep["floor"] += id(path) in floor
        for key, v in values.items():               # file units: cm
            setattr(chain, key, [x * 100.0 for x in v] if key == "Gravity"
                    else v * 100.0 if key == "LimitForce" else v)
        touching = False
        for i, planned in enumerate(path.targets):
            node = ctc.Node()
            node.BoneName = part.bones[planned]
            shape, radius = _node_shape(plan, path, i, heads, own, others, id(path) in floor, rep)
            node.CollisionShape, node.BoneColRadius = shape, radius * 100.0
            if shape and not touching:
                p = np.array(heads[i])
                touching = any(rest_clearance._axis_distance(p, p, np.array(c), np.array(d)) - r < radius
                               for _b, c, d, r in (colliders[k] for k in own))
            last = i + 1 == len(path.targets) or path.source(i) is None
            lim = None if last else physics.limit_frame(src, ch, path.source(i), path.source(i + 1), path.sample(i))
            if lim is None:
                node.AngleMode, W = 0, None
            else:
                mode, node.AngleLimitRadius, ratio, W = lim
                node.AngleMode = int(ANGLE_MODES[mode])
                if mode == "4":
                    node.WidthRate = ratio
                rep["limits"] += 1
            node.NodeMatrix.matrix = _frame(part, path, i, W)
            chain.NodeList.append(node)
        if touching:
            rep["contacts"].append(path.targets[0])
        chains.append(chain)

    shapes = []
    for bone, a, b, r in colliders.values():
        inv = part.matrix(bone).inverted()
        col = ccl.Collision()
        col.StartName = col.EndName = part.bones[bone]
        col.ColShape = int((b - a).length > 1e-4)
        col.StartPos = list((inv @ a) * 100.0)
        col.EndPos = list((inv @ b) * 100.0)
        col.ColRadius = r * 100.0
        shapes.append(col)

    known = set(bpy.data.collections)
    if bpy.ops.mhw_ctc.create_ctc_collection(collectionName=part.stem) != {'FINISHED'}:
        raise RuntimeError("create_ctc_collection")
    col = context.scene.mhw_ctc_toolpanel.ctcCollection
    created.extend(c for c in bpy.data.collections if c not in known)
    header = next(o for o in col.all_objects if o.get("~TYPE") == "MHW_CTC_HEADER")

    def entries(label):
        c = bpy.data.collections.new(label)
        col.children.link(c)
        return c

    made = set(col.all_objects)
    make_chains(chains, part.arm, header, entries(f"Chain Entries - {col.name}"), False)
    if shapes:
        make_colliders(shapes, part.arm, header, entries(f"Collision Entries - {col.name.replace('ctc', 'ccl')}"))
    new = [o.get("~TYPE") for o in set(col.all_objects) - made]
    if new.count("MHW_CTC_NODE") != sum(len(c.NodeList) for c in chains):
        raise RuntimeError(f"{col.name}: chain nodes missing")
    rep["collections"].append(col.name)
    rep["chains"] += len(chains)
    rep["nodes"] += new.count("MHW_CTC_NODE")
    rep["colliders"] += len(shapes)
