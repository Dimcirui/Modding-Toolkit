"""Give a ported rig the target game's own frames on the bones that sit at a tilt.

An animation channel is the bone's full local transform against its parent, and the
body chain carries rotation channels only.  So every bone animation drives must have
the frame the target's own character has *relative to the mesh it carries*: the game
puts the frame where its vanilla rig has it, and the mesh follows the frame.  The port
used to keep the source game's frames, which is harmless where both games agree and
a fixed rotation of the mesh where they do not (Karin, MHWilds -> RE4: thumbs 45 / 39 /
37 degrees off Leon's, clavicles 15, Neck_0 10; checked in-game 2026-12-06, the ported
mod with Leon's frames looks right).

Which bones: every body-chain role (``core.skeleton_roles``) of the target's reference
skeleton; no bone names are listed here.  Where the two rigs already agree -- both
T-posed onto ``_REE_ZERO_BASIS @ C`` -- the change is below :data:`EPS_DEG` and the bone
is left alone, so in practice it is the bones the target holds at a tilt (more than
:data:`TOLERANCE_DEG` off its basis: spine, neck, head, clavicles, thumbs per
docs/research/generic-skeleton/rest_mats/rest_dump.json, values per game and in RE4 per
character) plus the bones the *source* holds at a tilt where the target does not --
MHWilds' thumbs ported to MH Rise, whose thumbs are upright, have to come upright too.

Where the target frames come from: the game's skeleton spec
(``assets/skeleton_specs/<game>.json``, one entry per bundled reference skeleton, read
through ``core.skeleton_spec.reference_frames``), which ``scripts/gen_reference_frames.py``
measured with :func:`measure_reference` -- each frame stored relative to
``_REE_ZERO_BASIS @ C``.  A reference the spec has no entry for (one a user added) is
measured at port time instead, the way every port did before.

How: the ported rig is T-posed on a throwaway copy, and each such bone gets the
bone-local rotation ``D`` that turns the copy's frame into the reference's T-posed one.  ``D`` is right-multiplied onto the rig's rest frame,
which is pose-independent for the same reason the cross-convention C is: posing only
left-multiplies the frame.  Heads, lengths and the mesh stay where they are.

The T-pose writes a fixed frame onto the feet, toes, hands and fingers outright, so the
comparison above cannot see those bones; they are compared on the rest frames before
the T-pose, each against its parent, and only an axis relabel is taken
(:func:`zeroed_deltas`) -- what a mapping that brings another bone's frame looks like
(RE4 -> MHWilds: Leon's ``L_ToeEnd`` onto ``L_Toe``).

Anything stored in such a bone's local space has to be re-expressed by the same ``D``:
the chain / clsp colliders bound to it (``compensate_colliders``).  jcns constraints
read and write bone-local rotations and are not converted; ``jcns_references`` lists
the ones that name a re-framed bone so the port can report them.
"""

import math

import bpy
from mathutils import Matrix

#: A reference bone further than this from its convention basis counts as tilted
#: (reported; the rule itself does not depend on it).
TOLERANCE_DEG = 1.0

#: A change smaller than this is not written.
EPS_DEG = 0.01

#: A bone the T-pose sets outright is only re-framed when its difference is within
#: this of an axis relabel (:func:`zeroed_deltas`).  Measured on Karin: a mapping that
#: brings another bone's frame (RE4 -> MHWilds toes) is a relabel to 0.0 degrees; the
#: pose differences mixed in elsewhere leave 1 to 40 (wrists, finger curl, and the
#: forearm, whose A-pose bend reads as 60-70 degrees off).
ZEROED_MAX_RESIDUAL_DEG = 5.0

#: Plumbing, not anatomy: the file origin, never animated as a body bone.
_SKIP_ROLES = frozenset({"root"})

#: RE-Chain-Editor's collision object markers (same set as ``chain_convert``'s
#: ``COLLISION_OBJECT_TYPES``; restated to keep this module free of the chain side).
_COLLISION_TYPES = frozenset({
    "RE_CHAIN_COLLISION_SINGLE",
    "RE_CHAIN_COLLISION_CAPSULE_ROOT",
    "RE_CHAIN_COLLISION_CAPSULE_START",
    "RE_CHAIN_COLLISION_CAPSULE_END",
    "RE_CHAIN_COLLISION_PLANE",
    "RE_CHAIN_COLLISION_BOX",
})

