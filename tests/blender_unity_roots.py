"""Trace PhysBone roots across FBX import, outfit merging and chain culling.

Run in a disposable Blender scene, with the same mesh defaults as quick make.
blender -b --factory-startup --python-exit-code 1 --python tests/blender_unity_roots.py \
    -- <Assets> <avatar.prefab> [outfit.prefab ...] [--convert]

--convert also checks which imported meshes reach the MHWS mesh collection.
Add --pose Spine_1 15 or --pose L_Thigh 20 to count moving vertices after
conversion. Each test rotates one target bone around local X and restores it.
No package, prefab, FBX or blend file is written.
"""
import argparse
import importlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

import addon_utils
import bpy


def emit(stage, **values):
    print("AUDIT", stage, json.dumps(values, ensure_ascii=False), flush=True)


def unity_path(go):
    """Display quoted Unicode names without changing the resolver's input."""
    names, seen = [], set()
    while go is not None and go not in seen:
        seen.add(go)
        name = go.name
        if name.startswith('"'):
            try:
                name = json.loads(name)
            except ValueError:
                pass
        names.append(name)
        go = go.parent
    return "/".join(reversed(names))


def inspect_roots(imp, physics, sources, paths, body, raw, excluded):
    ps = imp.prefab_scene
    reader = ps.Reader(imp._asset_path(sources.guids))
    scopes = [(p, reader.read(p)) for p in paths]
    components = {}
    for k, (_, sc) in enumerate(scopes):
        # Unpacked prefabs reference model meshes without instantiating an FBX.
        ps.all_meshes(sc, reader)
        seen = set()
        for fid, c in sc.comps.items():
            if c in seen or not c.live() or "ignoreTransforms" not in c.refs:
                continue
            seen.add(c)
            components[f"{k}:{fid}"] = ps._root(sc, c)

    before = physics.prepare_graft(body, sources)
    bones = set(body.data.bones.keys())
    weighted = imp.chain_cull.weighted_bones(body)
    removed, count, kept = imp._cull(bpy.context, body, scopes)
    after = physics.prepare_graft(body, sources)
    lost = bones - set(body.data.bones.keys())
    assert len(lost) == count and not lost & weighted, (lost, count, lost & weighted)
    assert len(components) == len(before.chains) + before.skipped == len(after.chains) + after.skipped
    emit("cull", active=len(components), roots_before=len(before.chains), roots_after=len(after.chains),
         bones_before=len(bones), bones_after=len(body.data.bones), dropped=sorted(lost),
         dropped_roots=removed, protected_roots=kept)

    for key, go in components.items():
        pre = before.chains[key].root if key in before.chains else None
        post = after.chains[key].root if key in after.chains else None
        if post and pre == post:
            continue
        # A same-name bone can belong to a different hierarchy. Report both
        # the Unity path and candidates, without assuming identity by name.
        name = go.name if go else None
        if go and go.fbx and go.node >= 0:
            name = go.fbx.nodes[go.node].name
        candidates = []
        for path, (nodes, _, _) in reader._trees.items():
            for n in nodes:
                if n.name == name:
                    candidates.append(dict(model=Path(path).name, kind=n.kind,
                                           parent=nodes[n.parent].name if n.parent >= 0 else None,
                                           imported=path in raw, bone=n.name in raw.get(path, set())))
        emit("root", key=key, path=unity_path(go) if go else None, candidates=candidates,
             before=pre, after=post, removed=pre in lost)
    for mesh, groups in excluded.items():
        if groups & lost:
            emit("excluded_mesh", mesh=mesh, weighted_to_removed_names=sorted(groups & lost))
    return after


def probe_motion(ref, meshes, poses):
    import numpy as np
    from mathutils import Matrix

    def positions():
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        out = {}
        for ob in meshes:
            obj = ob.evaluated_get(graph)
            xyz = np.empty(3 * len(obj.data.vertices), dtype=np.float32)
            obj.data.vertices.foreach_get("co", xyz)
            world = np.asarray(obj.matrix_world)
            out[ob.name] = xyz.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]
        return out

    base = positions()
    emit("vertices", counts={name: len(pts) for name, pts in base.items()})
    for name, degrees in poses:
        bone = ref.pose.bones[name]
        saved = bone.matrix_basis.copy()
        try:
            bone.matrix_basis = saved @ Matrix.Rotation(math.radians(float(degrees)), 4, 'X')
            moved = {}
            for mesh, points in positions().items():
                displacement = np.linalg.norm(points - base[mesh], axis=1)
                moved[mesh] = int(np.count_nonzero(displacement > 1e-5))
            emit("pose", bone=name, degrees=float(degrees), moved=moved)
        finally:
            bone.matrix_basis = saved
            bpy.context.view_layer.update()


