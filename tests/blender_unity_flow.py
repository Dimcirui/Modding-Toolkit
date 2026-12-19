"""Unity quick make in a disposable Blender factory scene.

blender -b --factory-startup --python-exit-code 1 --python tests/blender_unity_flow.py
Append -- MHWS <Assets folder> <avatar prefab> [outfits ...] for a real model.
Add --static to simulate no PhysBones, --export to also write a temporary mod.
"""
import importlib
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import addon_utils
import bpy


def synthetic(flow, physics, quick):
    ctx = bpy.context
    ws = ctx.scene.mhws_quick_ws
    imp, qm = flow.import_ops, flow.qm

    def rig(name):
        ob = bpy.data.objects.new(name, bpy.data.armatures.new(name))
        ctx.scene.collection.objects.link(ob)
        return ob

    def expect_error(fn, *args, **kw):
        try:
            fn(*args, **kw)
        except ValueError:
            return
        raise AssertionError(f"{fn.__name__} accepted invalid input")

    src, ref, other = rig("Avatar"), rig("Target"), rig("Other")
    qm.link_pair(src, ref, keep_twist=False)
    src[qm.KEY_DONE_SRC] = ref[qm.KEY_DONE] = True
    ref[qm.KEY_GAME] = "MHWS"
    src[imp.KEY_SOURCE] = json.dumps(dict(prefab="body.prefab", outfits=["dress.prefab"]))
    other[imp.KEY_SOURCE] = json.dumps(dict(prefab="body.prefab", outfits=[]))
    for bad in ({"fbx": None}, {"owners": []}, {"names": {"model": [1]}}, {"outfits": [" "]},
                {"merge_roots": {"coat": ["unknown"]}}):
        assert imp.read_source({imp.KEY_SOURCE: json.dumps(dict(prefab="body.prefab", **bad))}) is None
    ws.liltoon_prefab = "body.prefab"
    flow._select(ctx, other)
    assert flow.unity_armature(ctx, ws) == other and qm.source_of(ctx) == other
    ws.unity_outfits.add().path = "dress.prefab"
    assert flow.unity_armature(ctx, ws) == src
    ws.unity_outfits[0].path = "wrong.prefab"
    expect_error(flow.unity_armature, ctx, ws)
    ws.unity_outfits[0].path = "dress.prefab"
    other[imp.KEY_SOURCE] = src[imp.KEY_SOURCE]
    bpy.ops.object.select_all(action='DESELECT')
    expect_error(flow.unity_armature, ctx, ws)
    flow._select(ctx, ref)
    assert flow.unity_armature(ctx, ws) == src
    messages = []
    op = SimpleNamespace(report=lambda level, text: messages.append((level, text)))
    empty = physics.Plan({}, [], [], [], 0, 1.).dump()
    ref[physics.KEY_PLAN] = empty
    with patch.object(imp, 'sources_of', side_effect=AssertionError('reopened prefab')):
        assert flow.run_model(op, ctx, "MHWS") == ref
        ref[physics.KEY_PLAN] = '{"paths":[]}'
        assert not flow.run_model(op, ctx, "MHWS") and 'ERROR' in messages[-1][0]
        damaged = dict(json.loads(empty), colliders=[["arm", [], {}, "sphere"]],
                       chains={"0:1": ["arm", {}, [-1]]})
        expect_error(physics.Plan.load, json.dumps(damaged))
        expect_error(physics.Plan.load, json.dumps(dict(json.loads(empty), scale=0)))
        ref[physics.KEY_PLAN] = empty
        assert not flow.run_model(op, ctx, "RE4") and 'MHWS' in messages[-1][1]
        ref[qm.KEY_SRC] = other
        assert not flow.run_model(op, ctx, "MHWS") and 'ERROR' in messages[-1][0]
        ref[qm.KEY_SRC] = src
    print("PASS source, outfit, selected pair, static snapshot and mismatch checks")

    def bound(arm, kind):
        c = bpy.data.collections.new("part." + kind)
        c["~TYPE"] = "RE_CLSP_COLLECTION" if kind == "clsp" else "RE_CHAIN_COLLECTION"
        ctx.scene.collection.children.link(c)
        ob = bpy.data.objects.new("bound", None)
        c.objects.link(ob)
        ob["TYPE"] = "RE_CHAIN_NODE" if kind != "clsp" else "RE_CHAIN_COLLISION_SINGLE"
        con = ob.constraints.new("COPY_LOCATION")
        con.name, con.target = "BoneName", arm
        return c

    for kind in ("chain2", "clsp", "chain"):
        bound(other, kind)
        assert quick._own_collection(ref, kind, scene=ctx.scene) is None
        mine = bound(ref, kind)
        assert quick._own_collection(ref, kind, scene=ctx.scene) == mine
        bound(ref, kind)
        expect_error(quick._own_collection, ref, kind, scene=ctx.scene)
    print("PASS per-rig physics collection selection and ambiguity")

    def fail(context, path, coll):
        ob = bpy.data.objects.new("Partial", None)
        coll.objects.link(ob)
        ob[imp.KEY_SOURCE] = src[imp.KEY_SOURCE]
        flow._select(ctx, ob)
        raise ValueError("interrupted FBX")

    before = set(bpy.data.objects), set(bpy.data.collections)
    with patch.object(imp.prefab_scene.Reader, 'read', return_value=imp.prefab_scene.Scope()), \
         patch.object(imp.prefab_scene, 'all_meshes', return_value=[("a.fbx", "body", object(), True)]), \
         patch.object(imp.fbx_tree, 'is_binary_fbx', return_value=True), \
         patch.object(imp, '_import_fbx', fail):
        expect_error(imp.import_unity, ctx, SimpleNamespace(guids={}), "a.prefab", require_armature=True)
    assert before == (set(bpy.data.objects), set(bpy.data.collections))
    assert ctx.active_object == ref and ref.select_get()
    print("PASS interrupted import restored selection and preserved existing objects")

    # An unpacked outfit's renamed joints still belong to its own branch
    # during both chain culling and PhysBone planning.
    ps = imp.prefab_scene
    sc = ps.Scope()
    a, b = ps.GameObject("Armature"), ps.GameObject("Armature")
    sc.objects = {10: a, 20: b}
    record = dict(fbx="body", owners={"body": 0, "a": 0, "b": 0},
                  names={"a": {"Ribbon": "Ribbon_A"}, "b": {"Ribbon": "Ribbon_B"}},
                  merge_roots={"a": [10], "b": [20]})
    bones = {"Ribbon", "Ribbon_A", "Ribbon_B"}
    resolve = imp.bone_resolver(record, 0, sc, bones)
    go = ps.GameObject("Ribbon")
    assert resolve(go) == "Ribbon"
    go.parent = b
    assert resolve(go) == "Ribbon_B"
    go.parent = a
    assert resolve(go) == "Ribbon_A"
    bones.remove("Ribbon_A")
    assert resolve(go) is None
    print("PASS same-named outfit joints remain scoped after merging and culling")

    # Only complete local transforms under the primary model root can be
    # anchored without a bone. Reject an outfit, a broken chain and a cycle.
    sc = ps.Scope()
    root, go, hair = ps.GameObject("Avatar"), ps.GameObject("Ground"), ps.GameObject("Hair")
    root.fbx = ps.Model("model.fbx", "guid", [])
    go.parent, go.tf = root, ((0, .03, 0), (0, 0, 0, 1), (1, 1, 1))
    col, pb = ps.Component("MonoBehaviour", go), ps.Component("MonoBehaviour", hair)
    col.physics, col.refs = {"shapeType": 2}, {"rootTransform": [0]}
    pb.physics, pb.refs = {}, {"rootTransform": [0], "ignoreTransforms": [], "colliders": [1]}
    sc.roots, sc.comps = [root], {1: col, 2: pb}
    record = dict(fbx="model.fbx", prefab=__file__)

    def gather(*scopes):
        with patch.object(ps.Reader, "read", side_effect=scopes):
            return physics.gather(SimpleNamespace(guids={}), record, {"Hair"})

    _, cols, notes = gather(sc)
    assert not notes and len(cols) == 1 and cols[0].bone is None and cols[0].chain == [go.tf]
    record["outfits"] = [__file__]
    assert not gather(ps.Scope(), sc)[1]
    record["outfits"] = []
    for parent in (None, go, ps.GameObject("Unknown")):
        go.parent = parent
        _, cols, notes = gather(sc)
        assert not cols and notes
    print("PASS avatar root plane, detached, outfit and cyclic transforms")

    # An armature may have more bones than the game's weighted index can fit.
    # Only count bones actually used on exportable faces.
    col = bpy.data.collections.new("sample.mesh")
    col["~TYPE"] = "RE_MESH_COLLECTION"
    ctx.scene.collection.children.link(col)
    col.objects.link(ref)
    bpy.ops.object.mode_set(mode='EDIT')
    for i in range(258):
        ref.data.edit_bones.new(f"joint{i}").tail = (0, 0, 1)
    bpy.ops.object.mode_set(mode='OBJECT')
    me = bpy.data.meshes.new("budget")
    me.from_pydata([(i, i % 2, 0) for i in range(258)], [], [(i, i+1, i+2) for i in range(255)])
    mesh = bpy.data.objects.new("budget", me)
    col.objects.link(mesh)
    for i in range(258):
        mesh.vertex_groups.new(name=f"joint{i}").add([i], 1., 'REPLACE')
    assert "257" in flow._bone_budget_error(ref, "RE4")
    assert flow._bone_budget_error(ref, "MHWS") is None
    mesh.vertex_groups["joint256"].add([256], 0.0001, 'REPLACE')
    assert flow._bone_budget_error(ref, "RE4") is None
    print("PASS game-specific bone budget, loose vertices and tiny weights")


