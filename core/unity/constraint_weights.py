"""Constrained bones of an imported avatar: their weight shared before conversion."""

import os

import numpy as np

from . import constraints, import_ops, prefab_scene


def _gather(sources, record, bones, cloth_names=None):
    """({bone: [(fields, source bones)]}, number of live Cloth components)."""
    reader = prefab_scene.Reader(import_ops._asset_path(sources.guids))
    found, cloth = {}, 0
    for k, path in enumerate([record["prefab"]] + list(record.get("outfits", ()))):
        if not os.path.isfile(path):
            continue
        sc = reader.read(path)
        bone_of = import_ops.bone_resolver(record, k, sc, bones)
        for c in dict.fromkeys(sc.comps.values()):
            if c.kind == "Cloth" and c.live():
                cloth += 1
                if cloth_names is not None:
                    cloth_names.append(c.owner.name or os.path.basename(path))
        for target, fields, refs in prefab_scene.bone_constraints(sc):
            bone = bone_of(target)
            if bone is not None:
                found.setdefault(bone, []).append(
                    (fields, [s if s == "" else (bone_of(s) if s is not None else None) for s in refs]))
    return found, cloth


def _skin(meshes, wanted):
    """{bone: (world points, weights, [(mesh, group index, vertex indices)])} of *wanted*."""
    out = {}
    for ob in meshes:
        groups = {g.index: g.name for g in ob.vertex_groups if g.name in wanted}
        rows = {}
        for v in ob.data.vertices if groups else ():
            for g in v.groups:
                if g.group in groups and g.weight > 0:
                    rows.setdefault(g.group, []).append((v.index, g.weight))
        mw = np.array(ob.matrix_world)
        for gi, hits in rows.items():
            idx = [i for i, _w in hits]
            co = np.array([ob.data.vertices[i].co[:] for i in idx]) @ mw[:3, :3].T + mw[:3, 3]
            out.setdefault(groups[gi], []).append((ob, idx, co, np.array([w for _i, w in hits])))
    return out


def apply(src, meshes, sources, keep):
    """Share the weight of the constrained bones of *src* that will not survive as
    bones of their own.  *keep*: bones driven otherwise (mapped, simulated).
    Returns dict(shared, unsupported, cloth): bone names, bone names, a count."""
    rep = {"shared": [], "unsupported": [], "cloth": 0, "cloth_names": []}
    record = import_ops.read_source(src)
    if record is None:
        return rep
    found, rep["cloth"] = _gather(sources, record, set(src.data.bones.keys()), rep["cloth_names"])
    found = {b: rows for b, rows in found.items() if b not in keep}
    skin = _skin(meshes, found)
    head = {b.name: np.array(src.matrix_world @ b.head_local) for b in src.data.bones}
    moves = {}
    for bone, rows in found.items():
        usable = [(f, s) for f, s in rows if f["kind"] in constraints.KINDS]
        share = constraints.shares(*usable[0]) if len(usable) == 1 == len(rows) else None
        if share is None or bone in share:
            if bone in skin:
                rep["unsupported"].append(bone)
            continue
        if usable[0][0]["kind"] == "rotation":
            if bone in skin:
                co = np.concatenate([p[2] for p in skin[bone]])
                w = np.concatenate([p[3] for p in skin[bone]])
            else:                                    # only followed by others: its head's spot
                co, w = head[bone][None], np.ones(1)
            # neighbours a bone sits between swing together: they count as one, at their middle
            middle = sum(v * head[s] for s, v in share.items()) / sum(share.values())
            f = constraints.pivot_factor(co, w, head[bone], middle)
            share = {s: v * f for s, v in share.items()}
        moves[bone] = {s: v for s, v in share.items() if v > 1e-4}
    if not moves:
        return rep
    final = constraints.resolve(moves)
    todo = {}
    for bone, parts in skin.items():                 # all reads were done before any write
        row = final.get(bone)
        if not row or set(row) == {bone}:
            continue
        rep["shared"].append(bone)
        for ob, idx, _co, w in parts:
            todo.setdefault(ob, []).append((bone, row, idx, w))
    for ob, jobs in todo.items():
        change = {}
        for bone, row, idx, w in jobs:
            for dest, share in row.items():
                to = change.setdefault(dest, {})
                gain = share - 1.0 if dest == bone else share
                for i, weight in zip(idx, w):
                    to[i] = to.get(i, 0.0) + float(weight) * gain
            if bone not in row:
                own = change.setdefault(bone, {})
                for i, weight in zip(idx, w):
                    own[i] = own.get(i, 0.0) - float(weight)
        have = {vg.index: vg.name for vg in ob.vertex_groups if vg.name in change}
        for v in ob.data.vertices:
            for g in v.groups:
                rows = change.get(have.get(g.group))
                if rows is not None and v.index in rows:
                    rows[v.index] += g.weight
        for dest, rows in change.items():
            vg = ob.vertex_groups.get(dest) or ob.vertex_groups.new(name=dest)
            for i, weight in rows.items():
                if weight > 1e-6:
                    vg.add([i], weight, 'REPLACE')
                else:
                    vg.remove([i])
    return rep
