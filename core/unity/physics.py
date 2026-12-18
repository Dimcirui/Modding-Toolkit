"""VRC PhysBones and their colliders as RE Engine chains and colliders.

Runs on the game skeleton quick make converted to; the Unity data comes back
from the prefabs the import recorded (``import_ops.read_source``).  What is
carried over (REE-Modding-Skill ``sources/vrchat/03-physbone.md``):

* chains: one group per root-to-leaf path of each enabled PhysBone (the root and
  every descendant, minus the ignored bones); later paths start below the branch
  point.  Built by the toolkit's chain builder (``re_chain_utils``), so header,
  collider filter, node shapes per part type and Exe Order are the ones-click's;
* node radius = PhysBone radius x radius curve x port scale; a PhysBone that
  lists no colliders has no node shapes and CLSP Flags A 0 (``allowCollision``
  is not read: it only lets colliders outside the list, other players' hands, in),
  and so do the part types that collide with nothing (breasts, hips, ears, bouncy
  accessories), whatever colliders their PhysBone lists;
* angle limits: Angle -> cone, Hinge -> hinge, Polar -> oval, angle x 2, the
  frame from the bone's rest rotation, ``limitRotation`` and the next bone;
* colliders: every collider an enabled PhysBone lists, one shape and one bit
  each (at most 32): sphere = capsule of zero length, capsule along its local Y,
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

import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector

from . import import_ops, physbone, prefab_scene

#: Unity world vector u -> Blender world Cm @ u (left-handed Y-up -> right-handed Z-up)
Cm = Matrix(((-1, 0, 0), (0, 0, -1), (0, 1, 0)))
#: Unity bone frame = Blender bone frame @ K0 (legacy FBX importer, bone axes kept)
K0 = Matrix(((1, 0, 0), (0, 0, 1), (0, -1, 0)))
MAX_COLLIDERS = 32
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
    __slots__ = ("bone", "chain", "fields", "name")

    def __init__(self, bone, chain, fields, name):
        self.bone, self.chain, self.fields, self.name = bone, chain, fields, name


class Chain:
    __slots__ = ("root", "ignore", "fields", "colliders")

    def __init__(self, root, ignore, fields, colliders):
        self.root, self.ignore, self.fields, self.colliders = root, ignore, fields, colliders


def gather(sources, record, bones):
    """``(chains, colliders, notes)`` from the recorded prefabs; *bones* is the set
    of the source armature's bone names (the body's names after merging)."""
    notes = {}
    reader = prefab_scene.Reader(import_ops._asset_path(sources.guids), notes)
    names = record.get("names", {})
    primary = os.path.normcase(record.get("fbx", ""))
    prefabs = [record["prefab"]] + list(record.get("outfits", ()))
    chains, colliders, by_comp = [], [], {}
    for k, path in enumerate(prefabs):
        if not os.path.isfile(path):
            notes["prefab not found: " + path] = 1
            continue
        sc = reader.read(path)
        fbx_of_scope = {os.path.normcase(m.path) for m in sc.models}
        own_paths = [p for p in names if p in fbx_of_scope] or list(names)

        def bone_name(go):
            """The armature bone *go* is, or None."""
            if go.fbx is not None and go.node >= 0:
                p, n = os.path.normcase(go.fbx.path), go.fbx.nodes[go.node].name
                hit = n if p == primary else names.get(p, {}).get(n)
                return hit if hit in bones else None
            for p in own_paths:                      # an unpacked prefab's object, named as its bone
                hit = names[p].get(go.name)
                if hit in bones:
                    return hit
            return go.name if go.name in bones else None

        def anchor(go):
            """(bone, [own transforms from the bone down to *go*]) or (None, [])."""
            chain = []
            while go is not None:
                b = bone_name(go)
                if b is not None:
                    return b, list(reversed(chain))
                chain.append(go.tf or ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0), (1.0, 1.0, 1.0)))
                go = go.parent
            return None, []

        for c in sc.comps.values():
            if c.kind != "MonoBehaviour" or not physbone.is_collider(c.text) or c.owner is None:
                continue
            go = prefab_scene._root(sc, c)
            b, offs = anchor(go)
            f = physbone.read_collider(c.text)
            if f["insideBounds"] and f["radius"] <= 0:   # pins an aim bone: a jcns Aim, not a collider
                continue
            if b is not None:
                by_comp[id(c)] = Collider(b, offs, f, go.name)
        for c in sc.comps.values():
            if c.kind != "MonoBehaviour" or not c.live() or not physbone.is_physbone(c.text):
                continue
            root = prefab_scene._root(sc, c)
            rb = bone_name(root) if root is not None else None
            if rb is None:                           # its bones were removed or not imported
                notes["skipped"] = notes.get("skipped", 0) + 1
                continue
            ignore = {n for n in (bone_name(o) for o in prefab_scene._refs(sc, c.text, "ignoreTransforms")) if n}
            cols = []
            for fid in physbone.collider_refs(c.text):
                comp = sc.comps.get(fid) if fid else None
                if comp is not None and id(comp) in by_comp:
                    col = by_comp[id(comp)]
                    if col not in colliders:
                        colliders.append(col)
                    cols.append(col)
            chains.append(Chain(rb, ignore, physbone.read_physbone(c.text), cols))
    return chains, colliders, notes


# ── geometry ────────────────────────────────────────────────────────────────

def unity_frame(arm, bone):
    """(Unity frame as a Blender-world rotation, head in Blender world) of *bone*."""
    m = arm.matrix_world @ arm.data.bones[bone].matrix_local
    return m.to_3x3().normalized() @ K0, m.translation.copy()


def collider_world(arm, col, k):
    """(centre, unit axis, radius, half length, lossy scale) of *col* in Blender world."""
    F, p = unity_frame(arm, col.bone)
    R = F                                            # Blender-world rotation of the frame so far
    scale = Vector((1.0, 1.0, 1.0))
    for pos, rot, scl in col.chain:
        lp = Vector((pos[0] * scale.x, pos[1] * scale.y, pos[2] * scale.z))
        p = p + R @ (Cm @ lp) * k
        R = R @ (Cm @ _uq(rot) @ Cm.transposed())
        scale = Vector((scale.x * scl[0], scale.y * scl[1], scale.z * scl[2]))
    f = col.fields
    lp = Vector(f["position"])
    lp = Vector((lp.x * scale.x, lp.y * scale.y, lp.z * scale.z))
    centre = p + R @ (Cm @ lp) * k
    R = R @ (Cm @ _uq(f["rotation"]) @ Cm.transposed())
    axis = (R @ (Cm @ Vector((0.0, 1.0, 0.0)))).normalized()
    sc = [abs(x) for x in scale]
    if f["shapeType"] == 1:
        r = f["radius"] * max(sc[0], sc[2]) * k
        half = max(f["height"] * sc[1] * k / 2.0 - r, 0.0)
    else:
        r, half = f["radius"] * max(sc) * k, 0.0
    return centre, axis, r, half


def chain_paths(arm, chain):
    """Root-to-leaf bone paths of *chain* in *arm*; later paths start below the branch point."""
    bones = arm.data.bones
    if chain.root not in bones:
        return []
    leaves, stack, member = [], [bones[chain.root]], []
    while stack:
        b = stack.pop()
        if b.name in chain.ignore and b.name != chain.root:
            continue
        member.append(b.name)
        kids = [c for c in b.children if c.name not in chain.ignore]
        if not kids:
            leaves.append(b)
        stack.extend(reversed(kids))
    used, out = set(), []
    for leaf in sorted(leaves, key=lambda b: member.index(b.name)):
        path, b = [], leaf
        while b is not None:
            path.append(b.name)
            if b.name == chain.root:
                break
            b = b.parent
        path = [n for n in reversed(path) if n not in used]
        used.update(path)
        if len(path) >= 2:
            out.append(path)
    return out


def depth_ratio(arm, chain):
    """{bone: depth / deepest depth} over the chain (0 at the root), as PhysBone curves read it."""
    bones = arm.data.bones
    depth, stack = {}, [(chain.root, 0)]
    while stack:
        n, d = stack.pop()
        if n not in bones or (n in chain.ignore and n != chain.root):
            continue
        depth[n] = d
        stack.extend((c.name, d + 1) for c in bones[n].children)
    deepest = max(depth.values(), default=0) or 1
    return {n: d / deepest for n, d in depth.items()}


def limit_frame(src, chain, bone, next_bone, t):
    """(angle mode, angle, oval ratio, frame world rotation) of the node on *bone*, or None
    for no limit.  *next_bone* None: the segment is the PhysBone's endpoint offset."""
    f = chain.fields
    lt = f.get("limitType", 0)
    if not lt:
        return None
    F, head = unity_frame(src, bone)
    if next_bone is not None and next_bone in src.data.bones:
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
    ref = record.get("ref_bone", "")
    z0 = record.get("ref_z", 0.0)
    if ref in src.data.bones and abs(z0) > 1e-6:
        return (src.matrix_world @ src.data.bones[ref].head_local).z / z0
    return 1.0