def real(flow, physics, quick, game, folder, prefab, *outfits, static=False, export=False):
    ctx = bpy.context
    ws = flow._ws(ctx, game)
    ws.source_kind = 'VRCHAT'
    ws.liltoon_sources.add().path = folder
    ws.liltoon_prefab = prefab
    for path in outfits:
        ws.unity_outfits.add().path = path
    if static:
        physics.physbone.is_physbone = lambda doc: False
    with tempfile.TemporaryDirectory() as tmp:
        ws.mods_dir, ws.mod_name = tmp, "QuickFlow"
        assert bpy.ops.mt.unity_model(game=game) == {'FINISHED'}
        ref = ctx.active_object
        plan = physics.Plan.load(ref[physics.KEY_PLAN])
        assert bool(plan.paths) != static
        before = set(bpy.data.objects), set(bpy.data.collections), len(ref.data.bones)
        assert bpy.ops.mt.unity_model(game=game) == {'FINISHED'}
        assert ctx.active_object == ref
        assert before == (set(bpy.data.objects), set(bpy.data.collections), len(ref.data.bones))
        kind = 'chain2' if game == 'MHWS' else 'chain'
        chain = quick._own_collection(ref, kind, scene=ctx.scene)
        if static:
            assert chain is None and quick._own_collection(ref, "clsp", scene=ctx.scene) is None
        else:
            physics._bound_groups(chain, ref, plan.paths)
        print("PASS model and retry", game, len(plan.paths), "groups", flush=True)
        if export:
            if game == 'MHWS':
                settings = ctx.scene.mhw_suite_settings
                settings.mhws_armor_scheme = "mhws_armor_sets.json"
                settings.mhws_selected_armor = "pl001"
                settings.mhws_armor_variant = "mm"
            assert bpy.ops.mt.unity_make_mod(game=game) == {'FINISHED'}
            files = [p for p in Path(tmp).rglob("*") if p.is_file() and p.stat().st_size]
            kinds = {p.name.split(".")[-2] for p in files if "." in p.name}
            assert {"mesh", "mdf2", "tex", "modinfo"} <= kinds, kinds
            if not static:
                assert kind in kinds
            if game == "MHWS":
                from_binding = flow._game_module(game).__package__ + ".batch_export"
                binding = importlib.import_module(from_binding).get_binding
                for typ in ("chain2", "clsp"):
                    col = quick._own_collection(ref, typ, scene=ctx.scene)
                    assert binding(ctx.scene, "pl001", "mm", ws.part, typ) == (col.name if col else "")
            print("PASS temporary export", game, sorted(kinds))


if __name__ == "__main__":
    addon = "Modding-Toolkit-dev"
    for name in ("RE-Mesh-Editor", "RE-Chain-Editor-DimFork", addon):
        assert addon_utils.enable(name, default_set=True), name
    flow = importlib.import_module(addon + ".core.unity.quick_flow")
    physics = importlib.import_module(addon + ".core.unity.physics")
    quick = importlib.import_module(addon + ".core.quick_chain_ops")
    assert Path(flow.__file__).resolve().parents[2] == Path(__file__).resolve().parents[1]
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if args:
        real(flow, physics, quick, *(a for a in args if a not in ("--static", "--export")),
             static="--static" in args, export="--export" in args)
    else:
        synthetic(flow, physics, quick)
