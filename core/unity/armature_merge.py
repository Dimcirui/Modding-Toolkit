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

Unmatched bones are copied in with their rest matrix under their (merged) parent;
a name the body already uses gets the outfit's name appended.  The
outfit's meshes move to the body armature, vertex groups renamed to match, and
the outfit armature is deleted.  Nothing is dropped.
"""

import re

import bpy
from mathutils import Matrix, Vector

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


def _match_ma(src, x, target, prefix, suffix):
    kids = {}
    for b in src.data.bones:
        kids.setdefault(b.parent.name if b.parent else None, {})[b.name] = b
    start = target if target in src.data.bones else None
    out = {}
    for b in sorted(x.data.bones, key=_depth):
        if b.parent is None:
            pool = kids.get(start, {})
        elif b.parent.name in out:
            pool = kids.get(out[b.parent.name], {})
        else:
            continue
        hit = pool.get(_strip(b.name, prefix, suffix))
        if hit is not None:
            out[b.name] = hit.name
    return out


def _match_near(src, x, tol):
    heads = {b.name: src.matrix_world @ b.head_local for b in src.data.bones}
    out = {}
    for b in x.data.bones:
        wh = x.matrix_world @ b.head_local
        for n in (b.name, _SUFFIX.sub("", b.name)):
            if n in heads and (heads[n] - wh).length < tol:
                out[b.name] = n
                break
    return out


def _meshes_of(arm):
    return [o for o in bpy.data.objects if o.type == 'MESH' and (
        o.parent == arm or any(m.type == 'ARMATURE' and m.object == arm for m in o.modifiers))]


def merge(context, src, x, *, mode="near", target="", prefix="", suffix="", tol=0.01, tag=""):
    """Merge armature object *x* into *src*.  A copied bone whose name *src* already uses
    gets ``_<tag>`` (default: *x*'s name).  Returns a report dict."""
    matched = (_match_ma(src, x, target, prefix, suffix) if mode == "ma"
               else _match_near(src, x, tol))
    S = src.matrix_world.inverted() @ x.matrix_world
    s = S.to_scale()[0]
    rest = {b.name: (b.matrix_local.copy(), b.length, b.parent.name if b.parent else None)
            for b in x.data.bones}
    order = [b.name for b in sorted(x.data.bones, key=_depth)]
    tag = tag or x.name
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
            new = name
            if new in eb:
                new = "%s_%s" % (name, tag)
                k = 1
                while new in eb:
                    k += 1
                    new = "%s_%s%d" % (name, tag, k)
            loc, rot, _scale = (S @ mat).decompose()
            e = eb.new(new)
            e.head, e.tail = loc, loc + Vector((0, 0, 0.01))
            e.matrix = Matrix.LocRotScale(loc, rot, None)
            e.length = max(length * s, 1e-3)
            pn = matched.get(parent) or added.get(parent)
            if pn is not None:
                e.parent = eb[pn]
            e.use_connect = False
            added[name] = new
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    ren = dict(matched)
    ren.update({k: v for k, v in added.items() if k != v})
    meshes = _meshes_of(x)
    coll = src.users_collection[0] if src.users_collection else None
    for o in meshes:
        for vg in o.vertex_groups:
            if vg.name in ren:
                vg.name = ren[vg.name]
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
    names = dict(matched)
    names.update(added)
    return dict(armature=tag, mode=mode, merged=len(matched), added=len(added), names=names,
                renamed={k: v for k, v in added.items() if k != v}, meshes=[o.name for o in meshes])
