"""VRC PhysBones and their colliders as RE Engine chains and colliders.

Plan on the merged source before conversion. Bind to the grafted target and
persist the plan for the separate Create Chain step. What is
carried over (REE-Modding-Skill ``sources/vrchat/03-physbone.md``):

* chains: one group per root-to-leaf path of each enabled PhysBone (the root and
  every descendant, minus the ignored bones); later paths start below the branch
  point.  Built by the toolkit's chain builder (``re_chain_utils``), so header,
  collider filter, node shapes per part type and Exe Order are the ones-click's;
* node radius = PhysBone radius x radius curve x port scale; a PhysBone that
  lists no colliders has no node shapes and CLSP Flags A 0 (``allowCollision``
  is not read: it only lets colliders outside the list, other players' hands, in),
  as do body-jiggle groups. Other explicit lists take precedence over guessed
  presets; contacts at rest are reported without changing authored radii;
* angle limits: Angle -> cone, Hinge -> hinge, Polar -> oval, angle x 2, the
  frame from the bone's rest rotation, ``limitRotation`` and the next bone;
* colliders: every collider an enabled PhysBone lists, one shape each,
  one filter bit per distinct set of users: sphere = capsule of zero length, capsule along its local Y,
  plane through its position (needs RE-Chain-Editor-DimFork).  Into a new .clsp
  for chain2 games, into the .chain itself for RE4.  A group's CLSP Flags A is
  the bits of its PhysBone's colliders.

Chain Settings (MH Wilds only): Damping, Spring Force, Gravity, Reduce Distance
and Motion Force come from the PhysBone through a fitted mapping
(``physbone_kinematics``); groups that come out alike share one settings
object, a copy of the part preset's, which keeps the rest (wind and so on).
Other games keep the part presets (the mapping was calibrated on MH Wilds'
chain2 only).

Unity's bone frame is the Blender bone's frame times ``K0`` when the FBX was
imported without automatic bone orientation (measured on every bone of a real
avatar whose .meta records its rest pose).
"""

import json
import math
import os
import sys
from dataclasses import asdict, dataclass, field

import bpy
from mathutils import Matrix, Quaternion, Vector

from . import collision_plan, import_ops, physbone, prefab_scene, physics_plan

#: Unity world vector u -> Blender world Cm @ u (left-handed Y-up -> right-handed Z-up)
Cm = Matrix(((-1, 0, 0), (0, 0, -1), (0, 1, 0)))
#: Unity bone frame = Blender bone frame @ K0 (legacy FBX importer, bone axes kept)
K0 = Matrix(((1, 0, 0), (0, 0, 1), (0, -1, 0)))
MIN_RADIUS = 0.001


def _uq(q):
    return Quaternion((q[3], q[0], q[1], q[2])).to_matrix()


def _ueuler(e):
    """Unity Euler degrees: Z, then X, then Y (matrix Ry @ Rx @ Rz), in Unity axes."""
    r = [math.radians(v) for v in e]
    return (Matrix.Rotation(r[1], 3, 'Y') @ Matrix.Rotation(r[0], 3, 'X')
            @ Matrix.Rotation(r[2], 3, 'Z'))


# ── the Unity side ──────────────────────────────────────────────────────────

class Collider:
    __slots__ = ("bone", "chain", "fields", "name", "key")

    def __init__(self, bone, chain, fields, name, key=""):
        self.bone, self.chain, self.fields, self.name = bone, chain, fields, name
        self.key = key


class Chain:
    __slots__ = ("root", "ignore", "fields", "colliders", "key", "order")

    def __init__(self, root, ignore, fields, colliders, key, order):
        self.key, self.order = key, order
        self.root, self.ignore, self.fields, self.colliders = root, ignore, fields, colliders


