"""Integration test with an unpacked avatar and RE Chain Editor.

blender -b --factory-startup --python-exit-code 1 --python tests/blender_unity_physics.py \
    -- MHWS <source folder> <prefab path> [outfit prefab ...]
Only run on a disposable factory scene. Export files live in a temporary directory.
Insert --reopen before the game to build in a fresh process without source paths.
"""
import hashlib
import importlib
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import addon_utils
import bpy
from mathutils import Quaternion, Vector


def check_export(game, core, col, src, target, plan, groups, report):
    """Compare the actual exported filters against the ORIGINAL component lists.

    These fixtures fit in the budget and have all their attachment bones.
    Both editor exporters sort groups and collision roots by name.
    """
    def editor(name):
        return importlib.import_module("RE-Chain-Editor-DimFork.modules." + name)

    convert = importlib.import_module(core + "chain_convert")
    chain2 = convert.is_chain2(game)
    version = int(convert.chain_version(game))
    classify = importlib.import_module(core + "chain_classifier").classify_heads
    heads = {p.targets[0]: target.data.bones[p.targets[0]] for p, _ in groups.values()}
    types = classify(heads, {n for p, _ in groups.values() for n in p.targets}, region_defaults=False)
    expected = {}
    for g, (p, _) in groups.items():
        refs = plan.chains[p.component].colliders
        expected[g] = {c for c in refs if not c.fields["insideBounds"]
                       and types[p.targets[0]] != "body_jiggle"}
    sources = [c for c in plan.colliders if any(c in refs for refs in expected.values())]
    with tempfile.TemporaryDirectory() as folder:
        path = str(Path(folder) / f"test{convert.chain_ext(game)}.{version}")
        errors = editor("blender_re_chain").chainStructureErrors(col)
        assert not errors, errors
        assert editor("blender_re_chain").exportChainFile(path, {"targetCollection": col.name}, version, chain2)
        if chain2:
            data = editor("file_re_chain2").readREChain2(path)
            if sources:
                clsp = bpy.data.collections[report["clsp"]]
                errors = editor("blender_re_clsp").clspStructureErrors(clsp)
                assert not errors, errors
                clsp_path = str(Path(folder) / "test.clsp.3")
                assert editor("blender_re_clsp").exportCLSPFile(clsp_path, {"targetCollection": clsp.name}, 3)
                shapes = editor("file_re_clsp").readRECLSP(clsp_path).clspEntryList
            else:
                assert report["clsp"] is None
                shapes = []
            if game == "MHWS":
                assert data.Header.calculateStepTime == convert.chain2_header(game)["calculateStepTime"]
            assert all(c.unknBitFlag1 == 0 for c in shapes)
            bits = [c.unknBitFlag0 & 0xffffffff for c in shapes]
        else:
            data = editor("file_re_chain").readREChain(path)
            shapes = data.ChainCollisionList
            bits = [c.collisionFilterFlags & 0xffffffff for c in shapes]
    assert len(data.ChainGroupList) == len(groups)
    assert len(bits) == len(sources), (len(bits), len(sources))
    assert all(b and not b & (b - 1) for b in bits)
    assert len(set(bits)) == len({frozenset(g for g in expected if c in expected[g]) for c in sources})
    physics = importlib.import_module(core + "unity.physics")
    hash_bone = editor("blender_re_chain").hash_wide
    frames = {hash_bone(b.name): target.matrix_world @ b.matrix_local for b in target.data.bones}
    for c, s in zip(sources, shapes):
        centre, axis, radius, half = physics.collider_world(src, c, plan.scale)
        frame = frames[s.jointNameHash]
        if c.bone is None:
            assert c.fields["shapeType"] == 2 and s.jointNameHash == hash_bone("root")
        if c.fields["shapeType"] == 2:
            assert s.chainCollisionShape == 4
            if chain2:
                normal = Vector((s.x1, s.y1, s.z1))
                point = -s.collisionCapsuleStartRadius * normal
            else:
                normal = Quaternion((s.rotOffsetW, s.rotOffsetX, s.rotOffsetY, s.rotOffsetZ)) @ Vector((0, 1, 0))
                point = Vector((s.posX, s.posY, s.posZ))
            assert abs(axis.dot(frame @ point - centre)) < 1e-5
            assert abs(axis.dot(frame.to_3x3() @ normal)) > .9999
            continue
        assert s.chainCollisionShape == (1 if chain2 else 2) and s.jointNameHash == s.pairJointNameHash
        a = (s.x1, s.y1, s.z1) if chain2 else (s.posX, s.posY, s.posZ)
        b = (s.x2, s.y2, s.z2) if chain2 else (s.pairPosX, s.pairPosY, s.pairPosZ)
        assert (frame @ Vector(a) - (centre - axis * half)).length < 1e-5, c.name
        assert (frame @ Vector(b) - (centre + axis * half)).length < 1e-5, c.name
        assert abs((s.collisionSphereRadius if chain2 else s.radius) - max(radius, physics.MIN_RADIUS)) < 1e-6
    enabled = 65536 if chain2 else 32
    for obj, g in zip(sorted(groups, key=lambda o: o.name), data.ChainGroupList):
        assert g.clspFlags1 == 0 and not g.attrFlags & 8
        assert bool(g.attrFlags & enabled) == bool(expected[obj])
        path, nodes = groups[obj]
        assert len(g.nodeList) == len(nodes)
        # RE resolves a group from its terminal joint and walks up the skeleton.
        assert g.terminateNodeNameHash == hash_bone(path.targets[-1]), obj.name
        bone = target.data.bones[path.targets[-1]]
        for name in reversed(path.targets):
            assert bone and bone.name == name, (obj.name, name)
            bone = bone.parent
        if not chain2:
            assert g.collisionFilterFlags == -1
            assert all(n.collisionFilterFlags == g.clspFlags0 for n in g.nodeList)
        actual = {c for c, b in zip(sources, bits) if b & g.clspFlags0}
        assert actual == expected[obj], (obj.name, [c.name for c in actual ^ expected[obj]])
        for i, n in enumerate(g.nodeList):
            assert bool(n.collisionShape) == bool(i and actual), (obj.name, i, n.collisionShape)
    print("MASK", game, len(bits), "shapes", len(set(bits)), "bits",
          sum(map(len, expected.values())), "links", len(groups)*len(bits), "pairs checked", flush=True)