def main(folder, avatar, outfits, convert, pose):
    assert bpy.app.background and not bpy.data.filepath, "Use -b --factory-startup"
    addon = "Modding-Toolkit-dev"
    for name in ("RE-Mesh-Editor", "RE-Chain-Editor-DimFork", addon):
        assert addon_utils.enable(name, default_set=True), name
    flow = importlib.import_module(addon + ".core.unity.quick_flow")
    physics = importlib.import_module(addon + ".core.unity.physics")
    pose_bake = importlib.import_module(addon + ".core.pose_bake")
    imp = flow.import_ops
    assert Path(imp.__file__).resolve().parents[2] == Path(__file__).resolve().parents[1]
    ctx = bpy.context
    ws = ctx.scene.mhws_quick_ws
    ws.source_kind = "VRCHAT"
    ws.liltoon_sources.add().path = folder
    ws.liltoon_prefab = avatar
    for path in outfits:
        ws.unity_outfits.add().path = path
    sources = imp.sources_of(ws)
    raw, excluded = defaultdict(set), {}
    import_fbx, remove = imp._import_fbx, imp._remove

    def capture(context, path, collection):
        objects = import_fbx(context, path, collection)
        raw[path].update(b.name for o in objects if o.type == "ARMATURE" for b in o.data.bones)
        roots = {n.name for n in imp.fbx_tree.read_tree(path) if n.kind == "Root"}
        for o in objects:
            if o.type == "ARMATURE":
                emit("fbx", model=Path(path).name, armature=o.name, bones=len(o.data.bones),
                     roots=[b.name for b in o.data.bones if not b.parent])
            elif o.type == "MESH" and roots:
                for name in roots.intersection(o.vertex_groups.keys()):
                    idx = o.vertex_groups[name].index
                    count = sum(g.group == idx and g.weight > 0 for v in o.data.vertices for g in v.groups)
                    if count:
                        assert name in raw[path], (o.name, name)
                        emit("skin_root", model=Path(path).name, mesh=o.name, bone=name, weighted=count)
        return objects

    def exclude(ob):
        names = {g.index: g.name for g in ob.vertex_groups}
        excluded[ob.name] = {names[g.group] for v in ob.data.vertices for g in v.groups
                             if g.weight > 0 and g.group in names}
        remove(ob)

    with patch.object(imp, "_import_fbx", capture), patch.object(imp, "_remove", exclude):
        rep = imp.import_unity(ctx, sources, avatar, outfits, cull=False, require_armature=True)
    body = rep["armature"]
    assert body is not None, rep["notes"]
    for row in rep["merged"]:
        missing = set(row["names"].values()) - set(body.data.bones.keys())
        emit("merge", armature=row["armature"], mode=row["mode"], matched=row["merged"],
             added=row["added"], renamed=len(row["renamed"]), missing=sorted(missing))
        assert not missing, (row["armature"], missing)
    plan = inspect_roots(imp, physics, sources, [avatar, *outfits], body, raw, excluded)
    branches = defaultdict(list)
    for path in plan.paths:
        branches[path.component].append(path.bones)
    for key, paths in branches.items():
        if len(paths) > 1:
            emit("branches", root=plan.chains[key].root, paths=paths)
    meshes = {o for o in rep["collection"].all_objects if o.type == "MESH"}
    detached = meshes - set(pose_bake.attached_meshes(body))
    emit("binding", imported=len(meshes), detached=sorted(o.name for o in detached))
    if convert or pose:
        flow._select(ctx, body)
        assert bpy.ops.mhws.quick_tpose() == {"FINISHED"}
        flow._select(ctx, body)
        assert bpy.ops.mhws.quick_convert() == {"FINISHED"}
        ref = body[flow.qm.KEY_REF]
        saved = physics.Plan.load(ref[physics.KEY_PLAN])
        target = set(flow.qm.mesh_collection_of(ref).all_objects)
        emit("converted", retained=len(meshes & target), absent=sorted(o.name for o in meshes - target),
             skipped=saved.missing_roots)
        assert saved.missing_roots == plan.missing_roots, "Root resolution changed after import"
        if pose:
            probe_motion(ref, sorted(meshes & target, key=lambda ob: ob.name), pose)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder")
    parser.add_argument("avatar")
    parser.add_argument("outfits", nargs="*")
    parser.add_argument("--convert", action="store_true")
    parser.add_argument("--pose", action="append", nargs=2, metavar=("BONE", "DEGREES"))
    main(**vars(parser.parse_args(sys.argv[sys.argv.index("--") + 1:])))