def _terminal(group):
    con = next((c for c in group.constraints if c.type == 'COPY_LOCATION'), None)
    return con.subtarget if con is not None else None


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


def _make_colliders(context, tgt, col, shapes, rep):
    """Shapes [(name, bone, kind, a, b, r, normal)] in Blender world -> objects with one bit each."""
    from .. import ctc_port_ops
    plane_mod = next((m for k, m in sys.modules.items() if k.endswith("re_chain_shapes")
                      and hasattr(m, "createPlaneCollision")), None)
    tool = context.scene.re_chain_toolpanel
    saved = (tool.chainCollection, tool.chainFileType, tool.collisionShape)
    made = []
    report = {"collider_failed": [], "unwritable_collider_fields": set()}
    try:
        tool.chainCollection = col
        context.view_layer.objects.active = tgt
        if context.mode != 'POSE':
            bpy.ops.object.mode_set(mode='POSE')
        for i, (name, bone, kind, a, b, r, n) in enumerate(shapes):
            inv = (tgt.matrix_world @ tgt.data.bones[bone].matrix_local).inverted()
            bit = 1 << i
            if kind == "plane":
                if plane_mod is None:
                    rep["planes_skipped"].append(name)
                    made.append(None)
                    continue
                nl = (inv.to_3x3() @ n).normalized()
                pl = inv @ a
                if context.mode != 'OBJECT':
                    bpy.ops.object.mode_set(mode='OBJECT')
                o = plane_mod.createPlaneCollision("COL_%02d_PLANE %s - %s" % (i, bone, name), col, tgt, bone,
                                                   nl, -nl.dot(pl))
                o.re_chain_chaincollision.clspBitFlag0 = bit
                made.append(o)
                bpy.ops.object.mode_set(mode='POSE')
                continue
            s = {"name": name, "begin_target": bone, "end_target": bone, "shape": "2",
                 "begin_radius": r, "end_radius": 0.0, "begin_offset": inv @ a, "end_offset": inv @ b}
            root = ctc_port_ops._build_collider(context, tgt, col, s, report)
            if root is not None:
                root.re_chain_chaincollision.clspBitFlag0 = bit
                root.name = "COL_%02d - %s > %s" % (i, bone, name)
            made.append(root)
    finally:
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        tool.chainCollection, tool.chainFileType = saved[:2]
        if saved[2]:
            tool.collisionShape = saved[2]
    rep["collider_failed"] += report["collider_failed"]
    return made