#: The tag a property set on an armature after a port: the bones re-framed, so a later
#: chain port can tell (read by nothing at export time).
FRAMED_PROP = "mt_reference_frames"

#: The last run's :func:`zeroed_deltas` measurements, for inspection only.
LAST_ZEROED = {}


class _Bone:
    __slots__ = ("name", "parent", "head")

    def __init__(self, name, parent, head):
        self.name, self.parent, self.head = name, parent, head


def world_rot(arm_obj, name):
    """A bone's rest frame in world space, scale removed."""
    m = (arm_obj.matrix_world @ arm_obj.data.bones[name].matrix_local).to_3x3()
    m.normalize()
    return m


def angle_deg(a, b):
    """The rotation angle between two orthonormal 3x3 frames, in degrees."""
    q = (a.transposed() @ b).to_quaternion()
    deg = math.degrees(q.angle)
    return min(deg, 360.0 - deg)


def _corrections(arm_obj, game_code):
    """The full per-bone C for *game_code* (T-pose table plus supplement)."""
    from .pose_ops import _REE_BONE_CORRECTION, _REE_C_SUPPLEMENT, _has_reme_re9_axes
    if _has_reme_re9_axes(arm_obj):
        return {}
    out = dict(_REE_C_SUPPLEMENT.get(game_code) or {})
    out.update(_REE_BONE_CORRECTION.get(game_code) or {})
    return out


def body_roles(arm_obj):
    """``{bone: role key}`` for *arm_obj*'s body-chain bones, or ``{}``."""
    from . import skeleton_roles
    mw = arm_obj.matrix_world
    bones = [_Bone(b.name, b.parent.name if b.parent else "", tuple(mw @ b.head_local))
             for b in arm_obj.data.bones]
    res = skeleton_roles.resolve(bones)
    if res is None:
        return {}
    return {n: key for key, names in res.roles.items() if key not in _SKIP_ROLES
            for n in names}


def _basis(c):
    from .pose_ops import _REE_ZERO_BASIS
    return _REE_ZERO_BASIS @ Matrix(c) if c is not None else _REE_ZERO_BASIS


def _rows(m):
    return [[float(v) for v in row] for row in m]


def measure_reference(ref_arm, ref_rest):
    """What a port needs from a reference skeleton, as plain data (the skeleton spec's
    per-reference entry).

    *ref_arm* must be **T-posed**; *ref_rest* is its :func:`rest_frames` as imported,
    before the T-pose.  Returns::

        {"game": code,
         "targets": {bone: {"role": key, "C": 3x3 or None,
                            "frame": 3x3, "off_deg": degrees}},
         "zeroed": [bone, ...],
         "rest_local": {bone: [parent, 3x3]}}

    *frame* is the bone's T-posed world rotation relative to its basis
    ``_REE_ZERO_BASIS @ C`` (``basis^T @ R``; the basis is a signed permutation, so
    the round trip is exact).  *zeroed*: the bones whose frame against their parent
    the T-pose changed.  *rest_local*: each target bone's rest rotation against its
    parent, before the T-pose (:func:`zeroed_deltas`).
    """
    from .pose_ops import _detect_ree_game
    code = _detect_ree_game(ref_arm)
    corr = _corrections(ref_arm, code)
    roles = body_roles(ref_arm)
    targets = {}
    for name, role in roles.items():
        r = world_rot(ref_arm, name)
        c = corr.get(name)
        basis = _basis(c)
        targets[name] = {"role": role,
                         "C": [list(row) for row in c] if c is not None else None,
                         "frame": _rows(basis.transposed() @ r),
                         "off_deg": angle_deg(r, basis)}
    rest_local = {}
    for name in roles:
        parent = ref_rest.get(name, (None,))[0]
        if parent is None or parent not in ref_rest:
            continue
        rest_local[name] = [parent, _rows(ref_rest[parent][1].transposed() @ ref_rest[name][1])]
    return {"game": code, "targets": targets,
            "zeroed": sorted(_zeroed_by_tpose(ref_rest, ref_arm)),
            "rest_local": rest_local}


class ReferenceFrames:
    """:func:`measure_reference`'s data, as the matrices the port works with.

    *targets*     ``{bone: (world rotation, degrees off basis)}``
    *zeroed*      the bones the reference's T-pose set outright
    *rest_local*  ``{bone: (parent, rest rotation against the parent)}``
    """

    def __init__(self, data):
        self.game = data.get("game")
        self.targets = {name: (_basis(t["C"]) @ Matrix(t["frame"]), t["off_deg"])
                        for name, t in data["targets"].items()}
        self.zeroed = frozenset(data["zeroed"])
        self.rest_local = {n: (p, Matrix(m)) for n, (p, m) in data["rest_local"].items()}