def existing_plane(context, arm, bone, mask):
    mod = importlib.import_module("RE-Chain-Editor-DimFork.modules.re_chain_shapes")
    col = bpy.data.collections.new("existing.clsp")
    col["~TYPE"] = "RE_CLSP_COLLECTION"
    context.scene.collection.children.link(col)
    root = mod.createPlaneCollision("Existing plane", col, arm, bone, Vector((0, 1, 0)), -.3)
    pg = root.re_chain_chaincollision
    pg.clspBitFlag0, pg.clspBitFlag1 = mask, 0
    return root


def legacy_check(physics, context, core, game):
    """An old graft's *_End can have children. Never treat it as a source."""
    leaf = "LS_Veil_Frill.001"
    end = leaf + "_End"

    def rig(name, names):
        arm = bpy.data.objects.new(name, bpy.data.armatures.new(name))
        context.scene.collection.objects.link(arm)
        context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode='EDIT')
        previous = None
        for i, n in enumerate(names):
            b = arm.data.edit_bones.new(n)
            b.head, b.tail = (0, 0, i), (0, 0, i + .2)
            b.parent = previous
            previous = b
        bpy.ops.object.mode_set(mode='OBJECT')
        return arm

    src = rig("Source", [leaf])
    fields = dict(endpointPosition=(.01, .06, -.02), limitType=1, radius=.02, allowCollision=0,
                  maxAngleX=40, limitRotation=(0, 0, 0))
    def shape(name, kind, y, inside=0, radius=.01):
        f = dict(shapeType=kind, insideBounds=inside, radius=radius, height=.1,
                 position=(0, y, 0), rotation=(0, 0, 0, 1), bonesAsSpheres=1)
        return physics.Collider(leaf, [], f, name)

    # Parent stretches X by 3. A quarter turn about Z maps the child's
    # +Y onto -X. Check against hand-computed Unity coordinates, independently
    # of the geometry calculation used for export readback.
    nested = shape("nested", 1, .2)
    nested.chain = [((.1, 0, 0), (0, 0, 0, 1), (3, 1, 1)),
                    ((.1, 0, 0), (0, 0, 2**-.5, 2**-.5), (1, 2, 1))]
    centre, axis, radius, half = physics.collider_world(src, nested, 1.5)
    frame, head = physics.unity_frame(src, leaf)
    basis = frame @ physics.Cm
    assert (centre - head - basis @ Vector((-1.2, 0, 0))).length < 1e-6, centre
    assert (axis - basis @ Vector((-1, 0, 0))).length < 1e-6
    assert abs(radius - .015) < 1e-6 and abs(half - .435) < 1e-6

    # A ground plane inherits the avatar origin, including the shift baked
    # into the meshes. The Hips bone is not part of its transform.
    src["mtk_unity_port_origin"] = (.1, -.2, .03)
    floor = shape("Ground", 2, .01)
    floor.bone = None
    floor.chain = [((0, .02, 0), (0, 0, 0, 1), (1, 2, 1))]
    centre, axis, _, _ = physics.collider_world(src, floor, 1.5)
    assert (centre - Vector((.1, -.2, .09))).length < 1e-6
    assert (axis - Vector((0, 0, 1))).length < 1e-6

    # Only the plane touches the generated endpoint. It starts facing away.
    cols = [shape(str(i), 0, .5 + i * .01) for i in range(33)]
    cols[-1] = nested
    cols.extend([shape("plane", 2, .065), shape("inward", 1, 0, 1),
                 shape("pin", 0, 0, 1, 0)])
    chain = physics.Chain(leaf, set(), fields, cols, "0:1", {})
    with patch.object(physics, "bone_map", return_value={}):
        for names in ([leaf, end], [leaf, end, "child"]):
            target = rig("Old", names)
            paths = physics.physics_plan.plan_paths(src.data.bones, chain, True, [])
            plan = physics.Plan({chain.key: chain}, cols, paths, [], 0, 1.5)
            physics.finish_graft(context, src, target, plan, legacy=True)
            p, = physics.Plan.load(target[physics.KEY_PLAN]).paths
            assert p.bones == [leaf] and p.source(1) is None
            assert (p.targets[-1] == end) == (len(names) == 2)
            assert end not in src.data.bones
            if len(names) == 2 and game == "MHWS":
                # A PhysBone with an empty list still exports its chain.
                bare = physics.Chain(leaf, set(), dict(fields, colliderRefsEmpty=True), [], chain.key, {})
                empty = physics.Plan({bare.key: bare}, [], [p], [], 0, 1.5)
                target[physics.KEY_PLAN] = empty.dump()
                before = {c for c in bpy.data.collections if c.get("~TYPE") == "RE_CLSP_COLLECTION"}
                rep = physics.build(context, game, src, target, None, "NoColliders")
                assert before == {c for c in bpy.data.collections if c.get("~TYPE") == "RE_CLSP_COLLECTION"}
                col = bpy.data.collections[rep["collection"]]
                groups = physics._bound_groups(col, target, [p])
                pre = importlib.import_module(core + "pre_export_physics")
                assert not any(c == "no_collision" for _, c, _ in pre.value_problems(col, None, target))
                check_export(game, core, col, src, target, empty, groups, rep)
            if len(names) == 3:
                bones = target.data.bones
                assert bones["child"].parent == bones[end]
                delta = bones[p.targets[-1]].head_local - bones[leaf].head_local
                expected = physics.unity_frame(src, leaf)[0] @ physics.Cm @ Vector(fields["endpointPosition"])
                assert (delta - expected * 1.5).length < 1e-6
                existing = existing_plane(context, target, leaf, 1 << 21)
                existing_plane(context, src, leaf, 1 << 22)  # unrelated rig
                rep = physics.build(context, game, src, target, None, "Legacy")
                assert rep["groups"] == 1 and rep["limits"] == 1, rep
                assert rep["inside_skipped"] == ["inward", "pin"] and rep["planes_flipped"] == ["plane"], rep
                assert (rep["colliders"], rep["slots"], len(rep["contacts"])) == (34, 1, 1), rep
                col = bpy.data.collections[rep["collection"]]
                groups = physics._bound_groups(col, target, [p])
                group, = groups
                assert not rep["slot_conflicts"]
                assert existing.re_chain_chaincollision.clspBitFlag0 == 1 << 21
                assert group.re_chain_chaingroup.clspFlags0 == (1 << 22 if game == "MHWS" else 1)
                _, nodes = next(iter(groups.values()))
                assert abs(nodes[-1].re_chain_chainnode.collisionRadius - .03) < 1e-7
                check_export(game, core, col, src, target, plan, groups, rep)
                nodes[0].constraints["BoneName"].subtarget = end
                try:
                    physics._bound_groups(col, target, [p])
                except ValueError as e:
                    assert "unexpected PhysBone bindings" in str(e)
                else:
                    raise AssertionError("accepted a mismatched source node")
    print("PASS legacy tails, endpoint placement, bindings and angle limits")


