"""Merge an outfit's (or ears', tail's) armature into the body's, as Unity would.

Two ways to decide which outfit bone *is* a body bone:

* ``ma``: the outfit carries Modular Avatar's Merge Armature.  Matching is MA's:
  by name (after removing the component's prefix and suffix) among the children
  of the bone the parent matched, starting at the merge target.  Position is not
  checked: MA merges matching names wherever the bone sits, and at rest a mesh
  bound to the body bone instead does not move.
* ``near``: no such component (two models in one prefab).  A bone whose name, as
  is or without Blender's ``.001``, is a body bone with its head within ``tol``
  is that bone (REE-Modding-Skill ``sources/vrchat/02-skeleton.md`` step merge).

All matches use the original body, before adding any outfit bones. Unmatched
bones are copied with their rest matrix under their (merged) parent. Names
shared by independent branches get an outfit suffix on each copy. The
outfit's meshes move to the body armature, vertex groups renamed to match, and
the outfit armature is deleted.  Nothing is dropped.
"""

import re
from collections import Counter
from dataclasses import dataclass

import bpy
from mathutils import Matrix, Vector

from .. import weight_utils
from ..bone_mapper import _normalize_bone_name

_SUFFIX = re.compile(r"\.\d{3,}$")


def _depth(b):
    n = 0
    while b.parent is not None:
        b, n = b.parent, n + 1
    return n


def _strip(name, prefix, suffix):
    if prefix and name.startswith(prefix):
        name = name[len(prefix):]
    if suffix and name.endswith(suffix):
        name = name[:-len(suffix)]
    return name


def _match_ma(parents, x, start, prefix, suffix):
    out = {}
    for b in sorted(x.data.bones, key=_depth):
        if b.parent is None:
            parent = start
        elif b.parent.name in out:
            parent = out[b.parent.name]
        else:
            continue
        name = _strip(b.name, prefix, suffix)
        if name in parents and parents[name] == parent:
            out[b.name] = name
    return out


def _match_near(heads, x, tol):
    out = {}
    for b in x.data.bones:
        wh = x.matrix_world @ b.head_local
        for n in (b.name, _SUFFIX.sub("", b.name)):
            if n in heads and (heads[n] - wh).length < tol:
                out[b.name] = n
                break
    return out


@dataclass
class MergePlan:
    mode: str
    tag: str
    start: str | None
    attach: str | None
    matched: dict
    copies: dict


def _plan(parents, heads, x, *, mode="near", target="", prefix="", suffix="", tol=0.01, tag="", attach=None):
    start = target if mode == "ma" and target in parents else None
    matched = (_match_ma(parents, x, start, prefix, suffix) if mode == "ma"
               else _match_near(heads, x, tol))
    copies = {n: n for n in x.data.bones.keys() if n not in matched}
    return MergePlan(mode, tag or x.name, start, attach if attach in parents else None, matched, copies)


def _tagged_name(name, tag, taken):
    # Blender limits bone names to 63 UTF-8 bytes. Preserve room for the
    # identifier and counter even when the original name fills that limit.
    label = tag.encode("utf-8")[:30].decode("utf-8", "ignore")
    i = 1
    while True:
        suffix = "_" + label + (str(i) if i > 1 else "")
        room = 63 - len(suffix.encode("utf-8"))
        candidate = name.encode("utf-8")[:room].decode("utf-8", "ignore") + suffix
        if _normalize_bone_name(candidate) not in taken:
            return candidate
        i += 1


