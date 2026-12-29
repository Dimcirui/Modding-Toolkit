"""Approximate a single vertical Unity Cloth panel by a skinned native CTC strip.

There is no Unity simulation at runtime. Preserve the existing body weights near
the pins, fit an arc through the panel, and keep the last node unweighted.
"""
from collections import Counter
import math
import re

import bpy
from mathutils import Vector
import numpy as np

from ...core.i18n import T
from ...core.pre_export_check import EXPORT_MIN_WEIGHT
from ...core.unity import physics, physics_plan

KEY = "mtk_unity_cloth"


def _fit(obj, arm, driven):
    text = obj[KEY]
    distances = np.asarray([float(x) for x in re.findall(
        r"(?m)^\s*-?\s*maxDistance:\s*([0-9.eE+-]+)", text)])
    if not len(distances) or not np.isfinite(distances).all() or distances.min() < 0:
        raise ValueError("constraints")
    if distances.max() == 0:
        raise ValueError("fixed")

    def field(key, default):
        match = re.search(r"(?m)^  m_" + key + r":\s*([0-9.eE+-]+)", text)
        return min(1., max(0., float(match[1]))) if match else default

    groups = {vg.index: vg.name for vg in obj.vertex_groups if vg.name in arm.data.bones}
    rows = [{groups[g.group]: g.weight for g in v.groups if g.group in groups and g.weight > 0}
            for v in obj.data.vertices]
    loads = Counter()
    for row in rows:
        loads.update(row)
    if driven.intersection(loads):
        raise ValueError("PhysBone")
    if not loads or not rows:
        raise ValueError("anchor")
    anchor, strength = loads.most_common(1)[0]
    if strength < 0.8 * sum(loads.values()):
        raise ValueError("anchors")
    points = np.array([tuple(obj.matrix_world @ v.co) for v in obj.data.vertices])
    height = float(np.ptp(points[:, 2]))
    if height < 0.001 or max(np.ptp(points[:, :2], axis=0)) > height * 1.3:
        raise ValueError("orientation")
    t = (points[:, 2].max() - points[:, 2]) / height
    distances /= distances.max()
    pins = distances < 1e-6
    if not pins.any() or np.mean(pins) > .35:
        raise ValueError("pins")
    ordered = len(t) == len(pins) and t[pins].max() < .22 and t[distances > .9].mean() > .25
    if not ordered:
        # Unity can weld or reorder the imported FBX. Reconstruct only a
        # top-pinned vertical gradient; never trust incompatible indices.
        if abs(len(t) - len(pins)) > .25 * len(t):
            raise ValueError("vertex count")
        ranks = np.argsort(t, kind="stable")
        factor = np.empty_like(t)
        factor[ranks] = np.interp(np.linspace(0., 1., len(t)),
                                  np.linspace(0., 1., len(distances)), np.sort(distances))
    else:
        factor = distances
    n = 8 if height > .43 else 6 if height > .2 else 4
    axis = np.linspace(0., 1., n)
    centers = []
    for z in axis:
        section = points[np.abs(t - z) < .55 / (n - 1)]
        if not len(section):
            raise ValueError("gap")
        p = section.mean(axis=0)
        p[2] = points[:, 2].max() - z * height
        centers.append(Vector(tuple(p)))
    fields = dict(mhwiCloth=True, damping=field("Damping", .4),
                  bending=field("BendingStiffness", .5), gravity=field("UseGravity", 1.),
                  radius=.03)
    return anchor, centers, t, factor, rows, fields, ordered


def _bones(context, arm, anchor, centers):
    context.view_layer.objects.active = arm
    inv = arm.matrix_world.inverted()
    bpy.ops.object.mode_set(mode='EDIT')
    names = []
    try:
        bones = arm.data.edit_bones
        parent = bones[anchor]
        for i, pos in enumerate(centers):
            length = (centers[min(i + 1, len(centers) - 1)] - centers[i]).length
            bone = bones.new("Cloth.Panel.%02d" % i)
            bone.parent = parent
            bone.head = inv @ pos
            bone.tail = inv @ (pos + Vector((0., 0., max(length, .005))))
            bone.roll = 0.
            names.append(bone.name)
            parent = bone
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    return names


def _weights(obj, names, anchor, rows, t, factor):
    groups = {name: obj.vertex_groups.new(name=name) for name in names[:-1]}
    for i, (row, z, free) in enumerate(zip(rows, t, factor)):
        u = float(z) * (len(names) - 1)
        amount = min(float(free), u, 1.)
        base = row or {anchor: 1.}
        norm = sum(base.values())
        # Quadratic B-spline over adjacent segments. Clamp contributions
        # outside the strip onto its ends, never onto the CTC endpoint.
        k = int(math.floor(u))
        x = u - k
        weights = Counter({name: weight * (1. - amount) / norm for name, weight in base.items()})
        for j, v in ((k - 1, .5 * (1. - x)**2), (k, .5 + x - x*x), (k + 1, .5 * x*x)):
            weights[names[min(max(j, 0), len(names) - 2)]] += amount * v
        # Normalise after the same threshold used during MOD3 cleanup.
        total = sum(w for w in weights.values() if w >= EXPORT_MIN_WEIGHT)
        for name, weight in weights.items():
            if weight >= EXPORT_MIN_WEIGHT:
                obj.vertex_groups[name].add([i], weight / total, 'REPLACE')
            elif name in row:
                obj.vertex_groups[name].remove([i])


def convert(op, context, ref, meshes):
    panels = [ob for ob in meshes if ob.get(KEY)]
    if not panels:
        return
    plan = (physics.Plan.load(ref[physics.KEY_PLAN]) if physics.KEY_PLAN in ref
            else physics.Plan({}, [], [], [], 0, 1.))
    driven = {name for path in plan.paths for name in path.targets}
    for obj in panels:
        try:
            anchor, centers, t, factor, rows, fields, ordered = _fit(obj, ref, driven)
        except ValueError as err:
            op.report({'WARNING'}, T("mhwi.quick.cloth_names").format(names=f"{obj.name} ({err})"))
            continue
        names = _bones(context, ref, anchor, centers)
        _weights(obj, names, anchor, rows, t, factor)
        key = "cloth:" + names[0]
        # Use the body's existing lower-body collision objects. No extra
        # PhysBone or whole duplicate set of CCL entries is introduced.
        cols = [c for c in plan.colliders if c.bone and not c.fields.get("insideBounds")
                and c.fields.get("shapeType") in (0, 1)
                and re.search(r"hip|pelvis|thigh|leg|knee|shin|腰|脚|膝", c.bone, re.I)]
        plan.chains[key] = physics.Chain(names[0], (), fields, cols, key, {})
        axis = np.linspace(0., 1., len(names)).tolist()
        plan.paths.append(physics_plan.Path(key, names[:-1], axis[:-1], True, names))
        op.report({'INFO'}, T("mhwi.quick.cloth_strip").format(name=obj.name, n=len(names),
                                                               count=len(rows), fixed=int((factor == 0).sum())))
        if not ordered:
            op.report({'WARNING'}, T("mhwi.quick.cloth_order").format(name=obj.name))
    ref[physics.KEY_PLAN] = plan.dump()
