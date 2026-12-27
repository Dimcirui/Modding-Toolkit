"""Persistent VRChat instances and append-only changes to a converted pair.

An instance is a slot in the source record, never an index in the editable
outfit list. Component IDs are local to that slot. Stage only the new FBXs
on a copy of the original body and commit their bones and meshes in place.
"""

import json
import os
from contextlib import contextmanager

import bpy

from .. import quick_make as qm
from ..i18n import T
from . import import_ops as imp, physics


RIG = "mtk_unity_rig"
MATERIALS = "mtk_unity_materials_through"
PHYSICS = "mtk_unity_physics_through"
BONES = physics.KEY_BONES
MDF = "mtk_unity_mdf"
_K = "core.unity_flow."


def key(path):
    return os.path.normcase(os.path.normpath(bpy.path.abspath(path)))


def instances(record):
    return [record["prefab"], *record.get("outfits", ())]


def additions(record, ws):
    """Only a superset of the original selection can extend an existing rig."""
    if not ws.liltoon_prefab.strip():
        if imp.outfit_paths(ws) and record.get("guids"):
            raise ValueError(T(_K + "different_prefab"))
        return []
    saved = set(map(key, record.get("outfits", ())))
    wanted = imp.outfit_paths(ws)
    paths = set(map(key, wanted))
    if (key(record["prefab"]) != key(ws.liltoon_prefab.strip())
            or not saved <= paths or len(paths) != len(wanted)):
        raise ValueError(T(_K + "different_prefab"))
    return [p for p in wanted if key(p) not in saved]


def stage_status(context, ws):
    """Last successful stages, indexed by prefab, without opening the packages."""
    from .quick_flow import unity_armature
    try:
        src = unity_armature(context, ws)
    except ValueError:
        return {}
    record = imp.read_source(src)
    ref = qm.obj_prop(src, qm.KEY_REF) if src else None
    if (not record or not record.get("guids") or not ref or not ref.get(qm.KEY_DONE)
            or ref.name not in context.scene.objects):
        return {}
    return {key(p): (True, i < ref.get(MATERIALS, 0), i < ref.get(PHYSICS, 0))
            for i, p in enumerate(instances(record))}


def _resolve_materials(ref, meshes):
    """Share an exact .mat GUID, never an accidental Blender .001 suffix.
    Keep new texture stems distinct even after RE name normalization."""
    from ..liltoon.pipeline import SLOT_GUID
    from ..mdf_generator_base import _slugify, _strip_blender_suffix
    col = qm.mesh_collection_of(ref)
    old = qm._used_materials(col)
    known = {}
    for mat in old:
        if mat.get(SLOT_GUID):
            known.setdefault(mat[SLOT_GUID], mat)
    taken = {name.removesuffix("_UseSC").casefold() for name in qm._re_names(col).values()}
    seen = set()
    for ob in meshes:
        for slot in ob.material_slots:
            mat = slot.material
            if not mat:
                continue
            if mat.get(SLOT_GUID) in known:
                slot.material = known[mat[SLOT_GUID]]
                continue
            if mat in seen or mat in old:
                continue
            seen.add(mat)
            base = _strip_blender_suffix(mat.name)
            stem = _slugify(base).removesuffix("_UseSC").casefold()
            if stem in taken:
                base = base.encode()[:44].decode("utf8", "ignore")
                i = 1
                while True:
                    name = f"{base}_outfit{i}"
                    stem = _slugify(name).casefold()
                    if stem not in taken and not bpy.data.materials.get(name):
                        mat.name = name
                        break
                    i += 1
            taken.add(stem)


def material_inputs(ref, mesh_col, mdf_col):
    """Limit conversion and mesh separation to unfinished instances."""
    first = ref.get(MATERIALS, 0)
    # A converted legacy file has no per-mesh tags. Its existing MDF entries
    # are just as valuable, even though it cannot accept another outfit.
    fallback = -1 if imp.KEY_BASIS in ref[qm.KEY_SRC] else 0
    meshes = {o for o in mesh_col.all_objects if o.type == 'MESH' and o.get(imp.KEY_OWNER, fallback) >= first}
    if not meshes:
        return meshes, set()
    names = qm._re_names(mesh_col)
    have = qm._mdf_names(mdf_col)
    pending = {slot.material.name for ob in meshes for slot in ob.material_slots
               if slot.material and names[slot.material.name] not in have}
    if fallback == 0:
        meshes = {ob for ob in meshes if any(slot.material and slot.material.name in pending
                                             for slot in ob.material_slots)}
    return meshes, pending


