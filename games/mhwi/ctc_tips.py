"""Check real CTC endpoints on the bound MHWI model, before numbering."""

import math

import bpy
from mathutils import Vector

from ...core import pose_bake, weight_utils
from ...core.i18n import T
from ...core.unity import physics, physics_ctc


def _issues(part, meshes):
    """Use actual weights, not the presence of a vertex group or a name suffix."""
    paths = [(p, part.bones[p.targets[-1]]) for p in part.chains]
    if not paths:
        return []
    mass = weight_utils.bone_weight_mass(meshes, (name for _, name in paths))
    return [(p, name) for p, name in paths if mass[name] > 0.0]


def _next_head(part, path):
    # Bone tails may be oriented along a common authoring axis. Extend the
    # last nonzero rest segment in this path, never the attachment to a trunk.
    rig = part.arm.data.bones
    points = [rig[part.bones[name]].head_local.copy() for name in path.targets]
    for i in range(len(points) - 1, 0, -1):
        delta = points[i] - points[i-1]
        if all(math.isfinite(v) for v in delta) and delta.length > 1e-6:
            return points[-1] + delta, delta
    raise ValueError(T("mhwi.quick.tail_length").format(name=path.targets[-1]))


def _available(parent, reserved):
    """Never create a bone on an existing empty or unrelated weight group."""
    for i in range(len(reserved) + 2):
        suffix = "_End" if not i else f"_End_{i}"
        prefix = parent.encode("utf8")[:63-len(suffix)].decode("utf8", "ignore")
        name = prefix + suffix
        if name not in reserved:
            reserved.add(name)
            return name


def validate(plan, parts):
    """Final cross-check using the stamped identities of each split armature."""
    owners, missing = physics_ctc.assign_paths(plan, parts)
    if missing:
        raise ValueError(T("mhwi.quick.physics_missing").format(n=len(missing), names=", ".join(missing[:8])))
    bad = []
    for part in owners:
        if part.chains:
            meshes = pose_bake.attached_meshes(part.arm)
            bad.extend(part.stem + "/" + name for _, name in _issues(part, meshes))
    if bad:
        raise ValueError(T("mhwi.quick.tail_stale").format(n=len(bad), names=", ".join(bad[:5])))


def repair(context, ref, meshes):
    """Append one target-only bone per weighted tip. No source or weight edits."""
    if physics.KEY_PLAN not in ref:
        return 0, 0
    raw = ref[physics.KEY_PLAN]
    plan = physics.Plan.load(raw)
    if not plan.paths:
        return 0, 0
    (part,), missing = physics_ctc.assign_paths(plan, [(ref, ref.name)])
    if missing:
        raise ValueError(T("mhwi.quick.physics_missing").format(n=len(missing), names=", ".join(missing[:8])))
    issues = _issues(part, meshes)
    if not issues:
        return len(plan.paths), 0

    reserved = set(ref.data.bones.keys())
    reserved.update(g.name for mesh in meshes for g in mesh.vertex_groups)
    reserved.update(t for path in plan.paths for t in path.targets)
    todo = []
    for path, name in issues:
        # A weighted generated endpoint signals stale bindings. A second
        # virtual node would break Plan's single-endpoint contract.
        if path.endpoint:
            raise ValueError(T("mhwi.quick.tail_stale").format(n=1, names=name))
        head, delta = _next_head(part, path)
        todo.append((path, name, _available(name, reserved), head, delta))

    if context.mode != 'OBJECT':
        raise ValueError(T("mhwi.quick.tail_object"))
    active = context.view_layer.objects.active
    selected = ref.select_get()
    added = []
    try:
        ref.select_set(True)
        context.view_layer.objects.active = ref
        bpy.ops.object.mode_set(mode='EDIT')
        try:
            bones = ref.data.edit_bones
            for path, parent, name, head, delta in todo:
                tip = bones.new(name)
                added.append(tip.name)
                if tip.name != name:
                    raise ValueError(T("mhwi.quick.tail_name").format(name=name))
                tip.parent = bones[parent]
                tip.use_connect = False
                tip.head = head
                tip.tail = head + Vector((0., 0., max(.005, delta.length * .5)))
                tip.roll = 0.
                path.endpoint = True
                path.targets.append(name)
            updated = plan.dump()
            physics.Plan.load(updated)
        finally:
            bpy.ops.object.mode_set(mode='OBJECT')
        for _, parent, name, _, _ in todo:
            tip = ref.data.bones.get(name)
            if not tip or not tip.parent or tip.parent.name != parent or tip.children:
                raise ValueError(T("mhwi.quick.tail_name").format(name=name))
            tip[physics_ctc.KEY_BONE] = name
        ref[physics.KEY_PLAN] = updated
    except Exception:
        if added:
            bpy.ops.object.mode_set(mode='EDIT')
            try:
                bones = ref.data.edit_bones
                for name in reversed(added):
                    if name in bones:
                        bones.remove(bones[name])
            finally:
                bpy.ops.object.mode_set(mode='OBJECT')
        ref[physics.KEY_PLAN] = raw
        raise
    finally:
        ref.select_set(selected)
        context.view_layer.objects.active = active
    return len(plan.paths), len(added)
