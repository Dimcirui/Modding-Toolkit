"""Fit the source arms and fingers to an intact Iceborne reference before snapping.

All landmarks are world-space bone heads after the normal grounding/scale pass.
Only the two arm subtrees are deformed. A saved reference must not accumulate a
second fit when a workspace is revisited.
"""

import bpy
import numpy as np
from mathutils import Matrix, Vector

from ...core import normal_utils, pose_bake
from ...core.bone_mapper import BoneMapManager


_DIGITS = ("thumb", "index", "middle", "ring", "pinky")
_EPS = 1e-6


def _between(a, b, dst_a, dst_b):
    """Map both ends of a segment, keeping transverse thickness."""
    before = b - a
    after = dst_b - dst_a
    if min(before.length, after.length) < _EPS:
        return Matrix.Translation(dst_a - a)
    u = np.asarray(before.normalized())
    stretch = np.eye(3) + np.outer(u, u) * (after.length / before.length - 1)
    linear = before.rotation_difference(after).to_matrix() @ Matrix(stretch)
    return Matrix.Translation(dst_a) @ linear.to_4x4() @ Matrix.Translation(-a)


def _palm(src, dst, digits):
    """Fit the palm from wrist and knuckles without flattening its depth."""
    fingers = [row[0] for key, row in digits.items() if key != "thumb"]
    if len(fingers) < 2:
        return Matrix.Translation(dst - src)

    def frame(i, origin):
        length = sum((p[i] for p in fingers), Vector()) / len(fingers) - origin
        span = fingers[-1][i] - fingers[0][i]
        return Matrix((length, span, length.cross(span).normalized())).transposed()

    a, b = frame(1, src), frame(2, dst)
    if min(abs(a.determinant()), abs(b.determinant())) < _EPS:
        return Matrix.Translation(dst - src)
    return Matrix.Translation(dst) @ (b @ a.inverted()).to_4x4() @ Matrix.Translation(-src)


def _terminal_dirs(meshes, pending):
    """Get the last phalanx axis from the weighted fingertip, not FBX display tails."""
    clouds = {name: [] for name in pending}
    for obj in meshes:
        use = {g.index: clouds[g.name] for g in obj.vertex_groups if g.name in clouds}
        if not use:
            continue
        world = obj.matrix_world
        for v in obj.data.vertices:
            for g in v.groups:
                if g.group in use and g.weight >= .5:
                    use[g.group].append(world @ v.co)
    for name, (head, incoming, target, outgoing) in pending.items():
        points = clouds[name]
        direction = incoming
        if len(points) >= 6:
            delta = np.asarray(points) - np.asarray(head)
            along = delta @ np.asarray(incoming.normalized())
            # Ignore detached ornaments far outside the length of this finger.
            good = (along > .15 * incoming.length) & (np.linalg.norm(delta, axis=1) < 2.5 * incoming.length)
            if good.sum() >= 4:
                outer = good & (along >= np.quantile(along[good], .75))
                direction = Vector(delta[outer].mean(axis=0))
        yield name, direction, _between(head, head + direction, target, target + outgoing.normalized() * direction.length)



def _surface(landmarks):
    """Smooth displacement field shared by bare fingers and gloves.

    A vertex at the thumb web often mixes three bones with very different
    lengths. Interpolating the displacements of actual landmarks here avoids a
    crease wherever equivalent meshes happen to have different skinning.
    """
    before = np.array([a for a, _ in landmarks])
    delta = np.array([b for _, b in landmarks]) - before
    distance = np.linalg.norm(before[:, None] - before[None, :], axis=-1)
    # Near coincident joints and a folded fist are better left to bone weights.
    if np.min(distance + np.eye(len(distance))) < 1e-4:
        return None
    weights = np.linalg.solve(
        np.block([[distance, np.ones((len(before), 1))],
                  [np.ones((1, len(before))), np.zeros((1, 1))]]),
        np.vstack((delta, np.zeros(3))))
    return before, weights


def _sample(surface, points):
    centers, weights = surface
    rel = points[:, None, :] - centers[None, :, :]
    radii = np.linalg.norm(rel, axis=-1)
    offsets = radii @ weights[:-1] + weights[-1]
    grad = np.einsum('rj,nrk->njk', weights[:-1], rel / np.maximum(radii[..., None], 1e-8))
    return offsets, grad