def main(game=None, folder=None, prefab=None, *outfits, reopen=False):
    addon = "Modding-Toolkit-dev"
    for name in ("RE-Mesh-Editor", "RE-Chain-Editor-DimFork", addon):
        assert addon_utils.enable(name, default_set=True), name
    core = addon + ".core."
    physics = importlib.import_module(core + "unity.physics")
    assert Path(physics.__file__).resolve().parents[2] == Path(__file__).resolve().parents[1]
    flow = importlib.import_module(core + "unity.quick_flow")
    quick = importlib.import_module(core + "quick_chain_ops")
    context = bpy.context
    if game == "--resume":
        game, digest = outfits
        assert bpy.ops.wm.open_mainfile(filepath=folder, load_ui=False) == {'FINISHED'}
        src = bpy.data.objects[prefab]
        assert snapshot_digest(src[flow.qm.KEY_REF], physics) == digest
        with patch.object(physics.import_ops, "sources_of", side_effect=AssertionError("source lookup")), \
             patch.object(physics, "gather", side_effect=AssertionError("prefab lookup")):
            verify_build(game, core, physics, flow, quick, context, src)
        return
    if not folder:
        return legacy_check(physics, context, core, game or "MHWS")
    ws = getattr(context.scene, game.lower() + "_quick_ws")
    ws.source_kind = 'VRCHAT'
    ws.liltoon_sources.add().path = folder
    ws.liltoon_prefab = prefab
    for outfit in outfits:
        ws.unity_outfits.add().path = outfit
    assert bpy.ops.mt.unity_import(ws_attr=game.lower() + "_quick_ws") == {'FINISHED'}
    src = flow.unity_armature(context)
    flow._select(context, src)
    ops = getattr(bpy.ops, game.lower())
    assert ops.quick_tpose() == {'FINISHED'}
    flow._select(context, src)
    assert ops.quick_convert() == {'FINISHED'}
    if reopen:
        digest = snapshot_digest(src[flow.qm.KEY_REF], physics)
        ws.liltoon_sources.clear()
        ws.unity_outfits.clear()
        ws.liltoon_prefab = ""
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "converted.blend")
            assert bpy.ops.wm.save_as_mainfile(filepath=path, copy=True, relative_remap=False) == {'FINISHED'}
            subprocess.run([bpy.app.binary_path, "-b", "--factory-startup", "--python-exit-code", "1",
                            "--python", str(Path(__file__).resolve()), "--", "--resume",
                            path, src.name, game, digest], check=True)
        print("PASS save/reopen", game, digest, flush=True)
        return
    verify_build(game, core, physics, flow, quick, context, src)