def gather(sources, record, bones, missing_roots=None, *, mhwi=False, omitted=None):
    """``(chains, colliders, notes)`` from the recorded prefabs; *bones* is the set
    of the source armature's bone names (the body's names after merging)."""
    notes = {}
    reader = prefab_scene.Reader(import_ops._asset_path(sources.guids), notes)
    prefabs = [record["prefab"]] + list(record.get("outfits", ()))
    chains, colliders = [], []
    for k, path in enumerate(prefabs):
        if k < record.get("append_from", 0):
            continue
        if not os.path.isfile(path):
            # Missing input must not become a saved "no physics" result.
            raise FileNotFoundError(path)
        sc = reader.read(path)
        by_comp = {}
        bone_name = import_ops.bone_resolver(record, k, sc, bones)
        removed = set(record.get("culled_bones", ())) if mhwi else set()
        culled = import_ops.bone_resolver(record, k, sc, removed) if removed else None
        parents = {o.parent for o in sc.objects.values()} if mhwi else set()
        avatar_root = sc.roots[0] if k == 0 and len(sc.roots) == 1 else None
        if (avatar_root is None or avatar_root.fbx is None or avatar_root.node != -1
                or os.path.normcase(avatar_root.fbx.path) != os.path.normcase(record.get("fbx", ""))):
            avatar_root = None

        def anchor(go, plane):
            """Return the bone and offsets, or None for an unresolved anchor.
            A plane under the avatar's FBX scene root has no source bone."""
            chain, seen = [], set()
            while go is not None and go not in seen:
                seen.add(go)
                if plane and go is avatar_root and None not in chain:
                    return None, list(reversed(chain))
                if (mhwi and plane and k > 0 and go.parent is None and go in sc.roots
                        and go.fbx is not None and go.node == -1 and None not in chain):
                    # A plane parented under the outfit's unskinned model root.
                    return None, list(reversed(chain))
                b = bone_name(go)
                if b is not None:
                    return b, [tf for tf in reversed(chain) if tf is not None]
                chain.append(go.tf)
                go = go.parent
            return None

        # One component can be referenced under both an instance ID and a
        # stripped alias. Preserve the instance identity throughout planning.
        components = {}
        for fid, c in sc.comps.items():
            if c.physics is not None and c.live():
                components.setdefault(c, f"{k}:{fid}")
        order = {}
        for obj in dict.fromkeys(sc.objects.values()):
            if obj.order is not None:
                n = bone_name(obj)
                if n:
                    order[n] = obj.order
        for c in components:
            if "shapeType" not in c.physics:
                continue
            go = prefab_scene._root(sc, c)
            f = c.physics
            resolved = anchor(go, f["shapeType"] == 2)
            if resolved is not None:
                b, offs = resolved
                by_comp[c] = Collider(b, offs, f, go.name, components[c])
        for c, key in components.items():
            if "ignoreTransforms" not in c.refs:
                continue
            root = prefab_scene._root(sc, c)
            rb = bone_name(root) if root is not None else None
            if rb is None:                           # its bones were removed or not imported
                if mhwi and root and omitted is not None:
                    if culled and culled(root):
                        omitted.setdefault("culled", []).append(key)
                        continue
                    if (root is c.owner and not c.refs["rootTransform"][0] and
                            root not in parents and not any(f.get("endpointPosition", ()))):
                        omitted.setdefault("empty", []).append(key)
                        continue
                notes["skipped"] = notes.get("skipped", 0) + 1
                if missing_roots is not None:
                    missing_roots.append(f"{root.name} ({key})" if root else key)
                continue
            ignore = {n for n in (bone_name(o) for o in prefab_scene.ignored_objects(sc, c)) if n}
            ignore.update(import_ops.foreign_branches(record, k, sc, root))
            # An unused branch copied from an unpacked outfit's full FBX
            # must not turn an authored linear PhysBone into a fork.
            ignore.update(record.get("unused_branches", ()))
            cols = []
            for fid in c.refs["colliders"]:
                comp = sc.comps.get(fid) if fid else None
                if comp in by_comp:
                    col = by_comp[comp]
                    if col not in colliders:
                        colliders.append(col)
                    cols.append(col)
                elif fid and (comp is None or comp.live()):
                    notes[f"{rb}: unresolved collider {k}:{fid}"] = 1
            # Keep authored absence distinct from a reference we failed to
            # resolve. Only the former should bypass the generic export hint.
            fields = dict(c.physics, colliderRefsEmpty=not any(c.refs["colliders"]))
            chains.append(Chain(rb, ignore, fields, cols, key, order))
    return chains, colliders, notes


# ── geometry ────────────────────────────────────────────────────────────────

def unity_frame(arm, bone):
    """(Unity frame as a Blender-world rotation, head in Blender world) of *bone*."""
    m = arm.matrix_world @ arm.data.bones[bone].matrix_local
    return m.to_3x3().normalized() @ K0, m.translation.copy()


def collider_world(arm, col, k):
    """(centre, unit axis, radius, half length) of *col* in Blender world."""
    if col.bone is None:
        F, p = Matrix.Identity(3), Vector(arm["mtk_unity_port_origin"])
    else:
        F, p = unity_frame(arm, col.bone)
    # Keep the full linear transform for points. Parent scale and child
    # rotation do not commute. Keep rotation alone for Unity's local up axis.
    linear = rotation = F @ Cm
    for pos, rot, scl in col.chain:
        p = p + linear @ Vector(pos) * k
        local = _uq(rot)
        linear = linear @ local @ Matrix.Diagonal(Vector(scl))
        rotation = rotation @ local
    f = col.fields
    centre = p + linear @ Vector(f["position"]) * k
    axis = (rotation @ _uq(f["rotation"]).col[1]).normalized()
    # Approximate a sheared transform by the lengths of its three basis vectors.
    sc = [v.length for v in linear.col]
    if f["shapeType"] == 1:
        r = f["radius"] * max(sc[0], sc[2]) * k
        half = max(f["height"] * sc[1] * k / 2.0 - r, 0.0)
    else:
        r, half = f["radius"] * max(sc) * k, 0.0
    return centre, axis, r, half


KEY_PLAN = "mtk_unity_physics_v1"
KEY_BONES = "mtk_unity_bones"