def build(context, game, src, tgt, sources, stem):
    """Chains and colliders on *tgt* (the game skeleton) from the PhysBones of *src*
    (the imported armature).  Returns a report dict, or raises ValueError."""
    from .. import chain_convert, re_chain_utils
    record = import_ops.read_source(src)
    if record is None:
        raise ValueError("no Unity source recorded on " + src.name)
    rep = dict(chains=0, groups=0, colliders=0, limits=0, planes_skipped=[], collider_failed=[],
               missing_roots=[], too_many=0, skipped=0, collection=None, clsp=None)
    chains, colliders, notes = gather(sources, record, set(src.data.bones.keys()))
    rep["skipped"] = notes.pop("skipped", 0)
    rep["notes"] = notes
    k = _scale(src, record)
    mapping = bone_map(context, src, tgt)
    if len(colliders) > MAX_COLLIDERS:
        rep["too_many"] = len(colliders) - MAX_COLLIDERS
        colliders = colliders[:MAX_COLLIDERS]
    # colliders in Blender world, on the game skeleton's bones
    shapes, bit_of = [], {}
    for col in colliders:
        bone = game_bone(col.bone, src, tgt, mapping)
        if bone is None:
            rep["collider_failed"].append(col.name)
            continue
        centre, axis, r, half = collider_world(src, col, k)
        kind = "plane" if col.fields["shapeType"] == 2 else "capsule"
        a, b = (centre, centre) if kind == "plane" else (centre - axis * half, centre + axis * half)
        bit_of[id(col)] = 1 << len(shapes)
        shapes.append((col.name, bone, kind, a, b, max(r, MIN_RADIUS), axis))
    # chain paths on the game skeleton (chain bones keep their source names)
    explicit, spec = [], {}
    for ch in chains:
        if ch.root not in tgt.data.bones:
            rep["missing_roots"].append(ch.root)
            continue
        ratio = depth_ratio(src, ch)
        for path in chain_paths(tgt, ch):
            explicit.append((ch.root, path))
            spec[path[-1]] = (ch, path, ratio)
        rep["chains"] += 1
    if not explicit:
        return rep
    chain2 = chain_convert.is_chain2(game)
    config = re_chain_utils.REChainConfig(
        chain_format=chain_convert.chain_ext(game),
        chain_file_type="chain2" if chain2 else "chain",
        auto_create_collection=True, collection_name=stem, settings_mode='GUESS',
        tuning=chain_convert.chain2_header(game), collider_filter_path=chain_convert.collider_filter(game),
        game=game, explicit_paths=explicit)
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
    # colliders: a .clsp beside it for chain2, the .chain itself for RE4
    target = _clsp_collection(context, col, stem) if chain2 else col
    made = _make_colliders(context, tgt, target, shapes, rep)
    rep["colliders"] = sum(1 for o in made if o is not None)
    rep["clsp"] = target.name if chain2 else None
    # per group: radii, collision bits, angle limits
    context.view_layer.objects.active = tgt
    from ..compat import op_available
    if op_available('re_chain', 'fix_angle_limit_frames'):
        tool = context.scene.re_chain_toolpanel
        tool.chainCollection = col
        try:
            bpy.ops.re_chain.fix_angle_limit_frames()
        except RuntimeError:
            pass
    context.view_layer.update()
    for g in [o for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_CHAINGROUP"]:
        hit = spec.get(_terminal(g))
        if hit is None:
            continue
        ch, path, ratio = hit
        rep["groups"] += 1
        f = ch.fields
        bits = 0
        for c in ch.colliders:
            bits |= bit_of.get(id(c), 0)
        gp = g.re_chain_chaingroup
        nodes = re_chain_utils._group_nodes(g)
        # allowCollision is about colliders outside this list (other players' hands);
        # the listed ones always collide.  Except in a group the one-click left without
        # any node shape: breasts, hips, ears, bouncy accessories collide with nothing
        # (chain-skill), whatever colliders the PhysBone lists.
        silent = all(n.re_chain_chainnode.collisionShape == "0" for n in nodes)
        collide = bits != 0 and not silent
        for i, node in enumerate(nodes):
            np_ = node.re_chain_chainnode
            bone = path[i] if i < len(path) else None
            t = ratio.get(bone, 1.0) if bone else 1.0
            if not collide:
                if np_.collisionShape != "0":
                    np_.collisionShape = "0"
                np_.collisionRadius = MIN_RADIUS
            elif np_.collisionShape != "0":
                np_.collisionRadius = max(abs(f.get("radius", 0.0)) * physbone.curve_eval(f.get("radiusCurve"), t) * k,
                                          MIN_RADIUS)
            last = i == len(nodes) - 1 or bone is None
            lim = None if last else limit_frame(src, ch, bone, path[i + 1] if i + 1 < len(path) else None, t)
            if lim is None:
                np_.angleMode, np_.angleLimitRad = "0", 0.0
                continue
            mode, angle, ratio_d, W = lim
            np_.angleMode, np_.angleLimitRad = mode, angle
            if mode == "4" and hasattr(np_, "angleLimitDistance"):
                np_.angleLimitDistance = ratio_d
            if _set_frame(node, W):
                rep["limits"] += 1
        if hasattr(gp, "clspFlags0"):
            gp.clspFlags0 = bits if collide else 0
        if hasattr(gp, "clspFlags1"):
            gp.clspFlags1 = 0
    if game == "MHWS":                       # calibrated against MH Wilds' chain2 only
        rep["settings"] = _apply_kinematics(context, col, spec)
    if not chain2:
        chain_convert.apply_own_collider_filters(col)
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
        hit = spec.get(_terminal(g))
        cs = g.parent
        if hit is None or cs is None or getattr(cs, "re_chain_chainsettings", None) is None:
            continue
        mapped = pk.chain2_settings(hit[0].fields)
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