def _surface_delta(surface, obj, vi):
    co = np.empty((len(obj.data.vertices), 3), np.float32)
    obj.data.vertices.foreach_get("co", co.ravel())
    mw = np.asarray(obj.matrix_world)
    linear = mw[:3, :3]
    inv = np.linalg.inv(linear)
    local = co[vi]
    delta, grad = _sample(surface, local @ linear.T + mw[:3, 3])
    jac = inv @ grad @ linear
    # Local affine delta so shape keys and corner normals follow the same warp.
    dst = np.zeros((len(local), 4, 4))
    dst[:, :3, :3] = jac
    dst[:, :3, 3] = delta @ inv.T - np.einsum("vij,vj->vi", jac, local)
    return dst


def _transforms(src, ref, meshes, x, y):
    def landmark(key):
        name = x.get_matches_for_standard(src, key)[0]
        match = y.mapping_data.get(key, {})
        names = match.get('main') or ()
        if not (name and names and names[0] in ref.data.bones) or match.get('skip_snap'):
            return None
        return (name, src.matrix_world @ src.data.bones[name].head_local,
                ref.matrix_world @ ref.data.bones[names[0]].head_local)

    moves, pending, joints = {}, {}, []
    arm_names = set()
    fields, groups = [], {}
    for side in ("_L", "_R"):
        shoulder, elbow, wrist = (landmark(k + side) for k in ("upperarm", "forearm", "hand"))
        if not (shoulder and elbow and wrist):
            continue
        digits = {}
        for digit in _DIGITS:
            row = [landmark(f"{digit}_0{i}{side}") for i in range(1, 4)]
            row = [p for p in row if p]
            if len(row) >= 2 and len({p[0] for p in row}) == len(row):
                digits[digit] = row
        if not digits:
            continue
        arm1, arm2 = (elbow[1] - shoulder[1]), (wrist[1] - elbow[1])
        if min(arm1.length, arm2.length) < _EPS:
            continue
        # The global fit preserved the original shoulder and legs. Distribute the
        # remaining reach on BOTH arm segments rather than pulling on the wrist.
        moves[shoulder[0]] = _between(shoulder[1], elbow[1], shoulder[1], elbow[2])
        moves[elbow[0]] = _between(elbow[1], wrist[1], elbow[2], wrist[2])
        moves[wrist[0]] = _palm(wrist[1], wrist[2], digits)
        arm_names.update((shoulder[0], elbow[0]))
        field = [wrist[1:]]
        use_surface = len(digits) >= 3
        members = {wrist[0]: 1.0}
        for row in digits.values():
            # Blend back to the per-digit fit beyond the shared web. Distal
            # joints still share a continuous warp across sharp weight changes.
            members.update({p[0]: 1.0 - .5 * i / (len(row) - 1) for i, p in enumerate(row)})
            field.extend(p[1:] for p in row)
            joints.extend(row)
            for (name, a, da), (_, b, db) in zip(row, row[1:]):
                moves[name] = _between(a, b, da, db)
                if (b-a).normalized().dot((db-da).normalized()) < .5:
                    use_surface = False
            name, tip, dst = row[-1]
            pending[name] = (tip, tip - row[-2][1], dst, dst - row[-2][2])
        if use_surface:
            # The wrist cuff must remain round when the thumb changes angle.
            radius = max((p[0][1]-wrist[1]).length for p in digits.values()) * .32
            for axis in ((0,1,0), (0,-1,0), (0,0,1), (0,0,-1)):
                d = Vector(axis) * radius
                field.append((wrist[1] + d, wrist[2] + d))
            for name, influence in members.items():
                groups[name] = (len(fields), influence)
            fields.append(field)
    if not joints or max((p - d).length for _, p, d in joints) < _EPS:
        return {}, [], {}, []
    for name, direction, matrix in _terminal_dirs(meshes, pending):
        moves[name] = matrix
        if name in groups:
            a = pending[name][0]
            b = a + direction
            fields[groups[name][0]].append((b, matrix @ b))
    fields = [_surface(row) for row in fields]

    # Twist bones participate in the same stretch as the surrounding sleeve.
    # A dangling accessory or PhysBone chain just moves with its attachment.
    for bone in src.data.bones:
        if bone.name in moves:
            continue
        chain, parent = [bone], bone.parent
        while parent and parent.name not in moves:
            chain.append(parent)
            parent = parent.parent
        if not parent:
            continue
        m = moves[parent.name]
        for child in reversed(chain):
            if parent.name in arm_names and 'twist' in child.name.lower():
                arm_names.add(child.name)
            else:
                anchor = src.matrix_world @ child.head_local
                m = Matrix.Translation(m @ anchor - anchor)
            moves[child.name] = m
            parent = child
    return moves, joints, groups, fields