@dataclass
class Plan:
    chains: dict
    colliders: list
    paths: list
    notes: list
    skipped: int
    scale: float
    missing_roots: list = field(default_factory=list)
    omitted: dict = field(default_factory=dict)

    def protected(self):
        names = {n for p in self.paths for n in p.bones}
        names.update(ch.root for ch in self.chains.values())
        names.update(c.bone for c in self.colliders if c.bone is not None)
        return names

    def dump(self):
        # A snapshot on the target keeps Convert -> save/reopen -> Create Chain
        # independent of temporary package extraction paths and component order.
        index = {c: i for i, c in enumerate(self.colliders)}
        return json.dumps(dict(
            chains={key: [ch.root, ch.fields, [index[c] for c in ch.colliders]]
                    for key, ch in self.chains.items()},
            colliders=[[c.bone, c.chain, c.fields, c.name, c.key] for c in self.colliders],
            paths=[asdict(p) for p in self.paths], notes=self.notes, skipped=self.skipped,
            missing_roots=self.missing_roots, omitted=self.omitted,
            scale=self.scale), ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def load(cls, raw):
        try:
            data = json.loads(raw)
            if (not isinstance(data["colliders"], list) or not isinstance(data["paths"], list)
                    or not isinstance(data["notes"], list) or not isinstance(data["skipped"], int)
                    or not math.isfinite(data["scale"]) or data["scale"] <= 0):
                raise ValueError("invalid plan data")
            cols = [Collider(*row) for row in data["colliders"]]
            chains = {}
            for key, (root, fields, indices) in data["chains"].items():
                if (not isinstance(fields, dict) or not isinstance(indices, list)
                        or any(type(i) is not int or not 0 <= i < len(cols) for i in indices)):
                    raise ValueError(key)
                chains[key] = Chain(root, (), fields, [cols[i] for i in indices], key, {})
            paths = [physics_plan.Path(**p) for p in data["paths"]]
            for p in paths:
                if (p.component not in chains or not p.bones or not isinstance(p.targets, list)
                        or len(p.positions) != len(p.bones)
                        or len(p.targets) != len(p.bones) + int(p.endpoint)):
                    raise ValueError(p.component)
            if not chains and cols:
                raise ValueError("colliders without PhysBones")
            return cls(chains, cols, paths, data["notes"], data["skipped"], data["scale"],
                       data.get("missing_roots", []), data.get("omitted", {}))
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as e:
            raise ValueError(f"Invalid PhysBone snapshot: {e}") from e


def prepare_graft(src, sources, add_end=True, *, mhwi=False):
    """Freeze source membership and curve positions before any bone merges."""
    record = import_ops.read_source(src)
    if record is None:
        raise ValueError("no Unity source recorded on " + src.name)
    missing = []
    omitted = {}
    chains, colliders, notes = gather(sources, record, set(src.data.bones.keys()), missing, mhwi=mhwi, omitted=omitted)
    skipped = notes.pop("skipped", 0)
    warnings = list(notes)
    paths = [p for ch in chains for p in physics_plan.plan_paths(src.data.bones, ch, add_end, warnings)]
    if mhwi:
        paths = physics_plan.nested_paths(src.data.bones, chains, paths, warnings)
    return Plan({c.key: c for c in chains}, colliders, paths, warnings, skipped, _scale(src, record), missing, omitted)


def finish_graft(context, src, tgt, plan, legacy=False):
    """Bind paths to the graft. Only the target owns generated endpoints."""
    mapping = bone_map(context, src, tgt)
    plan.paths = physics_plan.bind_paths(plan.paths, tgt.data.bones, mapping, plan.notes)
    ends = []
    for path in plan.paths:
        if not path.endpoint:
            continue
        leaf = path.bones[-1]
        parent = path.targets[-1]
        # Converted scenes from before plans existed may already have a tail.
        # A real source bone named *_End must never be mistaken for one.
        existing = tgt.data.bones.get(parent + "_End")
        if (legacy and existing and existing.name not in src.data.bones
                and existing.parent and existing.parent.name == parent and not existing.children):
            path.targets.append(existing.name)
            continue
        F, _ = unity_frame(src, leaf)
        ep = plan.chains[path.component].fields["endpointPosition"]
        delta = tgt.matrix_world.inverted().to_3x3() @ (F @ (Cm @ Vector(ep))) * plan.scale
        if delta.length < 1e-7:
            raise ValueError(f"{leaf}: zero length PhysBone endpoint")
        ends.append((path, delta))
    if ends:
        context.view_layer.objects.active = tgt
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            bones = tgt.data.edit_bones
            for path, delta in ends:
                parent = bones[path.targets[-1]]
                # Blender resolves name collisions/truncation. Record its actual name.
                end = bones.new(parent.name + "_End")
                end.parent = parent
                end.head = parent.head + delta
                end.tail = end.head + delta.normalized() * max(delta.length * 0.5, 0.005)
                path.targets.append(end.name)
        finally:
            bpy.ops.object.mode_set(mode='OBJECT')
    tgt[KEY_PLAN] = plan.dump()
    if import_ops.KEY_BASIS in src or "mtk_unity_fit" in src:
        tgt[KEY_BONES] = json.dumps({
            b.name: mapping.get(b.name, b.name) for b in src.data.bones
            if mapping.get(b.name, b.name) in tgt.data.bones}, ensure_ascii=False)


def limit_frame(src, chain, bone, next_bone, t, *, segment_world=None):
    """(angle mode, angle, oval ratio, frame world rotation) of the node on *bone*, or None
    for no limit.  *next_bone* None: the segment is the PhysBone's endpoint offset."""
    f = chain.fields
    lt = f.get("limitType", 0)
    if not lt or bone is None or bone not in src.data.bones:
        return None
    F, head = unity_frame(src, bone)
    if segment_world is not None:
        d = Cm.transposed() @ (F.transposed() @ segment_world)
    elif next_bone is not None and next_bone in src.data.bones:
        delta = (src.matrix_world @ src.data.bones[next_bone].head_local) - head
        d = Cm.transposed() @ (F.transposed() @ delta)          # Unity bone-local direction
    else:
        d = Vector(f.get("endpointPosition", (0.0, 0.0, 0.0)))
    if d.length < 1e-9:
        return None
    rseg = Vector((0.0, 1.0, 0.0)).rotation_difference(d.normalized()).to_matrix()
    ev = physbone.curve_eval
    mx = f.get("maxAngleX", 0.0) * ev(f.get("maxAngleXCurve"), t)
    mz = f.get("maxAngleZ", 0.0) * ev(f.get("maxAngleZCurve"), t)
    lr = [f["limitRotation"][j] * ev(f.get("limitRotation%sCurve" % "XYZ"[j]), t) for j in range(3)]
    U = _ueuler(lr) @ rseg                                       # in the bone's Unity frame
    to_world = F @ Cm                                            # Unity bone-local -> Blender world
    axis, fy, fz = (to_world @ (U @ Vector(v)) for v in ((0, 1, 0), (0, 0, 1), (1, 0, 0)))
    axis.normalize()
    fy = (fy - axis * fy.dot(axis)).normalized()
    fz = axis.cross(fy)
    W = Matrix((axis, fy, fz)).transposed()
    if lt == 1:
        return "1", min(2 * math.radians(mx), 2 * math.pi), 0.0, W
    if lt == 2:
        return "2", min(2 * math.radians(mx), 2 * math.pi), 0.0, W
    big, small = (mx, mz) if mx >= mz else (mz, mx)
    if mz > mx:
        W = Matrix((axis, fz, -fy)).transposed()
    ratio = math.sin(math.radians(small)) / max(math.sin(math.radians(big)), 1e-6)
    return "4", min(2 * math.radians(big), 2 * math.pi), ratio, W


# ── bone names: source -> game skeleton ─────────────────────────────────────

def bone_map(context, src, tgt):
    """{source bone: game bone} for the bones the presets map; chain bones keep their names."""
    from ..bone_mapper import BoneMapManager, resolve_preset
    settings = context.scene.mhw_suite_settings
    out = {}
    x, _ = resolve_preset(settings.import_preset_enum, src, True)
    y, _ = resolve_preset(settings.target_preset_enum, tgt, False)
    mx, my = BoneMapManager(), BoneMapManager()
    if not (x and y and mx.load_preset(x, is_import_x=True) and my.load_preset(y)):
        return out
    for key in mx.mapping_data:
        s, _aux = mx.get_matches_for_standard(src, key)
        t, _aux = my.get_matches_for_standard(tgt, key) if key in my.mapping_data else (None, ())
        if s and t:
            out[s] = t
    return out


def game_bone(name, src, tgt, mapping):
    """*name*'s bone in the game skeleton: mapped, same-named, or the nearest such ancestor."""
    b = src.data.bones.get(name)
    while b is not None:
        hit = mapping.get(b.name) or (b.name if b.name in tgt.data.bones else None)
        if hit is not None:
            return hit
        b = b.parent
    return None


# ── building ────────────────────────────────────────────────────────────────

def _scale(src, record):
    if "mtk_unity_port_scale" in src:
        return src["mtk_unity_port_scale"]
    ref = record.get("ref_bone", "")
    z0 = record.get("ref_z", 0.0)
    if ref in src.data.bones and abs(z0) > 1e-6:
        return (src.matrix_world @ src.data.bones[ref].head_local).z / z0
    return 1.0


def _bound_groups(col, tgt, paths, *, allow_extra=False):
    """Match by the full ordered BoneName constraints, never the terminal alone."""
    from .. import re_chain_utils
    pending = {tuple(p.targets): p for p in paths}
    groups = {}
    for group in col.all_objects:
        if group.get("TYPE") != "RE_CHAIN_CHAINGROUP":
            continue
        nodes = re_chain_utils._group_nodes(group)
        refs = [n.constraints.get("BoneName") for n in nodes]
        actual = tuple(c.subtarget if c and c.target == tgt else "" for c in refs)
        path = pending.pop(actual, None)
        if path is None:
            if allow_extra:
                continue  # Users may have added other chains after conversion.
            raise ValueError(f"{group.name}: unexpected PhysBone bindings {actual}")
        groups[group] = (path, nodes)
    if pending:
        raise ValueError(f"Missing RE Chain for {next(iter(pending))}")
    return groups


def _set_frame(node, W):
    """Give the node's angle-limit frame the world rotation *W*."""
    frame = next((c for c in node.children if c.get("TYPE") == "RE_CHAIN_NODE_FRAME"), None)
    if frame is None or frame.parent is None:
        return False
    base = (frame.parent.matrix_world @ frame.matrix_parent_inverse).to_3x3().normalized()
    saved = frame.rotation_mode
    frame.rotation_mode = 'QUATERNION'
    frame.rotation_quaternion = (base.inverted() @ W).to_quaternion()
    frame.rotation_mode = saved
    return True


def _clsp_collection(context, chain_col, stem):
    """A new .clsp collection beside *chain_col*."""
    col = bpy.data.collections.new(stem + ".clsp")
    col.color_tag = "COLOR_02"
    col["~TYPE"] = "RE_CLSP_COLLECTION"
    parent = next((c for c in bpy.data.collections if chain_col.name in c.children), None)
    (parent or context.scene.collection).children.link(col)
    return col


def _collision_inputs(context, src, tgt, plan, groups, chain2, rep, existing, reserved=0, embedded_count=0):
    """Resolve just the shapes used by actual RE groups before spending any bits."""
    from ..chain_classifier import classify_heads
    heads = {p.targets[0]: tgt.data.bones[p.targets[0]] for p, _ in groups.values()}
    # A pendant can be parented to Chest. The region fallback alone must
    # not veto the explicit list as if this were a body-jiggle group.
    types = classify_heads(heads, {n for p, _ in groups.values() for n in p.targets},
                           region_defaults=False)
    users = {c: set() for c in plan.colliders}
    for g, (path, _) in groups.items():
        ch = plan.chains[path.component]
        if types.get(path.targets[0]) == "body_jiggle":
            if ch.colliders:
                rep["body_skipped"].append(path.targets[0])
            continue
        for c in ch.colliders:
            users[c].add(g)
    # A later physics stage must not depend on the currently selected presets.
    mapping = json.loads(tgt[KEY_BONES]) if KEY_BONES in tgt else bone_map(context, src, tgt)
    geometry = {}
    plane_factory = "createPlaneCollision" if chain2 else "createChainShapeCollision"
    plane_mod = next((m for k, m in sys.modules.items() if k.endswith("re_chain_shapes")
                      and hasattr(m, plane_factory)), None)
    for c, consumers in users.items():
        if not consumers:
            continue
        f = c.fields
        if f["insideBounds"]:
            # An outward push would invert this constraint. Keep the reference
            # in the source plan for a future constraint pass, not in CLSP.
            rep["inside_skipped"].append(c.name)
            continue
        if f["shapeType"] == 2 and plane_mod is None:
            rep["planes_skipped"].append(c.name)
            continue
        if c.bone is None:
            # Only a known scene-root plane may follow the game's root.
            # Do not guess from hips, outfit roots or legacy scenes lacking
            # the original grounding shift.
            root = tgt.data.bones.get("root")
            bone = root.name if (root and not root.parent and f["shapeType"] == 2
                                 and "mtk_unity_port_origin" in src) else None
        else:
            bone = game_bone(c.bone, src, tgt, mapping)
        if bone is None or f["shapeType"] not in (0, 1, 2):
            rep["collider_failed"].append(c.name)
            continue
        centre, axis, r, half = collider_world(src, c, plan.scale)
        kind = "plane" if f["shapeType"] == 2 else "capsule"
        if kind == "plane":
            # The first node is fixed. Orient toward the moving nodes if they
            # agree; do not silently reverse a plane shared by opposite sides.
            distances = [axis.dot(tgt.matrix_world @ tgt.data.bones[n].head_local - centre)
                         for g in consumers for n in groups[g][0].targets[1:]]
            side = collision_plan.plane_side(distances)
            if side < 0:
                axis = -axis
                rep["planes_flipped"].append(c.name)
            elif not side:
                rep["planes_mixed"].append(c.name)
        geometry[c] = (c.name, bone, kind, centre - axis * half, centre + axis * half,
                       max(r, MIN_RADIUS), axis)
    slots = collision_plan.allocate({c: users[c] for c in geometry}, chain2,
                                    occupied=[mask for _, mask in existing],
                                    reserved=reserved, embedded_count=embedded_count)
    rep["overflow"] = [c.name for c in geometry if c not in slots]
    return plane_mod, [(c, geometry[c], slots[c], users[c]) for c in slots]


def _make_colliders(context, tgt, col, entries, plane_mod, chain2, rep):
    """Create each physical shape separately. Only successful shapes enter masks."""
    from .. import ctc_port_ops
    tool = context.scene.re_chain_toolpanel
    saved = (tool.chainCollection, tool.chainFileType, tool.collisionShape)
    by_group, planes, used = {}, [], set()
    report = {"collider_failed": [], "unwritable_collider_fields": set()}
    header = None if chain2 else next((o for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_HEADER"), None)
    try:
        tool.chainCollection = col
        context.view_layer.objects.active = tgt
        if context.mode != 'POSE':
            bpy.ops.object.mode_set(mode='POSE')
        for i, (source, geometry, bit, users) in enumerate(entries):
            name, bone, kind, a, b, r, n = geometry
            inv = (tgt.matrix_world @ tgt.data.bones[bone].matrix_local).inverted()
            if kind == "plane":
                nl = (inv.to_3x3() @ n).normalized()
                pl = inv @ a
                bpy.ops.object.mode_set(mode='OBJECT')
                label = "COL_%03d_PLANE %s - %s" % (i, bone, name)
                if chain2:
                    root = plane_mod.createPlaneCollision(label, col, tgt, bone, nl, -nl.dot(pl))
                else:
                    # Embedded planes are header children with a local +Y
                    # normal. CLSP planes instead use +Z and a signed offset.
                    if header is None:
                        raise ValueError(f"{col.name}: missing chain header")
                    rotation = Vector((0, 1, 0)).rotation_difference(nl)
                    root = plane_mod.createChainShapeCollision(label, col, header, tgt, bone, "4", pl, rotation)
                planes.append((root, a, n))
                bpy.ops.object.mode_set(mode='POSE')
            else:
                shape = {"name": name, "begin_target": bone, "end_target": bone, "shape": "2",
                         "begin_radius": r, "end_radius": 0.0, "begin_offset": inv @ a, "end_offset": inv @ b}
                root = ctc_port_ops._build_collider(context, tgt, col, shape, report)
                if root is None:
                    continue
                root.name = "COL_%03d - %s > %s" % (i, bone, name)
            pg = root.re_chain_chaincollision
            if source.key:
                root["mtk_unity_collider"] = source.key
            pg.clspBitFlag0, pg.clspBitFlag1 = collision_plan.signed32(bit), 0
            if not chain2:
                pg.collisionFilterFlags = pg.clspBitFlag0
            used.add(bit)
            rep["colliders"] += 1
            for g in users:
                by_group.setdefault(g, {})[source] = bit
    finally:
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        tool.chainCollection, tool.chainFileType = saved[:2]
        if saved[2]:
            tool.collisionShape = saved[2]
    rep["collider_failed"] += report["collider_failed"]
    rep["slots"] = len(used)
    return by_group, planes, sum(used)


def _group_collision(group, nodes, slots, chain2, rep):
    """Write explicit collision switches, independent of a shared settings preset."""
    from .. import chain_convert, re_chain_utils
    table = chain_convert.GROUP_ATTR_FLAGS_CHAIN2 if chain2 else chain_convert.GROUP_ATTR_FLAGS_CHAIN
    gp = group.re_chain_chaingroup
    bits = 0
    for bit in slots.values():
        bits |= bit
    mask = collision_plan.signed32(bits)
    gp.clspFlags0, gp.clspFlags1 = mask, 0
    attr = int(gp.attrFlags) & ~(re_chain_utils._collision_bits(chain2) | table["CollisionDefault"])
    if bits:
        attr |= table["CollisionCharacter" if chain2 else "CollisionModel"]
    gp.attrFlags = attr
    if not chain2:
        gp.collisionFilterFlags = -1
    # PhysBone chooses sphere-vs-segment per collider. RE chooses once
    # per node, so prefer spheres for a mixed list and report the compromise.
    sphere_modes = {bool(c.fields.get("bonesAsSpheres")) for c in slots}
    if len(sphere_modes) > 1 and any(n.re_chain_chainnode.collisionShape == "2" for n in nodes):
        rep["mixed_spheres"].append(group.name)
    for i, node in enumerate(nodes):
        pg = node.re_chain_chainnode
        if not chain2:
            pg.collisionFilterFlags = mask
        if not bits or i == 0:
            pg.collisionShape = "0"
            pg.collisionRadius = MIN_RADIUS
        elif True in sphere_modes or pg.collisionShape == "0":
            pg.collisionShape = "1"


def pending_paths(tgt, col, plan):
    """Only a recorded append authorizes missing groups. Validate old
    paths first so broken constraints never get 'repaired' by duplicating."""
    from .workspace import PHYSICS
    first = tgt.get(PHYSICS)
    if first is None:
        if col is None:
            return plan.paths
        built, pending = plan.paths, []
    else:
        built, pending = [], []
        for p in plan.paths:
            (built if int(p.component.split(":")[0]) < first else pending).append(p)
    if built:
        if col is None:
            raise ValueError(f"Missing RE Chain for {built[0].targets}")
        _bound_groups(col, tgt, built, allow_extra=True)
    return pending


def build(context, game, src, tgt, sources, stem, *, append_to=None):
    """Chains and colliders on *tgt* (the game skeleton) from the PhysBones of *src*
    (the imported armature).  Returns a report dict, or raises ValueError."""
    raw = tgt.get(KEY_PLAN)
    if raw:
        plan = Plan.load(raw)
    else:
        plan = prepare_graft(src, sources)
        finish_graft(context, src, tgt, plan, legacy=True)
    clsp = None
    if append_to is not None:
        from ..quick_chain_ops import _own_collection
        from ..re_chain_utils import _existing_chain_paths
        from ..i18n import T
        plan.paths = pending_paths(tgt, append_to, plan)
        taken = {n for path in _existing_chain_paths(append_to) for n in path}
        shared = taken.intersection(n for p in plan.paths for n in p.targets)
        if shared:
            raise ValueError(T("core.unity_flow.bone_conflict").format(name=min(shared)))
        active = {p.component for p in plan.paths}
        plan.chains = {k: c for k, c in plan.chains.items() if k in active}
        shapes = {c for ch in plan.chains.values() for c in ch.colliders}
        plan.colliders = [c for c in plan.colliders if c in shapes]
        if game == "MHWS":
            clsp = _own_collection(tgt, "clsp", scene=context.scene)
    # Only collections created by this attempt may be rolled back. In
    # particular do not mistake an old, same-named collection for our own.
    created = []
    old_objects = set(bpy.data.objects)
    tool = context.scene.re_chain_toolpanel
    previous = (tool.chainCollection, tool.chainFileType)
    try:
        return _build(context, game, src, tgt, plan, stem, created, append_to, clsp)
    except Exception:
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        tool.chainCollection, tool.chainFileType = previous
        for col in (append_to, clsp):
            if col is not None:
                for obj in set(col.all_objects) - old_objects:
                    bpy.data.objects.remove(obj, do_unlink=True)
        for name in reversed(created):
            col = bpy.data.collections.get(name)
            if col is not None:
                for obj in list(col.all_objects):
                    if obj not in old_objects:
                        bpy.data.objects.remove(obj, do_unlink=True)
                bpy.data.collections.remove(col)
        raise


def _build(context, game, src, tgt, plan, stem, created, append_to=None, clsp=None):
    from .. import chain_convert, re_chain_utils
    from . import collision_scene
    rep = dict(chains=0, groups=0, colliders=0, limits=0, planes_skipped=[], collider_failed=[],
               missing_roots=plan.missing_roots, overflow=[], slots=0, skipped=plan.skipped, notes=plan.notes,
               body_skipped=[], inside_skipped=[], planes_flipped=[], planes_mixed=[], mixed_spheres=[],
               contacts=[], slot_conflicts=[], collection=None, clsp=None)
    if not plan.paths:
        return rep
    for path in plan.paths:
        missing = ([n for n in path.bones if n not in src.data.bones] +
                   [n for n in path.targets if n not in tgt.data.bones])
        if missing:
            raise ValueError(f"{path.component}: PhysBone plan no longer matches skeleton ({missing[0]})")
    explicit = [(path.targets[0], path.targets) for path in plan.paths]
    active = {p.component for p in plan.paths}
    rep["chains"] = len(active)
    k = plan.scale
    chain2 = chain_convert.is_chain2(game)
    # Snapshot before creating groups, whose temporary defaults include all bits.
    existing = collision_scene.occupied(context.scene, tgt) if game == "MHWS" and plan.colliders else []
    reserved = embedded_count = 0
    if append_to is not None:
        if chain2:
            for name, mask in existing:
                if name == append_to.name or (clsp is not None and name == clsp.name):
                    reserved |= mask
        else:
            for ob in append_to.all_objects:
                if ob.get("TYPE") in {"RE_CHAIN_COLLISION_SINGLE", "RE_CHAIN_COLLISION_CAPSULE_ROOT",
                                       "RE_CHAIN_COLLISION_PLANE", "RE_CHAIN_COLLISION_BOX"}:
                    embedded_count += 1
                    reserved |= ob.re_chain_chaincollision.collisionFilterFlags
                elif ob.get("TYPE") == "RE_CHAIN_NODE" and ob.re_chain_chainnode.collisionShape != "0":
                    reserved |= ob.re_chain_chainnode.collisionFilterFlags
    config = re_chain_utils.REChainConfig(
        chain_format=chain_convert.chain_ext(game),
        chain_file_type="chain2" if chain2 else "chain",
        auto_create_collection=append_to is None, collection_name=stem, settings_mode='GUESS',
        selected_collection=append_to.name if append_to is not None else "",
        tuning=chain_convert.chain2_header(game) if append_to is None else None,
        collider_filter_path=chain_convert.collider_filter(game),
        game=game, explicit_paths=explicit, created_collections=created)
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
    groups = _bound_groups(col, tgt, plan.paths, allow_extra=append_to is not None)
    plane_mod, entries = _collision_inputs(context, src, tgt, plan, groups, chain2, rep, existing,
                                           reserved, embedded_count)
    # Do not bind an empty CLSP to an equipment slot when the avatar has no
    # external shapes. Embedded RE4 collisions always belong to the chain.
    target = col
    if chain2 and entries:
        target = clsp or _clsp_collection(context, col, stem)
        if clsp is None:
            created.append(target.name)
    by_group, planes, used = _make_colliders(context, tgt, target, entries, plane_mod, chain2, rep)
    rep["slot_conflicts"] = collision_scene.conflicts(existing, used)
    if chain2 and entries:
        rep["clsp"] = target.name
    # per group: radii, collision bits, angle limits
    context.view_layer.objects.active = tgt
    from ..compat import op_available
    if op_available('re_chain', 'fix_angle_limit_frames'):
        tool = context.scene.re_chain_toolpanel
        tool.chainCollection = col
        try:
            with context.temp_override(selected_objects=list(groups)):
                bpy.ops.re_chain.fix_angle_limit_frames()
        except RuntimeError:
            pass
    context.view_layer.update()
    for g, (path, nodes) in groups.items():
        ch = plan.chains[path.component]
        g["mtk_unity_physbone"] = path.component
        rep["groups"] += 1
        f = ch.fields
        _group_collision(g, nodes, by_group.get(g, {}), chain2, rep)
        if chain2 and f.get("colliderRefsEmpty") and not ch.colliders:
            g["mtk_unity_no_colliders"] = path.targets[-1]
        for i, node in enumerate(nodes):
            np_ = node.re_chain_chainnode
            bone = path.source(i)
            t = path.sample(i)
            if np_.collisionShape != "0":
                np_.collisionRadius = max(abs(f.get("radius", 0.0)) * physbone.curve_eval(f.get("radiusCurve"), t) * k,
                                          MIN_RADIUS)
            last = i == len(nodes) - 1 or bone is None
            lim = None if last else limit_frame(src, ch, bone, path.source(i + 1), t)
            if lim is None:
                np_.angleMode, np_.angleLimitRad = "0", 0.0
                continue
            mode, angle, ratio_d, W = lim
            np_.angleMode, np_.angleLimitRad = mode, angle
            if mode == "4" and hasattr(np_, "angleLimitDistance"):
                np_.angleLimitDistance = ratio_d
            if _set_frame(node, W):
                rep["limits"] += 1
    if game == "MHWS":                       # calibrated against MH Wilds' chain2 only
        rep["settings"] = _apply_kinematics(context, col, {g: plan.chains[p.component] for g, (p, _) in groups.items()})
    if rep["colliders"]:
        from .. import rest_clearance
        context.view_layer.update()
        contacts = rest_clearance.check(col, tgt, [target] if chain2 else [], groups, planes,
                                        wilds=game == "MHWS")
        # VRC authors sometimes rely on contact at rest. Diagnose, do not
        # silently shrink curves or remove a group's only collision channel.
        rep["contacts"] = [c["node"].name for c in contacts]
    return rep


def _copy_props(src, dst, skip=("id", "name", "rna_type")):
    """Every plain property of one PropertyGroup onto another (collections item by item)."""
    for p in src.bl_rna.properties:
        k = p.identifier
        if k in skip or p.is_readonly and p.type != 'COLLECTION':
            continue
        if p.type == 'COLLECTION':
            dcol = getattr(dst, k)
            dcol.clear()
            for item in getattr(src, k):
                _copy_props(item, dcol.add(), skip=("rna_type",))
        elif p.type != 'POINTER':
            try:
                setattr(dst, k, getattr(src, k))
            except (AttributeError, TypeError, ValueError):
                pass


def _apply_kinematics(context, col, spec):
    """Each PhysBone group's Chain Settings from its PhysBone (``physbone_kinematics``):
    groups whose mapped values agree share one settings object, a copy of the part
    preset's with the mapped fields written over it.  Returns the settings count."""
    from . import physbone_kinematics as pk
    from ..compat import op_available
    if pk.FIELDS is None or not op_available('re_chain', 'create_chain_settings'):
        return 0
    clusters = {}
    for g in [o for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_CHAINGROUP"]:
        hit = spec.get(g)
        cs = g.parent
        if hit is None or cs is None or getattr(cs, "re_chain_chainsettings", None) is None:
            continue
        mapped = pk.chain2_settings(hit.fields)
        clusters.setdefault((cs.name, pk.settings_key(mapped)), (cs, mapped, []))[2].append(g)
    tool = context.scene.re_chain_toolpanel
    saved = (tool.chainCollection, tool.chainFileType)
    used = {}
    made = 0
    try:
        tool.chainCollection, tool.chainFileType = col, "chain2"
        for (cs_name, _key), (cs, mapped, groups) in clusters.items():
            if cs_name not in used:          # the first cluster takes the preset's own object
                used[cs_name] = True
                target = cs
            else:
                before = {o.name for o in col.all_objects}
                if bpy.ops.re_chain.create_chain_settings() != {'FINISHED'}:
                    continue
                new = [o for o in col.all_objects if o.name not in before
                       and o.get("TYPE") == "RE_CHAIN_CHAINSETTINGS"]
                if not new:
                    continue
                target = new[0]
                _copy_props(cs.re_chain_chainsettings, target.re_chain_chainsettings)
                if cs.parent is not None and target.parent is not cs.parent:
                    target.parent = cs.parent
                for g in groups:
                    wm = g.matrix_world.copy()
                    g.parent = target
                    g.matrix_world = wm
            pg = target.re_chain_chainsettings
            for k, v in mapped.items():
                try:
                    setattr(pg, k, v)
                except (AttributeError, TypeError, ValueError):
                    print(f"[PhysBone] Chain Settings field not set: {k}", file=sys.stderr)
            made += 1
    finally:
        tool.chainCollection, tool.chainFileType = saved
    return made