def spec_reference_frames(game_code, ref_file):
    """The skeleton spec's :class:`ReferenceFrames` for *ref_file*, or None when the
    spec has no entry for it."""
    from . import skeleton_spec
    data = skeleton_spec.reference_frames(game_code, ref_file)
    return ReferenceFrames(data) if data is not None else None


def reference_frames(ref_arm):
    """``{bone: (world rotation, degrees off basis)}`` for the body-chain bones of a
    **T-posed** reference skeleton."""
    return ReferenceFrames(measure_reference(ref_arm, rest_frames(ref_arm))).targets


def tilted(targets, tol_deg=TOLERANCE_DEG):
    """The bones of :func:`reference_frames`' result more than *tol_deg* off basis."""
    return {n: off for n, (_r, off) in targets.items() if off > tol_deg}


def frame_deltas(probe_arm, targets, eps_deg=EPS_DEG):
    """``{bone: D}`` with ``world_rot(probe) @ D == target``, for bones *probe_arm* has.

    *probe_arm* is a T-posed copy of the rig to change; *targets* is
    :func:`reference_frames`' result.  Bones already within *eps_deg* are left out.
    """
    out = {}
    for name, (target, _off) in targets.items():
        if name not in probe_arm.data.bones:
            continue
        d = world_rot(probe_arm, name).transposed() @ target
        if angle_deg(Matrix.Identity(3), d) > eps_deg:
            out[name] = d
    return out


def apply_frame_deltas(arm_obj, deltas):
    """Right-multiply each named bone's rest frame by its ``D``; returns the count.

    Rest-only, written on edit bones with the pose at identity, so no vertex moves
    (see ``mesh_port_ops.apply_corrections``).  Children connected to a changed bone
    are disconnected first, or its new tail would drag their heads; every head is
    checked afterwards and a move raises rather than ship a re-shaped rig.
    """
    if not deltas:
        return 0
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='EDIT')
    changed = 0
    try:
        eb = arm_obj.data.edit_bones
        heads = {b.name: b.head.copy() for b in eb}
        for name in deltas:
            e = eb.get(name)
            if e is None:
                continue
            for child in e.children:
                child.use_connect = False
        for name, d in deltas.items():
            e = eb.get(name)
            if e is None:
                continue
            length = e.length
            m = e.matrix.to_3x3()
            m.normalize()
            m = (m @ d).to_4x4()
            m.translation = heads[name]
            e.matrix = m
            e.length = length
            changed += 1
        moved = [b.name for b in eb if (b.head - heads[b.name]).length > 1e-6]
        if moved:
            raise RuntimeError(f"re-framing moved bone heads: {moved[:5]}")
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    return changed


def _bound_bone(obj, arm_obj):
    """The bone *obj*'s ``BoneName`` Child Of names on a rig sharing *arm_obj*'s data.

    Compared by armature **data**, not object: a model split into parts keeps one
    armature data block under several objects (Karin's RE4 body / hair / head), and a
    hair chain bound to the hair object moves with the body object's re-framing.
    """
    con = obj.constraints.get("BoneName")
    if con is None or con.type != 'CHILD_OF':
        return None
    target = getattr(con, "target", None)
    data = getattr(target, "data", None)
    if data is None or data.name != arm_obj.data.name:
        return None
    return con.subtarget or None


