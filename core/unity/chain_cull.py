"""Remove physics bone chains that no mesh is weighted to.

A chain is what a VRC PhysBone moves: its root bone and every descendant, minus
the ignored bones and theirs.  When not one bone of a chain carries weight on any
mesh of the armature (the avatar's own skirt under an outfit, a hair variant not
imported), its bones are removed.  Bones outside every chain are never touched,
so unweighted helper bones (constraint targets, shape key drivers) stay; so does
a chain holding a bone a PhysBone collider sits on.  Ignored bones below a removed
chain move up to the chain's parent.
"""

import bpy


def weighted_bones(arm):
    """Names of the vertex groups with some weight, on the meshes *arm* deforms."""
    out = set()
    for ob in bpy.data.objects:
        if ob.type != 'MESH' or not any(m.type == 'ARMATURE' and m.object == arm for m in ob.modifiers):
            continue
        index = {vg.index: vg.name for vg in ob.vertex_groups}
        found = set()
        for v in ob.data.vertices:
            for g in v.groups:
                if g.weight > 0.0:
                    found.add(g.group)
        out |= {index[i] for i in found if i in index}
    return out


def chain_bones(arm, root, ignored):
    bones = arm.data.bones
    if root not in bones:
        return set()
    out, stack = set(), [bones[root]]
    while stack:
        b = stack.pop()
        if b.name in ignored and b.name != root:
            continue
        out.add(b.name)
        stack.extend(b.children)
    return out


def cull(context, arm, chains, protected=()):
    """*chains*: ``[(root bone, ignored bone names)]``.  Returns
    ``(removed chain roots, removed bone count, chain roots kept for a collider)``."""
    weighted = weighted_bones(arm)
    protected = set(protected)
    drop, roots, kept, keep = set(), [], [], set()
    for root, ignored in chains:
        bones = chain_bones(arm, root, set(ignored))
        if bones & weighted:
            # An overlapping unweighted component must not remove a real
            # unweighted tip belonging to a retained chain.
            keep |= bones
            continue
        if not bones:
            continue
        if bones & protected:
            if root not in kept:
                kept.append(root)
            keep |= bones                            # another chain's removal must not take these
            continue
        if root not in roots:
            roots.append(root)
        drop |= bones
    drop -= keep
    roots = [n for n in roots if n in drop]
    if not drop:
        return [], 0, kept
    if context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    arm.hide_set(False)
    context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        eb = arm.data.edit_bones
        for name in drop:
            e = eb.get(name)
            if e is not None:
                eb.remove(e)                         # children move up to its parent
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    for ob in bpy.data.objects:                      # empty groups of the removed bones
        if ob.type == 'MESH' and any(m.type == 'ARMATURE' and m.object == arm for m in ob.modifiers):
            for vg in [vg for vg in ob.vertex_groups if vg.name in drop]:
                ob.vertex_groups.remove(vg)
    return roots, len(drop), kept