def _fit_mesh(src, obj, moves, finger_groups, fields):
    """Bake the same weighted rest delta into every key and the authored normals."""
    groups = {g.index: g.name for g in obj.vertex_groups if g.name in src.data.bones}
    if not any(n in moves for n in groups.values()):
        return
    world = obj.matrix_world
    local = world.inverted()
    delta = {i: np.array(local @ moves[n] @ world) - np.eye(4)
             for i, n in groups.items() if n in moves}
    spatial = {i: finger_groups[n] for i, n in groups.items() if n in finger_groups and fields[finger_groups[n][0]]}
    samples = [[] for _ in fields]
    ids, maps = [], []
    for v in obj.data.vertices:
        parts = [(g.group, g.weight) for g in v.groups if g.group in groups and g.weight > 0.]
        if not any(i in delta for i, _ in parts):
            continue
        total = sum(w for _, w in parts)
        # Smooth the transition to unaffected torso weights only for this
        # deformation. Never rewrite the actual vertex groups.
        fraction = sum(w for i, w in parts if i in delta) / total
        total /= fraction * (3 - 2 * fraction)
        mat = np.eye(4)
        for i, w in parts:
            if i in spatial:
                field_id, alpha = spatial[i]
                if alpha:
                    samples[field_id].append((len(ids), w * alpha / total))
                if alpha < 1:
                    mat += delta[i] * (w * (1 - alpha) / total)
            elif i in delta:
                mat += delta[i] * (w / total)
        maps.append(mat)
        ids.append(v.index)
    if not ids:
        return
    if obj.data.users > 1:
        obj.data = obj.data.copy()
    me = obj.data
    ids, maps = np.array(ids), np.array(maps)
    for field, items in zip(fields, samples):
        if items:
            rows, weights = zip(*items)
            rows, lookup = np.unique(rows, return_inverse=True)
            amounts = np.bincount(lookup, weights=weights)
            maps[rows] += _surface_delta(field, obj, ids[rows]) * amounts[:, None, None]
    normals = normal_utils.corner_normals(me) if me.has_custom_normals else None
    intent = normal_utils._intent_field(me)
    values = np.empty((len(me.vertices), 3), np.float32)
    for points in [me.vertices] + ([k.data for k in me.shape_keys.key_blocks] if me.shape_keys else []):
        points.foreach_get('co', values.ravel())
        values[ids] = np.einsum('vij,vj->vi', maps[:, :3, :3], values[ids]) + maps[:, :3, 3]
        points.foreach_set('co', values.ravel())
    me.update()
    if normals is None and intent is None:
        return
    indices = np.full(len(me.vertices), -1, np.int32)
    indices[ids] = np.arange(len(ids))
    lv = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", lv)
    loc = indices[lv]
    selected = loc >= 0
    inverse = np.linalg.pinv(maps[:, :3, :3])[loc[selected]]
    for field in (normals, intent):
        if field is not None:
            field[selected] = normal_utils.normalize(np.einsum('vi,vij->vj', field[selected], inverse))
    if normals is not None:
        me.normals_split_custom_set(normals.tolist())
    if intent is not None:
        normal_utils._intent_field(me, intent)
    me.update()