def compensate_colliders(arm_obj, deltas):
    """Re-express the colliders bound to re-framed bones so they stay put in the world.

    RE-Chain-Editor keeps a collider's offset and rotation as the object's own
    transform in its bone's space (a ``BoneName`` Child Of): the file's pos /
    rotOffset, a capsule end's position, a plane's normal, a box's axes.  The bone's
    frame becoming ``R @ D`` therefore needs the transform to become ``D^-1 @ T``.
    Scale (radii, box half extents) is in the object's own axes and is untouched.
    Returns ``[(object, bone)]`` for what was changed.
    """
    done = []
    roots = set()
    for obj in bpy.data.objects:
        if obj.get("TYPE") not in _COLLISION_TYPES:
            continue
        bone = _bound_bone(obj, arm_obj)
        if bone is None or bone not in deltas:
            continue
        inv = deltas[bone].transposed().to_4x4()
        obj.matrix_basis = inv @ obj.matrix_basis
        done.append((obj.name, bone))
        if obj.get("TYPE") in ("RE_CHAIN_COLLISION_CAPSULE_START",
                               "RE_CHAIN_COLLISION_CAPSULE_END") and obj.parent is not None:
            roots.add(obj.parent)
        elif obj.get("TYPE") == "RE_CHAIN_COLLISION_SINGLE":
            pg = getattr(obj, "re_chain_chaincollision", None)
            if pg is not None:
                pg.collisionOffset = obj.location
    # The root mirrors its two ends' positions (what syncCollisionOffsets writes on
    # export); kept in step so a reader of the property sees the same numbers.
    for root in roots:
        pg = getattr(root, "re_chain_chaincollision", None)
        if pg is None:
            continue
        for child in root.children:
            if child.get("TYPE") == "RE_CHAIN_COLLISION_CAPSULE_START":
                pg.collisionOffset = child.location
            elif child.get("TYPE") == "RE_CHAIN_COLLISION_CAPSULE_END":
                pg.endCollisionOffset = child.location
    return done


def _strings(value, depth=0):
    """String values reachable from an object's custom and registered properties."""
    if depth > 2 or value is None:
        return
    if hasattr(value, "keys"):
        try:
            for key in value.keys():
                v = value[key]
                if isinstance(v, str):
                    yield v
        except Exception:
            pass
    rna = getattr(value, "bl_rna", None)
    if rna is None:
        return
    for prop in rna.properties:
        if prop.identifier in ("rna_type", "name"):
            continue
        try:
            v = getattr(value, prop.identifier)
        except Exception:
            continue
        if prop.type == 'STRING':
            if isinstance(v, str) and v:
                yield v
        elif prop.type == 'POINTER' and depth < 2 and not isinstance(v, bpy.types.ID):
            yield from _strings(v, depth + 1)
        elif prop.type == 'COLLECTION' and depth < 2 and prop.identifier not in (
                "constraints", "modifiers", "children", "users_collection"):
            try:
                for item in v:
                    yield from _strings(item, depth + 1)
            except Exception:
                pass


def jcns_references(bone_names):
    """``{bone: [jcns collection, ...]}`` for the re-framed bones a jcns names.

    A jcns reads or writes bone-local rotations, so a constraint on a re-framed bone
    means something else afterwards.  REE JCNS Editor's data model is not read here;
    any string on an object of a ``RE_JCNS_COLLECTION`` that equals a bone name counts.
    """
    names = set(bone_names)
    out = {}
    if not names:
        return out
    for col in bpy.data.collections:
        if col.get("~TYPE") != "RE_JCNS_COLLECTION":
            continue
        for obj in col.all_objects:
            values = set(_strings(obj))
            for con in obj.constraints:
                values.add(getattr(con, "subtarget", "") or "")
            for name in names & values:
                cols = out.setdefault(name, [])
                if col.name not in cols:
                    cols.append(col.name)
    return out


def rest_frames(arm_obj):
    """``{bone: (parent name or None, world rest rotation)}``, for :func:`zeroed_deltas`."""
    return {b.name: (b.parent.name if b.parent else None, world_rot(arm_obj, b.name))
            for b in arm_obj.data.bones}


def snap_axis_relabel(m):
    """The proper signed permutation nearest to 3x3 *m*, or None if there is none."""
    out = Matrix(((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)))
    rows = set()
    for col in range(3):
        row = max(range(3), key=lambda r: abs(m[r][col]))
        if row in rows:
            return None
        rows.add(row)
        out[row][col] = 1.0 if m[row][col] > 0 else -1.0
    return out if out.determinant() > 0 else None