def snapshot_digest(target, physics):
    return hashlib.sha256(target[physics.KEY_PLAN].encode("utf8")).hexdigest()


def verify_build(game, core, physics, flow, quick, context, src):
    target = src[flow.qm.KEY_REF]
    plan = physics.Plan.load(target[physics.KEY_PLAN])
    print("PLAN", len(plan.chains), len(plan.paths), len(plan.colliders),
          "skipped", plan.missing_roots, plan.notes[:12], flush=True)
    assert plan.paths
    for path in plan.paths:
        assert len(path.targets) == len(path.bones) + int(path.endpoint)
        if path.endpoint:
            end = target.data.bones[path.targets[-1]]
            assert end.parent.name == path.targets[-2]
            assert path.source(len(path.targets) - 1) is None
            assert path.sample(len(path.targets) - 1) == 1.0
            assert (end.head_local - end.parent.head_local).length > 1e-7
    flow._select(context, target)
    before = set(bpy.data.collections)
    with patch.object(physics, "_make_colliders", side_effect=ValueError("simulated failure")):
        try:
            physics.build(context, game, src, target, None, "rollback")
        except ValueError as error:
            assert str(error) == "simulated failure", error
        else:
            raise AssertionError("fault injection did not run")
    assert before <= set(bpy.data.collections)
    assert not any(c.name.startswith("rollback.") for c in bpy.data.collections)
    kind = importlib.import_module(core + "chain_convert").chain_ext(game).lstrip(".")
    assert quick._own_collection(target, kind) is None
    flow._select(context, target)
    reports = []
    build = physics.build

    def record(*args, **kwargs):
        reports.append(build(*args, **kwargs))
        return reports[-1]

    with patch.object(physics, "build", record):
        assert bpy.ops.modder.quick_create_chains(game=game) == {'FINISHED'}
    col = context.scene.re_chain_toolpanel.chainCollection
    groups = physics._bound_groups(col, target, plan.paths)
    assert len(groups) == len(plan.paths)
    before = set(bpy.data.objects), set(bpy.data.collections)
    flow._select(context, target)
    assert bpy.ops.modder.quick_create_chains(game=game) == {'FINISHED'}
    assert before == (set(bpy.data.objects), set(bpy.data.collections))
    assert bpy.ops.mt.unity_model(game=game) == {'FINISHED'}
    # A collection is not proof that every required binding still exists.
    first = next(iter(groups.values()))[1][0].constraints["BoneName"]
    saved = first.subtarget
    first.subtarget = "damaged binding"
    messages = []
    op = SimpleNamespace(report=lambda level, msg: messages.append((level, msg)))
    try:
        assert not flow.run_model(op, context, game)
        assert 'ERROR' in messages[-1][0] and "Missing RE Chain" in messages[-1][1]
        assert before == (set(bpy.data.objects), set(bpy.data.collections))
    finally:
        first.subtarget = saved
    if game == "MHWS":
        conv = importlib.import_module(core + "chain_convert")
        pre = importlib.import_module(core + "pre_export_physics")
        header = next(o.re_chain_header for o in col.all_objects if o.get("TYPE") == "RE_CHAIN_HEADER")
        assert header.calculateStepTime == conv.chain2_header(game)["calculateStepTime"]
        problems = pre.value_problems(col, conv.chain2_header(game), target)
        assert not [p for p in problems if p[1] == "header"], problems
        print("STEP", header.calculateStepTime, flush=True)
    for path, nodes in groups.values():
        assert nodes[-1].re_chain_chainnode.angleMode == "0"
    check_export(game, core, col, src, target, plan, groups, reports[-1])
    print("PASS Unity physics", game, len(groups), "groups, rollback and retry", flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    reopen = args[:1] == ["--reopen"]
    main(*(args[1:] if reopen else args), reopen=reopen)