def _hand_clearance(meshes, groups):
    """Keep a fitted glove clear of the hand when their skin weights differ.

    Check the actual deformed hand surfaces. Only touch an outfit mesh with
    finger weights, only at hand contacts, and leave the base avatar alone.
    """
    from mathutils.bvhtree import BVHTree
    from ...core.unity.import_ops import KEY_OWNER

    if not groups or not any(obj.get(KEY_OWNER, 0) for obj in meshes):
        return
    skin, gloves = [], []
    for obj in meshes:
        owner = obj.get(KEY_OWNER)
        if owner is None:
            continue
        relevant = {g.index for g in obj.vertex_groups if g.name in groups}
        if len(relevant) < 4:
            continue
        me = obj.data
        selected = {v.index for v in me.vertices if sum(
            g.weight for g in v.groups if g.group in relevant) >= .5}
        polys = [tuple(f.vertices) for f in me.polygons if all(i in selected for i in f.vertices)]
        if not polys:
            continue
        points = [obj.matrix_world @ v.co for v in me.vertices]
        tree = BVHTree.FromPolygons(points, polys)
        (skin if owner == 0 else gloves).append((obj, tree, points, polys))
    for obj, shell, points, polys in gloves:
        inverse = obj.matrix_world.to_3x3().inverted()
        delta = {}
        for _, surface, _, _ in skin:
            touched = {v for i, _ in shell.overlap(surface) for v in polys[i]}
            if not touched:
                continue
            ring = {v for p in polys if not touched.isdisjoint(p) for v in p}
            for i in ring:
                near, normal, _, distance = surface.find_nearest(points[i], .003)
                if near is None or (points[i] - near).dot(normal) < -.00025:
                    continue
                offset = (.00022 if i in touched else .00011) * normal
                delta[i] = inverse @ offset
        if not delta:
            continue
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        me = obj.data
        # UV and shading splits may duplicate a position on this mesh.
        by_point = {tuple(points[i]): shift for i, shift in delta.items()}
        delta = {i: by_point[tuple(p)] for i, p in enumerate(points) if tuple(p) in by_point}
        authored = normal_utils.corner_normals(me) if me.has_custom_normals else None
        for vertices in [me.vertices] + ([k.data for k in me.shape_keys.key_blocks] if me.shape_keys else []):
            for index, shift in delta.items():
                vertices[index].co += shift
        me.update()
        if authored is not None:
            me.normals_split_custom_set(authored.tolist())
            me.update()


def fit(context, src, ref):
    settings = context.scene.mhw_suite_settings
    x, y = BoneMapManager(), BoneMapManager()
    if not (x.load_preset(settings.import_preset_enum, is_import_x=True)
            and y.load_preset(settings.target_preset_enum, is_import_x=False)):
        return
    meshes = pose_bake.attached_meshes(src)
    moves, joints, groups, fields = _transforms(src, ref, meshes, x, y)
    if not moves:
        return
    world = src.matrix_world
    inv = world.inverted()
    # Unity collider offsets are per source bone. Keep the arm segment
    # stretch in its new rest frame without also stretching the radius.
    arm_frames = {}
    for key in ("upperarm_L", "upperarm_R", "forearm_L", "forearm_R"):
        name = x.get_matches_for_standard(src, key)[0]
        if name and name in moves:
            b = src.data.bones[name]
            arm_frames[name] = moves[name].to_3x3() @ (world @ b.matrix_local).to_3x3().normalized()
    bones = {}
    for name, matrix in moves.items():
        b = src.data.bones[name]
        local = inv @ matrix @ world
        bones[name] = (local @ b.head_local, local @ b.tail_local)
    for obj in meshes:
        _fit_mesh(src, obj, moves, groups, fields)
    _hand_clearance(meshes, groups)
    from ...core.quick_make import select_only
    select_only(context, (src,), src)
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        edited = src.data.edit_bones
        connected = [n for n in bones if edited[n].use_connect]
        for n in connected:
            edited[n].use_connect = False
        for n, (a, b) in bones.items():
            edited[n].head, edited[n].tail = a, b
        for n in connected:
            child = edited[n]
            if child.parent.name in bones:
                child.parent.tail = child.head
            child.use_connect = True
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    for name, frame in arm_frames.items():
        b = src.data.bones[name]
        current = (world @ b.matrix_local).to_3x3().normalized()
        correction = current.inverted_safe() @ frame
        b["mt_mhwi_ccl_linear"] = [v for row in correction for v in row]
    ref["mtk_mhwi_finger_joints"] = len(joints)