def plan_merges(src, options, *, reserved=()):
    """Snapshot body topology and positions before the first edit-mode change.

    Resolve all outfits up front. Only independently copied bones compete for
    names. Use stable source order for ties, regardless of actual merge order.
    """
    parents = {b.name: b.parent.name if b.parent else None for b in src.data.bones}
    heads = {b.name: src.matrix_world @ b.head_local for b in src.data.bones}
    plans = {x: _plan(parents, heads, x, **opts) for x, opts in options.items()}
    # Preset lookup ignores separators and case. An extra UpperLeg_L must
    # never shadow the body's Upper_leg.L during grafting.
    body = {_normalize_bone_name(n) for n in parents}
    # Appending: these names are taken, but they are NOT attachment targets.
    body.update(_normalize_bone_name(n) for n in reserved)
    counts = Counter()
    for plan in plans.values():
        counts.update({_normalize_bone_name(n) for n in plan.copies})
    taken = body.union(counts)
    for plan in plans.values():
        for name in plan.copies:
            key = _normalize_bone_name(name)
            if key in body or counts[key] > 1:
                dest = _tagged_name(name, plan.tag, taken)
                plan.copies[name] = dest
                taken.add(_normalize_bone_name(dest))
    return plans


def _meshes_of(arm):
    return [o for o in bpy.data.objects if o.type == 'MESH' and (
        o.parent == arm or any(m.type == 'ARMATURE' and m.object == arm for m in o.modifiers))]


def _remap_groups(ob, mapping):
    # Free names first: e.g. a prefixed Spine must become Spine while the
    # original Spine is being copied under another name. Blender would
    # otherwise give one of the groups an unbound .001 suffix.
    pending = []
    targets = set(mapping.values())
    serial = 0
    for vg in ob.vertex_groups:
        dest = mapping.get(vg.name)
        if dest and dest != vg.name:
            if dest not in ob.vertex_groups:
                vg.name = dest
                continue
            while True:
                serial += 1
                temp = f"_mtk_merge_{serial}"
                if temp not in targets and temp not in ob.vertex_groups:
                    break
            vg.name = temp
            pending.append((vg.name, dest))
    for old, dest in pending:
        weight_utils.rename_or_merge_vgroup(ob, old, dest)


def merge(context, src, x, *, plan=None, **options):
    """Apply a precomputed outfit plan, or plan a single standalone merge."""
    if plan is None:
        plan = plan_merges(src, {x: options})[x]
    matched = plan.matched
    S = src.matrix_world.inverted() @ x.matrix_world
    s = S.to_scale()[0]
    rest = {b.name: (b.matrix_local.copy(), b.length, b.parent.name if b.parent else None)
            for b in x.data.bones}
    order = [b.name for b in sorted(x.data.bones, key=_depth)]
    view = context.view_layer
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    src.hide_set(False)
    view.objects.active = src
    bpy.ops.object.mode_set(mode='EDIT')
    eb = src.data.edit_bones
    added = {}
    try:
        for name in order:
            if name in matched:
                continue
            mat, length, parent = rest[name]
            loc, rot, _scale = (S @ mat).decompose()
            e = eb.new(plan.copies[name])
            e.head, e.tail = loc, loc + Vector((0, 0, 0.01))
            e.matrix = Matrix.LocRotScale(loc, rot, None)
            e.length = max(length * s, 1e-3)
            pn = plan.start if parent is None else matched.get(parent) or added.get(parent)
            if name == plan.attach:
                pn = plan.attach
            if pn is not None:
                e.parent = eb[pn]
            e.use_connect = False
            added[name] = e.name  # Blender may truncate or uniquify a long name
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    names = {**matched, **added}
    meshes = _meshes_of(x)
    coll = src.users_collection[0] if src.users_collection else None
    for o in meshes:
        _remap_groups(o, names)
        mw = o.matrix_world.copy()
        o.parent = src
        o.matrix_world = mw
        for m in o.modifiers:
            if m.type == 'ARMATURE' and m.object == x:
                m.object = src
        if coll is not None and coll not in o.users_collection:
            for c in list(o.users_collection):
                c.objects.unlink(o)
            coll.objects.link(o)
    data = x.data
    bpy.data.objects.remove(x, do_unlink=True)
    if data.users == 0:
        bpy.data.armatures.remove(data)
    branches = [n for n in added if rest[n][2] in matched or (rest[n][2] is None and plan.start is not None)]
    return dict(armature=plan.tag, mode=plan.mode, merged=len(matched), added=len(added), names=names,
                branches=branches,
                renamed={k: v for k, v in added.items() if k != v}, meshes=[o.name for o in meshes])