def zeroed_deltas(probe_rest, ref_local, names, parent_deltas,
                  max_residual_deg=ZEROED_MAX_RESIDUAL_DEG):
    """``({bone: D}, {bone: (degrees, residual)})`` for the bones the T-pose sets outright.

    REE to T-Pose writes a fixed world frame onto the feet, toes, hands and fingers it
    lists, so on both T-posed rigs those bones agree whatever their rest frames were and
    :func:`frame_deltas` sees nothing.  They are compared instead on the rest frames as
    they were before the T-pose, each against its parent -- after the parent's own
    ``D`` -- which mixes in the one joint's bend where the two rigs are posed apart
    (an ankle, a wrist, a finger's curl).  So only a difference that is an axis relabel
    is taken, snapped to it: RE4 -> MHWilds brings Leon's ``L_ToeEnd`` frame onto
    ``L_Toe``, 90 degrees off (``R_Toe`` 180).  *names*: the bones whose frame the
    reference's T-pose changed; *parent_deltas*: the ``D`` already found for the rest;
    *ref_local*: the reference's ``{bone: (parent, rest rotation against it)}``
    (:class:`ReferenceFrames` ``rest_local``).
    """
    out, seen = {}, {}
    ident = Matrix.Identity(3)

    def depth(n):
        k = 0
        while probe_rest.get(n, (None,))[0] is not None:
            n, k = probe_rest[n][0], k + 1
        return k

    for name in sorted(names, key=depth):
        if name not in probe_rest or name not in ref_local:
            continue
        parent = probe_rest[name][0]
        if parent is None or parent != ref_local[name][0]:
            continue
        rel_probe = probe_rest[parent][1].transposed() @ probe_rest[name][1]
        rel_ref = ref_local[name][1]
        d_parent = out.get(parent) or parent_deltas.get(parent) or ident
        raw = rel_probe.transposed() @ d_parent @ rel_ref
        deg = angle_deg(ident, raw)
        if deg <= EPS_DEG:
            continue
        snap = snap_axis_relabel(raw)
        residual = angle_deg(raw, snap) if snap is not None else 180.0
        seen[name] = (round(deg, 2), round(residual, 2))
        if snap is None or residual > max_residual_deg:
            continue
        if angle_deg(ident, snap) > EPS_DEG:
            out[name] = snap
    return out, seen


def _zeroed_by_tpose(ref_rest, ref_arm, eps_deg=EPS_DEG):
    """Bones whose frame relative to their parent a T-pose changed: *ref_rest* is the
    rig's :func:`rest_frames` before it, *ref_arm* the rig after."""
    out = set()
    for name, (parent, r) in ref_rest.items():
        if parent is None or name not in ref_arm.data.bones:
            continue
        before = ref_rest[parent][1].transposed() @ r
        now = world_rot(ref_arm, parent).transposed() @ world_rot(ref_arm, name)
        if angle_deg(before, now) > eps_deg:
            out.add(name)
    return out


def match_reference_frames(context, arm_obj, frames, tpose):
    """Run the whole step on a ported rig; returns ``(deltas, colliders, report)``.

    *frames* is the target reference's :class:`ReferenceFrames` (the skeleton spec's,
    or :func:`measure_reference` of a T-posed reference); *tpose(context, arm)* is the
    T-pose runner (``mesh_port_ops._tpose``).  The rig is measured on an
    armature-only copy, which is removed again.  *report* maps each re-framed bone to
    its angle in degrees.
    """
    targets = frames.targets
    if not targets:
        return {}, [], {}
    probe_rest = rest_frames(arm_obj)
    LAST_ZEROED.clear()

    def measure(pre=None):
        probe = arm_obj.copy()
        probe.data = arm_obj.data.copy()
        probe.name = arm_obj.name + "_frames_probe"
        context.scene.collection.objects.link(probe)
        try:
            if pre:
                apply_frame_deltas(probe, pre)
            tpose(context, probe)
            found = frame_deltas(probe, targets)
            zeroed = set()
            if not pre:
                zeroed = ((frames.zeroed | _zeroed_by_tpose(probe_rest, probe))
                          & set(targets))
            return found, zeroed
        finally:
            data = probe.data
            bpy.data.objects.remove(probe, do_unlink=True)
            if data is not None and not data.users:
                bpy.data.armatures.remove(data)

    deltas, zeroed = measure()
    for name in zeroed:
        deltas.pop(name, None)
    if zeroed:
        zd, seen = zeroed_deltas(probe_rest, frames.rest_local, zeroed, deltas)
        LAST_ZEROED.update(seen)
        if zd:
            # A re-framed zeroed bone changes how the T-pose carries the bones below
            # it that it leaves alone (a hand's thumb): measure those again with it.
            again, _z = measure(zd)
            deltas = {n: d for n, d in again.items() if n not in zeroed}
            deltas.update(zd)
    apply_frame_deltas(arm_obj, deltas)
    colliders = compensate_colliders(arm_obj, deltas)
    report = {n: round(angle_deg(Matrix.Identity(3), d), 2) for n, d in deltas.items()}
    if report:
        arm_obj.data[FRAMED_PROP] = sorted(report)
    return deltas, colliders, report