def bind_materials(ref, mesh_col, mdf_col):
    """Keep direct ID links through splits, renames, saves and reopens."""
    names = qm._re_names(mesh_col)
    targets = {o.re_mdf_material.materialName: o for o in mdf_col.all_objects
               if o.get("~TYPE") == "RE_MDF_MATERIAL"}
    for mat in qm._used_materials(mesh_col):
        if not mat.get(MDF) and names[mat.name] in targets:
            mat[MDF] = targets[names[mat.name]]
    ref[MDF] = mesh_col[MDF] = mdf_col
    ref[MATERIALS] = len(instances(imp.read_source(ref[qm.KEY_SRC])))


@contextmanager
def preserve_mdf_labels(ref):
    """RE Mesh Editor reindexes and renames MDF objects during export.
    Keep the user's outliner labels on the linked workspace objects."""
    col = ref.get(MDF)
    names = {o: o.name for o in col.all_objects if o.get("~TYPE") == "RE_MDF_MATERIAL"} if col else {}
    try:
        yield
    finally:
        if names:
            changed = [o for o in col.all_objects if o in names and o.name != names[o]]
            for ob in changed:  # release occupied names before restoring a permutation
                ob.name = ".mtk_export_material"
            for ob in changed:
                ob.name = names[ob]


@contextmanager
def _staging(context):
    # Conversion can fail after creating a reference, before the pair is
    # linked. Only discard IDs allocated by this synchronous operation.
    before = {kind: set(getattr(bpy.data, kind)) for kind in
              ("objects", "collections", "meshes", "armatures", "materials", "images")}
    keep = set()
    try:
        yield keep
    finally:
        if context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        for kind, existing in before.items():
            data = getattr(bpy.data, kind)
            for item in set(data) - existing - keep:
                if kind in ("objects", "collections"):
                    data.remove(item, do_unlink=True)
                elif not item.users:
                    data.remove(item)


@contextmanager
def _edit(context, arm):
    hidden = arm.hide_get()
    arm.hide_set(False)
    qm.select_only(context, (arm,), arm)
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        yield arm.data.edit_bones
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
        arm.hide_set(hidden)


def _extend(context, arm, staged, names, added):
    """Keep the live armature, its pose, constraints and all existing bones."""
    if not names:
        return
    with _edit(context, arm) as bones:
        for b in staged.data.bones:
            if b.name not in names:
                continue
            if b.name in bones or (b.parent and b.parent.name not in bones):
                raise ValueError(T(_K + "bone_conflict").format(name=b.name))
            dest = bones.new(b.name)
            added.append(dest.name)
            dest.head, dest.tail = b.head_local, b.tail_local
            dest.matrix = b.matrix_local
            dest.use_deform = b.use_deform
            if b.parent:
                dest.parent = bones[b.parent.name]
    for name in added:
        for k, value in staged.pose.bones[name].items():
            arm.pose.bones[name][k] = value


def _merge_plan(old, new):
    used = {n for path in old.paths for n in path.targets}
    for path in new.paths:
        overlap = used.intersection(path.targets)
        if overlap:
            raise ValueError(T(_K + "bone_conflict").format(name=min(overlap)))
    if old.chains.keys() & new.chains.keys() or abs(old.scale - new.scale) > 1e-5:
        raise ValueError(T(_K + "bad_source"))
    old.chains.update(new.chains)
    old.paths.extend(new.paths)
    old.colliders.extend(new.colliders)
    old.notes.extend(new.notes)
    old.missing_roots.extend(new.missing_roots)
    old.skipped += new.skipped
    return old.dump()


def _commit(context, src, ref, stage, target, keep):
    record, delta = imp.read_source(src), imp.read_source(stage)
    first = len(instances(record))
    meshes = [o for o in qm.pose_bake.attached_meshes(target) if o.get(imp.KEY_OWNER, -1) >= first]
    if (set(range(first, len(instances(delta)))) != {m[imp.KEY_OWNER] for m in meshes}
            or set(delta["renderers"]) != {m[imp.KEY_RENDERER] for m in meshes}):
        raise ValueError(T(_K + "incomplete_outfit"))
    if record["owners"].keys() & delta["owners"].keys():
        # The importer identifies FBX meshes by path and node. Until it
        # supports repeated models, never overwrite an earlier owner's map.
        raise ValueError(T(_K + "shared_fbx"))
    old = physics.Plan.load(ref[physics.KEY_PLAN])
    new = physics.Plan.load(target[physics.KEY_PLAN])
    combined = _merge_plan(old, new)
    # Only private joints belong to the new outfits. The original body's
    # bones can also occur in the staging rig, including ones culled earlier.
    private = set(stage.data.bones.keys()) - set(src[imp.KEY_BASIS].bones.keys())
    graft = private.intersection(target.data.bones.keys())
    graft.update(p.targets[-1] for p in new.paths if p.endpoint)
    required = {n for p in new.paths for n in p.targets}
    required.update(v.name for m in meshes for v in m.vertex_groups if v.name in target.data.bones)
    missing = required - graft - set(ref.data.bones.keys())
    if missing:
        raise ValueError(T(_K + "bone_conflict").format(name=min(missing)))
    mapping = json.loads(ref[BONES])
    mapping.update({n: dest for n, dest in json.loads(target[BONES]).items() if n in private})
    record["outfits"] = delta["outfits"]
    record["guids"].extend(delta["guids"][first:])
    for field in ("owners", "names", "merge_roots", "private_branches", "renderers"):
        record[field].update(delta[field])
    record["unused_branches"].extend(delta["unused_branches"])
    undo = {src: [], ref: []}
    previous = src[imp.KEY_SOURCE], ref[BONES], ref[physics.KEY_PLAN]
    _resolve_materials(ref, meshes)
    try:
        _extend(context, src, stage, private, undo[src])
        _extend(context, ref, target, graft, undo[ref])
        for ob in meshes:
            ob.matrix_world = ref.matrix_world @ target.matrix_world.inverted() @ ob.matrix_world
        qm.rebind_meshes(context, meshes, ref)
        src[imp.KEY_SOURCE] = json.dumps(record, ensure_ascii=False)
        ref[BONES] = json.dumps(mapping, ensure_ascii=False)
        ref[physics.KEY_PLAN] = combined
        keep.update(meshes)
    except Exception:
        src[imp.KEY_SOURCE], ref[BONES], ref[physics.KEY_PLAN] = previous
        for arm, names in undo.items():
            if names:
                with _edit(context, arm) as bones:
                    for name in reversed(names):
                        if name in bones:
                            bones.remove(bones[name])
        raise
    return len(meshes)


def append(op, context, ws, game, src, ref, outfits):
    """Run normal T-pose, weight conversion and graft on the incoming batch."""
    from .quick_flow import _select
    record = imp.read_source(src)
    if (not src.get(imp.KEY_BASIS) or not src.get("mtk_unity_fit") or not record.get("guids")
            or BONES not in ref or physics.KEY_PLAN not in ref or not qm.mesh_collection_of(ref)):
        raise ValueError(T(_K + "no_basis"))
    sources = imp.sources_of(ws)
    ticks = {m.key: m.keep for m in ws.unity_meshes}
    try:
        with _staging(context) as keep:
            rep = imp.import_unity(context, sources, record["prefab"], record["outfits"] + outfits,
                                   ticks, ws.unity_cull_chains, require_armature=True, base=src,
                                   mhwi=game.upper() == "MHWI")
            stage = rep["armature"]
            if not stage:
                raise ValueError(T(_K + "incomplete_outfit"))
            for message in rep["notes"]:
                op.report({'WARNING'}, T("core.unity.note").format(msg=message))
            _select(context, stage)
            ops = getattr(bpy.ops, game.lower())
            if ('FINISHED' not in ops.quick_tpose()
                    or 'FINISHED' not in ops.quick_convert('EXEC_DEFAULT', keep_twist=src[qm.KEY_TWIST])):
                raise ValueError(T(_K + "incomplete_outfit"))
            target = qm.obj_prop(stage, qm.KEY_REF)
            n = _commit(context, src, ref, stage, target, keep)
    finally:
        _select(context, ref)
    op.report({'INFO'}, T(_K + "appended").format(n=len(outfits), meshes=n))
